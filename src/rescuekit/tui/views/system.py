# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Shell and power."""

from textual import on
from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, Static

from rescuekit.core.command import run_command, run_interactive
from rescuekit.tui.dialogs import ConfirmDialog
from rescuekit.tui.views.base import View

# The Appropriate Legal Notices of the licence. NOTICE asks others to keep them.
CREDIT = """\
AI rescue USB. Copyright (C) 2026 Shahab Bahreini
https://github.com/shahabahreini/ai-rescue-usb
Free software under GPL-3.0-or-later, without any warranty. Keep this credit when
you pass it on. Terms: /usr/share/licenses/rescue-usb"""

_NOTICE = """
This is a root shell. Disks are read-only, but root can change that.
Type 'exit' to go back to the menu.
"""


class SystemView(View):
    TITLE = "Shell, power"

    def compose(self) -> ComposeResult:
        yield Static("Alt+F2 opens a second root shell at any time. Alt+F1 returns here.")
        yield Static("", classes="message")
        with Horizontal(classes="actions"):
            yield Button("Open shell", id="shell")
            yield Button("Restart", id="reboot")
            yield Button("Switch off", id="poweroff")
        yield Static(CREDIT, id="credit", classes="muted")

    @on(Button.Pressed)
    def _pressed(self, event: Button.Pressed) -> None:
        action = str(event.button.id)
        if action == "shell":
            with self.app.suspend():
                print(_NOTICE)
                run_interactive(["zsh", "-i"])
            return

        def answered(agreed: bool | None) -> None:
            if agreed:
                run_command(["systemctl", action])

        title = str(event.button.label)
        text = "Backups that are only in RAM are lost."
        self.app.push_screen(ConfirmDialog(f"{title}?", text, title), answered)
