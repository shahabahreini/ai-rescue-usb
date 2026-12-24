"""Finding out why GRUB or the kernel does not start. Reads only, and changes nothing."""

import re
import struct
import zlib
from pathlib import Path

from rescuekit.core.models import Finding, Severity

SECTOR = 512
_UUID = re.compile(r"(?:root=UUID=|--set=root\s+(?:--hint\S*\s+)*)([0-9a-fA-F-]{9,36})")
_MENU_ENTRY = re.compile(r"^\s*(menuentry|blscfg)\b", re.M)
_BOOT_FILE = re.compile(r"^\s*(linux|initrd)(?:16|efi)?\s+(.+)$", re.M)
_INITRD_MAGIC = (
    b"070701", b"070702", b"\x1f\x8b", b"\x28\xb5\x2f\xfd", b"\xfd7zXZ", b"\x02\x21\x4c\x18",
    b"\x04\x22\x4d\x18", b"BZh", b"\x89LZO", b"\x5d\x00\x00",
)  # fmt: skip


def _error(title: str, detail: str) -> Finding:
    return Finding(Severity.WARNING, title, detail)


def _valid_gpt_header(sector: bytes) -> bool:
    if sector[:8] != b"EFI PART":
        return False
    size, checksum = struct.unpack_from("<II", sector, 12)
    if not 92 <= size <= SECTOR:  # noqa: PLR2004 - limits from the UEFI specification
        return False
    header = sector[:16] + bytes(4) + sector[20:size]
    return zlib.crc32(header) == int(checksum)


def check_disk_start(name: str, first: bytes, last: bytes, *, uefi: bool) -> list[Finding]:
    """`first` is the first two sectors of the disk and `last` its last sector."""
    findings = []
    primary, backup = _valid_gpt_header(first[SECTOR:]), _valid_gpt_header(last)
    if backup and not primary:
        findings.append(
            _error(
                f"The partition table at the start of {name} is damaged",
                "The copy at the end of the disk is intact and can be restored with sgdisk.",
            )
        )
    if not uefi and not any(first[:440]):
        findings.append(
            _error(
                f"{name} has no boot code in its first sector",
                "A PC that starts in BIOS mode needs GRUB installed there (grub-install).",
            )
        )
    return findings


def _boot_path(root: Path, name: str) -> Path:
    """GRUB paths start at the boot partition, which is /boot when it is separate."""
    relative = name.lstrip("/")
    direct = root / relative
    return direct if direct.exists() or relative.startswith("boot/") else root / "boot" / relative


def _check_grub_config(root: Path, config: Path, uuids: set[str]) -> list[Finding]:
    text = config.read_text(encoding="utf-8", errors="replace")
    if not _MENU_ENTRY.search(text):
        return [
            _error("GRUB's menu file is empty or damaged", "grub-mkconfig writes grub.cfg again.")
        ]
    findings = []
    if text.count("{") != text.count("}"):
        findings.append(_error("GRUB's menu file is cut off", "Its brackets do not match."))
    missing = {value for value in _UUID.findall(text) if value.lower() not in uuids}
    findings += [
        _error("GRUB looks for a disk that does not exist", f"grub.cfg names UUID {value}.")
        for value in sorted(missing)
    ]
    files: set[str] = set()
    for command, rest in _BOOT_FILE.findall(text):
        files.update(rest.split() if command == "initrd" else rest.split()[:1])
    findings += [
        _error("GRUB's menu names a file that does not exist", name)
        for name in sorted(files)
        if name.startswith("/") and not _boot_path(root, name).exists()
    ]
    return findings


def _check_kernels(boot: Path, root: Path) -> list[Finding]:
    findings = []
    kernels = [path for path in boot.glob("vmlinuz*") if path.is_file()]
    if not kernels:
        copies = [str(path.relative_to(root)) for path in root.glob("usr/lib/modules/*/vmlinuz")]
        detail = f"A copy is in /{copies[0]}." if copies else "Reinstall the kernel package."
        findings.append(_error("There is no kernel in /boot", detail))
    for kernel in kernels:
        with kernel.open("rb") as file:
            head = file.read(0x206)
        if head[0x202:0x206] != b"HdrS":
            findings.append(_error(f"The kernel {kernel.name} is damaged", "Restore or reinstall."))
    images = [*boot.glob("initramfs*.img"), *boot.glob("initrd.img*"), *boot.glob("initrd-*")]
    images = [path for path in images if path.is_file()]
    if kernels and not images:
        findings.append(
            _error("There is no initramfs in /boot", "mkinitcpio, dracut or update-initramfs.")
        )
    for image in images:
        with image.open("rb") as file:
            head = file.read(6)
        if not head.startswith(_INITRD_MAGIC):
            findings.append(_error(f"{image.name} is empty or damaged", "Generate it again."))
    return findings


def check_installed_boot(root: Path, uuids: set[str], *, uefi: bool) -> list[Finding]:
    """Check the boot files of the Linux system at `root`."""
    boot = root / "boot"
    if not (root / "etc").is_dir() or not boot.is_dir() or not any(boot.iterdir()):
        return []  # no Linux, or a separate boot partition, which is reported elsewhere
    findings = _check_kernels(boot, root)
    grub = next((path for path in (boot / "grub", boot / "grub2") if path.is_dir()), None)
    if grub is None:
        return findings
    if (grub / "grub.cfg").is_file():
        findings += _check_grub_config(root, grub / "grub.cfg", uuids)
    else:
        findings.append(_error("GRUB has no menu file", "grub-mkconfig writes grub.cfg again."))
    platform = "x86_64-efi" if uefi else "i386-pc"
    if not (grub / platform / "normal.mod").is_file():
        findings.append(
            _error(f"GRUB's files for {platform} are missing", "grub-install restores them.")
        )
    return findings


def check_core_image(name: str, first: bytes) -> list[Finding]:
    """`first` is the start of the small partition that GRUB uses on GPT disks in BIOS mode."""
    if any(first):
        return []
    return [_error(f"GRUB's core on {name} is empty", "grub-install writes it again.")]


def check_efi_partition(
    name: str, folder: Path, partition_uuid: str, entries: str
) -> list[Finding]:
    """`entries` is the output of efibootmgr, which names partitions by their UUID."""
    loaders = [path for path in folder.rglob("*") if path.suffix.lower() == ".efi"]
    names = {path.relative_to(folder).as_posix().lower() for path in loaders if path.stat().st_size}
    if not names:
        detail = "grub-install puts one on the EFI partition."
        return [_error(f"{name} has no boot loader", detail)]
    # Firmware starts this file from any disk, also without an entry.
    has_default = "efi/boot/bootx64.efi" in names
    if has_default or not partition_uuid or partition_uuid.lower() in entries.lower():
        return []
    found = ", ".join(sorted(names)[:4])
    return [
        _error(f"The firmware has no boot entry for {name}", f"efibootmgr can add one for {found}.")
    ]
