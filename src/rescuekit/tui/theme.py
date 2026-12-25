# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Look shared by the boot menu and the image builder.

A bare Linux console has 16 colours and few symbols. The console theme uses exactly its
palette, and no widget relies on colour alone or on characters outside the console font.
"""

import os

from textual.theme import Theme

CONSOLE_THEME = Theme(
    name="rescue-console",
    primary="#55ffff",
    secondary="#00aaaa",
    accent="#ffff55",
    foreground="#ffffff",
    background="#000000",
    surface="#000000",
    panel="#0000aa",
    success="#55ff55",
    warning="#ffff55",
    error="#ff5555",
    dark=True,
    variables={
        # Dark, because the coloured severities must stay readable on the selected line.
        "block-cursor-background": "#0000aa",
        "block-cursor-text-style": "none",  # the console shows bold black as grey
        "block-cursor-blurred-text-style": "none",
        "block-cursor-foreground": "#ffffff",
        "block-cursor-blurred-background": "#00aaaa",
        "block-cursor-blurred-foreground": "#000000",
        "footer-background": "#0000aa",
        "footer-foreground": "#ffffff",
        "footer-key-foreground": "#ffff55",
        "footer-description-foreground": "#ffffff",
        "input-cursor-background": "#ffffff",
        "scrollbar": "#00aaaa",
        "scrollbar-background": "#000000",
        "text-muted": "#aaaaaa",
        "border": "#00aaaa",
        "border-blurred": "#555555",
    },
)

DESKTOP_THEME = Theme(
    name="rescue-desktop",
    primary="#6cb6c9",
    secondary="#4d7f8c",
    accent="#e8b84b",
    foreground="#dfe5e8",
    background="#12181b",
    surface="#182024",
    panel="#223037",
    success="#7fc08a",
    warning="#e8b84b",
    error="#e57368",
    dark=True,
    variables={
        "block-cursor-background": "#1f4e5f",
        "block-cursor-foreground": "#ffffff",
        "block-cursor-blurred-background": "#223037",
        "block-cursor-blurred-foreground": "#dfe5e8",
        "footer-background": "#223037",
        "footer-key-foreground": "#e8b84b",
        "border": "#6cb6c9",
        "border-blurred": "#3b4d55",
    },
)

# Flat widgets: the default ones draw with symbols that a console font lacks.
BASE_CSS = """
Screen { background: $background; color: $foreground; }
Button, Button:focus, Button:hover, Button.-active {
    border: none; height: 1; min-width: 10; margin: 0 1 0 0; padding: 0 1;
    background: $panel; color: $foreground; text-style: none; tint: transparent;
}
Button:focus, Button:hover { background: $primary; color: $background; }
Button:disabled { color: $text-muted; }
Input, Input:focus {
    border: none; height: 1; padding: 0 1; background: $panel; color: $foreground;
}
Input:focus { background: $secondary; color: $background; }
Input.-invalid, Input.-invalid:focus { border: none; color: $error; }
OptionList, OptionList:focus, DataTable, DataTable:focus {
    border: none; padding: 0; background: $background; background-tint: transparent;
}
VerticalScroll, Static { background-tint: transparent; }
.title { color: $accent; text-style: bold; }
.muted { color: $text-muted; }
.error { color: $error; }
.warning { color: $warning; }
.success { color: $success; }
.actions { height: auto; margin-top: 1; }
ModalScreen { align: center middle; background: $background; }
.dialog {
    width: 72; max-width: 100%; height: auto; max-height: 100%;
    border: solid $primary; padding: 1 2;
}
"""


def on_bare_console() -> bool:
    return os.environ.get("RESCUE_CONSOLE") == "1" or os.environ.get("TERM") == "linux"


def prepare_console() -> None:
    """Must run before Textual is imported. Programs inside tmux inherit the setting."""
    if on_bare_console():
        os.environ["RESCUE_CONSOLE"] = "1"
        os.environ.setdefault("TEXTUAL_COLOR_SYSTEM", "standard")
        os.environ.setdefault("TEXTUAL_ANIMATIONS", "none")
