"""Test disks for the VM tests."""

import hashlib
import os
from collections.abc import Iterable
from pathlib import Path

from rescuebuild.image.engine import mount
from rescuebuild.project import project_root
from rescuebuild.vm.tools import run_tools

PASSPHRASE = "rescue-test"  # noqa: S105 - protects only a generated test disk
UNCHANGED_DISKS = ("ext4", "xfs", "btrfs", "ntfs", "luks-lvm", "raid-a", "raid-b")
REPAIR_DISK = "repair"


def disk_checksum(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def create_boot_disks(folder: Path, names: Iterable[str]) -> dict[str, Path]:
    """Installed systems, each broken in one way. The first run installs a base system."""
    cache = [
        mount("rescue-usb-testsystem", "/cache"),
        mount("rescue-usb-pkgcache", "/var/cache/pacman/pkg"),
    ]
    run_tools(["python3", "/src/boot_fixtures.py", *names], [*_options(folder), *cache])
    return {name: folder / f"{name}.img" for name in names}


def _options(folder: Path) -> list[str]:
    return [
        "--privileged",
        f"--env=HOST_OWNER={os.getuid()}:{os.getgid()}",
        mount(folder, "/out"),
        mount(project_root() / "container", "/src", read_only=True),
    ]


def create_test_disks(folder: Path) -> dict[str, Path]:
    run_tools(["python3", "/src/fixtures.py"], _options(folder))
    return {name: folder / f"{name}.img" for name in (*UNCHANGED_DISKS, REPAIR_DISK)}
