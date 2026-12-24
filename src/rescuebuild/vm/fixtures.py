"""Test disks for the VM tests."""

import hashlib
import os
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


def create_test_disks(folder: Path) -> dict[str, Path]:
    options = [
        "--privileged",
        f"--env=HOST_OWNER={os.getuid()}:{os.getgid()}",
        mount(folder, "/out"),
        mount(project_root() / "container", "/src", read_only=True),
    ]
    run_tools(["python3", "/src/fixtures.py"], options)
    return {name: folder / f"{name}.img" for name in (*UNCHANGED_DISKS, REPAIR_DISK)}
