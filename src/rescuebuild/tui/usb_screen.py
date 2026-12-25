# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Choosing a stick and writing it."""

import subprocess
from pathlib import Path

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import Button, DataTable, Footer, Input, Static

from rescuebuild.config.sizes import GB
from rescuebuild.usb.sticks import Stick, UsbError, list_sticks
from rescuebuild.usb.writer import writer_command


class UsbScreen(Screen[None]):
    BINDINGS = [Binding("escape", "dismiss", "Back"), Binding("f5", "reload", "Refresh")]
    CSS = """
    UsbScreen Vertical { padding: 1 2; }
    UsbScreen DataTable { height: 1fr; margin: 1 0; }
    UsbScreen Input { width: 30; }
    UsbScreen #message { height: auto; margin: 1 0; }
    """

    def __init__(self, iso: Path, model: Path | None = None) -> None:
        super().__init__()
        self._iso = iso
        self._model = model
        self._sticks: dict[str, Stick] = {}

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Static("Write a USB stick", classes="title")
            yield Static(f"{self._iso.name}. Everything on the stick is erased.", markup=False)
            yield DataTable(cursor_type="row")
            yield Static("", id="message", markup=False)
            with Horizontal(classes="actions"):
                yield Input(id="confirm", placeholder="name of the stick")
                yield Button("Erase and write", id="write", disabled=True)
                yield Button("Back", id="back")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one(DataTable).add_columns("Name", "Model", "Size")
        self.action_reload()

    def _say(self, text: str) -> None:
        self.query_one("#message", Static).update(text)

    def action_reload(self) -> None:
        table = self.query_one(DataTable)
        table.clear()
        try:
            self._sticks = {stick.id: stick for stick in list_sticks()}
        except (UsbError, OSError) as error:
            self._sticks = {}
            self._say(str(error))
            return
        for stick in self._sticks.values():
            table.add_row(stick.id, stick.name, f"{stick.size / GB:.1f} GB", key=stick.id)
        self._say(
            "To continue, type the name of the stick to erase."
            if self._sticks
            else "No USB stick was found. Plug one in and press F5."
        )

    @on(Input.Changed)
    def _typed(self, event: Input.Changed) -> None:
        self.query_one("#write", Button).disabled = event.value.strip() not in self._sticks

    @on(Button.Pressed, "#back")
    def _back(self) -> None:
        self.dismiss()

    @on(Button.Pressed, "#write")
    @on(Input.Submitted)
    def _write(self) -> None:
        stick = self._sticks.get(self.query_one("#confirm", Input).value.strip())
        if stick is None:
            self._say("That is not the name of a stick in the list.")
            return
        with self.app.suspend():
            print(f"\nWriting {self._iso.name} to {stick.id} ({stick.name}).")
            print("Your administrator password is needed to write to a disk.\n")
            code = subprocess.run(
                writer_command(self._iso, stick, self._model), check=False
            ).returncode
            input("\nPress Enter to go back. ")
        self._say("The stick is ready." if code == 0 else "The stick was not written completely.")
