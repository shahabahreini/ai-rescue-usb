# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

import base64
from dataclasses import replace

import pytest

from rescuebuild.config import rules
from rescuebuild.config.presets import PRESETS, load_preset
from rescuebuild.config.rules import validate_build_config
from rescuebuild.config.schema import (
    BuildConfig,
    ClaudeInstall,
    Compression,
    CustomModel,
    ModelLocation,
    Output,
    Use,
)
from rescuebuild.config.sizes import GB, estimate_iso_size, smallest_stick
from rescuebuild.config.store import ConfigError, dump_build_config, parse_build_config

KEY = "ssh-ed25519 " + base64.b64encode(b"\0\0\0\x0bssh-ed25519" + bytes(36)).decode()
SHA = "a" * 64


def fields(config):
    return {violation.field for violation in validate_build_config(config)}


@pytest.mark.parametrize("preset", [preset.key for preset in PRESETS])
def test_every_preset_is_valid(preset):
    assert not validate_build_config(load_preset(preset))


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"agents": ("skynet",)}, "agents"),
        ({"claude_install": ClaudeInstall.PREINSTALL, "agents": ()}, "claude_install"),
        ({"claude_install": ClaudeInstall.PREINSTALL, "use": Use.PUBLIC}, "claude_install"),
        ({"model": "gpt"}, "model"),
        ({"model_location": ModelLocation.USB}, "model_location"),
        ({"model": "tmax-4b", "model_location": ModelLocation.USB}, "model_location"),
        ({"model": "tmax-4b", "use": Use.PUBLIC}, "use"),
        ({"model": "custom"}, "custom_model"),
        (
            {"model": "custom", "custom_model": CustomModel("http://x/y", SHA, "MIT")},
            "custom_model",
        ),
        ({"model": "custom", "custom_model": CustomModel("/m.gguf", "abc", "MIT")}, "custom_model"),
        ({"model": "custom", "custom_model": CustomModel("/m.gguf", SHA, " ")}, "custom_model"),
        ({"ssh_key": "hello"}, "ssh_key"),
        ({"ssh_key": "ssh-ed25519 bm90IGEga2V5"}, "ssh_key"),
        ({"ssh_key": f'command="x" {KEY}'}, "ssh_key"),
        ({"ssh_key": f"{KEY}\n{KEY}"}, "ssh_key"),
        ({"ssh_key": KEY, "use": Use.PUBLIC}, "ssh_key"),
        ({"keymap": "us; rm"}, "keymap"),
        ({"locale": "de_DE"}, "locale"),
        ({"timezone": "Mars/Base"}, "timezone"),
        ({"extra_packages": ("htop", "--overwrite")}, "extra_packages"),
        ({"snapshot": "yesterday"}, "snapshot"),
        ({"snapshot": "20261223"}, "snapshot"),
        ({"snapshot": "2020-01-01"}, "snapshot"),
        ({"snapshot": "2999-01-01"}, "snapshot"),
    ],
)
def test_each_rule_rejects_its_case(changes, field):
    assert field in fields(replace(BuildConfig(), **changes))


def test_valid_special_cases():
    assert not fields(replace(BuildConfig(), ssh_key=f"{KEY} me@example"))
    custom = CustomModel("https://example.org/m.gguf", SHA, "MIT")
    assert not fields(replace(BuildConfig(), model="custom", custom_model=custom))


def test_a_model_partition_is_allowed_on_linux(monkeypatch):
    monkeypatch.setattr(rules.sys, "platform", "linux")
    config = replace(
        BuildConfig(), model="tmax-4b", model_location=ModelLocation.USB, output=Output.USB
    )
    assert not fields(config)


def test_a_model_brings_its_client():
    config = replace(BuildConfig(), agents=(), model="tmax-4b")
    assert config.effective_agents == ("opencode",)


def test_claude_code_is_downloaded_unless_preinstalled():
    config = BuildConfig()
    assert config.downloadable_agents == ("claude-code",)
    assert "claude-code" not in config.installed_agents
    inside = replace(config, claude_install=ClaudeInstall.PREINSTALL)
    assert "claude-code" in inside.installed_agents


def test_configs_survive_a_round_trip():
    config = replace(
        BuildConfig(),
        model="custom",
        custom_model=CustomModel('/a "b"\\c.gguf', SHA, "MIT"),
        extra_packages=("htop", "ncdu"),
        compression=Compression.FAST,
        ssh_key=KEY,
    )
    assert parse_build_config(dump_build_config(config)) == config


@pytest.mark.parametrize(
    "text",
    [
        "surprise = 1",
        "use = 'everyone'",
        "agents = 'codex'",
        "agents = [1]",
        "saved_credentials = 1",
        "keymap = 5",
        "custom_model = 1",
        "[custom_model]\nurl = 'x'",
        "not toml",
    ],
)
def test_bad_files_give_a_clear_error(text):
    with pytest.raises(ConfigError):
        parse_build_config(text)


def test_sizes_match_the_published_estimates():
    assert estimate_iso_size(load_preset("minimal")) == pytest.approx(1.35 * GB, rel=0.03)
    assert estimate_iso_size(load_preset("standard")) == pytest.approx(1.55 * GB, rel=0.03)
    assert estimate_iso_size(load_preset("offline")) == pytest.approx(4.15 * GB, rel=0.03)
    assert smallest_stick(load_preset("offline")) == 8
