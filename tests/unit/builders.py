# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Small stand-ins for the files of an installed system."""

import gzip
import struct
from compression import zstd

VERSION = "7.3.1-test"
OTHER = "6.1.0-old"


def kernel(version=VERSION):
    head = bytearray(0x400)
    head[0x1F1] = 1
    struct.pack_into("<I", head, 0x1F4, 4)
    head[0x202:0x206] = b"HdrS"
    struct.pack_into("<H", head, 0x20E, 0x100)
    text = f"{version} (builder@host) #1".encode() + b"\0"
    head[0x300 : 0x300 + len(text)] = text
    return bytes(head) + bytes(64)


def cpio(names):
    out = b""
    for name in (*names, "TRAILER!!!"):
        data = b"content" if name != "TRAILER!!!" else b""
        raw = name.encode() + b"\0"
        fields = [1, 0o100644, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(raw), 0]
        out += b"070701" + b"".join(b"%08X" % value for value in fields) + raw
        out += bytes(-len(out) % 4) + data
        out += bytes(-len(out) % 4)
    return out


def initramfs(version=VERSION, modules=("ext4", "virtio_blk"), programs=(), pack=zstd.compress):
    names = [f"usr/lib/modules/{version}/kernel/{name}.ko.zst" for name in modules]
    names += [f"usr/bin/{name}" for name in ("init", *programs)]
    early = cpio(["kernel/x86/microcode/AuthenticAMD.bin"]) + bytes(512)
    return early + pack(cpio(names))


def efi_program(machine=0x8664, *, signed=False):
    head = bytearray(1024)
    head[:2] = b"MZ"
    struct.pack_into("<I", head, 0x3C, 0x80)
    head[0x80:0x84] = b"PE\0\0"
    struct.pack_into("<HH", head, 0x84, machine, 0)
    struct.pack_into("<HHH", head, 0x94, 240, 0, 0x20B)
    if signed:
        struct.pack_into("<II", head, 0x98 + 112 + 32, 512, 256)
    return bytes(head)


def hive(size=4096):
    head = bytearray(4096)
    head[:4] = b"regf"
    struct.pack_into("<I", head, 40, size)
    total = 0
    for (word,) in struct.iter_unpack("<I", head[:508]):
        total ^= word
    struct.pack_into("<I", head, 508, total)
    return bytes(head) + bytes(size)


GZIP = gzip.compress
