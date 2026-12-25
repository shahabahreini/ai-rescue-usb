# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Which operating system is on a filesystem.

The package database counts more than the name: derivatives rename themselves, but they are
repaired with the tools of the family they belong to.
"""

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from rescuekit.core.models import BlockDevice
from rescuekit.systems.files import exists, find_any_case, inside, read_text


class Family(StrEnum):
    DEBIAN = "debian"
    POP = "pop"
    FEDORA = "fedora"
    OSTREE = "ostree"
    ARCH = "arch"
    SUSE = "suse"
    NIXOS = "nixos"
    GENTOO = "gentoo"
    ALPINE = "alpine"
    LINUX = "linux"  # a Linux that none of the others describes
    WINDOWS = "windows"
    MACOS = "macos"
    FREEBSD = "freebsd"
    CHROMEOS = "chromeos"

    @property
    def is_linux(self) -> bool:
        return self not in {Family.WINDOWS, Family.MACOS, Family.FREEBSD, Family.CHROMEOS}


@dataclass(frozen=True, slots=True)
class Identity:
    family: Family
    name: str
    version: str = ""


_IDS = {
    "pop": Family.POP,
    "nixos": Family.NIXOS,
    "debian": Family.DEBIAN,
    "ubuntu": Family.DEBIAN,
    "fedora": Family.FEDORA,
    "rhel": Family.FEDORA,
    "centos": Family.FEDORA,
    "arch": Family.ARCH,
    "suse": Family.SUSE,
    "opensuse": Family.SUSE,
    "opensuse-tumbleweed": Family.SUSE,
    "opensuse-leap": Family.SUSE,
    "sles": Family.SUSE,
    "gentoo": Family.GENTOO,
    "alpine": Family.ALPINE,
}
_DATABASES = (
    ("var/lib/dpkg/status", Family.DEBIAN),
    ("var/lib/pacman/local", Family.ARCH),
    ("lib/apk/db/installed", Family.ALPINE),
    ("usr/lib/apk/db/installed", Family.ALPINE),
    ("var/db/pkg", Family.GENTOO),
)
# Partition types that name their system. Linux cannot repair these, but must recognise them.
_PARTITION_TYPES = {
    "7c3457ef-0000-11aa-aa11-00306543ecac": Identity(Family.MACOS, "macOS (APFS)"),
    "48465300-0000-11aa-aa11-00306543ecac": Identity(Family.MACOS, "macOS (HFS+)"),
    "53746f72-6167-11aa-aa11-00306543ecac": Identity(Family.MACOS, "macOS (Core Storage)"),
    "516e7cb6-6ecf-11d6-8ff8-00022d09712b": Identity(Family.FREEBSD, "FreeBSD (UFS)"),
    "516e7cba-6ecf-11d6-8ff8-00022d09712b": Identity(Family.FREEBSD, "FreeBSD (ZFS)"),
    "fe3a2a5d-4f32-41a7-b725-accc3285a309": Identity(Family.CHROMEOS, "ChromeOS"),
}


def parse_release(text: str) -> dict[str, str]:
    values = {}
    for line in text.splitlines():
        key, equals, value = line.strip().partition("=")
        if equals and not key.startswith("#"):
            values[key] = value.strip("\"'")
    return values


def _linux(root: Path, release: dict[str, str]) -> Identity:
    names = [release.get("ID", ""), *release.get("ID_LIKE", "").split()]
    family = next((_IDS[name] for name in names if name in _IDS), Family.LINUX)
    database = next((kind for path, kind in _DATABASES if exists(root, path)), None)
    if exists(root, "etc/NIXOS"):
        family = Family.NIXOS
    elif database and (family, database) != (Family.POP, Family.DEBIAN):
        family = database
    return Identity(
        family,
        release.get("PRETTY_NAME") or release.get("NAME") or "Linux",
        release.get("VERSION_ID", ""),
    )


def find_ostree_root(root: Path) -> Path | None:
    """The newest deployment of an image-based system such as Silverblue."""
    found = [path for path in root.glob("ostree/deploy/*/deploy/*.[0-9]*") if path.is_dir()]
    return max(found, key=lambda path: path.stat().st_mtime) if found else None


def identify(root: Path) -> Identity | None:
    if deployment := find_ostree_root(root):
        release = parse_release(read_text(deployment, "usr/lib/os-release"))
        name = release.get("PRETTY_NAME", "OSTree system")
        return Identity(Family.OSTREE, name, release.get("VERSION_ID", ""))
    text = read_text(root, "etc/os-release") or read_text(root, "usr/lib/os-release")
    if text:
        return _linux(root, parse_release(text))
    if find_any_case(root, "Windows/System32"):
        return Identity(Family.WINDOWS, "Windows")
    # os-release itself can be what was lost, so other signs of an installed system count too.
    if inside(root, "etc/fstab").is_file() and inside(root, "usr").is_dir():
        return _linux(root, {})
    if exists(root, "nix/store") and exists(root, "etc"):
        return Identity(Family.NIXOS, "NixOS")
    return None


def identify_partition(device: BlockDevice) -> Identity | None:
    return _PARTITION_TYPES.get(device.partition_type)
