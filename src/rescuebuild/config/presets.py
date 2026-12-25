# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""The ready-made configs in configs/."""

from dataclasses import dataclass

from rescuebuild.config.schema import BuildConfig
from rescuebuild.config.store import load_build_config
from rescuebuild.project import project_root

DEFAULT_PRESET = "standard"


@dataclass(frozen=True, slots=True)
class Preset:
    key: str
    title: str
    summary: str


PRESETS = (
    Preset("standard", "Standard", "Codex, OpenCode, and Claude Code after boot."),
    Preset("minimal", "Minimal", "Rescue tools and diagnosis, no AI."),
    Preset("offline", "Offline", "A local model that needs no network."),
    Preset("custom", "Custom", "Choose every option yourself."),
)


def load_preset(key: str) -> BuildConfig:
    if key == "custom":
        return BuildConfig()
    return load_build_config(project_root() / "configs" / f"{key}.toml")
