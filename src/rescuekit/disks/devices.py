# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Disk discovery and write locks.

Every disk is read-only by default: a udev rule locks each device as it appears, and
`lock_all()` verifies the result at boot. `allow_writes()` is the only way to open one.
"""

import hashlib
import json
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from rescuekit.core.command import run_command
from rescuekit.core.errors import RescueError
from rescuekit.core.jsonio import read_json, write_json
from rescuekit.core.models import BlockDevice, DiskIdentity
from rescuekit.core.paths import ISO_ROOT, LOCK_STATE_FILE

_COLUMNS = (
    "PATH,NAME,TYPE,SIZE,RO,FSTYPE,LABEL,UUID,PARTTYPE,PARTUUID,MOUNTPOINTS,MODEL,SERIAL,TRAN"
)
_IGNORED_KINDS = {"loop", "rom"}
_IGNORED_PREFIXES = ("zram", "ram", "loop", "sr", "fd")
_MAPPED_KINDS = {"crypt", "lvm"}
_ID_LENGTH = 4
ISO_LABEL_PREFIX = "RESCUE_"


def parse_lsblk(output: str) -> list[BlockDevice]:
    """Flatten lsblk's tree. A RAID array appears once per member there, once here."""
    found: dict[str, BlockDevice] = {}

    def visit(node: dict[str, Any], parent: str | None) -> None:
        path = str(node["path"])
        parents = (parent,) if parent else ()
        if path in found:
            known = found[path]
            found[path] = replace(known, parents=tuple(dict.fromkeys(known.parents + parents)))
        else:
            found[path] = BlockDevice(
                path=path,
                name=str(node["name"]),
                kind=str(node["type"]),
                size=int(node["size"] or 0),
                read_only=bool(node["ro"]),
                fstype=node.get("fstype") or "",
                label=node.get("label") or "",
                uuid=node.get("uuid") or "",
                partition_type=(node.get("parttype") or "").lower(),
                mountpoints=tuple(point for point in node.get("mountpoints") or () if point),
                model=(node.get("model") or "").strip(),
                serial=(node.get("serial") or "").strip(),
                transport=node.get("tran") or "",
                parents=parents,
                partition_uuid=(node.get("partuuid") or "").lower(),
            )
        for child in node.get("children") or ():
            visit(child, path)

    for root in json.loads(output)["blockdevices"]:
        visit(root, None)
    return list(found.values())


def list_block_devices() -> list[BlockDevice]:
    """All disks and what is on them, without loop, optical and RAM devices.

    What lies on a loop device belongs to the live system, such as the open encrypted partition.
    """
    result = run_command(["lsblk", "--json", "--bytes", "--output", _COLUMNS], check=True)
    return [
        device
        for device in parse_lsblk(result.stdout)
        if device.kind not in _IGNORED_KINDS
        and not device.name.startswith(_IGNORED_PREFIXES)
        and not (device.parents and all(p.startswith("/dev/loop") for p in device.parents))
    ]


def get_device(path: str, devices: Iterable[BlockDevice] | None = None) -> BlockDevice:
    """Find a device by path. Links such as /dev/disk/by-uuid/... are followed."""
    pool = list_block_devices() if devices is None else list(devices)
    by_path = {device.path: device for device in pool}
    if path in by_path:
        return by_path[path]
    if path.startswith("/dev/"):
        resolved = Path(path).resolve()
        for device in pool:
            if Path(device.path).resolve() == resolved:
                return device
    raise RescueError(f"{path} is not a known block device")


def ancestors(device: BlockDevice, devices: Iterable[BlockDevice]) -> list[BlockDevice]:
    by_path = {item.path: item for item in devices}
    seen: dict[str, BlockDevice] = {}
    queue = list(device.parents)
    while queue:
        path = queue.pop()
        if path not in seen and path in by_path:
            seen[path] = by_path[path]
            queue.extend(by_path[path].parents)
    return list(seen.values())


def descendants(device: BlockDevice, devices: Iterable[BlockDevice]) -> list[BlockDevice]:
    pool = list(devices)
    seen: dict[str, BlockDevice] = {}
    queue = [device.path]
    while queue:
        path = queue.pop()
        for item in pool:
            if path in item.parents and item.path not in seen:
                seen[item.path] = item
                queue.append(item.path)
    return list(seen.values())


def physical_disks(device: BlockDevice, devices: Iterable[BlockDevice]) -> list[BlockDevice]:
    """The real disks behind a device. A RAID array or LVM volume can have several."""
    chain = [device, *ancestors(device, devices)]
    return sorted((item for item in chain if not item.parents), key=lambda item: item.path)


def disk_identity(device: BlockDevice) -> DiskIdentity:
    return DiskIdentity(device.path, device.model, device.serial, device.size)


def disk_id(disk: DiskIdentity) -> str:
    """The characters the approver types: the serial's last four, or a derived ID."""
    serial = "".join(char for char in disk.serial if char.isalnum())
    if len(serial) >= _ID_LENGTH:
        return serial[-_ID_LENGTH:].upper()
    seed = f"{disk.path}|{disk.model}|{disk.size}".encode()
    return hashlib.sha256(seed).hexdigest()[:_ID_LENGTH].upper()


def find_boot_device(devices: Iterable[BlockDevice] | None = None) -> BlockDevice | None:
    """The stick this system started from, even after Archiso copied itself to RAM."""
    pool = list_block_devices() if devices is None else list(devices)
    source = run_command(["findmnt", "-n", "-o", "SOURCE", "--mountpoint", str(ISO_ROOT)])
    candidates = [device for device in pool if source.ok and device.path == source.stdout.strip()]
    candidates += [
        device
        for device in pool
        if device.fstype == "iso9660" and device.label.startswith(ISO_LABEL_PREFIX)
    ]
    for candidate in candidates:
        disks = physical_disks(candidate, pool)
        if disks:
            return disks[0]
    return None


def is_locked(path: str) -> bool:
    result = run_command(["blockdev", "--getro", path])
    return result.ok and result.stdout.strip() == "1"


def set_read_only(path: str, read_only: bool) -> None:
    """Change the kernel's write lock on one device and confirm that it took effect."""
    flag = "--setro" if read_only else "--setrw"
    run_command(["blockdev", flag, path], check=True)
    if is_locked(path) != read_only:
        raise RescueError(f"The kernel did not accept {flag} on {path}")


def _allow_writes_through(device: BlockDevice) -> None:
    """Encrypted and LVM volumes are mapped read-only, which --setrw alone does not change.

    The mapping goes through stdin, because that of an encrypted volume contains its key.
    """
    if device.kind not in _MAPPED_KINDS:
        return
    table = run_command(["dmsetup", "table", "--showkeys", device.path], check=True).stdout
    run_command(["dmsetup", "reload", device.path], stdin=table, check=True)
    run_command(["dmsetup", "resume", device.path], check=True)


def lock_all() -> list[str]:
    """Lock every device. Returns the paths that could not be locked."""
    failed: list[str] = []
    # Children first: a mapped volume must be locked before the disk below it.
    for device in reversed(list_block_devices()):
        try:
            set_read_only(device.path, True)
        except RescueError:
            failed.append(device.path)
    return failed


def lockdown() -> bool:
    """Lock everything at boot and record the outcome. Agents need this to succeed."""
    try:
        failed = lock_all()
        error = f"Could not lock: {', '.join(failed)}" if failed else ""
    except RescueError as problem:
        error = str(problem)
    write_json(
        LOCK_STATE_FILE,
        {"locked": not error, "error": error, "checked": datetime.now(UTC).isoformat()},
        mode=0o644,
    )
    return not error


def lockdown_error() -> str:
    """Empty when the boot lockdown succeeded, otherwise the reason."""
    try:
        state = read_json(LOCK_STATE_FILE)
        return "" if state["locked"] is True else str(state["error"] or "unknown failure")
    except OSError, ValueError, KeyError, TypeError:
        return "The disk lockdown has not run"


def unlocked_devices() -> list[str]:
    return [device.path for device in list_block_devices() if not device.read_only]


def write_set(targets: Iterable[BlockDevice], devices: Iterable[BlockDevice]) -> list[BlockDevice]:
    """The devices that must be writable for a change to `targets`, disks first.

    That is each target, everything below it and everything on top of it. Sibling
    partitions are not included.
    """
    pool = list(devices)
    wanted: dict[str, BlockDevice] = {}
    for target in targets:
        for device in (*ancestors(target, pool), target, *descendants(target, pool)):
            wanted[device.path] = device
    return [device for device in pool if device.path in wanted]


@contextmanager
def allow_writes(targets: Iterable[BlockDevice]) -> Iterator[list[BlockDevice]]:
    """Open the write lock for some devices, and lock every device again afterwards."""
    opened = write_set(targets, list_block_devices())
    try:
        for device in opened:
            _allow_writes_through(device)
            set_read_only(device.path, False)
        yield opened
    finally:
        run_command(["sync"], timeout=300)
        # The command may have created partitions, so everything is locked, not only `opened`.
        failed = lock_all()
        if failed:
            raise RescueError(f"Could not lock again: {', '.join(failed)}. Power off now.")
