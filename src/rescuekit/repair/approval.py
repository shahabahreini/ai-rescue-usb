# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""The only path that writes to a disk, and it needs a person."""

import difflib
import fcntl
import os
import shutil
import stat
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath

from rescuekit.broker.readers import resolve_target_path
from rescuekit.core.command import run_command
from rescuekit.core.errors import RefusedError, RescueError
from rescuekit.core.models import (
    BlockDevice,
    Proposal,
    ProposalKind,
    ProposalRecord,
    ProposalStatus,
)
from rescuekit.core.paths import APPROVAL_LOCK, REPAIR_ROOT, TARGET_ROOT
from rescuekit.core.text import show_command, visible
from rescuekit.diagnostics import smart
from rescuekit.disks.devices import (
    allow_writes,
    descendants,
    disk_id,
    find_boot_device,
    get_device,
    is_locked,
    list_block_devices,
    lockdown_error,
)
from rescuekit.disks.mounts import (
    FILESYSTEMS,
    is_hibernated_windows,
    is_mounted,
    mount_read_only,
    subvolume_option,
    unmount,
)
from rescuekit.repair.backup import backup_folder, backup_system_files, create_backup
from rescuekit.repair.proposals import (
    ProposalStore,
    erases_data,
    identify_disks,
    involved_devices,
)
from rescuekit.repair.sandbox import run_sandboxed
from rescuekit.systems.layout import place
from rescuekit.systems.selection import deselected

Progress = Callable[[str], None]
_MAX_RESULT = 100_000


@dataclass(frozen=True, slots=True)
class Review:
    """What the approver reads. Built from the devices as they are now, not from the agent."""

    record: ProposalRecord
    action: str
    disk_ids: tuple[str, ...]
    backup_plan: str
    warnings: tuple[str, ...]
    blocked: str = ""

    @property
    def confirmation(self) -> str:
        """What must be typed: one ID for each disk, and ERASE first if data can be lost."""
        words = ("ERASE",) if erases_data(self.record.proposal) else ()
        return " ".join((*words, *self.disk_ids))


def describe_action(proposal: Proposal) -> str:
    """The exact command, with nothing hidden."""
    if proposal.kind is ProposalKind.WRITE_FILE:
        where = place(proposal.target, proposal.subvolume)
        return f"Write {visible(proposal.file_path)} on {visible(where)}"
    text = show_command(proposal.argv)
    if proposal.kind is ProposalKind.CHROOT:
        mounts = [
            f"{visible(place(item.device, item.subvolume))} on {visible(item.path)}"
            for item in proposal.mounts
        ]
        root = visible(place(proposal.target, proposal.subvolume))
        text += "\nRuns inside: " + ", ".join([f"{root} on /", *mounts])
        text += "\nNetwork: " + ("YES" if proposal.network else "no")
    if proposal.devices:
        text += "\nAlso opens: " + ", ".join(proposal.devices)
    return text


def _check_devices(proposal: Proposal, devices: list[BlockDevice]) -> list[BlockDevice]:
    """The disks must still be the ones that were there when the proposal was made."""
    involved = involved_devices(proposal, devices)
    if identify_disks(involved, devices) != proposal.disks:
        raise RefusedError(
            "The disks have changed since this was proposed. Ask for a new proposal."
        )
    boot = find_boot_device(devices)
    if boot and any(disk.path == boot.path for disk in proposal.disks):
        raise RefusedError("The rescue stick itself cannot be a target.")
    affected = {i.path: i for d in involved for i in (d, *descendants(d, devices))}
    # The selected system is only open for reading, and is closed while a repair runs.
    if busy := [
        item.path
        for item in affected.values()
        if any(not Path(point).is_relative_to(TARGET_ROOT) for point in item.mountpoints)
    ]:
        raise RefusedError(f"{', '.join(busy)} is mounted. Unmount it first.")
    return involved


@contextmanager
def _temporary_mount(device: BlockDevice, subvolume: str = "") -> Iterator[Path]:
    mount_read_only(device, REPAIR_ROOT, subvolume)
    try:
        yield REPAIR_ROOT
    finally:
        unmount(REPAIR_ROOT)


def _refuse_hibernated(proposal: Proposal, devices: list[BlockDevice]) -> None:
    affected: dict[str, BlockDevice] = {}
    for item in involved_devices(proposal, devices):
        affected |= {device.path: device for device in (item, *descendants(item, devices))}
    for device in affected.values():
        if device.fstype != "ntfs":
            continue
        with _temporary_mount(device) as root:
            if is_hibernated_windows(root):
                raise RefusedError(
                    f"Windows is hibernated on {device.path}. Start Windows and shut it down first."
                )


def review(store: ProposalStore, proposal_id: str) -> Review:
    record = store.load(proposal_id)
    proposal = record.proposal
    warnings: list[str] = []
    blocked = ""
    try:
        if record.status is not ProposalStatus.PENDING:
            raise RefusedError(f"This proposal is already {record.status}.")
        if problem := lockdown_error():
            raise RefusedError(f"Disk protection is not active: {problem}")
        devices = list_block_devices()
        _check_devices(proposal, devices)
        _refuse_hibernated(proposal, devices)
        for disk in proposal.disks:
            if smart.is_failing(smart.read_smart(disk.path)):
                warnings.append(f"{disk.path} is failing. Copy it with ddrescue first.")
    except RescueError as error:
        blocked = str(error)
    if erases_data(proposal):
        warnings.append("THIS CAN ERASE DATA. It is rarely right for a PC that does not start.")
    if proposal.kind is ProposalKind.CHROOT:
        warnings.append(
            "This runs a program from the broken disk. Reject it if you do not trust it."
        )
    if proposal.network:
        warnings.append("That program can use the network. Allow it only to install packages.")
    if any(item.startswith(("--delete-bootnum", "-B", "-b")) for item in proposal.argv[1:]) and (
        PurePosixPath(proposal.argv[0]).name == "efibootmgr"
    ):
        warnings.append("This changes or removes a firmware entry. Another system may need it.")
    if len(proposal.disks) > 1:
        warnings.append(f"This opens {len(proposal.disks)} disks for writing.")
    folder, durable = backup_folder()
    if not durable:
        warnings.append("Backups are kept in RAM and are lost at power-off. Copy them elsewhere.")
    return Review(
        record,
        describe_action(proposal),
        tuple(disk_id(disk) for disk in proposal.disks),
        f"Partition tables, LUKS headers, firmware entries, EFI partition, /etc and /boot, to "
        f"{folder / proposal.id}",
        tuple(warnings),
        blocked,
    )


@contextmanager
def _single_approval() -> Iterator[None]:
    APPROVAL_LOCK.parent.mkdir(parents=True, exist_ok=True)
    handle = os.open(APPROVAL_LOCK, os.O_CREAT | os.O_RDWR | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    except BlockingIOError as error:
        raise RescueError("Another repair is running.") from error
    finally:
        os.close(handle)


@contextmanager
def _writable_mount(device: BlockDevice, path: Path, subvolume: str) -> Iterator[None]:
    if device.fstype not in FILESYSTEMS:
        raise RefusedError(f"{device.path} has no filesystem that can be mounted for a repair.")
    options = ",".join(("rw,nosuid,nodev", *subvolume_option(device, subvolume)))
    driver = FILESYSTEMS[device.fstype][0]
    run_command(["mount", "-t", driver, "-o", options, device.path, str(path)], check=True)
    try:
        yield
    finally:
        run_command(["umount", str(path)], timeout=300, check=True)


@contextmanager
def _repair_root(proposal: Proposal, devices: list[BlockDevice]) -> Iterator[Path]:
    """Mount the target and its extra partitions writable, in order, and unmount in reverse."""
    if is_mounted(REPAIR_ROOT):
        raise RescueError(f"{REPAIR_ROOT} is already in use.")
    REPAIR_ROOT.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def nested(remaining: list[tuple[str, str, str]]) -> Iterator[None]:
        if not remaining:
            yield
            return
        (device, subvolume, where), rest = remaining[0], remaining[1:]
        path = REPAIR_ROOT if where == "/" else resolve_target_path(where, REPAIR_ROOT)
        if not path.is_dir():
            raise RescueError(f"{where} does not exist on the target.")
        with _writable_mount(get_device(device, devices), path, subvolume), nested(rest):
            yield

    extra = sorted(proposal.mounts, key=lambda item: item.path.count("/"))
    others = [(item.device, item.subvolume, item.path) for item in extra]
    with nested([(proposal.target, proposal.subvolume, "/"), *others]):
        yield REPAIR_ROOT


def _write_file(proposal: Proposal, root: Path, backups: Path) -> str:
    """Replace one file, keeping its owner and mode. The old content goes into the backup."""
    path = resolve_target_path(proposal.file_path, root)
    old = b""
    owner, group, mode = 0, 0, 0o644
    if path.exists():
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode):
            raise RefusedError(f"{proposal.file_path} is not a regular file.")
        owner, group, mode = info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)
        shutil.copy2(path, backups / "original-file")
        old = path.read_bytes()
    temporary = path.with_name(f".{path.name}.rescue-{proposal.id}")
    try:
        with temporary.open("x", encoding="utf-8", newline="") as file:
            file.write(proposal.file_content)
            file.flush()
            os.fsync(file.fileno())
        os.chown(temporary, owner, group)
        temporary.chmod(mode)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    return diff_text(old.decode("utf-8", errors="replace"), proposal.file_content)


def diff_text(old: str, new: str) -> str:
    lines = difflib.unified_diff(
        old.splitlines(), new.splitlines(), "current", "proposed", lineterm=""
    )
    return visible("\n".join(lines), keep_newlines=True) or "(no difference)"


def preview_file(proposal: Proposal) -> str:
    """The change a file proposal makes, read from the disk without changing it."""
    device = get_device(proposal.target)
    with _temporary_mount(device, proposal.subvolume) as root:
        path = resolve_target_path(proposal.file_path, root)
        old = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
    return diff_text(old, proposal.file_content)


def _execute(
    proposal: Proposal, involved: list[BlockDevice], devices: list[BlockDevice], backups: Path
) -> tuple[int, str]:
    reachable = {
        item.path: item for target in involved for item in (target, *descendants(target, devices))
    }
    unit = f"rescue-repair-{proposal.id}"
    if proposal.kind is ProposalKind.COMMAND:
        result = run_sandboxed(unit, proposal.argv, reachable.values())
        return result.returncode, result.stdout + result.stderr
    with _repair_root(proposal, devices) as root:
        backup_system_files(root, backups)
        if proposal.kind is ProposalKind.WRITE_FILE:
            return 0, _write_file(proposal, root, backups)
        result = run_sandboxed(
            unit, proposal.argv, reachable.values(), root=root, network=proposal.network
        )
        return result.returncode, result.stdout + result.stderr


def approve_proposal(
    store: ProposalStore,
    proposal_id: str,
    typed: str,
    digest: str,
    progress: Progress = lambda _step: None,
) -> ProposalRecord:
    """Back up, open the lock, run, lock again and record.

    `digest` is the one the approver saw, so a different proposal can never run instead.
    """
    with _single_approval():
        checked = review(store, proposal_id)
        record = checked.record
        if checked.blocked:
            raise RefusedError(checked.blocked)
        if record.digest != digest:
            raise RefusedError("This is not the proposal that was shown.")
        if typed.strip().upper().split() != checked.confirmation.split():
            raise RefusedError("The disk ID does not match, so nothing was done.")

        proposal = record.proposal
        devices = list_block_devices()
        involved = _check_devices(proposal, devices)
        progress("Backing up")
        backups = create_backup(proposal.id, involved, devices)
        record = replace(
            record, status=ProposalStatus.RUNNING, backups=tuple(str(path) for path in backups)
        )
        store.save(record)
        try:
            progress("Running the repair")
            with deselected(), allow_writes(involved):
                code, output = _execute(proposal, involved, devices, backups[0].parent)
            progress("Locking the disks")
            if unlocked := [disk.path for disk in proposal.disks if not is_locked(disk.path)]:
                raise RescueError(f"Still writable: {', '.join(unlocked)}. Power off now.")
        except BaseException as error:
            store.save(replace(record, status=ProposalStatus.FAILED, result=str(error)))
            raise
        status = ProposalStatus.DONE if code == 0 else ProposalStatus.FAILED
        record = replace(
            record,
            status=status,
            returncode=code,
            result=visible(output, keep_newlines=True)[-_MAX_RESULT:],
        )
        store.save(record)
        return record
