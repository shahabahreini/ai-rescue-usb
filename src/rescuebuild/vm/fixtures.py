"""Test disks for the VM tests."""

import hashlib
import os
import subprocess
from pathlib import Path

from rescuebuild.image.engine import EngineError, find_engine, mount
from rescuebuild.project import load_defaults, project_root

PASSPHRASE = "rescue-test"  # noqa: S105 - protects only a generated test disk
UNCHANGED_DISKS = ("ext4", "xfs", "btrfs", "ntfs", "luks-lvm", "raid-a", "raid-b")
REPAIR_DISK = "repair"


def disk_checksum(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def create_test_disks(folder: Path) -> dict[str, Path]:
    engine, root = find_engine(), project_root()
    builder = f"rescue-usb-builder:{load_defaults().snapshot}"
    image = f"rescue-usb-fixtures:{load_defaults().snapshot}"
    build = [
        engine, "build", "--quiet", "--platform=linux/amd64", "--build-arg", f"BUILDER={builder}",
        "--tag", image, "--file", str(root / "container/fixtures.Dockerfile"),
        str(root / "container"),
    ]  # fmt: skip
    create = [
        engine, "run", "--rm", "--privileged", "--platform=linux/amd64",
        f"--env=HOST_OWNER={os.getuid()}:{os.getgid()}",
        mount(folder, "/out"), mount(root / "container", "/src", read_only=True),
        image, "python3", "/src/fixtures.py",
    ]  # fmt: skip
    for argv in (build, create):
        done = subprocess.run(argv, capture_output=True, text=True, check=False)
        if done.returncode:
            raise EngineError(f"Could not create the test disks:\n{done.stderr or done.stdout}")
    return {name: folder / f"{name}.img" for name in (*UNCHANGED_DISKS, REPAIR_DISK)}
