# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""The encrypted partition on the rescue stick for saved keys and backups."""

import json
from collections.abc import Iterator
from contextlib import contextmanager

from rescuekit.core.command import run_command
from rescuekit.core.errors import RescueError
from rescuekit.core.models import BlockDevice
from rescuekit.core.paths import DATA_ROOT
from rescuekit.disks.devices import (
    find_boot_device,
    get_device,
    list_block_devices,
    set_read_only,
)
from rescuekit.disks.mounts import is_mounted

DATA_LABEL = "RESCUE-DATA"
_MAPPER = "rescue-data"
_MIN_SECTORS = 128 * 1024 * 1024 // 512
MIN_PASSPHRASE = 8


def find_storage() -> BlockDevice | None:
    devices = list_block_devices()
    boot = find_boot_device(devices)
    partitions = [d for d in devices if boot and boot.path in d.parents]
    return next((d for d in partitions if _label(d) == DATA_LABEL), None)


def _label(device: BlockDevice) -> str:
    """Read from the partition itself. lsblk asks udev, which knows no label for a moment after
    each change, such as a failed try to open the partition."""
    probe = ["blkid", "--probe", "--match-tag", "LABEL", "--output", "value", device.path]
    return device.label or run_command(probe).stdout.strip()


def _start_of_free_space(disk: str) -> int:
    """The first free sector after the last partition, aligned to 1 MiB."""
    table = json.loads(run_command(["sfdisk", "--json", disk], check=True).stdout)
    partitions = table["partitiontable"].get("partitions", [])
    end = max((int(item["start"]) + int(item["size"]) for item in partitions), default=2048)
    # The ISO can be longer than its last partition, and its end must not be overwritten.
    size = run_command(["isosize", disk])
    if size.ok:
        end = max(end, -(-int(size.stdout) // 512))
    return -(-end // 2048) * 2048


def create_storage(passphrase: str) -> None:
    """Add a LUKS partition in the free space of the stick this system started from.

    Only the rescue stick is ever unlocked here, never a disk of the computer.
    """
    if len(passphrase) < MIN_PASSPHRASE:
        raise RescueError(f"Use at least {MIN_PASSPHRASE} characters.")
    if find_storage():
        raise RescueError("This stick already has an encrypted partition.")
    boot = find_boot_device()
    if boot is None:
        raise RescueError("The rescue stick was not found. Plug it back in.")
    start = _start_of_free_space(boot.path)
    if boot.size // 512 - start < _MIN_SECTORS + 2048:
        raise RescueError("The stick has no free space for another partition.")
    known = {device.path for device in list_block_devices()}
    set_read_only(boot.path, False)
    try:
        sfdisk = ["sfdisk", "--force", "--no-reread", "--no-tell-kernel"]
        # The ISO's table ends where the ISO ends. Move the GPT copy to the end of the stick.
        run_command([*sfdisk, "--relocate", "gpt-bak-std", boot.path])
        entry = f"start={start}, type=L, name={DATA_LABEL}\n"
        run_command([*sfdisk, "--append", boot.path], stdin=entry, check=True)
        run_command(["partx", "--update", boot.path])
        run_command(["udevadm", "settle", "--timeout=20"])
        created = [d for d in list_block_devices() if d.path not in known and d.kind == "part"]
        if len(created) != 1:
            raise RescueError("The new partition did not appear. Restart from the stick.")
        device = created[0]
        set_read_only(device.path, False)
        luks = ["cryptsetup", "luksFormat", "--batch-mode", "--type", "luks2", "--key-file=-"]
        luks += ["--label", DATA_LABEL, "--pbkdf-memory", "262144"]
        with _loop_device(device) as path:
            run_command([*luks, path], stdin=passphrase, timeout=300, check=True)
        _open(device, passphrase)
        run_command(["mkfs.ext4", "-q", "-L", "rescue-data", f"/dev/mapper/{_MAPPER}"], check=True)
    except BaseException:
        run_command(["cryptsetup", "close", _MAPPER])
        set_read_only(boot.path, True)
        raise
    _mount()


@contextmanager
def _loop_device(device: BlockDevice) -> Iterator[str]:
    """Another way to a partition of the stick, for programs that want it for themselves alone.

    With little memory the stick stays mounted. The whole stick and its first partition have the
    same filesystem ID, so Archiso mounts one or the other, and nothing can claim a partition of
    a stick that is mounted as a whole.
    """
    loop = run_command(["losetup", "--find", "--show", device.path], check=True).stdout.strip()
    try:
        yield loop
    finally:
        # A loop device that is in use goes away by itself when its last user closes it.
        run_command(["losetup", "--detach", loop])
        run_command(["udevadm", "settle", "--timeout=20"])


def _open(device: BlockDevice, passphrase: str) -> None:
    with _loop_device(device) as path:
        run_command(
            ["cryptsetup", "open", "--key-file=-", path, _MAPPER],
            stdin=passphrase,
            timeout=180,
            check=True,
        )


def _mount() -> None:
    DATA_ROOT.mkdir(parents=True, exist_ok=True)
    options = "rw,nosuid,nodev,noexec"
    run_command(
        ["mount", "-t", "ext4", "-o", options, f"/dev/mapper/{_MAPPER}", str(DATA_ROOT)], check=True
    )
    DATA_ROOT.chmod(0o700)


def unlock_storage(passphrase: str) -> None:
    if is_mounted(DATA_ROOT):
        return
    device = find_storage()
    if device is None:
        raise RescueError("This stick has no encrypted partition yet.")
    for path in (*device.parents, device.path):
        set_read_only(get_device(path).path, False)
    _open(device, passphrase)
    _mount()


def lock_storage() -> None:
    if is_mounted(DATA_ROOT):
        run_command(["umount", str(DATA_ROOT)], check=True)
        run_command(["cryptsetup", "close", _MAPPER], check=True)
    if device := find_storage():
        for path in (device.path, *device.parents):
            set_read_only(path, True)
