# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""What the firmware starts, and whether the files it names exist and can run."""

import re
from dataclasses import dataclass
from pathlib import Path

from rescuekit.core.command import run_command
from rescuekit.core.models import BlockDevice, Finding, info, warning
from rescuekit.diagnostics.bootfiles import DamagedError, read_efi_program
from rescuekit.systems.files import find_any_case
from rescuekit.systems.layout import free_share

EFI_VARIABLES = Path("/sys/firmware/efi/efivars")
_GLOBAL = "8be4df61-93ca-11d2-aa0d-00e098032b8c"
_ENTRY = re.compile(r"^Boot([0-9A-Fa-f]{4})(\*?)\s+([^\t]*)(?:\t(.*))?$")
_PARTITION = re.compile(r"HD\(\d+,GPT,([0-9a-fA-F-]{36})")
_FILE = re.compile(r"(?:File\(|/)(\\[^)\s]+?\.efi)\)?", re.I)
_MAX_EFI = 64
_FULL = 0.02


@dataclass(frozen=True, slots=True)
class BootEntry:
    number: str
    active: bool
    label: str
    partition: str
    file: str


def parse_entries(output: str) -> tuple[list[BootEntry], list[str]]:
    """The entries and their order, from the output of `efibootmgr --verbose`."""
    entries, order = [], []
    for line in output.splitlines():
        if line.startswith("BootOrder:"):
            order = [item.strip().upper() for item in line.partition(":")[2].split(",")]
        elif match := _ENTRY.match(line):
            path = match[4] or line
            partition = _PARTITION.search(path)
            file = _FILE.search(path)
            entries.append(
                BootEntry(
                    match[1].upper(),
                    bool(match[2]),
                    match[3].strip(),
                    partition[1].lower() if partition else "",
                    file[1] if file else "",
                )
            )
    return entries, order


def secure_boot_enabled() -> bool | None:
    try:
        return (EFI_VARIABLES / f"SecureBoot-{_GLOBAL}").read_bytes()[-1:] == b"\x01"
    except OSError:
        return None


def firmware_machine() -> str:
    """The kind of program the firmware can start. Some 64-bit PCs have 32-bit firmware."""
    try:
        size = Path("/sys/firmware/efi/fw_platform_size").read_text(encoding="ascii").strip()
    except OSError:
        return ""
    return {"64": "x86_64", "32": "i386"}.get(size, "")


def check_entries(
    entries: list[BootEntry], order: list[str], devices: list[BlockDevice]
) -> list[Finding]:
    findings = []
    known = {device.partition_uuid for device in devices if device.partition_uuid}
    lost = [entry for entry in entries if entry.partition and entry.partition not in known]
    for entry in lost:
        title = f"The firmware entry '{entry.label}' names a partition that does not exist"
        findings.append(info(title, f"Boot{entry.number}, partition {entry.partition}", "FW-01"))
    for entry in entries:
        if entry.partition in known and entry.file and not entry.active:
            title = f"The firmware entry '{entry.label}' is switched off"
            findings.append(info(title, f"Boot{entry.number}", "FW-02"))
    usable = [entry for entry in entries if entry.partition in known and entry.file]
    first = next((e for number in order for e in usable if e.number == number), None)
    if first and len({entry.partition + entry.file.lower() for entry in usable}) > 1:
        names = ", ".join(f"{entry.label} (Boot{entry.number})" for entry in usable)
        title = f"The firmware starts '{first.label}' first"
        findings.append(info(title, f"Entries: {names}", "FW-02"))
    return findings


def _loader_files(folder: Path) -> dict[str, Path]:
    files = [path for path in folder.rglob("*") if path.suffix.lower() == ".efi" and path.is_file()]
    return {path.relative_to(folder).as_posix().lower(): path for path in files[:_MAX_EFI]}


def _check_programs(name: str, files: dict[str, Path]) -> list[Finding]:
    findings = []
    machine, secure = firmware_machine(), secure_boot_enabled()
    for short, path in files.items():
        try:
            program = read_efi_program(path)
        except (DamagedError, OSError) as error:
            title = f"The boot loader {short} on {name} is empty or damaged"
            playbook = "WIN-04" if "/microsoft/" in short else "FW-08"
            playbook = "RPM-03" if "/fedora/" in short or "/redhat/" in short else playbook
            findings.append(warning(title, str(error), playbook))
            continue
        is_default = short.startswith("efi/boot/boot")
        if is_default and machine and program.machine != machine:
            other = "efi/boot/bootx64.efi" if machine == "x86_64" else "efi/boot/bootia32.efi"
            if other not in files:
                title = f"{short} on {name} cannot run on this firmware"
                detail = f"It is for {program.machine}, and the firmware is {machine}."
                findings.append(warning(title, detail, "FW-05"))
        if secure and not program.signed:
            title = f"Secure Boot will refuse {short} on {name}"
            findings.append(warning(title, "It has no signature.", "FW-06"))
    return findings


_STUB_UUID = re.compile(
    r"(?:--fs-uuid|--fs-uuid\s+--set=\S+|search\.fs_uuid)\s+(?:--\S+\s+)*([0-9a-fA-F-]{9,36})"
)


def check_stubs(name: str, folder: Path, devices: list[BlockDevice]) -> list[Finding]:
    """Many distributions keep a tiny grub.cfg on the EFI partition that points to the real one."""
    uuids = {device.uuid.lower() for device in devices if device.uuid}
    findings = []
    for path in folder.glob("[Ee][Ff][Ii]/*/grub.cfg"):
        short = path.relative_to(folder).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        for value in _STUB_UUID.findall(text):
            if value.lower() not in uuids and "menuentry" not in text:
                title = f"GRUB's start file {short} on {name} names a disk that does not exist"
                findings.append(warning(title, f"UUID {value}", "RPM-02"))
        if not text.strip():
            title = f"GRUB's start file {short} on {name} is empty"
            findings.append(warning(title, "It must point to the menu in /boot.", "RPM-02"))
    return findings


def check_efi_partition(
    device: BlockDevice, folder: Path, entries: list[BootEntry], devices: list[BlockDevice]
) -> list[Finding]:
    name = device.path
    files = _loader_files(folder)
    if not any(path.stat().st_size for path in files.values()):
        detail = "The loader of the installed system must be put back on the EFI partition."
        return [warning(f"{name} has no boot loader", detail, "FW-08")]
    findings = _check_programs(name, files) + check_stubs(name, folder, devices)
    mine = [entry for entry in entries if entry.partition == device.partition_uuid]
    for entry in mine:
        if entry.file and not find_any_case(folder, entry.file.replace("\\", "/").strip("/")):
            title = f"The firmware entry '{entry.label}' starts a file that does not exist"
            findings.append(warning(title, f"{entry.file} on {name}", "FW-01"))
    # Firmware starts this file from any disk, also without an entry.
    has_default = {"efi/boot/bootx64.efi", "efi/boot/bootia32.efi"} & files.keys()
    if not mine and not has_default and device.partition_uuid:
        found = ", ".join(sorted(files)[:4])
        title = f"The firmware has no boot entry for {name}"
        findings.append(warning(title, f"efibootmgr can add one for {found}.", "FW-01"))
    free, share = free_share(folder)
    if share < _FULL:
        title = f"The EFI partition {name} is full"
        detail = f"{free // 1024} KiB are free. Do not format it: other systems may use it."
        findings.append(warning(title, detail, "FW-08"))
    return findings


def check_fat(device: BlockDevice) -> list[Finding]:
    result = run_command(["fsck.fat", "-n", device.path], timeout=120)
    noise = ("fsck.fat", "Dirty bit", "Automatically removing", "Leaving", device.path, "There are",
             "They are", "Both FATs appear", " ")  # fmt: skip
    lines = [line for line in result.stdout.splitlines() if line and not line.startswith(noise)]
    if result.ok or not lines:
        return []
    title = f"The EFI partition {device.path} has filesystem errors"
    return [warning(title, "; ".join(lines[:3]), "FW-08")]
