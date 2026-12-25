# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Formatting helpers. Text from a broken disk or an agent is never printed raw."""

import unicodedata

_KIB = 1024


def human_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KiB", "MiB", "GiB"):
        if value < _KIB:
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= _KIB
    return f"{value:.1f} TiB"


def visible(text: str, *, keep_newlines: bool = False) -> str:
    """Escape every character that could hide or reorder what the approver reads.

    Covers control characters, terminal escapes, bidirectional overrides, zero-width
    characters and unusual spaces.
    """
    out: list[str] = []
    for char in text:
        if (keep_newlines and char in "\n\t") or char == " ":
            out.append(char)
        elif unicodedata.category(char)[0] in "CZ":
            out.append(char.encode("unicode_escape").decode("ascii"))
        else:
            out.append(char)
    return "".join(out)


def quote_argument(argument: str) -> str:
    """Show where an argument starts and ends, with hidden characters escaped."""
    shown = visible(argument)
    plain = shown and all(char.isalnum() or char in "-_./=:,@%+" for char in shown)
    return shown if plain else "'" + shown.replace("'", "\\'") + "'"


def show_command(argv: tuple[str, ...]) -> str:
    return " ".join(quote_argument(argument) for argument in argv)
