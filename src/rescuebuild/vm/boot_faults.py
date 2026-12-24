"""Installed systems that do not start, the finding that must name the cause, and the repair.

`container/boot_fixtures.py` breaks the disks. In a repair, {DISK}, {ESP} and {ROOT} are replaced by
devices, {KERNEL} by the kernel copy of the package, and {FSTAB} by fstab without missing disks.
"""

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class BootFault:
    name: str
    finding: str  # part of the title; empty when nothing may be reported
    repairs: tuple[dict[str, Any], ...] = ()


def _command(*argv: str) -> dict[str, Any]:
    return {"kind": "command", "target": "{DISK}", "reason": "boot test", "argv": list(argv)}


def _inside(*argv: str, **more: Any) -> dict[str, Any]:
    base = {"kind": "chroot", "target": "{ROOT}", "reason": "boot test", "argv": list(argv)}
    return {**base, **more}


_GRUB_BIOS = _inside("grub-install", "--target=i386-pc", "{DISK}", devices=["{DISK}"])
_GRUB_EFI = _inside(
    *("grub-install", "--target=x86_64-efi", "--efi-directory=/boot/efi"),
    *("--bootloader-id=arch", "--no-nvram"),
    mounts=["{ESP}=/boot/efi"],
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
_FSTAB = {
    "kind": "write-file",
    "target": "{ROOT}",
    "reason": "boot test",
    "file_path": "/etc/fstab",
    "file_content": "{FSTAB}",
}

HEALTHY = BootFault("healthy", "")
_BOTH = (
    BootFault("config-missing", "GRUB has no menu file", (_MENU,)),
    BootFault("config-cut", "GRUB's menu file is empty or damaged", (_MENU,)),
    BootFault("config-uuid", "GRUB looks for a disk that does not exist", (_MENU,)),
    BootFault("initramfs-missing", "no initramfs", (_INITRAMFS,)),
    BootFault("initramfs-damaged", "initramfs-linux.img is empty", (_INITRAMFS,)),
    BootFault("kernel-missing", "no kernel in /boot", (_KERNEL,)),
    BootFault("kernel-damaged", "vmlinuz-linux is damaged", (_KERNEL,)),
    BootFault("fstab-uuid", "fstab mounts /home from a missing device", (_FSTAB,)),
)
FAULTS: dict[str, tuple[BootFault, ...]] = {
    "bios": (
        HEALTHY,
        BootFault("boot-sector", "no boot code", (_GRUB_BIOS,)),
        BootFault("core-image", "core on", (_GRUB_BIOS,)),
        BootFault("grub-files", "files for i386-pc are missing", (_GRUB_BIOS,)),
        # UEFI firmware repairs this by itself, from the copy at the end of the disk.
        BootFault("partition-table", "partition table at the start", (_TABLE,)),
        *_BOTH,
    ),
    "uefi": (
        HEALTHY,
        BootFault("efi-loader", "has no boot loader", (_GRUB_EFI, _EFI_ENTRY)),
        BootFault("efi-entry", "no boot entry", (_EFI_ENTRY,)),
        *_BOTH,
    ),
}


def boot_scenario(faults: tuple[BootFault, ...]) -> dict[str, Any]:
    """Disks are attached in this order, and QEMU numbers their serials."""
    steps = [{**asdict(f), "serial": f"TESTDISK{n:04d}"} for n, f in enumerate(faults)]
    return {"filesystems": [], "boot_faults": steps}
