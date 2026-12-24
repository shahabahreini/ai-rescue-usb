"""One function per report section. To add a section, write one and list it in COLLECTORS."""

import os
import re
import tempfile
from collections.abc import Callable
from pathlib import Path

from rescuekit.core.command import run_command
from rescuekit.core.errors import RescueError
from rescuekit.core.models import BlockDevice, Finding, ReportSection, Severity
from rescuekit.core.paths import TARGET_ROOT
from rescuekit.core.text import human_size
from rescuekit.diagnostics import bootloader, smart
from rescuekit.disks.devices import find_boot_device, list_block_devices
from rescuekit.disks.mounts import (
    is_hibernated_windows,
    mount_read_only,
    mounted_source,
    unmount,
)
from rescuekit.disks.unlock import is_encrypted

ESP_TYPE = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"
BIOS_BOOT_TYPE = "21686148-6449-6e6f-744e-656564454649"
_IO_ERROR = re.compile(r"I/O error|critical medium error|UNC|ata\d+.*failed|nvme.*timeout", re.I)
_MAX_LINES = 120


def is_uefi() -> bool:
    return Path("/sys/firmware/efi").is_dir()


def _output(argv: list[str], timeout: float = 30) -> str:
    result = run_command(argv, timeout=timeout)
    return result.stdout.strip() if result.ok else f"(unavailable: {result.error_text})"


def collect_system() -> ReportSection:
    fields = {
        "Vendor": "system-manufacturer",
        "Model": "system-product-name",
        "Firmware": "bios-version",
        "Processor": "processor-version",
    }
    lines = [f"Boot mode: {'UEFI' if is_uefi() else 'BIOS'}"]
    lines += [f"{name}: {_output(['dmidecode', '-s', key])}" for name, key in fields.items()]
    lines += [_output(["uname", "-srm"]), _output(["free", "-h"])]
    return ReportSection("system", "Computer", "\n".join(lines))


def _describe(device: BlockDevice) -> str:
    parts = [device.path, device.kind, human_size(device.size), device.fstype, device.label]
    parts += [device.model, f"uuid={device.uuid}" if device.uuid else ""]
    parts += ["locked" if device.read_only else "WRITABLE"]
    return "  ".join(part for part in parts if part)


def collect_disks() -> ReportSection:
    devices = list_block_devices()
    findings: list[Finding] = []
    if not any(device.is_physical for device in devices):
        findings.append(
            Finding(
                Severity.CRITICAL,
                "No disk was found",
                "Check the cable. In the firmware setup, try changing RAID/RST mode to AHCI.",
            )
        )
    findings += [
        Finding(Severity.INFO, f"{device.path} is encrypted", "Unlock it to look inside.")
        for device in devices
        if is_encrypted(device) and not any(device.path in item.parents for item in devices)
    ]
    text = "\n".join(_describe(device) for device in devices) or "No disks"
    return ReportSection("disks", "Disks", text, tuple(findings))


def collect_health() -> ReportSection:
    disks = [device for device in list_block_devices() if device.is_physical]
    findings = tuple(smart.assess(disk, smart.read_smart(disk.path)) for disk in disks)
    text = "\n".join(f"{finding.title}. {finding.detail}".strip() for finding in findings)
    return ReportSection("health", "Disk health", text or "No disks", findings)


def collect_boot() -> ReportSection:
    devices = list_block_devices()
    has_esp = any(device.partition_type == ESP_TYPE for device in devices)
    findings: list[Finding] = []
    if is_uefi():
        text = _output(["efibootmgr", "--verbose"])
        if devices and not has_esp:
            findings.append(
                Finding(
                    Severity.WARNING,
                    "No EFI system partition was found",
                    "This PC started in UEFI mode, which needs one to boot an installed system.",
                )
            )
    else:
        text = "Started in BIOS mode, so firmware boot entries cannot be read."
        if has_esp:
            findings.append(
                Finding(
                    Severity.INFO,
                    "The disk has an EFI partition but this PC started in BIOS mode",
                    "To repair a UEFI boot loader, restart this stick in UEFI mode.",
                )
            )
    for check in (_check_disk_starts, _check_boot_partitions, _check_installed_system):
        try:
            findings += check(devices)
        except (RescueError, OSError) as error:
            findings.append(Finding(Severity.WARNING, "A boot check could not finish", str(error)))
    return ReportSection("boot", "Boot loader", text, tuple(findings))


def _has_linux(disk: BlockDevice, devices: list[BlockDevice]) -> bool:
    linux = {"ext2", "ext3", "ext4", "xfs", "btrfs", "f2fs", "crypto_LUKS", "LVM2_member"}
    return any(disk.path in item.parents and item.fstype in linux for item in devices)


def _check_disk_starts(devices: list[BlockDevice]) -> list[Finding]:
    findings: list[Finding] = []
    boot = find_boot_device(devices)
    for disk in devices:
        if not disk.is_physical or (boot and disk.path == boot.path):
            continue
        with Path(disk.path).open("rb") as file:
            first = file.read(2 * bootloader.SECTOR)
            file.seek(-bootloader.SECTOR, os.SEEK_END)
            last = file.read(bootloader.SECTOR)
        # Without a system on it, a disk without boot code is normal.
        only_table = is_uefi() or not _has_linux(disk, devices)
        findings += bootloader.check_disk_start(disk.path, first, last, uefi=only_table)
    return findings


def _check_boot_partitions(devices: list[BlockDevice]) -> list[Finding]:
    findings: list[Finding] = []
    if not is_uefi():
        for device in devices:
            if device.partition_type == BIOS_BOOT_TYPE:
                with Path(device.path).open("rb") as file:
                    first = file.read(bootloader.SECTOR)
                findings += bootloader.check_core_image(device.path, first)
        return findings
    entries = run_command(["efibootmgr", "--verbose"]).stdout
    for device in devices:
        if device.partition_type != ESP_TYPE or device.fstype != "vfat" or device.mountpoints:
            continue
        with tempfile.TemporaryDirectory(prefix="rescue-esp-") as name:
            folder = Path(name)
            mount_read_only(device, folder)
            try:
                findings += bootloader.check_efi_partition(
                    device.path, folder, device.partition_uuid, entries
                )
            finally:
                unmount(folder)
    return findings


def _check_installed_system(devices: list[BlockDevice]) -> list[Finding]:
    if not mounted_source():
        return []
    uuids = {device.uuid.lower() for device in devices if device.uuid}
    return bootloader.check_installed_boot(TARGET_ROOT, uuids, uefi=is_uefi())


def collect_kernel_errors() -> ReportSection:
    result = run_command(["dmesg", "--level=emerg,alert,crit,err,warn"])
    lines = result.stdout.splitlines()
    errors = [line for line in lines if _IO_ERROR.search(line)]
    findings = (
        (Finding(Severity.WARNING, f"The kernel logged {len(errors)} disk errors", errors[-1]),)
        if errors
        else ()
    )
    return ReportSection(
        "kernel", "Kernel messages", "\n".join(lines[-_MAX_LINES:]) or "None", findings
    )


def check_fstab(fstab: str, devices: list[BlockDevice]) -> list[Finding]:
    """Entries that name a device this computer does not have stop many systems at boot."""
    uuids = {device.uuid.lower() for device in devices if device.uuid}
    labels = {device.label for device in devices if device.label}
    findings = []
    for line in fstab.splitlines():
        fields = line.split()
        if len(fields) < 2 or fields[0].startswith("#"):  # noqa: PLR2004
            continue
        key, _, value = fields[0].partition("=")
        value = value.strip('"')
        missing = (key == "UUID" and value.lower() not in uuids) or (
            key == "LABEL" and value not in labels
        )
        if missing:
            optional = "nofail" in line
            findings.append(
                Finding(
                    Severity.INFO if optional else Severity.WARNING,
                    f"fstab mounts {fields[1]} from a missing device",
                    fields[0],
                )
            )
    return findings


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def collect_target() -> ReportSection:
    """What is on the filesystem the user selected, if one is mounted."""
    source = mounted_source()
    if not source:
        return ReportSection("target", "Installed system", "No system is selected yet.")
    findings: list[Finding] = []
    usage = run_command(["df", "-h", "--output=size,used,avail,pcent", str(TARGET_ROOT)]).stdout
    lines = [f"{source} on {TARGET_ROOT}", usage.strip()]
    if usage.strip().endswith("100%"):
        findings.append(Finding(Severity.WARNING, "The selected filesystem is full"))
    if release := _read(TARGET_ROOT / "usr/lib/os-release") or _read(
        TARGET_ROOT / "etc/os-release"
    ):
        lines.append(release)
    if (TARGET_ROOT / "Windows/System32").is_dir():
        lines.append("Windows installation")
    if is_hibernated_windows(TARGET_ROOT):
        findings.append(
            Finding(
                Severity.WARNING,
                "Windows is hibernated on this partition",
                "It stays read-only. Start Windows and shut it down fully before a repair.",
            )
        )
    if fstab := _read(TARGET_ROOT / "etc/fstab"):
        lines.append(fstab)
        findings += check_fstab(fstab, list_block_devices())
    boot = TARGET_ROOT / "boot"
    if release and boot.is_dir() and not any(boot.iterdir()):
        findings.append(
            Finding(
                Severity.INFO, "/boot is empty here", "It may be a separate partition. Check fstab."
            )
        )
    return ReportSection("target", "Installed system", "\n".join(lines), tuple(findings))


Collector = Callable[[], ReportSection]

COLLECTORS: dict[str, Collector] = {
    "system": collect_system,
    "disks": collect_disks,
    "health": collect_health,
    "boot": collect_boot,
    "target": collect_target,
    "kernel": collect_kernel_errors,
}


def run_collector(key: str) -> ReportSection:
    """Run one collector. A failure becomes a finding, so the rest of the report survives."""
    try:
        return COLLECTORS[key]()
    except (RescueError, OSError, ValueError, KeyError) as error:
        finding = Finding(Severity.WARNING, f"The '{key}' check could not finish", str(error))
        return ReportSection(key, key.capitalize(), str(error), (finding,))
