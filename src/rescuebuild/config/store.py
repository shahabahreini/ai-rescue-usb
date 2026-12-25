# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Reading and writing build configs as TOML."""

import json
import tomllib
import types
from dataclasses import fields, is_dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, get_type_hints

from rescuebuild.config.schema import BuildConfig, CustomModel


class ConfigError(ValueError):
    """A config file that cannot be used, with a message for the user."""


def _convert(name: str, kind: Any, value: Any) -> Any:
    if isinstance(kind, type) and issubclass(kind, StrEnum):
        try:
            return kind(value)
        except ValueError as error:
            options = ", ".join(kind)
            raise ConfigError(f"'{name}' must be one of: {options}") from error
    if kind is CustomModel:
        if not isinstance(value, dict):
            raise ConfigError(f"'{name}' must be a table")
        return _build(CustomModel, value, f"{name}.")
    if isinstance(kind, types.GenericAlias):
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise ConfigError(f"'{name}' must be a list of names")
        return tuple(value)
    if type(value) is not kind:
        raise ConfigError(f"'{name}' must be {'text' if kind is str else 'true or false'}")
    return value


def _build[T](cls: type[T], data: dict[str, Any], prefix: str = "") -> T:
    hints = get_type_hints(cls)
    if unknown := data.keys() - hints.keys():
        raise ConfigError(f"Unknown options: {', '.join(prefix + key for key in sorted(unknown))}")
    return cls(**{key: _convert(prefix + key, hints[key], value) for key, value in data.items()})


def parse_build_config(text: str) -> BuildConfig:
    try:
        return _build(BuildConfig, tomllib.loads(text))
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"Not valid TOML: {error}") from error


def load_build_config(path: Path) -> BuildConfig:
    try:
        return parse_build_config(path.read_text(encoding="utf-8"))
    except (OSError, ConfigError) as error:
        raise ConfigError(f"{path}: {error}") from error


def _literal(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, tuple):
        return "[" + ", ".join(_literal(item) for item in value) + "]"
    # TOML basic strings use JSON's escapes, except that DEL must be escaped too.
    return json.dumps(str(value), ensure_ascii=False).replace("\x7f", "\\u007f")


def dump_build_config(config: BuildConfig) -> str:
    lines = ["# Build options for the rescue USB. Create or change with: rescue-build"]
    tables: list[str] = []
    for field in fields(config):
        value = getattr(config, field.name)
        if is_dataclass(value):
            if value != field.default:
                tables += ["", f"[{field.name}]"]
                tables += [f"{i.name} = {_literal(getattr(value, i.name))}" for i in fields(value)]
        else:
            lines.append(f"{field.name} = {_literal(value)}")
    return "\n".join([*lines, *tables]) + "\n"


def save_build_config(config: BuildConfig, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump_build_config(config), encoding="utf-8")
