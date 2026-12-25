# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

import uuid

import pytest
from builders import efi_program, hive

from rescuekit.core.models import BlockDevice
from rescuekit.diagnostics import firmware, windows

PART = "11111111-2222-3333-4444-555555555555"
ESP = BlockDevice("/dev/sda1", "sda1", "part", 1, True, "vfat", uuid="AB-12", partition_uuid=PART)
WIN = BlockDevice("/dev/sda3", "sda3", "part", 1, True, "ntfs", partition_uuid=PART[::-1])
LISTING = f"""BootCurrent: 0002
BootOrder: 0001,0000
Boot0000* arch\tHD(1,GPT,{PART},0x800,0x100000)/File(\\EFI\\arch\\grubx64.efi)
Boot0001  Windows Boot Manager\tHD(1,GPT,{PART},0x800,0x100000)/\\EFI\\Microsoft\\Boot\\bootmgfw.efi
Boot0002* UEFI: USB\tPciRoot(0x0)/Pci(0x14,0x0)/USB(1,0)
Boot0003* old\tHD(1,GPT,99999999-2222-3333-4444-555555555555,0x800,0x1000)/File(\\EFI\\old\\x.efi)
"""


@pytest.fixture(autouse=True)
def machine(monkeypatch):
    monkeypatch.setattr(firmware, "firmware_machine", lambda: "x86_64")
    monkeypatch.setattr(firmware, "secure_boot_enabled", lambda: False)
    monkeypatch.setattr(firmware, "free_share", lambda _path: (10**9, 0.9))


def titles(findings):
    return " | ".join(item.title for item in findings)


def esp(folder, entries=""):
    return titles(
        firmware.check_efi_partition(ESP, folder, firmware.parse_entries(entries)[0], [ESP])
    )


def put(folder, name, data):
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def test_reading_firmware_entries():
    entries, order = firmware.parse_entries(LISTING)
    assert order == ["0001", "0000"]
    assert entries[0].file == r"\EFI\arch\grubx64.efi"
    assert entries[1].file == r"\EFI\Microsoft\Boot\bootmgfw.efi"
    assert not entries[1].active
    found = titles(firmware.check_entries(entries, order, [ESP]))
    assert "'old' names a partition" in found
    assert "'Windows Boot Manager' is switched off" in found
    assert "starts 'Windows Boot Manager' first" in found


def test_efi_partitions(tmp_path):
    assert "no boot loader" in esp(tmp_path)
    loader = put(tmp_path, "EFI/arch/grubx64.efi", efi_program())
    assert "no boot entry" in esp(tmp_path)
    arch_only = "\n".join(LISTING.splitlines()[:3])
    assert esp(tmp_path, arch_only) == ""
    loader.write_bytes(b"MZ")
    assert "empty or damaged" in esp(tmp_path, arch_only)
    loader.rename(loader.with_name("other.efi"))
    assert "starts a file that does not exist" in esp(tmp_path, arch_only)


def test_the_kind_of_firmware(tmp_path):
    put(tmp_path, "EFI/BOOT/BOOTIA32.EFI", efi_program(0x14C))
    assert "cannot run on this firmware" in esp(tmp_path)
    put(tmp_path, "EFI/BOOT/BOOTX64.EFI", efi_program())
    assert esp(tmp_path) == ""


def test_secure_boot(tmp_path, monkeypatch):
    monkeypatch.setattr(firmware, "secure_boot_enabled", lambda: True)
    put(tmp_path, "EFI/BOOT/BOOTX64.EFI", efi_program())
    assert "Secure Boot will refuse" in esp(tmp_path)
    put(tmp_path, "EFI/BOOT/BOOTX64.EFI", efi_program(signed=True))
    assert esp(tmp_path) == ""


def test_the_start_file_of_grub(tmp_path):
    put(tmp_path, "EFI/BOOT/BOOTX64.EFI", efi_program())
    stub = put(
        tmp_path,
        "EFI/fedora/grub.cfg",
        b"search --no-floppy --root-dev-only --fs-uuid "
        b"--set=dev 1234abcd-0000-4000-8000-000000000000\nconfigfile $prefix/grub.cfg\n",
    )
    assert "names a disk that does not exist" in esp(tmp_path)
    stub.write_text("search.fs_uuid AB-12 root\nconfigfile x\n")
    assert esp(tmp_path) == ""


def windows_esp(folder, bcd):
    put(folder, "EFI/Microsoft/Boot/bootmgfw.efi", efi_program())
    put(folder, "EFI/Microsoft/Boot/BCD", bcd)
    return titles(windows.check_windows_loader(folder, "sda1", [WIN], expected=True))


def test_the_windows_boot_configuration(tmp_path):
    missing = windows.check_windows_loader(tmp_path, "sda1", [WIN], expected=True)
    assert "files are missing" in titles(missing)
    good = hive() + uuid.UUID(WIN.partition_uuid).bytes_le
    assert windows_esp(tmp_path, good) == ""
    assert "does not name a Windows partition" in windows_esp(tmp_path, hive())
    assert "is damaged" in windows_esp(tmp_path, b"")
    assert "is damaged" in windows_esp(tmp_path, hive()[:5000])


def test_windows_files(tmp_path):
    for name in ("winload.efi", "winload.exe", "ntoskrnl.exe"):
        put(tmp_path, f"Windows/System32/{name}", efi_program())
    system = put(tmp_path, "Windows/System32/config/SYSTEM", hive())
    put(tmp_path, "Windows/System32/config/software", hive())
    assert not windows.check_windows(tmp_path, WIN)
    system.write_bytes(bytes(8192))
    (tmp_path / "Windows/System32/ntoskrnl.exe").write_bytes(b"")
    found = titles(windows.check_windows(tmp_path, WIN))
    assert "ntoskrnl.exe" in found
    assert "registry file SYSTEM" in found


def test_windows_in_bios_mode(tmp_path):
    put(tmp_path, "Boot/BCD", hive() + uuid.UUID(WIN.partition_uuid).bytes_le)
    assert "bootmgr is missing" in titles(windows.check_bios_loader(tmp_path, "sda1", [WIN]))
