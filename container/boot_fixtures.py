"""Install a small Arch system with GRUB, then break copies of it. Runs in the tools container.

Usage: boot_fixtures.py NAME...   Each disk starts under BIOS and UEFI until it is broken.
"""

import os
import shutil
import sys
from pathlib import Path

from fixtures import MIB, OUT, blank, run

TREE = Path("/cache/installed-system")
ROOT = Path("/mnt/installed")
SIZE = 2600
BIOS_BOOT = "21686148-6449-6E6F-744E-656564454649"
ESP = "C12A7328-F81F-11D2-BA4B-00A0C93EC93B"
PACKAGES = ("base", "linux", "mkinitcpio", "grub", "efibootmgr", "dosfstools")
WRONG = "deadbeef-dead-4bad-8bad-deadbeefdead"
# Tells the test over the serial port that the installed system really started.
STARTED = """[Unit]
After=multi-user.target
[Service]
Type=oneshot
ExecStart=/bin/sh -c 'echo INSTALLED-SYSTEM-STARTED > /dev/ttyS0; systemctl poweroff'
[Install]
WantedBy=multi-user.target
"""


def install_tree():
    if (TREE / "complete").exists():
        return
    shutil.rmtree(TREE, ignore_errors=True)
    TREE.mkdir(parents=True)
    run("pacstrap", "-c", "-G", "-M", str(TREE), *PACKAGES)
    (TREE / "etc/mkinitcpio.conf").write_text(
        "MODULES=(virtio_pci virtio_blk ext4)\nHOOKS=(base udev modconf block filesystems fsck)\n"
    )
    grub = TREE / "etc/default/grub"
    text = grub.read_text().replace("GRUB_TIMEOUT=5", "GRUB_TIMEOUT=1")
    grub.write_text(text.replace("loglevel=3 quiet", "console=ttyS0"))
    (TREE / "etc/systemd/system/started.service").write_text(STARTED)
    run("arch-chroot", str(TREE), "systemctl", "enable", "started.service")
    run("arch-chroot", str(TREE), "mkinitcpio", "-P")
    (TREE / "complete").touch()


def edit(path, old, new):
    text = path.read_text()
    if old not in text:
        sys.exit(f"{path} does not contain {old!r}")
    path.write_text(text.replace(old, new))


def erase(device, start, length):
    with Path(device).open("r+b") as file:
        file.seek(start)
        file.write(bytes(length))


# Each fault gets the disk, its partitions, the mounted system and the UUID of its root.
def grub_files(_disk, _uuid):
    shutil.rmtree(ROOT / "boot/grub/i386-pc")


def config_uuid(_disk, uuid):
    edit(ROOT / "boot/grub/grub.cfg", uuid, WRONG)


def config_cut(_disk, _uuid):
    path = ROOT / "boot/grub/grub.cfg"
    path.write_text(path.read_text().split("menuentry ")[0])


def fstab_uuid(_disk, uuid):
    with (ROOT / "etc/fstab").open("a") as file:
        file.write(f"UUID={WRONG} /home ext4 rw 0 2\n")


FAULTS = {
    "healthy": lambda _disk, _uuid: None,
    "boot-sector": lambda disk, _uuid: erase(disk, 0, 440),
    "core-image": lambda disk, _uuid: erase(f"{disk}p1", 0, MIB),
    "grub-files": grub_files,
    "config-missing": lambda _disk, _uuid: (ROOT / "boot/grub/grub.cfg").unlink(),
    "config-cut": config_cut,
    "config-uuid": config_uuid,
    "initramfs-missing": lambda _disk, _uuid: [p.unlink() for p in ROOT.glob("boot/initramfs*")],
    "initramfs-damaged": lambda _disk, _uuid: [
        p.write_bytes(b"") for p in ROOT.glob("boot/initramfs*")
    ],
    "kernel-missing": lambda _disk, _uuid: (ROOT / "boot/vmlinuz-linux").unlink(),
    "kernel-damaged": lambda _disk, _uuid: (ROOT / "boot/vmlinuz-linux").write_bytes(b""),
    "fstab-uuid": fstab_uuid,
    "partition-table": lambda disk, _uuid: erase(disk, 512, 512),
    "efi-loader": lambda _disk, _uuid: shutil.rmtree(ROOT / "boot/efi/EFI"),
    # The firmware of a test starts without entries, so this is a lost boot entry.
    "efi-entry": lambda _disk, _uuid: shutil.rmtree(ROOT / "boot/efi/EFI/BOOT"),
}


def create(name):
    image = blank(name, SIZE)
    layout = f"label: gpt\nsize=1MiB, type={BIOS_BOOT}\nsize=64MiB, type={ESP}\ntype=L\n"
    run("sfdisk", str(image), stdin=layout)
    disk = run("losetup", "--find", "--show", "--partscan", str(image))
    try:
        run("mkfs.vfat", "-F", "32", f"{disk}p2")
        run("mkfs.ext4", "-q", "-L", name[:16], f"{disk}p3")
        ROOT.mkdir(exist_ok=True)
        run("mount", f"{disk}p3", str(ROOT))
        run("cp", "-a", f"{TREE}/.", str(ROOT))
        (ROOT / "boot/efi").mkdir(exist_ok=True)
        run("mount", f"{disk}p2", str(ROOT / "boot/efi"))
        root, esp = (run("blkid", "-s", "UUID", "-o", "value", f"{disk}p{n}") for n in (3, 2))
        (ROOT / "etc/fstab").write_text(
            f"UUID={root} / ext4 rw 0 1\nUUID={esp} /boot/efi vfat rw 0 2\n"
        )
        inside = ["arch-chroot", str(ROOT)]
        efi = ["--target=x86_64-efi", "--efi-directory=/boot/efi", "--no-nvram"]
        run(*inside, "grub-install", "--target=i386-pc", disk)
        run(*inside, "grub-install", *efi, "--bootloader-id=arch")
        run(*inside, "grub-install", *efi, "--removable")
        run(*inside, "grub-mkconfig", "-o", "/boot/grub/grub.cfg")
        FAULTS[name](disk, root)
        run("umount", "--recursive", str(ROOT))
    finally:
        run("losetup", "--detach", disk)
    owner = os.environ["HOST_OWNER"].split(":")
    os.chown(OUT / f"{name}.img", int(owner[0]), int(owner[1]))
    print(name, flush=True)


if __name__ == "__main__":
    # A container has its own /dev, where the partitions of a loop device would not appear.
    run("mount", "-t", "devtmpfs", "devtmpfs", "/dev")
    install_tree()
    for fault in sys.argv[1:] or FAULTS:
        create(fault)
