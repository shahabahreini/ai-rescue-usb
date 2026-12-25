# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

import struct
import zlib

from rescuekit.diagnostics.bootloader import check_core_image, check_disk_start


def gpt():
    header = bytearray(b"EFI PART" + struct.pack("<III", 0x10000, 92, 0) + bytes(72))
    struct.pack_into("<I", header, 16, zlib.crc32(bytes(header)))
    return bytes(header).ljust(512, b"\0")


def test_the_start_of_the_disk():
    good = b"\xeb".ljust(512, b"\0") + gpt()
    assert not check_disk_start("sda", good, gpt(), uefi=False)
    assert "no boot code" in check_disk_start("sda", bytes(512) + gpt(), gpt(), uefi=False)[0].title
    assert not check_disk_start("sda", bytes(512) + gpt(), gpt(), uefi=True)
    damaged = check_disk_start("sda", good[:512] + bytes(512), gpt(), uefi=False)
    assert "partition table" in damaged[0].title


def test_an_empty_core_image():
    assert check_core_image("sda1", bytes(512))
    assert not check_core_image("sda1", b"\x52" + bytes(511))
