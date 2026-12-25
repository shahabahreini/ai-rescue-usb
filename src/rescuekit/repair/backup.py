# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Backups made before every approved repair. If one fails, the repair does not run."""

import gzip
import os
import shutil
import tarfile
from collections.abc import Iterable
from pathlib import Path

from rescuekit.core.command import run_command
from rescuekit.core.errors import RescueError
from rescuekit.core.models import BlockDevice
from rescuekit.core.paths import BACKUP_DIR, DATA_ROOT
from rescuekit.disks.devices import ancestors, descendants, physical_disks
from rescuekit.disks.mounts import is_mounted
from rescuekit.systems.layout import ESP_TYPE

_EDGE = 1024 * 1024  # covers the MBR, both GPT copies and the usual boot loader gap
_CHUNK = 4 * 1024 * 1024
_RESERVE = 256 * 1024 * 1024
_NO_TABLE = "does not contain a recognized partition table"


def backup_folder() -> tuple[Path, bool]:
    """Where backups go, and whether they survive a power-off."""
    if is_mounted(DATA_ROOT):
        return DATA_ROOT / "backups", True
    return BACKUP_DIR, False


def _name(device: BlockDevice) -> str:
    return device.path.removeprefix("/dev/").replace("/", "_")


def _copy_range(source: Path, target: Path, offset: int, length: int) -> None:
    with source.open("rb") as reader, target.open("xb") as writer:
        reader.seek(offset)
        remaining = length
        while remaining:
            chunk = reader.read(min(_CHUNK, remaining))
            if not chunk:
                raise RescueError(f"Could not read all of {source}")
            writer.write(chunk)
            remaining -= len(chunk)
        writer.flush()
        os.fsync(writer.fileno())


def _backup_disk(disk: BlockDevice, folder: Path) -> list[Path]:
    made: list[Path] = []
    table = run_command(["sfdisk", "--dump", disk.path])
    if table.ok:
        dump = folder / f"{_name(disk)}.sfdisk"
        dump.write_text(table.stdout, encoding="utf-8")
        made.append(dump)
    elif _NO_TABLE not in table.stderr:
        raise RescueError(f"Could not read the partition table of {disk.path}: {table.error_text}")
    edge = min(_EDGE, disk.size)
    for label, offset in (("first-1MiB", 0), ("last-1MiB", max(0, disk.size - edge))):
        image = folder / f"{_name(disk)}.{label}.img"
        _copy_range(Path(disk.path), image, offset, edge)
        made.append(image)
    return made


def _backup_luks(device: BlockDevice, folder: Path) -> Path:
    image = folder / f"{_name(device)}.luks-header.img"
    argv = ["cryptsetup", "luksHeaderBackup", device.path, "--header-backup-file", str(image)]
    run_command(argv, check=True, timeout=120)
    return image


def _backup_partition(device: BlockDevice, folder: Path) -> Path:
    free = shutil.disk_usage(folder).free
    if free < device.size + _RESERVE:
        raise RescueError(f"There is not enough free space to back up {device.path}.")
    image = folder / f"{_name(device)}.img.gz"
    with Path(device.path).open("rb") as reader, gzip.open(image, "xb", compresslevel=1) as writer:
        shutil.copyfileobj(reader, writer, _CHUNK)
    return image


def _backup_firmware_entries(folder: Path) -> list[Path]:
    entries = run_command(["efibootmgr", "--verbose"])
    if not entries.ok or not entries.stdout:
        return []  # BIOS mode has none
    path = folder / "firmware-entries.txt"
    path.write_text(entries.stdout, encoding="utf-8")
    return [path]


def _listing(folder: Path) -> str:
    """Names, sizes and times. If they are the same, so are the files."""
    lines = []
    for path in sorted(folder.rglob("*")):
        info = path.lstat()
        lines.append(f"{info.st_mode:o} {info.st_size} {info.st_mtime_ns} {path}")
    return "\n".join(lines) or "(empty)"


def backup_system_files(root: Path, folder: Path) -> list[Path]:
    """/etc and /boot of the system that is about to be changed."""
    made = []
    for name in ("etc", "boot"):
        source = root / name
        if not source.is_dir():
            continue
        target = folder / f"{name}.tar.gz"
        listing = _listing(source)
        # The list is written after the archive, so a list always means a complete archive.
        same = next(
            (
                path
                for path in folder.parent.glob(f"*/{name}.list")
                if path.read_text(encoding="utf-8") == listing
            ),
            None,
        )
        if same:
            # Kernels are large and backups can be in RAM, so nothing is stored twice.
            note = folder / f"{name}.unchanged-since.txt"
            note.write_text(f"{same.parent.name}\n", encoding="utf-8")
            made.append(note)
            continue
        size = sum(
            path.lstat().st_size
            for path in source.rglob("*")
            if path.is_file(follow_symlinks=False)
        )
        if shutil.disk_usage(folder).free < size + _RESERVE:
            raise RescueError(f"There is not enough free space to back up /{name}.")
        with tarfile.open(target, "x:gz", compresslevel=1) as archive:
            archive.add(source, arcname=name)
        target.chmod(0o600)
        (folder / f"{name}.list").write_text(listing, encoding="utf-8")
        made.append(target)
    return made


def create_backup(
    name: str, targets: Iterable[BlockDevice], devices: Iterable[BlockDevice]
) -> list[Path]:
    """Back up the structures a repair of `targets` could destroy.

    Always the partition table and the edges of each disk. A LUKS header if one is in the
    chain, and the whole EFI partition if that is a target.
    """
    pool = list(devices)
    chosen = list(targets)
    base, _ = backup_folder()
    folder = base / name
    folder.mkdir(parents=True, mode=0o700)
    disks = {disk.path: disk for item in chosen for disk in physical_disks(item, pool)}
    made = [path for disk in disks.values() for path in _backup_disk(disk, folder)]
    related = {
        item.path: item
        for target in chosen
        for item in (target, *ancestors(target, pool), *descendants(target, pool))
    }
    made += [_backup_luks(i, folder) for i in related.values() if i.fstype == "crypto_LUKS"]
    made += [_backup_partition(i, folder) for i in chosen if i.partition_type == ESP_TYPE]
    made += _backup_firmware_entries(folder)
    run_command(["sync"], timeout=300)
    if empty := [path for path in made if path.stat().st_size == 0]:
        raise RescueError(f"The backup file {empty[0].name} is empty.")
    return made
