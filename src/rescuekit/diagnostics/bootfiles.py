# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Reading kernels, initramfs images and EFI programs without running anything from them."""

import bz2
import gzip
import io
import lzma
import re
import struct
import subprocess
from collections.abc import Iterator
from compression import zstd
from dataclasses import dataclass
from pathlib import Path
from typing import IO, cast

_CPIO = (b"070701", b"070702")
_HEADER = 110
_TRAILER = "TRAILER!!!"
_MODULE = re.compile(r"(?:^|/)lib/modules/([^/]+)/(?:.*/)?([^/]+)\.ko(?:\.\w+)?$")
_PROGRAMS = {
    "cryptsetup", "systemd-cryptsetup", "lvm", "mdadm", "btrfs", "init", "zfs",
}  # fmt: skip
_CHUNK = 1024 * 1024
_MAX_NAME = 65536
_PE_MACHINES = {0x8664: "x86_64", 0x14C: "i386", 0xAA64: "aarch64"}


class DamagedError(Exception):
    """The file is cut off or is not what its name says."""


@dataclass(frozen=True, slots=True)
class Kernel:
    version: str  # empty if it does not say


def read_kernel(path: Path) -> Kernel:
    """Offsets are from the x86 boot protocol in the kernel documentation."""
    size = path.stat().st_size
    with path.open("rb") as file:
        head = file.read(0x10000)
    if len(head) < 0x250 or head[0x202:0x206] != b"HdrS":  # noqa: PLR2004
        raise DamagedError("It is not a Linux kernel.")
    sectors = head[0x1F1] or 4
    (blocks,) = struct.unpack_from("<I", head, 0x1F4)
    if size < (sectors + 1) * 512 + blocks * 16:
        raise DamagedError("It is cut off.")
    (offset,) = struct.unpack_from("<H", head, 0x20E)
    text = head[offset + 0x200 :].split(b"\0", 1)[0] if offset else b""
    return Kernel(text.decode("ascii", errors="replace").split(" ", 1)[0])


@dataclass(frozen=True, slots=True)
class Initramfs:
    versions: frozenset[str]  # of the kernels its modules belong to
    modules: frozenset[str]
    programs: frozenset[str]

    def has_module(self, name: str) -> bool:
        return name.replace("-", "_") in self.modules


def _unpack_with(argv: list[str], source: IO[bytes]) -> IO[bytes]:
    """For the formats Python has no module for."""
    done = subprocess.run(argv, input=source.read(), capture_output=True, timeout=120, check=False)
    if done.returncode:
        raise DamagedError("It cannot be unpacked.")
    return io.BytesIO(done.stdout)


def _unpack(source: IO[bytes], magic: bytes) -> IO[bytes]:
    if magic.startswith(b"\x1f\x8b"):
        return cast("IO[bytes]", gzip.GzipFile(fileobj=source))
    if magic.startswith(b"\x28\xb5\x2f\xfd"):
        return cast("IO[bytes]", zstd.ZstdFile(source))
    if magic.startswith((b"\xfd7zXZ", b"\x5d\x00\x00")):
        return cast("IO[bytes]", lzma.LZMAFile(source))
    if magic.startswith(b"BZh"):
        return cast("IO[bytes]", bz2.BZ2File(source))
    if magic.startswith((b"\x02\x21\x4c\x18", b"\x04\x22\x4d\x18")):
        return _unpack_with(["lz4", "-dc"], source)
    raise DamagedError("It is not an initramfs.")


def _exactly(source: IO[bytes], length: int) -> bytes:
    data = source.read(length)
    if len(data) != length:
        raise DamagedError("It is cut off.")
    return data


def _skip(source: IO[bytes], length: int) -> None:
    while length > 0:
        length -= len(_exactly(source, min(length, _CHUNK)))


def _names(source: IO[bytes], *, nested: bool = False) -> Iterator[str]:
    """File names in the archives that follow each other in an initramfs."""
    found = False
    while True:
        byte = source.read(1)
        while byte == b"\0":  # padding between two archives
            byte = source.read(1)
        if not byte:
            break
        magic = byte + source.read(5)
        if magic not in _CPIO:
            if nested:
                raise DamagedError("It is damaged.")
            source.seek(-len(magic), io.SEEK_CUR)
            yield from _names(_unpack(source, magic), nested=True)
            return
        found = True
        while True:
            header = magic + _exactly(source, _HEADER - 6)
            try:
                size, name_size = int(header[54:62], 16), int(header[94:102], 16)
            except ValueError as error:
                raise DamagedError("It is damaged.") from error
            if name_size > _MAX_NAME:
                raise DamagedError("It is damaged.")
            name = _exactly(source, name_size)[:-1].decode("utf-8", errors="replace")
            _skip(source, -(_HEADER + name_size) % 4)
            if name == _TRAILER:
                break
            yield name
            _skip(source, size + -size % 4)
            magic = _exactly(source, 6)
            if magic not in _CPIO:
                raise DamagedError("It is damaged.")
    if not found:
        raise DamagedError("It is empty.")


def read_initramfs(path: Path) -> Initramfs:
    versions, modules, programs = set(), set(), set()
    try:
        with path.open("rb") as file:
            for name in _names(file):
                if match := _MODULE.search(name):
                    versions.add(match[1])
                    modules.add(match[2].replace("-", "_"))
                elif (base := name.rsplit("/", 1)[-1]) in _PROGRAMS:
                    programs.add(base)
    except (OSError, EOFError, lzma.LZMAError, zstd.ZstdError, ValueError) as error:
        raise DamagedError(f"It cannot be unpacked: {error}") from error
    except subprocess.TimeoutExpired as error:
        raise DamagedError("It takes too long to unpack.") from error
    return Initramfs(frozenset(versions), frozenset(modules), frozenset(programs))


@dataclass(frozen=True, slots=True)
class EfiProgram:
    machine: str
    signed: bool


def read_efi_program(path: Path) -> EfiProgram:
    size = path.stat().st_size
    with path.open("rb") as file:
        head = file.read(4096)
    if head[:2] != b"MZ" or len(head) < 0x40:  # noqa: PLR2004
        raise DamagedError("It is not an EFI program.")
    (start,) = struct.unpack_from("<I", head, 0x3C)
    if len(head) < start + 0xB0 or head[start : start + 4] != b"PE\0\0":
        raise DamagedError("It is not an EFI program.")
    machine, sections = struct.unpack_from("<HH", head, start + 4)
    (optional_size, _flags, magic) = struct.unpack_from("<HHH", head, start + 20)
    # The fifth data directory holds the signature.
    directory = start + 24 + (112 if magic == 0x20B else 96) + 4 * 8  # noqa: PLR2004
    signature = struct.unpack_from("<I", head, directory + 4)[0]
    table = start + 24 + optional_size
    for number in range(sections):
        entry = table + 40 * number
        if entry + 40 > len(head):
            break
        length, offset = struct.unpack_from("<II", head, entry + 16)
        if offset + length > size:
            raise DamagedError("It is cut off.")
    return EfiProgram(_PE_MACHINES.get(machine, hex(machine)), signature > 0)
