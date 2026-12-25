# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Small modal questions."""

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Static


class ConfirmDialog(ModalScreen[bool]):
    BINDINGS = [Binding("escape", "dismiss(False)", "Cancel")]

    def __init__(self, title: str, text: str, yes: str, no: str = "Cancel") -> None:
        super().__init__()
        self._texts = (title, text, yes, no)

    def compose(self) -> ComposeResult:
        title, text, yes, no = self._texts
        with Vertical(classes="dialog"):
            yield Static(title, classes="title", markup=False)
            yield Static(text, markup=False)
            with Horizontal(classes="actions"):
                yield Button(no, id="no")
                yield Button(yes, id="yes")

    @on(Button.Pressed)
    def _pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "yes")


class MessageDialog(ModalScreen[None]):
    BINDINGS = [Binding("escape,enter", "dismiss", "Close")]

    def __init__(self, title: str, text: str) -> None:
        super().__init__()
        self._texts = (title, text)

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Static(self._texts[0], classes="title", markup=False)
            yield Static(self._texts[1], markup=False)
            with Horizontal(classes="actions"):
                yield Button("Close")

    @on(Button.Pressed)
    def _pressed(self) -> None:
        self.dismiss()


class TextDialog(ModalScreen[str | None]):
    """Ask for one line of text. With `secret`, the text is not shown."""

    BINDINGS = [Binding("escape", "dismiss(None)", "Cancel")]

    def __init__(
        self, title: str, text: str, ok: str, *, secret: bool = False, repeat: bool = False
    ) -> None:
        super().__init__()
        self._texts = (title, text, ok)
        self._secret = secret
        self._repeat = repeat

    def compose(self) -> ComposeResult:
        title, text, ok = self._texts
        with Vertical(classes="dialog"):
            yield Static(title, classes="title", markup=False)
            yield Static(text, markup=False)
            yield Input(password=self._secret, id="value")
            if self._repeat:
                yield Static("Again:")
                yield Input(password=self._secret, id="again")
            yield Static("", id="problem", classes="error")
            with Horizontal(classes="actions"):
                yield Button("Cancel", id="no")
                yield Button(ok, id="yes")

    @on(Input.Submitted)
    def _submitted(self, event: Input.Submitted) -> None:
        if self._repeat and event.input.id == "value":
            self.query_one("#again", Input).focus()
        else:
            self._accept()

    @on(Button.Pressed)
    def _pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "yes":
            self._accept()
        else:
            self.dismiss(None)

    def _accept(self) -> None:
        value = self.query_one("#value", Input).value
        if self._repeat and value != self.query_one("#again", Input).value:
            self.query_one("#problem", Static).update("The two entries are different.")
            return
        if value:
            self.dismiss(value)
