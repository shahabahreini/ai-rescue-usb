# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Writing the ISO to a stick. Runs as root in its own process: `sudo python -m ...`."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

from rescuebuild.usb.sticks import Stick, UsbError, find_stick

MODEL_LABEL = "RESCUE-MODEL"  # rescuekit.agents.local_model looks for it
_CHUNK = 4 * 1024 * 1024
_SECTOR = 512

Progress = Callable[[str, int, int], None]


def writer_command(iso: Path, stick: Stick, model: Path | None = None) -> list[str]:
    """The command that asks for the administrator password and writes the stick."""
    argv = ["sudo", sys.executable, "-m", "rescuebuild.usb.writer", str(iso)]
    argv += ["--stick", stick.id, "--size", str(stick.size)]
    return [*argv, "--model", str(model)] if model else argv


def _run(*argv: str, stdin: str | None = None) -> str:
    done = subprocess.run(argv, input=stdin, capture_output=True, text=True, check=False)
    if done.returncode:
        raise UsbError(f"{argv[0]} failed: {(done.stderr or done.stdout).strip()}")
    return done.stdout


def _unmount(stick: Stick) -> None:
    if sys.platform == "darwin":
        _run("diskutil", "unmountDisk", stick.path)
        return
    for path in _run("lsblk", "-nro", "PATH,MOUNTPOINT", stick.path).splitlines():
        device, _, mountpoint = path.partition(" ")
        if mountpoint:
            _run("umount", device)


def _raw_path(stick: Stick) -> str:
    """macOS writes much faster through the raw device."""
    return stick.path.replace("/dev/disk", "/dev/rdisk") if sys.platform == "darwin" else stick.path


def write_image(iso: Path, target: Path, progress: Progress) -> None:
    """Copy the ISO, then read it back and compare."""
    total = iso.stat().st_size
    expected = hashlib.sha256()
    done = 0
    with iso.open("rb") as source, target.open("r+b", buffering=0) as device:
        while chunk := source.read(_CHUNK):
            expected.update(chunk)
            done += len(chunk)
            # Raw devices only accept whole sectors.
            device.write(chunk.ljust(-(-len(chunk) // _SECTOR) * _SECTOR, b"\0"))
            progress("Writing", done, total)
        os.fsync(device.fileno())
    actual = hashlib.sha256()
    done = 0
    with target.open("rb", buffering=0) as device:
        while done < total:
            chunk = device.read(_CHUNK)
            if not chunk:
                break
            actual.update(chunk[: total - done])
            done += len(chunk)
            progress("Checking", min(done, total), total)
    if actual.digest() != expected.digest():
        raise UsbError("The stick did not store the data correctly. Use another stick.")


def add_model_partition(stick: Stick, model: Path, iso_size: int) -> None:
    """Linux only: put the model on its own partition after the ISO."""
    table = json.loads(_run("sfdisk", "--json", stick.path))["partitiontable"]["partitions"]
    end = max([iso_size // _SECTOR, *(item["start"] + item["size"] for item in table)])
    start = -(-end // 2048) * 2048
    size = -(-(model.stat().st_size * 105 // 100 + 64 * 1024 * 1024) // _SECTOR)
    before = {f"{item['node']}" for item in table}
    _run("sfdisk", "--relocate", "gpt-bak-std", stick.path)
    entry = f"start={start}, size={size}, type=L, name={MODEL_LABEL}\n"
    _run("sfdisk", "--append", stick.path, stdin=entry)
    _run("partx", "--update", stick.path)
    _run("udevadm", "settle")
    after = json.loads(_run("sfdisk", "--json", stick.path))["partitiontable"]["partitions"]
    created = [item["node"] for item in after if item["node"] not in before]
    if len(created) != 1:
        raise UsbError("The model partition did not appear.")
    _run("mkfs.ext4", "-q", "-m", "0", "-L", MODEL_LABEL, created[0])
    with tempfile.TemporaryDirectory() as folder:
        _run("mount", created[0], folder)
        try:
            # The cache name starts with part of the checksum, which the image does not expect.
            _run("cp", str(model), str(Path(folder) / model.name.partition("-")[2]))
        finally:
            _run("umount", folder)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("iso", type=Path)
    parser.add_argument("--stick", required=True)
    parser.add_argument("--size", type=int, required=True)
    parser.add_argument("--model", type=Path)
    args = parser.parse_args()

    def show(step: str, done: int, total: int) -> None:
        print(f"\r{step}: {done * 100 // total:3d}%", end="", flush=True)

    try:
        stick = find_stick(args.stick, args.size)
        needed = args.iso.stat().st_size + (args.model.stat().st_size if args.model else 0)
        if needed > stick.size:
            raise UsbError("The stick is too small.")
        _unmount(stick)
        write_image(args.iso, Path(_raw_path(stick)), show)
        if args.model:
            print("\nAdding the model")
            add_model_partition(stick, args.model, args.iso.stat().st_size)
        if sys.platform == "darwin":
            _run("diskutil", "eject", stick.path)
    except (UsbError, OSError) as error:
        print(f"\nFailed: {error}", file=sys.stderr)
        return 1
    print("\nThe stick is ready.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
