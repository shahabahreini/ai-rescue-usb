# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Installed systems, and copies of them that are broken in one way. Runs in the tools container.

Usage: boot_fixtures.py NAME...

A name is SYSTEM.FAULT, or only FAULT for Arch with GRUB. Except for the systems in EFI_ONLY,
each disk starts under BIOS and UEFI until it is broken.
"""

import contextlib
import os
import shutil
import sys
from pathlib import Path

from fixtures import MIB, OUT, PASSPHRASE, blank, run

CACHE = Path("/cache")
ARCH_TREE = CACHE / "arch-2"
ROOT = Path("/mnt/installed")
SIZE = 3400
BIOS_BOOT = "21686148-6449-6E6F-744E-656564454649"
ESP = "C12A7328-F81F-11D2-BA4B-00A0C93EC93B"
PACKAGES = (
    "base", "linux", "mkinitcpio", "grub", "efibootmgr", "dosfstools", "btrfs-progs", "limine",
    "lvm2", "cryptsetup",
)  # fmt: skip
WRONG = "deadbeef-dead-4bad-8bad-deadbeefdead"
LVM = ("--config", "activation{udev_sync=0 udev_rules=0} devices{use_devicesfile=0}")
IMPORTED = ("debian", "fedora", "suse", "alpine")  # from container/systems, as CACHE/NAME.tar


def inside(*argv):
    return run("arch-chroot", str(ROOT), *argv)


def install_arch():
    if (ARCH_TREE / "complete").exists():
        return
    shutil.rmtree(ARCH_TREE, ignore_errors=True)
    ARCH_TREE.mkdir(parents=True)
    run("pacstrap", "-c", "-G", "-M", str(ARCH_TREE), *PACKAGES)
    (ARCH_TREE / "etc/mkinitcpio.conf").write_text(
        "MODULES=(virtio_pci virtio_blk ext4 btrfs)\n"
        "HOOKS=(base udev keyboard modconf block filesystems fsck)\n"
    )
    grub = ARCH_TREE / "etc/default/grub"
    text = grub.read_text().replace("GRUB_TIMEOUT=5", "GRUB_TIMEOUT=1")
    grub.write_text(text.replace("loglevel=3 quiet", "console=ttyS0"))
    started = ARCH_TREE / "usr/local/bin/started"
    shutil.copy("/src/systems/started.sh", started)
    started.chmod(0o755)
    shutil.copy("/src/systems/started.service", ARCH_TREE / "etc/systemd/system")
    run("arch-chroot", str(ARCH_TREE), "systemctl", "enable", "started.service")
    run("arch-chroot", str(ARCH_TREE), "mkinitcpio", "-P")
    (ARCH_TREE / "complete").touch()


def tree_of(system):
    if system not in IMPORTED:
        install_arch()
        return ARCH_TREE
    tree, archive = CACHE / system, CACHE / f"{system}.tar"
    if archive.exists():
        shutil.rmtree(tree, ignore_errors=True)
        tree.mkdir()
        run("tar", "--extract", "--numeric-owner", "--file", str(archive), "--directory", str(tree))
        # What a container leaves behind would make the system think that it runs in one.
        (tree / ".dockerenv").unlink(missing_ok=True)
        archive.unlink()
    return tree


def version():
    return next(path.name for path in ROOT.glob("lib/modules/*") if (path / "kernel").is_dir())


def uuid_of(device):
    return run("blkid", "-s", "UUID", "-o", "value", device)


def name_by_uuid(device):
    """Nobody else makes this link here. Without it, GRUB writes the name of the loop device."""
    folder = Path("/dev/disk/by-uuid")
    folder.mkdir(parents=True, exist_ok=True)
    link = folder / uuid_of(device)
    link.unlink(missing_ok=True)
    link.symlink_to(device)
    return link


def edit(path, old, new):
    text = path.read_text()
    if old not in text:
        sys.exit(f"{path} does not contain {old!r}")
    path.write_text(text.replace(old, new))


def erase(device, start, length):
    with Path(device).open("r+b") as file:
        file.seek(start)
        file.write(bytes(length))


def replace_all(folder, pattern, old, new):
    paths = list(folder.glob(pattern))
    if not paths:
        sys.exit(f"{folder}/{pattern} does not exist")
    for path in paths:
        edit(path, old, new)


def empty(pattern):
    paths = list(ROOT.glob(pattern))
    if not paths:
        sys.exit(f"{pattern} does not exist")
    for path in paths:
        path.write_bytes(b"")


def remove(pattern):
    paths = list(ROOT.glob(pattern))
    if not paths:
        sys.exit(f"{pattern} does not exist")
    for path in paths:
        shutil.rmtree(path) if path.is_dir() and not path.is_symlink() else path.unlink()


def cut_config(_disk, _uuid):
    path = ROOT / "boot/grub/grub.cfg"
    path.write_text(path.read_text().split("menuentry ")[0])


def missing_home(_disk, _uuid):
    with (ROOT / "etc/fstab").open("a") as file:
        file.write(f"UUID={WRONG} /home ext4 rw 0 2\n")


def wrong_modules(_disk, _uuid):
    """An initramfs that belongs to another kernel, as after an update that was cut short."""
    image = next(ROOT.glob("boot/initr*"))
    folder = Path("/tmp/other")  # noqa: S108 - inside the container
    shutil.rmtree(folder, ignore_errors=True)
    (folder / "lib/modules/5.0.0-old/kernel").mkdir(parents=True)
    (folder / "lib/modules/5.0.0-old/kernel/ext4.ko").write_bytes(b"x")
    run("bsdtar", "--format=newc", "-czf", str(image), "-C", str(folder), ".")


# Each fault gets the disk and the UUID of its root filesystem. The system is mounted.
FAULTS = {
    "healthy": lambda _disk, _uuid: None,
    "boot-sector": lambda disk, _uuid: erase(disk, 0, 440),
    "core-image": lambda disk, _uuid: erase(f"{disk}p1", 0, MIB),
    "grub-files": lambda _disk, _uuid: remove("boot/grub/i386-pc"),
    "config-missing": lambda _disk, _uuid: remove("boot/grub*/grub.cfg"),
    "config-cut": cut_config,
    "config-uuid": lambda _disk, uuid: edit(ROOT / "boot/grub/grub.cfg", uuid, WRONG),
    "initramfs-missing": lambda _disk, _uuid: remove("boot/init*"),
    "initramfs-damaged": lambda _disk, _uuid: empty("boot/init*"),
    "initramfs-other": wrong_modules,
    "kernel-missing": lambda _disk, _uuid: remove("boot/vmlinuz-linux"),
    "kernel-damaged": lambda _disk, _uuid: empty("boot/vmlinuz-linux"),
    "fstab-uuid": missing_home,
    "partition-table": lambda disk, _uuid: erase(disk, 512, 512),
    "efi-loader": lambda _disk, _uuid: remove("boot/efi/EFI"),
    # The firmware of a test starts without entries, so this is a lost boot entry.
    "efi-entry": lambda _disk, _uuid: remove("boot/efi/EFI/BOOT"),
    "lib-link": lambda _disk, _uuid: remove("lib"),
    "init-empty": lambda _disk, _uuid: empty("usr/lib/systemd/systemd"),
    "stub-uuid": lambda _disk, uuid: replace_all(ROOT, "boot/efi/EFI/*/grub.cfg", uuid, WRONG),
    "entries-missing": lambda _disk, _uuid: remove("boot/loader/entries/*.conf"),
    "entry-root": lambda _disk, uuid: replace_all(ROOT, "boot/loader/entries/*.conf", uuid, WRONG),
    "entry-break": lambda _disk, _uuid: replace_all(
        ROOT, "boot/loader/entries/*.conf", " console=", " systemd.unit=emergency.target console="
    ),
    "entry-path": lambda _disk, _uuid: replace_all(
        ROOT, "boot/loader/entries/*.conf", "/vmlinuz-linux", "/vmlinuz-gone"
    ),
    "loader-missing": lambda _disk, _uuid: [remove("boot/EFI/systemd"), remove("boot/EFI/BOOT")],
    "limine-path": lambda _disk, _uuid: edit(
        ROOT / "boot/limine.conf", "/vmlinuz-linux", "/vmlinuz-gone"
    ),
}


def grub(tool, name, disk, *, efi=True):
    config = "/boot/grub2/grub.cfg" if tool == "grub2" else "/boot/grub/grub.cfg"
    inside(f"{tool}-install", "--target=i386-pc", disk)
    if efi:
        options = ["--target=x86_64-efi", "--efi-directory=/boot/efi", "--no-nvram"]
        inside(f"{tool}-install", *options, f"--bootloader-id={name}")
        inside(f"{tool}-install", *options, "--removable")
    inside(f"{tool}-mkconfig", "-o", config)


def finish_arch(disk, _uuid):
    grub("grub", "arch", disk)


def finish_debian(disk, _uuid):
    inside("update-initramfs", "-u", "-k", "all")
    grub("grub", "debian", disk)


def finish_suse(disk, _uuid):
    inside("dracut", "--force", f"/boot/initrd-{version()}", version())
    grub("grub2", "opensuse", disk)


def finish_alpine(disk, _uuid):
    inside("mkinitfs", version())
    grub("grub", "alpine", disk)


def finish_fedora(disk, uuid):
    number = version()
    options = f"root=UUID={uuid} ro console=ttyS0"
    (ROOT / "etc/kernel").mkdir(exist_ok=True)
    (ROOT / "etc/kernel/cmdline").write_text(f"{options}\n")
    inside("systemd-machine-id-setup")
    for path in ROOT.glob("boot/loader/entries/*"):
        path.unlink()
    inside("dracut", "--force", f"/boot/initramfs-{number}.img", number)
    inside("kernel-install", "add", number, f"/lib/modules/{number}/vmlinuz")
    (ROOT / "boot/efi/EFI/fedora/grub.cfg").write_text(
        f"search --no-floppy --root-dev-only --fs-uuid --set=dev {uuid}\n"
        "set prefix=($dev)/boot/grub2\nexport $prefix\nconfigfile $prefix/grub.cfg\n"
    )
    inside("grub2-install", "--target=i386-pc", disk)
    inside("grub2-mkconfig", "-o", "/boot/grub2/grub.cfg")


def finish_systemd_boot(_disk, uuid):
    inside("bootctl", "--path=/boot", "--no-variables", "install")
    (ROOT / "boot/loader/loader.conf").write_text("timeout 1\n")
    (ROOT / "boot/loader/entries").mkdir(exist_ok=True)
    (ROOT / "boot/loader/entries/arch.conf").write_text(
        "title Arch\nlinux /vmlinuz-linux\ninitrd /initramfs-linux.img\n"
        f"options root=UUID={uuid} rw console=ttyS0\n"
    )


def finish_limine(_disk, uuid):
    (ROOT / "boot/EFI/BOOT").mkdir(parents=True)
    shutil.copy(ROOT / "usr/share/limine/BOOTX64.EFI", ROOT / "boot/EFI/BOOT/BOOTX64.EFI")
    (ROOT / "boot/limine.conf").write_text(
        "timeout: 1\n\n/Arch\n    protocol: linux\n    path: boot():/vmlinuz-linux\n"
        f"    cmdline: root=UUID={uuid} rw console=ttyS0\n"
        "    module_path: boot():/initramfs-linux.img\n"
    )


def finish_encrypted(disk, _uuid):
    """The key is in the initramfs, so that the test starts without anyone typing."""
    luks = uuid_of(f"{disk}p4")
    (ROOT / "crypto_keyfile.bin").write_text(PASSPHRASE)
    (ROOT / "crypto_keyfile.bin").chmod(0o600)
    edit(ROOT / "etc/mkinitcpio.conf", "block filesystems", "block encrypt lvm2 filesystems")
    with (ROOT / "etc/mkinitcpio.conf").open("a") as file:
        file.write("FILES=(/crypto_keyfile.bin)\n")
    edit(
        ROOT / "etc/default/grub",
        'GRUB_CMDLINE_LINUX=""',
        f'GRUB_CMDLINE_LINUX="cryptdevice=UUID={luks}:cryptlvm"',
    )
    inside("mkinitcpio", "-P")
    grub("grub", "arch", disk)


SYSTEMS = {
    "arch": finish_arch,
    "btrfs": finish_arch,
    "debian": finish_debian,
    "fedora": finish_fedora,
    "suse": finish_suse,
    "alpine": finish_alpine,
    "sdboot": finish_systemd_boot,
    "limine": finish_limine,
    "encrypted": finish_encrypted,
}
EFI_ONLY = {"sdboot", "limine"}


@contextlib.contextmanager
def encrypted_volume(partition, group):
    light = ("--pbkdf", "pbkdf2", "--pbkdf-force-iterations", "1000")
    luks = ("cryptsetup", "--batch-mode", "--key-file=-")
    run(*luks, "luksFormat", "--type", "luks2", *light, partition, stdin=PASSPHRASE)
    run(*luks, "open", partition, group, stdin=PASSPHRASE)
    run("dmsetup", "mknodes")
    try:
        run("vgcreate", *LVM, group, f"/dev/mapper/{group}")
        run("lvcreate", *LVM, "--yes", "--zero", "n", "-l", "100%FREE", "--name", "root", group)
        run("dmsetup", "mknodes")
        yield f"/dev/mapper/{group}-root"
        run("vgchange", *LVM, "--activate", "n", group)
    finally:
        run("cryptsetup", "close", group)


@contextlib.contextmanager
def filesystem(system, disk, name):
    """Create and mount the filesystems of the system. Yields its root device."""
    kind = "btrfs" if system == "btrfs" else "ext4"
    if system == "encrypted":
        # Two groups with the same name on one PC cannot both be opened.
        group = "vg" + name.split(".")[1].replace("-", "")
        volume = encrypted_volume(f"{disk}p4", group)
    else:
        volume = contextlib.nullcontext(f"{disk}p3")
    with volume as device:
        run(f"mkfs.{kind}", "-q", device)
        run("mount", device, str(ROOT))
        if system == "btrfs":
            run("btrfs", "subvolume", "create", str(ROOT / "@"))
            run("btrfs", "subvolume", "create", str(ROOT / "@home"))
            run("umount", str(ROOT))
            run("mount", "-o", "subvol=@", device, str(ROOT))
        yield device
        run("umount", "--recursive", str(ROOT))


def create(name):
    system, _, fault = name.rpartition(".")
    system = system or "arch"
    tree = tree_of(system)
    image = blank(name, SIZE)
    layout = f"label: gpt\nsize=1MiB, type={BIOS_BOOT}\nsize=300MiB, type={ESP}\n"
    layout += "size=400MiB, type=L\ntype=L\n" if system == "encrypted" else "type=L\n"
    run("sfdisk", str(image), stdin=layout)
    disk = run("losetup", "--find", "--show", "--partscan", str(image))
    efi = "/boot" if system in EFI_ONLY else "/boot/efi"
    ROOT.mkdir(exist_ok=True)
    try:
        run("mkfs.vfat", "-F", "32", f"{disk}p2")
        with filesystem(system, disk, name) as device:
            options = "btrfs subvol=/@" if system == "btrfs" else "ext4 rw"
            lines = [f"UUID={uuid_of(device)} / {options} 0 1"]
            (ROOT / "boot").mkdir()
            if system == "encrypted":
                run("mkfs.ext4", "-q", "-L", "BOOT", f"{disk}p3")
                run("mount", f"{disk}p3", str(ROOT / "boot"))
                lines.append(f"UUID={uuid_of(f'{disk}p3')} /boot ext4 rw 0 2")
            (ROOT / efi.strip("/")).mkdir(exist_ok=True)
            run("mount", f"{disk}p2", str(ROOT / efi.strip("/")))
            lines.append(f"UUID={uuid_of(f'{disk}p2')} {efi} vfat rw 0 2")
            run("cp", "-r", "--preserve=mode,links", f"{tree}/boot/.", str(ROOT / "boot"))
            run(
                "sh",
                "-c",
                f"cd {tree} && tar -c --exclude=./boot --exclude=./complete . | tar -x -C {ROOT}",
            )
            (ROOT / "etc/fstab").write_text("\n".join(lines) + "\n")
            link = name_by_uuid(device)
            SYSTEMS[system](disk, uuid_of(device))
            link.unlink()
            FAULTS[fault](disk, uuid_of(device))
    finally:
        run("losetup", "--detach", disk)
    owner = os.environ["HOST_OWNER"].split(":")
    os.chown(OUT / f"{name}.img", int(owner[0]), int(owner[1]))
    print(name, flush=True)


if __name__ == "__main__":
    # A container has its own /dev, where the partitions of a loop device would not appear.
    run("mount", "-t", "devtmpfs", "devtmpfs", "/dev")
    for item in sys.argv[1:]:
        create(item)
