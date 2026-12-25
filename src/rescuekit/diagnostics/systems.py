# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""The checks of every installed system, and what a repair needs to know about each."""

import re
import tempfile
from collections.abc import Callable, Iterable
from contextlib import ExitStack
from dataclasses import replace
from functools import partial
from pathlib import Path

from rescuekit.core.command import run_command
from rescuekit.core.errors import RescueError
from rescuekit.core.models import BlockDevice, Finding, ReportSection, Severity, info
from rescuekit.diagnostics import firmware, windows
from rescuekit.diagnostics.linux import LinuxCheck, check_linux, installed_versions
from rescuekit.diagnostics.menus import read_menus, used_loaders
from rescuekit.diagnostics.packages import check_packages, recent_changes
from rescuekit.diagnostics.startup import STAGES, check_last_start
from rescuekit.disks.devices import find_boot_device, list_block_devices, physical_disks
from rescuekit.disks.mounts import mount_read_only, unmount
from rescuekit.systems.files import find_any_case, read_text
from rescuekit.systems.identify import Family
from rescuekit.systems.known import KnownSystem, save_systems
from rescuekit.systems.layout import (
    ESP_TYPE,
    XBOOTLDR_TYPE,
    InstalledSystem,
    efi_partitions,
    is_linux,
    is_windows,
    opened_systems,
)

_HANDOFF = {
    Family.MACOS: ("macOS cannot be repaired from Linux", "MAC-01"),
    Family.FREEBSD: ("FreeBSD is best repaired with its own installer stick", "BSD-01"),
    Family.CHROMEOS: ("ChromeOS is restored with Google's recovery, which erases it", "CHR-01"),
}
# The same fault has another entry in the catalogue where the tools differ.
_FOR_FAMILY = {
    "RPM-01": {"debian": "DEB-06", "pop": "DEB-06", "suse": "SUSE-05", "fedora": "RPM-01"},
    "ARCH-04": {"arch": "ARCH-04"},
    "GEN-03": {"gentoo": "GEN-03", "alpine": "ALP-01", "debian": "DEB-03"},
}
_ELSEWHERE = {"RPM-01": "ARCH-01", "ARCH-04": "LX-04", "GEN-03": "LX-02"}
_IGNORED_DRIVERS = {"pcieport", "scsi_mod", "sd_mod", "usbcore", "usb_storage", "uas"}


def disk_drivers(disk: BlockDevice) -> frozenset[str]:
    """The kernel modules that reach this disk now. The installed system needs the same ones."""
    if disk.transport == "usb":
        return frozenset()  # it probably hangs on an adapter, away from its own PC
    here = Path(f"/sys/class/block/{disk.name}").resolve()
    found = set()
    for folder in (here / "device", *here.parents):
        module = folder / "driver/module"
        if module.exists():
            found.add(module.resolve().name.replace("-", "_"))
    return frozenset(found - _IGNORED_DRIVERS)


class _EfiFolders:
    """EFI and extended boot partitions, each mounted once while the checks run."""

    def __init__(self, stack: ExitStack) -> None:
        self._stack = stack
        self._folders: dict[str, Path] = {}
        self.problems: list[Finding] = []

    def get(self, device: BlockDevice) -> Path | None:
        if device.path not in self._folders:
            folder = Path(self._stack.enter_context(tempfile.TemporaryDirectory(prefix="esp-")))
            try:
                mount_read_only(device, folder)
            except RescueError as error:
                title = f"The EFI partition {device.path} cannot be opened"
                self.problems.append(
                    Finding(Severity.WARNING, title, str(error), "FW-08", device.path)
                )
                return None
            self._stack.callback(unmount, folder)
            self._folders[device.path] = folder
        return self._folders[device.path]


def _own_boot_partitions(system: InstalledSystem, devices: list[BlockDevice]) -> list[BlockDevice]:
    disks = {disk.path for disk in physical_disks(system.device, devices)}
    extended = [
        device
        for device in devices
        if device.partition_type == XBOOTLDR_TYPE
        and disks & {disk.path for disk in physical_disks(device, devices)}
        and device.fstype in {"vfat", "ext4"}
    ]
    return [*efi_partitions(system, devices), *extended]


def _generations(root: Path) -> tuple[list[int], str]:
    profiles = root / "nix/var/nix/profiles"
    found = (re.fullmatch(r"system-(\d+)-link", path.name) for path in profiles.glob("system-*"))
    current = profiles / "system"
    name = current.readlink().name if current.is_symlink() else ""
    return sorted(int(match[1]) for match in found if match), name


def _special_findings(system: InstalledSystem, check: LinuxCheck) -> list[Finding]:
    root, findings = check.root, []
    if system.identity.family is Family.NIXOS:
        numbers, _ = _generations(root)
        text = " ".join(f"{entry.source} {entry.title}" for entry in check.entries)
        shown = [n for n in numbers if re.search(rf"\b{n}\b", text)]
        if numbers and check.entries and numbers[-1] not in shown:
            title = f"The newest generation {numbers[-1]} is missing from the boot menu"
            detail = "The EFI partition was probably not mounted during the rebuild."
            findings.append(Finding(Severity.WARNING, title, detail, "NIX-02"))
        if not check.entries:
            title = "NixOS has no entries in the boot menu"
            findings.append(Finding(Severity.WARNING, title, "", "NIX-03"))
        if len(numbers) > 1:
            title = f"NixOS has {len(numbers)} generations"
            findings.append(info(title, "An older one can be chosen in the menu.", "NIX-01"))
    if system.identity.family is Family.OSTREE:
        count = len([p for p in root.glob("ostree/deploy/*/deploy/*.[0-9]*") if p.is_dir()])
        title = f"{system.identity.name} has {count} deployments"
        findings.append(info(title, "The previous one can be chosen in the boot menu.", "OST-01"))
    snapshots = len(list(root.glob(".snapshots/*/info.xml")))
    if snapshots:
        title = f"{system.title} has {snapshots} snapshots"
        detail = "If GRUB lists them, a working one can be started from its menu."
        findings.append(info(title, detail, "SUSE-01"))
    if system.identity.family is Family.ALPINE and "extlinux" in check.loaders:
        features = run_command(["dumpe2fs", "-h", system.device.path]).stdout
        if system.device.fstype == "ext4" and re.search(
            r"features:.*\b(64bit|metadata_csum_seed)\b", features
        ):
            title = "extlinux may not read this ext4 filesystem"
            findings.append(info(title, "It uses newer ext4 features.", "ALP-06"))
    return findings


def _no_loader(check: LinuxCheck) -> list[Finding]:
    if check.entries or "grub" in check.loaders or "unified kernel image" in check.loaders:
        return []
    if check.loaders:
        title = f"{check.loaders[0]} has no entry for {check.system.title}"
        return [Finding(Severity.WARNING, title, "Its menu files are missing.", "ARCH-06")]
    if check.system.identity.family in {Family.NIXOS, Family.OSTREE}:
        return []
    title = f"No boot loader of {check.system.title} was found"
    detail = "It may have been deleted, or it is on a partition that is not listed in fstab."
    return [Finding(Severity.WARNING, title, detail, "ARCH-06")]


def _describe(system: InstalledSystem, loaders: Iterable[str], kernels: Iterable[str]) -> str:
    mounts = ", ".join(f"{item.path} on {item.device}" for item in system.mounts)
    lines = [
        f"{system.title} ({system.identity.family})",
        f"Boot loader: {', '.join(loaders) or 'none found'}",
        f"Kernel versions: {', '.join(kernels) or 'none found'}",
        f"Separate partitions: {mounts or 'none'}",
        f"For `rescue propose chroot`: {system.repair_options()}",
    ]
    return "\n  ".join(lines)


def _fit(finding: Finding, system: InstalledSystem) -> Finding:
    """Name the system, and the catalogue entry for its family."""
    book = finding.playbook
    if book in _FOR_FAMILY:
        book = _FOR_FAMILY[book].get(str(system.identity.family), _ELSEWHERE[book])
    return replace(finding, playbook=book, device=finding.device or system.device.path)


def _guard(name: str, run: Callable[[], list[Finding]]) -> list[Finding]:
    """One failing check must not hide what the others found."""
    try:
        return run()
    except (RescueError, OSError, ValueError, IndexError, KeyError) as error:
        return [Finding(Severity.INFO, f"The {name} check could not finish", str(error))]


def _check_linux_system(
    system: InstalledSystem, devices: list[BlockDevice], efi: list[Path], *, uefi: bool
) -> tuple[KnownSystem, str, list[Finding]]:
    root = system.root or Path()
    entries = read_menus(system, efi)
    loaders = used_loaders(system, efi, entries)
    disks = physical_disks(system.device, devices)
    drivers = frozenset().union(*(disk_drivers(disk) for disk in disks))
    check = LinuxCheck(system, devices, entries, loaders, uefi, drivers)
    findings = list(system.problems)
    findings += _guard("boot files", lambda: check_linux(check))
    findings += _guard("boot loader", lambda: _no_loader(check))
    findings += _guard("system type", lambda: _special_findings(system, check))
    findings += _guard("package", lambda: check_packages(root, system.place))
    last, more = "", list[Finding]()
    try:
        last, more = check_last_start(root, system.place)
    except (RescueError, OSError, ValueError) as error:
        last = f"The log could not be read: {error}"
    versions = installed_versions(root)
    text = "\n  ".join([_describe(system, loaders, versions), last])
    if changes := recent_changes(root):
        text += "\n  Last package changes:\n    " + "\n    ".join(changes)
    fstab = read_text(root, "etc/fstab").strip()
    text += f"\n\n/etc/fstab:\n{fstab}" if fstab else ""
    known = _known(system, loaders, versions, devices)
    return known, text, findings + more


def _known(
    system: InstalledSystem,
    loaders: Iterable[str],
    versions: Iterable[str],
    devices: list[BlockDevice],
) -> KnownSystem:
    return KnownSystem(
        name=system.identity.name,
        family=str(system.identity.family),
        device=system.device.path,
        subvolume=system.subvolume,
        mounts=tuple((item.device, item.subvolume, item.path) for item in system.mounts),
        loaders=tuple(loaders),
        kernels=tuple(versions),
        efi=tuple(device.path for device in efi_partitions(system, devices)),
    )


def _check_efi(
    devices: list[BlockDevice], systems: list[InstalledSystem], folders: _EfiFolders, *, uefi: bool
) -> list[Finding]:
    stick = find_boot_device(devices)
    listing = run_command(["efibootmgr", "--verbose"]).stdout if uefi else ""
    entries, order = firmware.parse_entries(listing)
    findings = firmware.check_entries(entries, order, devices) if uefi else []
    for device in devices:
        disks = {disk.path for disk in physical_disks(device, devices)}
        if device.partition_type != ESP_TYPE or (stick and stick.path in disks):
            continue
        folder = folders.get(device) if device.fstype == "vfat" else None
        if folder is None:
            if device.fstype != "vfat":
                title = f"The EFI partition {device.path} has no readable filesystem"
                findings.append(Finding(Severity.WARNING, title, "", "FW-08", device.path))
            continue
        found = firmware.check_fat(device)
        if uefi:
            found += firmware.check_efi_partition(device, folder, entries, devices)
        here = [
            item.device
            for item in systems
            if is_windows(item)
            and disks & {disk.path for disk in physical_disks(item.device, devices)}
        ]
        others = any(
            find_any_case(other, "EFI/Microsoft/Boot")
            for item in devices
            if item.partition_type == ESP_TYPE
            and item.path != device.path
            and item.fstype == "vfat"
            and (other := folders.get(item))
        )
        found += windows.check_windows_loader(
            folder, device.path, here, expected=bool(here) and not others
        )
        findings += [replace(finding, device=device.path) for finding in found]
    return findings


def _check_reserved(
    devices: list[BlockDevice], systems: list[InstalledSystem], folders: _EfiFolders
) -> list[Finding]:
    """NTFS partitions that hold only the boot files of a BIOS Windows."""
    installed = [item.device for item in systems if is_windows(item)]
    findings = []
    for device in devices:
        if device.fstype != "ntfs" or not installed:
            continue
        if device in installed:
            folder = next((i.root for i in systems if i.device == device), None)
        else:
            folder = folders.get(device)
        if folder:
            found = windows.check_bios_loader(folder, device.path, installed)
            findings += [replace(finding, device=device.path) for finding in found]
    return findings


def _unknown(systems: list[InstalledSystem], findings: list[Finding]) -> list[Finding]:
    """No known fault: say so, and give a way to go on instead of silence."""
    if any(item.severity in {Severity.WARNING, Severity.CRITICAL} for item in findings):
        return []
    if not systems:
        title = "No installed system was found"
        detail = (
            "Unlock encrypted disks and look for LVM and RAID under Disks. "
            "If a disk is missing completely, check its cable and the firmware setup."
        )
        return [Finding(Severity.WARNING, title, detail, "LX-13")]
    title = "No known problem was found on the disks"
    detail = "Describe what you see on the screen with S. The stage where it stops tells most."
    return [info(title, detail, "LX-13")]


def collect_systems(*, uefi: bool, devices: list[BlockDevice] | None = None) -> ReportSection:
    devices = list_block_devices() if devices is None else devices
    known: list[KnownSystem] = []
    texts: list[str] = []
    with ExitStack() as stack:
        systems, findings = stack.enter_context(opened_systems(devices))
        folders = _EfiFolders(stack)
        for system in systems:
            place = system.device.path
            if system.identity.family in _HANDOFF:
                title, playbook = _HANDOFF[system.identity.family]
                findings.append(Finding(Severity.INFO, title, f"{system.title}", playbook, place))
                texts.append(system.title)
                continue
            if is_windows(system) and system.root:
                check = partial(windows.check_windows, system.root, system.device)
                found = _guard("Windows", check)
                known.append(_known(system, ["windows"], [], devices))
                text = system.title
            elif is_linux(system):
                own = _own_boot_partitions(system, devices)
                paths = [folder for device in own if (folder := folders.get(device))]
                item, text, found = _check_linux_system(system, devices, paths, uefi=uefi)
                known.append(item)
            findings += [_fit(item, system) for item in found]
            texts.append(text)
        findings += _guard("EFI", lambda: _check_efi(devices, systems, folders, uefi=uefi))
        findings += _guard("Windows boot", lambda: _check_reserved(devices, systems, folders))
        findings += folders.problems + _unknown(systems, findings)
    save_systems(known)
    stages = "\n".join(f"  {name}: {text}" for name, text in STAGES.items())
    body = "\n\n".join(texts) or "No installed system was found."
    return ReportSection(
        "systems", "Installed systems", f"{body}\n\nStages of a startup:\n{stages}", tuple(findings)
    )
