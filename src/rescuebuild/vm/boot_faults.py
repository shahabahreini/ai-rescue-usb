# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Installed systems that do not start, the finding that must name the cause, and the repair.

`container/boot_fixtures.py` makes and breaks the disks. In a repair, these stand for devices:
{DISK}, {ESP}, {BOOT} and {ROOT}. {ROOT_UUID} is a UUID, {VERSION} the kernel version, {KERNEL} the
kernel copy of the package, and {FSTAB} is fstab without missing disks.
"""

from dataclasses import dataclass
from typing import Any

Repair = dict[str, Any]


@dataclass(frozen=True, slots=True)
class BootFault:
    name: str
    finding: str  # part of the title; empty when nothing may be reported
    playbook: str = ""  # the catalogue entry it must lead to
    repairs: tuple[Repair, ...] = ()

    @property
    def is_healthy(self) -> bool:
        return not self.finding


def healthy(system: str = "") -> BootFault:
    return BootFault(f"{system}.healthy" if system else "healthy", "")


def _command(*argv: str) -> Repair:
    return {"kind": "command", "target": "{DISK}", "reason": "boot test", "argv": list(argv)}


def _inside(*argv: str, efi: str = "/boot/efi", **more: Any) -> Repair:
    base = {"kind": "chroot", "target": "{ROOT}", "reason": "boot test", "argv": list(argv)}
    return {**base, "mounts": [f"{{ESP}}={efi}"], **more}


def _write(target: str, path: str, content: str) -> Repair:
    base = {"kind": "write-file", "target": target, "reason": "boot test"}
    return {**base, "file_path": path, "file_content": content}


_GRUB_BIOS = _inside("grub-install", "--target=i386-pc", "{DISK}", devices=["{DISK}"])
_GRUB_EFI = _inside(
    *("grub-install", "--target=x86_64-efi", "--efi-directory=/boot/efi"),
    *("--bootloader-id=arch", "--no-nvram"),
    devices=["{DISK}"],
)
_EFI_ENTRY = _command(
    *("efibootmgr", "--create", "--disk", "{DISK}", "--part", "2", "--label", "arch"),
    *("--loader", r"\EFI\arch\grubx64.efi"),
)
_MENU = _inside("grub-mkconfig", "-o", "/boot/grub/grub.cfg")
_INITRAMFS = _inside("mkinitcpio", "-P")
_TABLE = _command("sgdisk", "--move-second-header", "{DISK}")
_KERNEL = _inside("install", "-m644", "{KERNEL}", "/boot/vmlinuz-linux")

_NO_MENU = "GRUB has no menu file"
_NO_IMAGE = "no initramfs"
_BOTH = (
    BootFault("config-missing", _NO_MENU, "ARCH-01", (_MENU,)),
    BootFault("config-cut", "GRUB's menu file is empty or damaged", "ARCH-01", (_MENU,)),
    BootFault("config-uuid", "GRUB looks for a disk that does not exist", "ARCH-05", (_MENU,)),
    BootFault("initramfs-missing", _NO_IMAGE, "LX-02", (_INITRAMFS,)),
    BootFault("initramfs-damaged", "initramfs-linux.img is empty", "LX-02", (_INITRAMFS,)),
    BootFault("initramfs-other", "belongs to another kernel", "LX-02", (_INITRAMFS,)),
    BootFault("kernel-missing", "no kernel in /boot", "LX-02", (_KERNEL,)),
    BootFault("kernel-damaged", "vmlinuz-linux is damaged", "LX-02", (_KERNEL,)),
    BootFault(
        "fstab-uuid",
        "fstab mounts /home from a missing device",
        "LX-03",
        (_write("{ROOT}", "/etc/fstab", "{FSTAB}"),),
    ),
)
_GRUB: dict[str, tuple[BootFault, ...]] = {
    "bios": (
        healthy(),
        BootFault("boot-sector", "no boot code", "ARCH-01", (_GRUB_BIOS,)),
        BootFault("core-image", "core on", "ARCH-01", (_GRUB_BIOS,)),
        BootFault("grub-files", "files for i386-pc are missing", "ARCH-01", (_GRUB_BIOS,)),
        # UEFI firmware repairs this by itself, from the copy at the end of the disk.
        BootFault("partition-table", "partition table at the start", "FW-09", (_TABLE,)),
        *_BOTH,
    ),
    "uefi": (
        healthy(),
        BootFault("efi-loader", "has no boot loader", "FW-08", (_GRUB_EFI, _EFI_ENTRY)),
        BootFault("efi-entry", "no boot entry", "FW-01", (_EFI_ENTRY,)),
        *_BOTH,
    ),
}

_FEDORA_ENTRY = _inside("kernel-install", "add", "{VERSION}", "/lib/modules/{VERSION}/vmlinuz")
_SYSTEMD_ENTRY = _write(
    "{ESP}",
    "/loader/entries/arch.conf",
    "title Arch\nlinux /vmlinuz-linux\ninitrd /initramfs-linux.img\n"
    "options root=UUID={ROOT_UUID} rw console=ttyS0\n",
)
_FEDORA_STUB = (
    "search --no-floppy --root-dev-only --fs-uuid --set=dev {ROOT_UUID}\n"
    "set prefix=($dev)/boot/grub2\nexport $prefix\nconfigfile $prefix/grub.cfg\n"
)
_LIMINE = (
    "timeout: 1\n\n/Arch\n    protocol: linux\n    path: boot():/vmlinuz-linux\n"
    "    cmdline: root=UUID={ROOT_UUID} rw console=ttyS0\n"
    "    module_path: boot():/initramfs-linux.img\n"
)
_ENCRYPTED: dict[str, Any] = {"mounts": ["{BOOT}=/boot", "{ESP}=/boot/efi"]}
_APT = ("apt-get", "install", "--reinstall", "--yes", "--no-install-recommends", "systemd")
_GONE_FILE = "names a file that does not exist"
_GONE_DISK = "told to use a disk that does not exist"
_SYSTEMS: dict[str, tuple[BootFault, ...]] = {
    "bios": (
        healthy("debian"),
        BootFault(
            "debian.initramfs-missing",
            _NO_IMAGE,
            "DEB-03",
            (_inside("update-initramfs", "-c", "-k", "{VERSION}"),),
        ),
        BootFault("debian.config-missing", _NO_MENU, "DEB-06", (_MENU,)),
        BootFault(
            "debian.init-empty",
            "missing or empty",
            "LX-11",
            (_inside("apt-get", "update", network=True), _inside(*_APT, network=True)),
        ),
        healthy("suse"),
        BootFault(
            "suse.initramfs-missing",
            _NO_IMAGE,
            "LX-02",
            (_inside("dracut", "--force", "/boot/initrd-{VERSION}", "{VERSION}"),),
        ),
        BootFault(
            "suse.config-missing",
            _NO_MENU,
            "SUSE-05",
            (_inside("grub2-mkconfig", "-o", "/boot/grub2/grub.cfg"),),
        ),
        healthy("alpine"),
        BootFault(
            "alpine.initramfs-missing", _NO_IMAGE, "ALP-01", (_inside("mkinitfs", "{VERSION}"),)
        ),
        BootFault("alpine.config-missing", _NO_MENU, "ARCH-01", (_MENU,)),
        healthy("encrypted"),
        BootFault(
            "encrypted.initramfs-missing",
            _NO_IMAGE,
            "LX-02",
            (_inside("mkinitcpio", "-P", **_ENCRYPTED),),
        ),
        BootFault(
            "encrypted.config-missing",
            _NO_MENU,
            "ARCH-01",
            (_inside("grub-mkconfig", "-o", "/boot/grub/grub.cfg", **_ENCRYPTED),),
        ),
        BootFault(
            "lib-link", "/lib does not exist", "LX-09", (_inside("ln", "-s", "usr/lib", "/lib"),)
        ),
    ),
    "uefi": (
        healthy("fedora"),
        BootFault(
            "fedora.stub-uuid",
            "start file EFI/fedora/grub.cfg",
            "RPM-02",
            (_write("{ESP}", "/EFI/fedora/grub.cfg", _FEDORA_STUB),),
        ),
        BootFault("fedora.entries-missing", "menu has no entries", "RPM-01", (_FEDORA_ENTRY,)),
        BootFault("fedora.entry-root", _GONE_DISK, "LX-01", (_FEDORA_ENTRY,)),
        BootFault("fedora.entry-break", "stops startup on purpose", "RPM-06", (_FEDORA_ENTRY,)),
        BootFault(
            "fedora.initramfs-missing",
            _NO_IMAGE,
            "LX-02",
            (_inside("dracut", "--force", "/boot/initramfs-{VERSION}.img", "{VERSION}"),),
        ),
        healthy("btrfs"),
        BootFault("btrfs.initramfs-missing", _NO_IMAGE, "LX-02", (_INITRAMFS,)),
        BootFault("btrfs.config-missing", _NO_MENU, "ARCH-01", (_MENU,)),
        healthy("sdboot"),
        BootFault(
            "sdboot.loader-missing",
            "has no boot loader",
            "FW-08",
            (
                _inside(
                    *("bootctl", "--path=/boot", "--no-variables", "install"),
                    efi="/boot",
                    devices=["{DISK}"],
                ),
            ),
        ),
        BootFault("sdboot.entries-missing", "has no entry for", "ARCH-06", (_SYSTEMD_ENTRY,)),
        BootFault("sdboot.entry-path", _GONE_FILE, "ARCH-07", (_SYSTEMD_ENTRY,)),
        BootFault("sdboot.entry-root", _GONE_DISK, "LX-01", (_SYSTEMD_ENTRY,)),
        healthy("limine"),
        BootFault(
            "limine.limine-path", _GONE_FILE, "ARCH-08", (_write("{ESP}", "/limine.conf", _LIMINE),)
        ),
    ),
}
FAULTS = {"grub": _GRUB, "systems": _SYSTEMS}


def boot_scenario(faults: tuple[BootFault, ...], passphrase: str) -> dict[str, Any]:
    """Disks are attached in this order, and QEMU numbers their serials."""
    steps = [
        {
            "name": fault.name,
            "finding": fault.finding,
            "playbook": fault.playbook,
            "repairs": list(fault.repairs),
            "serial": f"TESTDISK{number:04d}",
        }
        for number, fault in enumerate(faults)
    ]
    return {"filesystems": [], "boot_faults": steps, "boot_passphrase": passphrase}
