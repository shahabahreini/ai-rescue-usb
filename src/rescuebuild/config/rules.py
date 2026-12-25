# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Every rule a config must meet before a build starts. One function per rule."""

import base64
import binascii
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from zoneinfo import available_timezones

from rescuebuild.config.schema import (
    AGENTS,
    CUSTOM_MODEL,
    BuildConfig,
    ClaudeInstall,
    ModelLocation,
    Output,
    Use,
)
from rescuebuild.config.sizes import GB, estimate_iso_size
from rescuebuild.models.catalogue import load_model_catalogue
from rescuebuild.project import load_defaults

_PACKAGE = re.compile(r"[a-z0-9@_+][a-z0-9@._+-]*\Z")
_LOCALE = re.compile(r"[a-z]{2,3}_[A-Z]{2}\.UTF-8\Z|C\.UTF-8\Z")
_KEYMAP = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*\Z")
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_KEY_TYPES = ("ssh-ed25519", "ssh-rsa", "ecdsa-sha2-nistp256", "sk-ssh-ed25519@openssh.com")
_FIRST_SNAPSHOT = date(
    2026, 12, 1
)  # older snapshots have versions this project was not tested with


@dataclass(frozen=True, slots=True)
class Violation:
    field: str
    message: str


def _agents(config: BuildConfig) -> str | None:
    unknown = set(config.agents) - set(AGENTS)
    return f"Unknown agents: {', '.join(sorted(unknown))}." if unknown else None


def _claude_preinstall(config: BuildConfig) -> str | None:
    if config.claude_install is not ClaudeInstall.PREINSTALL:
        return None
    if "claude-code" not in config.agents:
        return "Claude Code is not selected, so it cannot be preinstalled."
    if config.use is Use.PUBLIC:
        return "A public image may not contain Claude Code. Let it download after boot."
    return None


def _model(config: BuildConfig) -> str | None:
    known = {"", CUSTOM_MODEL, *load_model_catalogue()}
    return None if config.model in known else f"Unknown model '{config.model}'."


def _model_location(config: BuildConfig) -> str | None:
    if config.model_location is not ModelLocation.USB:
        return None
    if not config.model:
        return "Choose a model first."
    if config.output is not Output.USB:
        return "A model on its own partition needs the USB stick output."
    if sys.platform != "linux":
        return "Only Linux can add a partition to the stick. Put the model inside the image."
    return None


def _custom_model(config: BuildConfig) -> str | None:
    model = config.custom_model
    if config.model != CUSTOM_MODEL:
        return None
    if not model.source:
        return "Give the path or https address of your GGUF file."
    if "://" in model.source and not model.source.startswith("https://"):
        return "Only https addresses are accepted."
    if not _SHA256.match(model.sha256):
        return "Give the SHA256 checksum of your model (64 lowercase hex digits)."
    if not model.license.strip():
        return "Give the licence name of your model."
    return None


def _public_size(config: BuildConfig) -> str | None:
    limit = load_defaults().public_size_limit
    if config.use is Use.PUBLIC and estimate_iso_size(config) > limit:
        return f"A public image must stay below {limit / GB:.1f} GB. Remove the model."
    return None


def _public_key(config: BuildConfig) -> str | None:
    if config.use is Use.PUBLIC and config.ssh_key:
        return "A public image may not give your SSH key access to other people's computers."
    return None


def _ssh_key(config: BuildConfig) -> str | None:
    if not config.ssh_key:
        return None
    message = "Paste one public key, such as 'ssh-ed25519 AAAA... name'."
    fields = config.ssh_key.split()
    if "\n" in config.ssh_key or len(fields) < 2 or fields[0] not in _KEY_TYPES:  # noqa: PLR2004
        return message
    try:
        blob = base64.b64decode(fields[1], validate=True)
    except binascii.Error:
        return message
    return None if fields[0].encode() in blob[:64] else message


def _keymap(config: BuildConfig) -> str | None:
    return None if _KEYMAP.match(config.keymap) else "Use a console keymap name, such as 'de'."


def _locale(config: BuildConfig) -> str | None:
    return None if _LOCALE.match(config.locale) else "Use a UTF-8 locale, such as 'de_DE.UTF-8'."


def _timezone(config: BuildConfig) -> str | None:
    if config.timezone in available_timezones():
        return None
    return "Use a time zone name, such as 'Europe/Berlin'."


def _packages(config: BuildConfig) -> str | None:
    bad = [name for name in config.extra_packages if not _PACKAGE.match(name)]
    return f"Not a package name: {', '.join(bad)}" if bad else None


def _snapshot(config: BuildConfig) -> str | None:
    if not config.snapshot:
        return None
    try:
        chosen = date.fromisoformat(config.snapshot)
    except ValueError:
        return "Use a date such as 2026-12-23."
    if chosen.isoformat() != config.snapshot:
        return "Use a date such as 2026-12-23."
    if not _FIRST_SNAPSHOT <= chosen <= datetime.now(UTC).date():
        return f"Use a date from {_FIRST_SNAPSHOT} until today."
    return None


RULES: tuple[tuple[str, Callable[[BuildConfig], str | None]], ...] = (
    ("agents", _agents),
    ("claude_install", _claude_preinstall),
    ("model", _model),
    ("model_location", _model_location),
    ("custom_model", _custom_model),
    ("use", _public_size),
    ("ssh_key", _public_key),
    ("ssh_key", _ssh_key),
    ("keymap", _keymap),
    ("locale", _locale),
    ("timezone", _timezone),
    ("extra_packages", _packages),
    ("snapshot", _snapshot),
)


def validate_build_config(config: BuildConfig) -> list[Violation]:
    """All problems at once, so the wizard can mark every field."""
    return [Violation(field, text) for field, rule in RULES if (text := rule(config))]
