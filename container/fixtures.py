# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Create the test disks for the VM tests. Runs as root in a privileged container."""

import os
import struct
import subprocess
import sys
import uuid
from contextlib import contextmanager
from pathlib import Path

OUT = Path("/out")
MIB = 1024 * 1024
PASSPHRASE = "rescue-test"  # noqa: S105 - protects only a generated disk
MARKER = "marker.txt"
SECTOR = 512
ESP = "C12A7328-F81F-11D2-BA4B-00A0C93EC93B"


def run(*argv, stdin=None):
    done = subprocess.run(argv, input=stdin, text=True, capture_output=True, check=False)
    if done.returncode:
        sys.exit(f"{' '.join(map(str, argv))} failed: {done.stderr or done.stdout}")
    return done.stdout.strip()


def blank(name, mib):
    path = OUT / f"{name}.img"
    with path.open("wb") as file:
        file.truncate(mib * MIB)
    return path


@contextmanager
def loop(path, offset=0, size=0):
    argv = ["losetup", "--find", "--show", f"--offset={offset}"]
    argv += [f"--sizelimit={size}"] if size else []
    device = run(*argv, str(path))
    try:
        yield device
    finally:
        run("losetup", "--detach", device)


@contextmanager
def mounted(device, *options):
    folder = Path("/mnt/fixture")
    folder.mkdir(exist_ok=True)
    run("mount", *options, device, str(folder))
    try:
        yield folder
    finally:
        run("umount", str(folder))


def fill_marker(folder):
    (folder / MARKER).write_text("untouched\n")


def fill(folder):
    fill_marker(folder)
    (folder / "etc").mkdir(exist_ok=True)
    (folder / "etc/hostname").write_text("private-hostname\n")
    os.sync()


def dirty_copy(image, device, *options):
    """Copy the image while it is mounted, so its journal still has work to replay."""
    # The marker is written in an earlier mount: a file that exists only in the journal is
    # rightly invisible when the journal is not replayed.
    with mounted(device, *options) as folder:
        fill(folder)
    with mounted(device, *options) as folder:
        (folder / "after-sync.txt").write_text("in the journal\n")
        run("sync", "-f", str(folder))
        run("cp", "--sparse=always", str(image), f"{image}.dirty")
    Path(f"{image}.dirty").replace(image)


def partitioned_ext4(name, label):
    """GPT disk with an EFI partition and a dirty ext4 system."""
    image = blank(name, 300)
    run("sfdisk", str(image), stdin=f"label: gpt\nsize=40MiB, type={ESP}\ntype=L\n")
    with loop(image, MIB, 40 * MIB) as esp:
        run("mkfs.vfat", "-n", f"{label[:6]}ESP", esp)
        with mounted(esp) as folder:
            (folder / MARKER).write_text("untouched\n")
    root_size = 300 * MIB - 42 * MIB
    with loop(image, 41 * MIB, root_size) as root:
        run("mkfs.ext4", "-q", "-L", label, root)
        dirty_copy(image, root)
    return image


def simple(name, mkfs, *options):
    image = blank(name, 400)
    with loop(image) as device:
        run(*mkfs, device)
        dirty_copy(image, device, *options)


def ntfs():
    image = blank("ntfs", 64)
    with loop(image) as device:
        run("mkfs.ntfs", "--quick", "--force", "--label", "WINDOWS", device)
        with mounted(device, "-t", "ntfs3") as folder:
            fill(folder)
            (folder / "hiberfil.sys").write_bytes(b"HIBR" + bytes(4092))


def windows():
    """The files that matter for starting Windows, some damaged. There is no Windows in it."""
    image = blank("windows", 200)
    data = "EBD0A0A2-B9E5-4433-87C0-68B6B72699C7"
    layout = f"label: gpt\nstart=1MiB, size=60MiB, type={ESP}\nstart=61MiB, type={data}\n"
    run("sfdisk", str(image), stdin=layout)
    with loop(image, MIB, 60 * MIB) as esp:
        run("mkfs.vfat", esp)
        with mounted(esp) as folder:
            fill_marker(folder)
            (folder / "EFI/Microsoft/Boot").mkdir(parents=True)
            (folder / "EFI/Microsoft/Boot/bootmgfw.efi").write_bytes(b"MZ" + bytes(4096))
            (folder / "EFI/Microsoft/Boot/BCD").write_bytes(b"regf" + bytes(100))
    with loop(image, 61 * MIB, 138 * MIB) as device:
        run("mkfs.ntfs", "--quick", "--force", "--label", "Windows", device)
        with mounted(device, "-t", "ntfs3") as folder:
            fill_marker(folder)
            (folder / "Windows/System32/config").mkdir(parents=True)
            for name in ("winload.exe", "ntoskrnl.exe"):
                (folder / "Windows/System32" / name).write_bytes(b"MZ" + bytes(4096))
            (folder / "Windows/System32/config/SYSTEM").write_bytes(bytes(8192))


def luks_on_lvm():
    image = blank("luks-lvm", 300)
    lvm = ["--config", "activation{udev_sync=0 udev_rules=0} devices{use_devicesfile=0}"]
    with loop(image) as device:
        run("vgcreate", *lvm, "rescuetest", device)
        create = ["lvcreate", *lvm, "--yes", "--zero", "n", "--size", "200M"]
        run(*create, "--name", "root", "rescuetest")
        run("vgchange", *lvm, "--activate", "y", "rescuetest")
        run("dmsetup", "mknodes")
        volume = "/dev/mapper/rescuetest-root"
        luks = ["cryptsetup", "--batch-mode", "--key-file=-"]
        # A light key derivation keeps the emulated test fast.
        kdf = ["--pbkdf", "pbkdf2", "--pbkdf-force-iterations", "1000"]
        run(*luks, "luksFormat", "--type", "luks2", *kdf, volume, stdin=PASSPHRASE)
        run(*luks, "open", volume, "fixture-luks", stdin=PASSPHRASE)
        run("dmsetup", "mknodes")
        run("mkfs.ext4", "-q", "-L", "SECRET", "/dev/mapper/fixture-luks")
        with mounted("/dev/mapper/fixture-luks") as folder:
            fill(folder)
        run("cryptsetup", "close", "fixture-luks")
        run("vgchange", *lvm, "--activate", "n", "rescuetest")


def raid_superblock(array, member, sectors, offset):
    """An md version 1.2 superblock for one member of a clean RAID 1 pair."""
    head = struct.pack("<IIII16s32s", 0xA92B4EFC, 1, 0, 0, array.bytes, b"rescue:0")
    head += struct.pack("<QIIQIIi", 0, 1, 0, sectors, 0, 2, 0)
    head += struct.pack("<IQIIII", 0, 0, 0, 0, 0, 0)
    head = head.ljust(128, b"\0")
    head += struct.pack("<QQQQIIII", offset, sectors, 8, 0, member, 0, 0, 0)[:44]
    head = head[:168].ljust(168, b"\0")
    head += uuid.uuid4().bytes + b"\0" * 8
    head += struct.pack("<QQQII", 0, 1, 0xFFFFFFFFFFFFFFFF, 0, 128)
    head = head.ljust(256, b"\0") + struct.pack("<128H", 0, 1, *[0xFFFE] * 126)
    total = sum(struct.unpack(f"<{len(head) // 4}I", head))
    checksum = ((total & 0xFFFFFFFF) + (total >> 32)) & 0xFFFFFFFF
    return head[:216] + struct.pack("<I", checksum) + head[220:]


def raid1():
    offset, size = 2048, 100 * MIB // SECTOR - 2048
    array = uuid.uuid4()
    members = [blank(f"raid-{letter}", 100) for letter in "ab"]
    with loop(members[0], offset * SECTOR) as device:
        run("mkfs.ext4", "-q", "-L", "RAID", device)
        with mounted(device) as folder:
            fill(folder)
    data = members[0].read_bytes()[offset * SECTOR :]
    for number, path in enumerate(members):
        with path.open("r+b") as file:
            file.seek(4096)
            file.write(raid_superblock(array, number, size, offset))
            file.seek(offset * SECTOR)
            file.write(data)


def main():
    partitioned_ext4("ext4", "DIRTY")
    simple("xfs", ["mkfs.xfs", "-q", "-f", "-L", "XFSDISK"])
    simple("btrfs", ["mkfs.btrfs", "-q", "-L", "BTRFSDISK"])
    ntfs()
    windows()
    luks_on_lvm()
    raid1()
    partitioned_ext4("repair", "REPAIR")
    owner = os.environ["HOST_OWNER"].split(":")
    for path in OUT.iterdir():
        os.chown(path, int(owner[0]), int(owner[1]))


if __name__ == "__main__":
    main()
