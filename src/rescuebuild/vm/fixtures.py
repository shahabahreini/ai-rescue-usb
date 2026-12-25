# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Test disks for the VM tests."""

import hashlib
import os
import subprocess
import tempfile
from collections.abc import Iterable
from pathlib import Path

from rescuebuild.image.engine import EngineError, find_engine, mount
from rescuebuild.project import project_root
from rescuebuild.vm.tools import run_tools

PASSPHRASE = "rescue-test"  # noqa: S105 - protects only a generated test disk
UNCHANGED_DISKS = ("ext4", "xfs", "btrfs", "ntfs", "luks-lvm", "raid-a", "raid-b", "windows")
REPAIR_DISK = "repair"


def disk_checksum(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _cache() -> list[str]:
    return [
        mount("rescue-usb-testsystem", "/cache"),
        mount("rescue-usb-pkgcache", "/var/cache/pacman/pkg"),
    ]


def _provide_system(name: str) -> None:
    """Build a distribution from its own packages and put its files into the cache."""
    folder = project_root() / "container/systems"
    file = folder / f"{name}.Dockerfile"
    if not file.is_file():
        return  # the fixtures install it themselves
    engine, tag = find_engine(), f"rescue-usb-system-{name}"
    build = [engine, "build", "--quiet", "--platform=linux/amd64", "--tag", tag]
    image = _output([*build, "--file", str(file), str(folder)])
    marker = f"/cache/{name}.id"
    known = run_tools(["sh", "-c", f"cat {marker} 2>/dev/null || true"], _cache()).decode()
    if known.strip() == image:
        return
    container = _output([engine, "create", "--platform=linux/amd64", tag])
    try:
        with tempfile.TemporaryFile() as archive:
            subprocess.run([engine, "export", container], stdout=archive, check=True)
            archive.seek(0)
            store = f"cat > /cache/{name}.tar && echo {image} > {marker}"
            run_tools(["sh", "-c", store], ["--interactive", *_cache()], stdin=archive)
    finally:
        _output([engine, "rm", container])


def _output(argv: list[str]) -> str:
    done = subprocess.run(argv, capture_output=True, text=True, check=False)
    if done.returncode:
        raise EngineError(f"{' '.join(argv[:2])} failed:\n{done.stderr[-2000:]}")
    return done.stdout.strip()


def create_boot_disks(folder: Path, names: Iterable[str]) -> dict[str, Path]:
    """Installed systems, each broken in one way. The first run installs the originals."""
    names = list(names)
    for system in dict.fromkeys(name.partition(".")[0] for name in names if "." in name):
        _provide_system(system)
    run_tools(["python3", "/src/boot_fixtures.py", *names], [*_options(folder), *_cache()])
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
