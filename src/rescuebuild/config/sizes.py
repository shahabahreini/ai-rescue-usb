# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Size estimates shown before a build."""

from rescuebuild.config.schema import BuildConfig, ModelLocation
from rescuebuild.models.catalogue import resolve_model
from rescuebuild.project import load_defaults

GB = 1_000_000_000
STICK_SIZES = (2, 4, 8, 16, 32, 64, 128)
_WORK_FACTOR = 5  # unpacked system, compressed system and the ISO exist at the same time


def model_size(config: BuildConfig) -> int:
    model = resolve_model(config)
    return model.size_bytes if model else 0


def estimate_iso_size(config: BuildConfig) -> int:
    sizes = load_defaults().sizes
    total = sizes["base"] + sum(sizes[agent] for agent in config.installed_agents)
    total += len(config.extra_packages) * sizes["extra_package"]
    if config.model:
        total += sizes["llama-cpp"]
        if config.model_location is ModelLocation.IMAGE:
            total += model_size(config)
    return total


def estimate_build_space(config: BuildConfig) -> int:
    model = model_size(config)
    return (estimate_iso_size(config) - model) * _WORK_FACTOR + model * 3


def smallest_stick(config: BuildConfig) -> int:
    """The smallest common USB stick size in GB that fits, with room for saved keys."""
    needed = estimate_iso_size(config)
    if config.model_location is ModelLocation.USB:
        needed += model_size(config)
    if config.saved_credentials:
        needed += GB // 2
    # Sticks hold slightly less than their label says.
    return next((size for size in STICK_SIZES if size * GB * 0.93 > needed), STICK_SIZES[-1])
