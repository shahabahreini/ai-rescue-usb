# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""The proposal queue. Root owns it; an agent can only add to it through the broker."""

import fcntl
import hashlib
import json
import os
import secrets
import stat
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import asdict, replace
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

from rescuekit.core.command import SAFE_PATH
from rescuekit.core.errors import RefusedError, RescueError
from rescuekit.core.jsonio import read_json, write_json
from rescuekit.core.models import (
    BlockDevice,
    DiskIdentity,
    ExtraMount,
    Proposal,
    ProposalKind,
    ProposalRecord,
    ProposalStatus,
)
from rescuekit.core.paths import PROPOSAL_DIR
from rescuekit.disks.devices import (
    disk_identity,
    find_boot_device,
    get_device,
    list_block_devices,
    physical_disks,
)
from rescuekit.disks.mounts import mount_options_for, subvolume_option
from rescuekit.repair.safeguards import (
    check_fits,
    check_keeps_data,
    check_linux_target,
    check_whole_disk,
)
from rescuekit.systems.known import load_systems
from rescuekit.systems.layout import split_place

MAX_PENDING = 20
MAX_ARGUMENTS = 64
MAX_ARGUMENT_LENGTH = 4096
MAX_REASON = 2000
MAX_FILE = 128 * 1024
MAX_MOUNTS = 10

# A shell or interpreter would hide the real command inside one argument.
_INTERPRETERS = (
    "sh", "bash", "zsh", "dash", "fish", "ksh", "tcsh", "csh", "busybox", "python", "perl",
    "ruby", "lua", "node", "awk", "gawk", "mawk", "sed", "ed", "ex", "vi", "vim", "nano", "expect",
    "tclsh", "env", "xargs", "find", "parallel", "sudo", "su", "doas", "run0", "pkexec", "setpriv",
    "runuser", "systemd-run", "systemctl", "nsenter", "unshare", "chroot", "arch-chroot", "tmux",
    "screen", "script", "ssh", "curl", "wget", "nc", "ncat", "socat", "gdb", "strace", "nohup",
    "timeout", "watch", "nice", "ionice", "setsid", "stdbuf", "flock", "make", "git", "tar",
    "rescue", "blockdev", "insmod", "modprobe", "kexec", "mount", "umount", "dmsetup",
)  # fmt: skip

# These act on the system they run in, which for a plain command is the rescue stick.
_BOOT_TOOLS = {
    "mkinitcpio", "dracut", "update-initramfs", "grub-install", "grub-mkconfig", "update-grub",
    "bootctl", "pacman", "apt", "apt-get", "dnf", "passwd", "grub2-install", "grub2-mkconfig",
    "mkinitfs", "mkinitramfs", "kernelstub", "kernel-install", "dpkg", "zypper", "apk", "yum",
}  # fmt: skip
_ERASING = {
    "wipefs", "blkdiscard", "shred", "dd", "sfdisk", "sgdisk", "gdisk", "fdisk", "parted",
    "pvcreate", "vgremove", "lvremove", "pvremove", "mke2fs", "badblocks",
}  # fmt: skip


def erases_data(proposal: Proposal) -> bool:
    """Whether the command can destroy a filesystem or a partition table."""
    names = {PurePosixPath(argument).name for argument in proposal.argv[:1]}
    return bool(names & _ERASING) or any(name.startswith(("mkfs", "mkswap")) for name in names)


def is_interpreter(name: str) -> bool:
    base = PurePosixPath(name).name.lower()
    return base in _INTERPRETERS or base.rstrip("0123456789.") in _INTERPRETERS


def find_program(name: str) -> str:
    """Resolve a program on the live system. Only root-owned, protected files are accepted."""
    folders = SAFE_PATH.split(":")
    options = [Path(name)] if "/" in name else [Path(folder) / name for folder in folders]
    for option in options:
        if not option.is_file():
            continue
        real = option.resolve()
        if is_interpreter(real.name) and not is_interpreter(name):
            raise RefusedError(f"'{name}' is another name for '{real.name}', which is refused.")
        for item in (real, *real.parents):
            info = item.stat()
            if info.st_uid != 0 or info.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
                raise RefusedError(f"'{name}' is in a place that others can change.")
        # Keep the requested name: tools such as fsck.ext4 act on the name they are called by.
        return str(option)
    raise RefusedError(f"'{name}' is not installed on this rescue system.")


def digest_of(proposal: Proposal) -> str:
    text = json.dumps(asdict(proposal), sort_keys=True, ensure_ascii=True)
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def _text(data: Mapping[str, Any], key: str, limit: int, *, required: bool = False) -> str:
    value = data.get(key, "")
    if not isinstance(value, str) or "\0" in value:
        raise RefusedError(f"'{key}' must be text.")
    if required and not value.strip():
        raise RefusedError(f"'{key}' is required.")
    if len(value.encode("utf-8", errors="replace")) > limit:
        raise RefusedError(f"'{key}' is too long.")
    return value


def _text_list(data: Mapping[str, Any], key: str, limit: int) -> tuple[str, ...]:
    value = data.get(key, [])
    if not isinstance(value, list) or len(value) > limit:
        raise RefusedError(f"'{key}' must be a list of at most {limit} items.")
    for item in value:
        if not isinstance(item, str) or "\0" in item or len(item) > MAX_ARGUMENT_LENGTH:
            raise RefusedError(f"'{key}' may only contain short text items.")
    return tuple(value)


def _clean_absolute(path: str, what: str) -> str:
    pure = PurePosixPath(path)
    if not pure.is_absolute() or ".." in pure.parts or path == "/":
        raise RefusedError(f"{what} must be an absolute path without '..'.")
    return str(pure)


def involved_devices(proposal: Proposal, devices: list[BlockDevice]) -> list[BlockDevice]:
    """Every device the repair may open: the target, its extra mounts and extra devices."""
    paths = [proposal.target, *(item.device for item in proposal.mounts), *proposal.devices]
    return [get_device(path, devices) for path in dict.fromkeys(paths)]


def identify_disks(
    involved: list[BlockDevice], devices: list[BlockDevice]
) -> tuple[DiskIdentity, ...]:
    disks = {disk.path: disk for item in involved for disk in physical_disks(item, devices)}
    return tuple(disk_identity(disks[path]) for path in sorted(disks))


def _checked_command(
    kind: ProposalKind, argv: tuple[str, ...], mounts: list[ExtraMount]
) -> tuple[str, ...]:
    if is_interpreter(argv[0]):
        raise RefusedError(
            f"'{argv[0]}' can run other commands, so the approver could not see what "
            "happens. Propose the final command itself."
        )
    if kind is not ProposalKind.COMMAND:
        return argv
    if PurePosixPath(argv[0]).name in _BOOT_TOOLS:
        raise RefusedError(
            f"'{argv[0]}' must run inside the broken system. Use the 'chroot' form, and "
            "--mount for a separate boot or EFI partition."
        )
    if mounts:
        raise RefusedError("Extra mounts are only for commands inside the system.")
    return (find_program(argv[0]), *argv[1:])


def build_proposal(data: Mapping[str, Any]) -> Proposal:
    """Check a request from an agent and turn it into an immutable proposal."""
    known = {"kind", "target", "reason", "argv", "mounts", "devices", "file_path", "file_content",
             "network"}  # fmt: skip
    if unknown := data.keys() - known:
        raise RefusedError(f"Unknown fields: {', '.join(sorted(map(str, unknown)))}")
    try:
        kind = ProposalKind(data.get("kind", "command"))
    except ValueError as error:
        raise RefusedError("Unknown kind of proposal.") from error

    argv = _text_list(data, "argv", MAX_ARGUMENTS)
    mounts: list[ExtraMount] = []
    for item in _text_list(data, "mounts", MAX_MOUNTS):
        where, _, path = item.rpartition("=")
        device, inner = split_place(where)
        mounts.append(ExtraMount(device, _clean_absolute(path, "A mount point"), inner))
    file_path = _text(data, "file_path", MAX_ARGUMENT_LENGTH)
    file_content = _text(data, "file_content", MAX_FILE)

    if kind is ProposalKind.WRITE_FILE:
        if argv or not file_path:
            raise RefusedError("A file proposal needs a path and no command.")
        file_path = _clean_absolute(file_path, "The file")
    else:
        if not argv or file_path or file_content:
            raise RefusedError("A command proposal needs a command and no file.")
        argv = _checked_command(kind, argv, mounts)

    devices = list_block_devices()
    name, subvolume = split_place(_text(data, "target", 256, required=True))
    target = get_device(name, devices)
    network = data.get("network", False)
    if not isinstance(network, bool) or (network and kind is not ProposalKind.CHROOT):
        raise RefusedError("Only a command inside the system can use the network.")
    if subvolume and kind is ProposalKind.COMMAND:
        raise RefusedError("A command works on the whole device. Leave out the subvolume.")
    subvolume_option(target, subvolume)  # refuses what is not a subvolume
    if kind is not ProposalKind.COMMAND:
        mount_options_for(target.fstype)  # refuses anything that is not a filesystem
    proposal = Proposal(
        id=secrets.token_hex(3),
        created=datetime.now(UTC).isoformat(timespec="seconds"),
        kind=kind,
        target=target.path,
        reason=_text(data, "reason", MAX_REASON, required=True),
        disks=(),
        argv=argv,
        mounts=tuple(
            replace(item, device=get_device(item.device, devices).path) for item in mounts
        ),
        devices=tuple(
            get_device(item, devices).path for item in _text_list(data, "devices", MAX_MOUNTS)
        ),
        file_path=file_path,
        file_content=file_content,
        subvolume=subvolume,
        network=network,
    )
    disks = identify_disks(involved_devices(proposal, devices), devices)
    check_keeps_data(proposal, devices)
    check_linux_target(proposal, target.fstype)
    check_whole_disk(proposal, disks)
    check_fits(proposal, load_systems())
    boot = find_boot_device(devices)
    if boot and any(disk.path == boot.path for disk in disks):
        raise RefusedError("The rescue stick itself cannot be a target.")
    return replace(proposal, disks=disks)


class ProposalStore:
    def __init__(self, folder: Path | None = None) -> None:
        self.folder = folder or PROPOSAL_DIR

    def _path(self, proposal_id: str) -> Path:
        if not proposal_id.isalnum() or not proposal_id.isascii():
            raise RescueError("That is not a proposal ID.")
        return self.folder / f"{proposal_id}.json"

    @contextmanager
    def _lock(self) -> Iterator[None]:
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        handle = os.open(self.folder / ".lock", os.O_CREAT | os.O_RDWR | os.O_CLOEXEC, 0o600)
        try:
            fcntl.flock(handle, fcntl.LOCK_EX)
            yield
        finally:
            os.close(handle)

    def submit(self, data: Mapping[str, Any]) -> Proposal:
        proposal = build_proposal(data)
        with self._lock():
            if len(self.pending()) >= MAX_PENDING:
                raise RefusedError("Too many proposals are waiting. Ask the operator to review.")
            self.save(ProposalRecord(proposal, digest_of(proposal), ProposalStatus.PENDING))
        return proposal

    def save(self, record: ProposalRecord) -> None:
        write_json(self._path(record.proposal.id), asdict(record))

    def load(self, proposal_id: str) -> ProposalRecord:
        try:
            data = read_json(self._path(proposal_id))
        except FileNotFoundError as error:
            raise RescueError(f"There is no proposal {proposal_id}.") from error
        raw = data["proposal"]
        proposal = Proposal(
            id=raw["id"],
            created=raw["created"],
            kind=ProposalKind(raw["kind"]),
            target=raw["target"],
            reason=raw["reason"],
            disks=tuple(DiskIdentity(**disk) for disk in raw["disks"]),
            argv=tuple(raw["argv"]),
            mounts=tuple(ExtraMount(**mount) for mount in raw["mounts"]),
            devices=tuple(raw["devices"]),
            file_path=raw["file_path"],
            file_content=raw["file_content"],
            subvolume=raw["subvolume"],
            network=raw["network"],
        )
        if digest_of(proposal) != data["digest"]:
            raise RefusedError(f"Proposal {proposal_id} was changed after it was submitted.")
        return ProposalRecord(
            proposal,
            data["digest"],
            ProposalStatus(data["status"]),
            data["result"],
            data["returncode"],
            tuple(data["backups"]),
        )

    def all(self) -> list[ProposalRecord]:
        records = [self.load(path.stem) for path in self.folder.glob("[!.]*.json")]
        return sorted(records, key=lambda record: record.proposal.created)

    def pending(self) -> list[ProposalRecord]:
        return [record for record in self.all() if record.status is ProposalStatus.PENDING]

    def reject(self, proposal_id: str, reason: str = "") -> None:
        with self._lock():
            record = self.load(proposal_id)
            if record.status is not ProposalStatus.PENDING:
                raise RescueError(f"Proposal {proposal_id} is already {record.status}.")
            text = reason or "Rejected by the operator."
            self.save(replace(record, status=ProposalStatus.REJECTED, result=text))
