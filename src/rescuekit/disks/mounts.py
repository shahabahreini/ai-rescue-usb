# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Mounting filesystems of the broken computer without changing them.

`ro` alone is not enough: ext4, XFS and Btrfs replay their journal on a read-only mount.
"""

from pathlib import Path

from rescuekit.core.command import run_command
from rescuekit.core.errors import RefusedError, RescueError
from rescuekit.core.models import BlockDevice
from rescuekit.core.paths import TARGET_ROOT

_HARDENING = ("nosuid", "nodev", "noexec")

# Filesystem -> (driver, options that prevent a journal replay).
# To support another filesystem, add a line here and a fixture in tests/vm.
FILESYSTEMS: dict[str, tuple[str, tuple[str, ...]]] = {
    "ext2": ("ext4", ("noload",)),
    "ext3": ("ext4", ("noload",)),
    "ext4": ("ext4", ("noload",)),
    "xfs": ("xfs", ("norecovery", "nouuid")),  # nouuid: also a copy of another disk
    "btrfs": ("btrfs", ("rescue=nologreplay",)),
    "f2fs": ("f2fs", ("norecovery",)),
    "ntfs": ("ntfs3", ()),
    "vfat": ("vfat", ()),
    "exfat": ("exfat", ()),
    "iso9660": ("iso9660", ()),
}

_CONTAINERS = {
    "crypto_LUKS": "it is encrypted. Unlock it first",
    "BitLocker": "it is encrypted with BitLocker. Unlock it first",
    "LVM2_member": "it holds LVM volumes. Mount one of those instead",
    "linux_raid_member": "it is part of a RAID array. Mount the array instead",
    "swap": "it is swap space and has no files",
}


def mount_options_for(fstype: str) -> str:
    if fstype not in FILESYSTEMS:
        reason = _CONTAINERS.get(fstype, f"'{fstype or 'unknown'}' has no safe mount options here")
        raise RefusedError(f"Cannot mount this device: {reason}.")
    return ",".join(("ro", *FILESYSTEMS[fstype][1], *_HARDENING))


def subvolume_option(device: BlockDevice, subvolume: str) -> tuple[str, ...]:
    if not subvolume:
        return ()
    if device.fstype != "btrfs":
        raise RefusedError(f"{device.path} is not Btrfs, so it has no subvolumes.")
    if "," in subvolume or ".." in subvolume.split("/"):
        raise RefusedError("That is not a subvolume.")
    return (f"subvol=/{subvolume.strip('/')}",)


def mount_read_only(
    device: BlockDevice, mountpoint: Path = TARGET_ROOT, subvolume: str = ""
) -> None:
    options = ",".join((mount_options_for(device.fstype), *subvolume_option(device, subvolume)))
    if not device.read_only:
        raise RefusedError(f"{device.path} is not locked, so it was not mounted.")
    if is_mounted(mountpoint):
        raise RescueError(f"{mountpoint} is already in use. Unmount it first.")
    mountpoint.mkdir(parents=True, exist_ok=True)
    driver = FILESYSTEMS[device.fstype][0]
    run_command(["mount", "-t", driver, "-o", options, device.path, str(mountpoint)], check=True)


def unmount(mountpoint: Path = TARGET_ROOT) -> None:
    if is_mounted(mountpoint):
        run_command(["umount", "--recursive", str(mountpoint)], check=True)


def is_mounted(mountpoint: Path) -> bool:
    return run_command(["mountpoint", "-q", str(mountpoint)]).ok


def mounted_source(mountpoint: Path = TARGET_ROOT) -> str:
    result = run_command(["findmnt", "-n", "-o", "SOURCE", "--mountpoint", str(mountpoint)])
    return result.stdout.strip() if result.ok else ""


def is_hibernated_windows(mountpoint: Path) -> bool:
    """Windows keeps a memory image in hiberfil.sys. Writing to that disk loses data."""
    try:
        with (mountpoint / "hiberfil.sys").open("rb") as file:
            return file.read(4).lower() in {b"hibr", b"wake", b"rstr"}
    except OSError:
        return False
