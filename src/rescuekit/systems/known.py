# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""What the last diagnosis found. Selecting a system and checking a proposal both need it."""

from dataclasses import asdict, dataclass
from typing import Any

from rescuekit.core.jsonio import read_json, write_json
from rescuekit.core.paths import SYSTEMS_FILE


@dataclass(frozen=True, slots=True)
class KnownSystem:
    name: str
    family: str
    device: str
    subvolume: str
    mounts: tuple[tuple[str, str, str], ...]  # device, subvolume, path
    loaders: tuple[str, ...]
    kernels: tuple[str, ...]
    efi: tuple[str, ...]


def _parse(item: dict[str, Any]) -> KnownSystem:
    return KnownSystem(
        name=item["name"],
        family=item["family"],
        device=item["device"],
        subvolume=item["subvolume"],
        mounts=tuple((device, inner, path) for device, inner, path in item["mounts"]),
        loaders=tuple(item["loaders"]),
        kernels=tuple(item["kernels"]),
        efi=tuple(item["efi"]),
    )


def save_systems(systems: list[KnownSystem]) -> None:
    write_json(SYSTEMS_FILE, {"systems": [asdict(item) for item in systems]}, mode=0o600)


def load_systems() -> list[KnownSystem]:
    try:
        return [_parse(item) for item in read_json(SYSTEMS_FILE)["systems"]]
    except OSError, ValueError, KeyError, TypeError:
        return []
