"""Backups made before every approved repair. If one fails, the repair does not run."""

import gzip
import os
import shutil
from collections.abc import Iterable
from pathlib import Path

from rescuekit.core.command import run_command
from rescuekit.core.errors import RescueError
from rescuekit.core.models import BlockDevice
from rescuekit.core.paths import BACKUP_DIR, DATA_ROOT
from rescuekit.disks.devices import ancestors, descendants, physical_disks
from rescuekit.disks.mounts import is_mounted

ESP_TYPE = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"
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
    run_command(["sync"], timeout=300)
    if empty := [path for path in made if path.stat().st_size == 0]:
        raise RescueError(f"The backup file {empty[0].name} is empty.")
    return made
