import struct
import zlib

import pytest

from rescuekit.diagnostics.bootloader import (
    check_core_image,
    check_disk_start,
    check_efi_partition,
    check_installed_boot,
)

UUID = "3f1c9a52-7d0e-4b1c-9a35-6f2f1f6f0a11"
CONFIG = f"""menuentry 'Arch' {{
  search --no-floppy --fs-uuid --set=root {UUID}
  linux /boot/vmlinuz-linux root=UUID={UUID} rw
  initrd /boot/initramfs-linux.img
}}
"""


def gpt():
    header = bytearray(b"EFI PART" + struct.pack("<III", 0x10000, 92, 0) + bytes(72))
    struct.pack_into("<I", header, 16, zlib.crc32(bytes(header)))
    return bytes(header).ljust(512, b"\0")


@pytest.fixture
def system(tmp_path):
    for folder in ("etc", "boot/grub/i386-pc", "boot/grub/x86_64-efi", "usr/lib/modules/7.3"):
        (tmp_path / folder).mkdir(parents=True)
    (tmp_path / "boot/vmlinuz-linux").write_bytes(bytes(0x202) + b"HdrS")
    (tmp_path / "usr/lib/modules/7.3/vmlinuz").write_bytes(b"x")
    (tmp_path / "boot/initramfs-linux.img").write_bytes(b"\x28\xb5\x2f\xfd" + bytes(20))
    (tmp_path / "boot/grub/grub.cfg").write_text(CONFIG)
    for platform in ("i386-pc", "x86_64-efi"):
        (tmp_path / "boot/grub" / platform / "normal.mod").write_bytes(b"x")
    return tmp_path


def titles(system, *, uefi=False):
    findings = check_installed_boot(system, {UUID}, uefi=uefi)
    return " | ".join(finding.title for finding in findings)


@pytest.mark.parametrize("uefi", [True, False])
def test_a_healthy_system_has_no_findings(system, uefi):
    assert titles(system, uefi=uefi) == ""


@pytest.mark.parametrize(
    ("path", "content", "expected"),
    [
        ("boot/grub/grub.cfg", None, "no menu file"),
        ("boot/grub/grub.cfg", b"", "empty or damaged"),
        ("boot/grub/grub.cfg", b'if [ x"${feature_menuentry_id}" = xy ]; then\nfi\n', "damaged"),
        ("boot/grub/grub.cfg", CONFIG[:-3].encode(), "cut off"),
        ("boot/grub/grub.cfg", CONFIG.replace("3f1c", "dead").encode(), "does not exist"),
        ("boot/grub/i386-pc/normal.mod", None, "files for i386-pc are missing"),
        ("boot/initramfs-linux.img", None, "no initramfs"),
        ("boot/initramfs-linux.img", b"", "initramfs-linux.img is empty"),
        ("boot/vmlinuz-linux", None, "no kernel"),
        ("boot/vmlinuz-linux", b"", "vmlinuz-linux is damaged"),
    ],
)
def test_each_fault_is_named(system, path, content, expected):
    if content is None:
        (system / path).unlink()
    else:
        (system / path).write_bytes(content)
    assert expected in titles(system)


def test_the_start_of_the_disk():
    good = b"\xeb".ljust(512, b"\0") + gpt()
    assert not check_disk_start("sda", good, gpt(), uefi=False)
    assert "no boot code" in check_disk_start("sda", bytes(512) + gpt(), gpt(), uefi=False)[0].title
    assert not check_disk_start("sda", bytes(512) + gpt(), gpt(), uefi=True)
    damaged = check_disk_start("sda", good[:512] + bytes(512), gpt(), uefi=False)
    assert "partition table" in damaged[0].title


def test_efi_partitions(tmp_path):
    def check(entries=""):
        found = check_efi_partition("sda1", tmp_path, "AB-12", entries)
        return found[0].title if found else ""

    assert "no boot loader" in check()
    (tmp_path / "EFI/arch").mkdir(parents=True)
    (tmp_path / "EFI/arch/grubx64.efi").write_bytes(b"MZ")
    assert "no boot entry" in check()
    assert not check("Boot0001* arch HD(2,GPT,ab-12,0x1000,0x20000)")
    (tmp_path / "EFI/BOOT").mkdir()
    (tmp_path / "EFI/BOOT/BOOTX64.EFI").write_bytes(b"MZ")
    assert not check()


def test_an_empty_core_image():
    assert check_core_image("sda1", bytes(512))
    assert not check_core_image("sda1", b"\x52" + bytes(511))
