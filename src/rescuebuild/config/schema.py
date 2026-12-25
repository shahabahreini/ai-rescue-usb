# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""One typed definition of every build option."""

from dataclasses import dataclass
from enum import StrEnum


class Use(StrEnum):
    PRIVATE = "private"
    PUBLIC = "public"


class ClaudeInstall(StrEnum):
    DOWNLOAD = "download"
    PREINSTALL = "preinstall"


class ModelLocation(StrEnum):
    IMAGE = "image"
    USB = "usb"


class Compression(StrEnum):
    SMALL = "xz"
    FAST = "zstd"


class Output(StrEnum):
    ISO = "iso"
    USB = "usb"


AGENTS = ("codex", "opencode", "claude-code")
CUSTOM_MODEL = "custom"


@dataclass(frozen=True, slots=True)
class CustomModel:
    """The user's own GGUF file."""

    source: str = ""  # a path or an https URL
    sha256: str = ""
    license: str = ""


@dataclass(frozen=True, slots=True)
class BuildConfig:
    preset: str = "custom"
    use: Use = Use.PRIVATE
    agents: tuple[str, ...] = AGENTS
    claude_install: ClaudeInstall = ClaudeInstall.DOWNLOAD
    model: str = ""
    model_location: ModelLocation = ModelLocation.IMAGE
    custom_model: CustomModel = CustomModel()
    saved_credentials: bool = False
    keymap: str = "us"
    locale: str = "en_US.UTF-8"
    timezone: str = "UTC"
    ssh_key: str = ""  # an empty key means that remote access is off
    extra_packages: tuple[str, ...] = ()
    snapshot: str = ""  # empty means the date pinned in build.toml
    compression: Compression = Compression.SMALL
    output: Output = Output.ISO

    @property
    def effective_agents(self) -> tuple[str, ...]:
        """A local model needs OpenCode as its client."""
        wanted = {*self.agents, *(("opencode",) if self.model else ())}
        return tuple(agent for agent in AGENTS if agent in wanted)

    @property
    def installed_agents(self) -> tuple[str, ...]:
        """Agents inside the image, as opposed to downloaded after boot."""
        download = self.claude_install is ClaudeInstall.DOWNLOAD
        return tuple(a for a in self.effective_agents if a != "claude-code" or not download)

    @property
    def downloadable_agents(self) -> tuple[str, ...]:
        return tuple(a for a in self.effective_agents if a not in self.installed_agents)
