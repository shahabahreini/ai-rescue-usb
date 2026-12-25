# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Finding every installed system, and putting its partitions together the way it does itself.

A system can keep /boot, the EFI partition or /usr elsewhere, or live in a Btrfs subvolume. A
check that looks at one partition alone would report files as missing that are only elsewhere.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path

from rescuekit.core.command import run_command
from rescuekit.core.errors import RescueError
from rescuekit.core.models import BlockDevice, ExtraMount, Finding, warning
from rescuekit.core.paths import SCAN_ROOT
from rescuekit.disks.devices import ancestors, find_boot_device, physical_disks
from rescuekit.disks.mounts import FILESYSTEMS, mount_read_only, unmount
from rescuekit.systems.files import inside, read_text
from rescuekit.systems.identify import Family, Identity, identify, identify_partition

ESP_TYPE = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"
XBOOTLDR_TYPE = "bc13c2ff-59e6-4262-a352-b275fd6f7172"
# What a repair or a check needs. Other mounts, such as /home, stay closed.
_NEEDED = ("/usr", "/var", "/nix", "/boot", "/efi", "/esp")
_SUBVOLUMES = ("@", "root", "@rootfs", "@root", "rootfs", "nixos")
_FSTAB_FIELDS = 4


@dataclass(frozen=True, slots=True)
class FstabEntry:
    spec: str
    path: str
    fstype: str
    options: tuple[str, ...]

    @property
    def subvolume(self) -> str:
        found = [item[7:] for item in self.options if item.startswith("subvol=")]
        return found[0].strip("/") if found else ""

    @property
    def is_optional(self) -> bool:
        return "nofail" in self.options or "noauto" in self.options


@dataclass(frozen=True, slots=True)
class InstalledSystem:
    identity: Identity
    device: BlockDevice
    subvolume: str = ""
    mounts: tuple[ExtraMount, ...] = ()
    problems: tuple[Finding, ...] = ()
    root: Path | None = field(default=None, compare=False)  # while it is mounted

    @property
    def title(self) -> str:
        return f"{self.identity.name} on {self.place}"

    @property
    def place(self) -> str:
        return place(self.device.path, self.subvolume)

    def repair_options(self) -> str:
        """The options `rescue propose chroot` needs to put this system together."""
        extra = [
            f"--mount {place(item.device, item.subvolume)}={item.path}" for item in self.mounts
        ]
        return " ".join([f"--target {self.place}", *extra])


def place(device: str, subvolume: str) -> str:
    return f"{device}[{subvolume}]" if subvolume else device


def split_place(text: str) -> tuple[str, str]:
    """`/dev/sda2[@]` names the subvolume @ of /dev/sda2, as findmnt writes it."""
    if text.endswith("]") and "[" in text:
        device, _, rest = text.partition("[")
        return device, rest[:-1].strip("/")
    return text, ""


def parse_fstab(text: str) -> list[FstabEntry]:
    entries = []
    for line in text.splitlines():
        fields = line.split()
        if len(fields) < _FSTAB_FIELDS - 1 or fields[0].startswith("#"):
            continue
        options = fields[3] if len(fields) >= _FSTAB_FIELDS else "defaults"
        path = fields[1].replace("\\040", " ")
        entries.append(FstabEntry(fields[0], path, fields[2], tuple(options.split(","))))
    return entries


def resolve_spec(spec: str, devices: list[BlockDevice]) -> BlockDevice | None:
    """The device that UUID=, LABEL=, PARTUUID= or a path in a configuration means."""
    key, equals, value = spec.partition("=")
    value = value.strip("\"'").lower()
    if equals:
        attribute = {"UUID": "uuid", "PARTUUID": "partition_uuid", "LABEL": "label"}.get(key)
        if attribute is None or not value:
            return None
        found = (item for item in devices if getattr(item, attribute).lower() == value)
        return next(found, None)
    for folder, attribute in (("by-uuid", "uuid"), ("by-partuuid", "partition_uuid")):
        if spec.startswith(f"/dev/disk/{folder}/"):
            wanted = spec.rsplit("/", 1)[1].lower()
            return next((i for i in devices if getattr(i, attribute).lower() == wanted), None)
    names = {spec, spec.replace("/dev/mapper/", "/dev/"), _mapper_name(spec)}
    return next((item for item in devices if item.path in names), None)


def _mapper_name(spec: str) -> str:
    """/dev/vg/root and /dev/mapper/vg-root are the same volume."""
    parts = spec.split("/")
    if len(parts) == 4 and parts[1] == "dev" and parts[2] not in {"mapper", "disk"}:  # noqa: PLR2004
        return "/dev/mapper/" + "-".join(part.replace("-", "--") for part in parts[2:])
    return spec


def _needed(path: str) -> bool:
    return any(path == item or path.startswith(item + "/") for item in _NEEDED)


def plan_mounts(
    fstab: str, root: BlockDevice, devices: list[BlockDevice]
) -> tuple[ExtraMount, ...]:
    mounts = []
    for entry in parse_fstab(fstab):
        device = resolve_spec(entry.spec, devices)
        if not _needed(entry.path) or device is None or device.fstype not in FILESYSTEMS:
            continue
        if device.path == root.path and not entry.subvolume:
            continue
        mounts.append(ExtraMount(device.path, entry.path, entry.subvolume))
    return tuple(sorted(mounts, key=lambda item: item.path.count("/")))


def _find_root(device: BlockDevice, folder: Path) -> tuple[Identity, str] | None:
    """Mount `device` at `folder` and leave it mounted if a system is on it."""
    mount_read_only(device, folder)
    if identity := identify(folder):
        return identity, ""
    if device.fstype == "btrfs":
        for name in _SUBVOLUMES:
            identity = identify(folder / name) if (folder / name).is_dir() else None
            if identity:
                unmount(folder)
                mount_read_only(device, folder, name)
                return identity, name
    unmount(folder)
    return None


def assemble(system: InstalledSystem, folder: Path, devices: list[BlockDevice]) -> InstalledSystem:
    """Add the other partitions of a system whose root is mounted at `folder`."""
    by_path = {device.path: device for device in devices}
    done, problems = [], []
    for item in plan_mounts(read_text(folder, "etc/fstab"), system.device, devices):
        where = inside(folder, item.path)
        if not where.is_dir():
            title = f"{item.path} does not exist on {system.place}"
            problems.append(warning(title, "fstab mounts a partition there.", "LX-05"))
            continue
        try:
            mount_read_only(by_path[item.device], where, item.subvolume)
        except RescueError as error:
            title = f"{item.path} of {system.place} cannot be opened"
            problems.append(warning(title, f"{item.device}: {error}", "RPM-10"))
            continue
        done.append(item)
    return replace(system, root=folder, mounts=tuple(done), problems=tuple(problems))


@contextmanager
def opened_systems(
    devices: list[BlockDevice], base: Path = SCAN_ROOT
) -> Iterator[tuple[list[InstalledSystem], list[Finding]]]:
    """Every installed system, mounted read-only and complete, until the block ends."""
    stick = find_boot_device(devices)
    systems: list[InstalledSystem] = []
    problems: list[Finding] = []
    folders: list[Path] = []
    seen: set[str] = set()
    try:
        for device in devices:
            disks = {disk.path for disk in physical_disks(device, devices)}
            if stick and stick.path in disks:
                continue
            if identity := identify_partition(device):
                systems.append(InstalledSystem(identity, device))
                continue
            if device.fstype not in FILESYSTEMS or device.fstype in {"vfat", "iso9660", "exfat"}:
                continue
            # A Btrfs filesystem on several disks is listed once for each of them. For the others,
            # the same ID means a copied disk, and each copy is checked.
            if device.fstype == "btrfs" and device.uuid:
                if device.uuid in seen:
                    continue
                seen.add(device.uuid)
            folder = base / device.name.replace("/", "_")
            folders.append(folder)
            try:
                found = _find_root(device, folder)
            except RescueError as error:
                title = f"The filesystem on {device.path} cannot be opened"
                finding = warning(title, str(error), "DEB-05")
                problems.append(replace(finding, device=device.path))
                continue
            if found:
                system = InstalledSystem(found[0], device, found[1])
                systems.append(assemble(system, folder, devices))
        yield systems, problems
    finally:
        for folder in reversed(folders):
            unmount(folder)


def efi_partitions(system: InstalledSystem, devices: list[BlockDevice]) -> list[BlockDevice]:
    """The EFI partitions on the disks of this system."""
    disks = {disk.path for disk in physical_disks(system.device, devices)}
    return [
        device
        for device in devices
        if device.partition_type == ESP_TYPE
        and device.fstype == "vfat"
        and disks & {disk.path for disk in physical_disks(device, devices)}
    ]


def is_mounted_by(system: InstalledSystem, device: BlockDevice) -> bool:
    return any(item.device == device.path for item in system.mounts)


def storage_chain(system: InstalledSystem, devices: list[BlockDevice]) -> list[BlockDevice]:
    """The root device and everything below it, down to the disks."""
    return [system.device, *ancestors(system.device, devices)]


def free_share(path: Path) -> tuple[int, float]:
    """Free bytes, and the share of the filesystem that is free."""
    result = run_command(["df", "-B1", "--output=avail,size", str(path)])
    values = result.stdout.split()[-2:]
    if not result.ok or not all(value.isdigit() for value in values) or values[1] == "0":
        return 0, 1.0
    return int(values[0]), int(values[0]) / int(values[1])


def is_linux(system: InstalledSystem) -> bool:
    return system.root is not None and system.identity.family.is_linux


def is_windows(system: InstalledSystem) -> bool:
    return system.root is not None and system.identity.family is Family.WINDOWS
