# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""The parts of a disk that a PC reads before any file. Reads only, and changes nothing."""

import struct
import zlib

from rescuekit.core.models import Finding, warning

SECTOR = 512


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
            warning(
                f"The partition table at the start of {name} is damaged",
                "The copy at the end of the disk is intact and can be restored with sgdisk.",
                "FW-09",
            )
        )
    if not uefi and not any(first[:440]):
        findings.append(
            warning(
                f"{name} has no boot code in its first sector",
                "A PC that starts in BIOS mode needs GRUB installed there (grub-install).",
                "ARCH-01",
            )
        )
    return findings


def check_core_image(name: str, first: bytes) -> list[Finding]:
    """`first` is the start of the small partition that GRUB uses on GPT disks in BIOS mode."""
    if any(first):
        return []
    return [warning(f"GRUB's core on {name} is empty", "grub-install writes it again.", "ARCH-01")]
