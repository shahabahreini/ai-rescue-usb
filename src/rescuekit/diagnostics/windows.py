# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""What can be told about a Windows that does not start, without Windows.

Repairs of BCD, NTFS and system files belong to Windows' own recovery. The findings give the
operator what they need there.
"""

import struct
import uuid
from pathlib import Path

from rescuekit.core.command import run_command
from rescuekit.core.models import BlockDevice, Finding, warning
from rescuekit.disks.mounts import is_hibernated_windows
from rescuekit.systems.files import find_any_case

_HIVE_HEADER = 512
_SYSTEM = "Windows/System32"


def hive_problem(path: Path) -> str:
    """The registry and the BCD use the same file format, which has a checksum."""
    size = path.stat().st_size
    with path.open("rb") as file:
        head = file.read(_HIVE_HEADER)
    if len(head) < _HIVE_HEADER or head[:4] != b"regf":
        return "It is empty or is not a registry file."
    total = 0
    for (word,) in struct.iter_unpack("<I", head[:508]):
        total ^= word
    # Windows never stores 0 or 0xFFFFFFFF here.
    expected = {0: 1, 0xFFFFFFFF: 0xFFFFFFFE}.get(total, total)
    if struct.unpack_from("<I", head, 508)[0] != expected:
        return "Its header checksum is wrong."
    if size < 4096 + struct.unpack_from("<I", head, 40)[0]:
        return "It is cut off."
    return ""


def check_bcd(path: Path, where: str, windows: list[BlockDevice]) -> list[Finding]:
    if problem := hive_problem(path):
        return [warning(f"The Windows boot configuration on {where} is damaged", problem, "WIN-01")]
    data = path.read_bytes()
    ids = [uuid.UUID(item.partition_uuid).bytes_le for item in windows if _is_uuid(item)]
    if ids and not any(value in data for value in ids):
        names = ", ".join(item.path for item in windows)
        title = f"The Windows boot configuration on {where} does not name a Windows partition"
        return [warning(title, f"Windows is on {names}.", "WIN-06")]
    return []


def _is_uuid(device: BlockDevice) -> bool:
    try:
        uuid.UUID(device.partition_uuid)
    except ValueError:
        return False
    return True


def check_windows_loader(
    folder: Path, where: str, windows: list[BlockDevice], *, expected: bool
) -> list[Finding]:
    """`folder` is an EFI partition. `expected` means Windows is there and nothing else holds it."""
    boot = find_any_case(folder, "EFI/Microsoft/Boot")
    if boot is None:
        if not expected:
            return []
        title = f"The Windows boot files are missing from {where}"
        return [warning(title, "bcdboot writes them again from Windows recovery.", "WIN-04")]
    findings = []
    manager = find_any_case(boot, "bootmgfw.efi")
    if manager is None or not manager.stat().st_size:
        title = f"The Windows boot manager is missing from {where}"
        findings.append(warning(title, "EFI/Microsoft/Boot/bootmgfw.efi", "WIN-04"))
    bcd = find_any_case(boot, "BCD")
    if bcd is None:
        title = f"The Windows boot configuration on {where} is missing"
        return [*findings, warning(title, "EFI/Microsoft/Boot/BCD", "WIN-01")]
    return findings + check_bcd(bcd, where, windows)


def check_bios_loader(folder: Path, where: str, windows: list[BlockDevice]) -> list[Finding]:
    """The 'System Reserved' partition, or the Windows partition itself, on BIOS systems."""
    findings = []
    bcd = find_any_case(folder, "Boot/BCD")
    manager = find_any_case(folder, "bootmgr")
    if bcd is None and manager is None:
        return []
    if manager is None:
        findings.append(warning(f"bootmgr is missing from {where}", "", "WIN-02"))
    if bcd is None:
        title = f"The Windows boot configuration on {where} is missing"
        findings.append(warning(title, "Boot/BCD", "WIN-01"))
        return findings
    # On MBR disks the BCD names a disk signature and an offset, so only the file is checked.
    gpt = [item for item in windows if _is_uuid(item)]
    return findings + check_bcd(bcd, where, gpt)


def check_windows(root: Path, device: BlockDevice) -> list[Finding]:
    findings = []
    where = device.path
    for name in ("winload.efi", "winload.exe", "ntoskrnl.exe"):
        path = find_any_case(root, f"{_SYSTEM}/{name}")
        if path is None or not path.stat().st_size or not _is_program(path):
            title = f"{name} of Windows on {where} is missing or damaged"
            findings.append(warning(title, f"{_SYSTEM}/{name}", "WIN-08"))
    for name in ("SYSTEM", "SOFTWARE"):
        path = find_any_case(root, f"{_SYSTEM}/config/{name}")
        problem = hive_problem(path) if path else "It does not exist."
        if problem:
            title = f"The Windows registry file {name} on {where} is damaged"
            findings.append(warning(title, problem, "WIN-09"))
    if is_hibernated_windows(root):
        title = f"Windows is hibernated on {where}"
        detail = "It stays read-only. Start Windows and shut it down fully before a repair."
        findings.append(warning(title, detail, "WIN-10"))
    result = run_command(["ntfsinfo", "--mft", device.path], timeout=60)
    if "DIRTY" in result.stdout:
        title = f"Windows marked its filesystem on {where} for checking"
        findings.append(warning(title, "Run chkdsk from Windows recovery.", "WIN-11"))
    return findings


def _is_program(path: Path) -> bool:
    with path.open("rb") as file:
        return file.read(2) == b"MZ"
