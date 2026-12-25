# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""The encrypted partition on the stick for keys and backups."""

from textual import on
from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, Static

from rescuekit.core.paths import DATA_ROOT
from rescuekit.disks.mounts import is_mounted
from rescuekit.disks.storage import (
    MIN_PASSPHRASE,
    create_storage,
    find_storage,
    lock_storage,
    unlock_storage,
)
from rescuekit.tui.dialogs import TextDialog
from rescuekit.tui.views.base import View


class StorageView(View):
    TITLE = "Saved keys"

    def compose(self) -> ComposeResult:
        yield Static("", id="state", classes="title")
        yield Static(
            "An encrypted partition on this stick can keep API keys, and copies of what a repair "
            "changed. Without it, log in each time, and backups are lost at power-off."
        )
        yield Static("", classes="message")
        with Horizontal(classes="actions"):
            yield Button("Create", id="create", disabled=True)
            yield Button("Unlock", id="unlock", disabled=True)
            yield Button("Lock", id="lock", disabled=True)

    def refresh_data(self) -> None:
        self.in_background(
            "Checking the stick",
            lambda: (find_storage() is not None, is_mounted(DATA_ROOT)),
            self._show,
        )

    def _show(self, state: tuple[bool, bool]) -> None:
        exists, is_open = state
        text = "Unlocked" if is_open else "Locked" if exists else "Not created yet"
        self.query_one("#state", Static).update(text)
        self.query_one("#create", Button).disabled = exists
        self.query_one("#unlock", Button).disabled = not exists or is_open
        self.query_one("#lock", Button).disabled = not is_open

    @on(Button.Pressed)
    def _pressed(self, event: Button.Pressed) -> None:
        def finished(_result: None) -> None:
            self.refresh_data()

        if event.button.id == "lock":
            self.in_background("Locking", lock_storage, finished)
            return
        creating = event.button.id == "create"

        def answered(passphrase: str | None) -> None:
            if passphrase:
                work = create_storage if creating else unlock_storage
                label = "Creating the partition" if creating else "Unlocking"
                self.in_background(label, lambda: work(passphrase), finished)

        text = (
            f"Choose a passphrase with at least {MIN_PASSPHRASE} characters. It cannot be reset."
            if creating
            else "Enter the passphrase."
        )
        title = "Create" if creating else "Unlock"
        self.app.push_screen(TextDialog(title, text, title, secret=True, repeat=creating), answered)
