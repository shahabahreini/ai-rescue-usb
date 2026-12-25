# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Locations and defaults of this repository."""

import os
import tomllib
from dataclasses import dataclass
from functools import cache
from pathlib import Path


def project_root() -> Path:
    """The checkout this code runs from."""
    root = Path(os.environ.get("RESCUE_USB_ROOT", Path(__file__).resolve().parents[2]))
    if not (root / "build.toml").is_file():
        raise FileNotFoundError(f"{root} is not a rescue-usb checkout: build.toml is missing")
    return root


def model_cache() -> Path:
    base = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    return base / "rescue-usb" / "models"


@dataclass(frozen=True, slots=True)
class BuildDefaults:
    snapshot: str
    iso_name: str
    iso_label_prefix: str
    public_size_limit: int
    sizes: dict[str, int]


@cache
def load_defaults() -> BuildDefaults:
    data = tomllib.loads((project_root() / "build.toml").read_text(encoding="utf-8"))
    return BuildDefaults(**data)
