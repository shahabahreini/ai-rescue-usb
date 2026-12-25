# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""The wizard's steps and their fields. A new option needs one entry here."""

from collections.abc import Callable
from dataclasses import dataclass

from rescuebuild.config.presets import PRESETS
from rescuebuild.config.schema import (
    CUSTOM_MODEL,
    BuildConfig,
    ClaudeInstall,
    Compression,
    ModelLocation,
    Output,
    Use,
)
from rescuebuild.config.sizes import GB
from rescuebuild.models.catalogue import load_model_catalogue
from rescuebuild.project import load_defaults
from rescuebuild.tui.fields import ChoiceField, Field, ManyField, TextField


@dataclass(frozen=True, slots=True)
class Step:
    key: str
    title: str
    intro: str
    fields: Callable[[], list[Field]]


def _preset_fields() -> list[Field]:
    options = [(preset.key, f"{preset.title:<10}{preset.summary}") for preset in PRESETS]
    return [ChoiceField("preset", "Start from", options, "You can change every option afterwards.")]


def _assistant_fields() -> list[Field]:
    return [
        ManyField(
            "agents",
            "Online assistants",
            [
                ("codex", "Codex (OpenAI account)"),
                ("opencode", "OpenCode (many providers)"),
                ("claude-code", "Claude Code (Anthropic account)"),
            ],
            "Space switches one on or off. Without any, the image has no online assistant.",
        ),
        ChoiceField(
            "claude_install",
            "Claude Code",
            [
                (ClaudeInstall.DOWNLOAD, "Download after boot"),
                (ClaudeInstall.PREINSTALL, "Put it in the image (private use only)"),
            ],
        ),
        ChoiceField(
            "saved_credentials",
            "Saved API keys",
            [
                (False, "Log in after every start"),
                (True, "Offer an encrypted partition on the stick"),
            ],
            "The partition is created in the boot menu, with your own passphrase.",
        ),
    ]


def _model_fields() -> list[Field]:
    models = [
        (key, f"{model.name}, {model.size_bytes / GB:.1f} GB. {model.summary}")
        for key, model in load_model_catalogue().items()
    ]
    return [
        ChoiceField(
            "model",
            "Offline assistant",
            [("", "None"), *models, (CUSTOM_MODEL, "My own GGUF file")],
            "Works without a network and an account. Slower and less reliable than online ones.",
        ),
        ChoiceField(
            "model_location",
            "Where to put the model",
            [
                (ModelLocation.IMAGE, "Inside the image"),
                (ModelLocation.USB, "On its own partition (Linux only)"),
            ],
        ),
        TextField("custom_model.source", "Own model: file or https address"),
        TextField("custom_model.sha256", "Own model: SHA256 checksum", read=_lower),
        TextField("custom_model.license", "Own model: licence name"),
    ]


def _lower(text: str) -> str:
    return text.strip().lower()


def _words(text: str) -> tuple[str, ...]:
    return tuple(text.replace(",", " ").split())


def _system_fields() -> list[Field]:
    return [
        TextField("keymap", "Keyboard", "Console keymap, such as us, de, fr or uk."),
        TextField("locale", "Language", "Such as en_US.UTF-8 or de_DE.UTF-8."),
        TextField("timezone", "Time zone", "Such as UTC or Europe/Berlin."),
        TextField(
            "ssh_key",
            "Remote access",
            "Paste an SSH public key to allow root login with it. Empty means off.",
            placeholder="ssh-ed25519 AAAA...",
        ),
        TextField(
            "extra_packages",
            "Extra packages",
            "Names from the official Arch repositories, separated by spaces.",
            read=_words,
            show=" ".join,
        ),
    ]


def _image_fields() -> list[Field]:
    return [
        ChoiceField(
            "use",
            "Who is it for",
            [(Use.PRIVATE, "Me"), (Use.PUBLIC, "Public release (size and licence limits)")],
        ),
        ChoiceField(
            "compression",
            "Compression",
            [(Compression.SMALL, "Smaller file"), (Compression.FAST, "Faster build")],
        ),
        ChoiceField(
            "output",
            "Result",
            [(Output.ISO, "ISO file"), (Output.USB, "ISO file, then write a USB stick")],
        ),
        TextField(
            "snapshot",
            "Arch Linux snapshot",
            "Empty uses the tested date. The same date always gives the same versions.",
            placeholder=load_defaults().snapshot,
        ),
    ]


STEPS = (
    Step("preset", "Preset", "What should the stick contain?", _preset_fields),
    Step("assistants", "Assistants", "They read and propose. You approve.", _assistant_fields),
    Step("model", "Local model", "An assistant that runs on the broken PC itself.", _model_fields),
    Step("system", "System", "Keyboard, language and access.", _system_fields),
    Step("image", "Image", "How the image is built.", _image_fields),
)


def get_value(config: BuildConfig, key: str) -> object:
    value: object = config
    for part in key.split("."):
        value = getattr(value, part)
    return value


def applies(config: BuildConfig, key: str) -> bool:
    """Whether a field matters for the current choices. Others are hidden."""
    if key == "claude_install":
        return "claude-code" in config.agents
    if key == "model_location":
        return bool(config.model)
    if key.startswith("custom_model."):
        return config.model == CUSTOM_MODEL
    return True
