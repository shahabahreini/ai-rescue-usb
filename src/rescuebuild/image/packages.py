# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Merging releng's package list with this project's changes and the user's choices."""

from collections.abc import Iterable
from pathlib import Path

from rescuebuild.config.schema import BuildConfig

AGENT_PACKAGES = {"codex": ("openai-codex",), "opencode": ("opencode",)}
MODEL_PACKAGES = ("llama-cpp",)


def read_list(path: Path) -> list[str]:
    """A list file: one entry per line, `#` starts a comment."""
    lines = (line.partition("#")[0].strip() for line in path.read_text("utf-8").splitlines())
    return [line for line in lines if line]


def merge_packages(
    base: Iterable[str], added: Iterable[str], removed: Iterable[str], config: BuildConfig
) -> list[str]:
    base_set, removed_set = set(base), set(removed)
    if gone := removed_set - base_set:
        # releng changed: the removal list has to be reviewed, not silently ignored.
        raise ValueError(f"packages.remove names packages releng lacks: {', '.join(sorted(gone))}")
    packages = (base_set - removed_set) | set(added) | set(config.extra_packages)
    for agent in config.installed_agents:
        packages.update(AGENT_PACKAGES.get(agent, ()))
    if config.model:
        packages.update(MODEL_PACKAGES)
    return sorted(packages)
