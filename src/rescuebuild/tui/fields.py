# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Form fields that read from and write to a BuildConfig."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from textual import on
from textual.app import ComposeResult
from textual.containers import Vertical
from textual.message import Message
from textual.widgets import Input, RadioButton, RadioSet, SelectionList, Static
from textual.widgets.selection_list import Selection


class Field(Vertical):
    """A label, a control, a hint and the rule this field breaks, if any."""

    DEFAULT_CSS = """
    Field { height: auto; margin-bottom: 1; }
    Field RadioSet, Field SelectionList {
        border: none; height: auto; padding: 0; background: $background; width: 100%;
    }
    Field SelectionList { max-height: 8; }
    Field RadioButton { padding: 0; }
    Field .problem { color: $error; height: auto; display: none; }
    Field.-invalid .problem { display: block; }
    """

    @dataclass
    class Changed(Message):
        name: str
        value: Any

    def __init__(self, name: str, label: str, hint: str = "") -> None:
        super().__init__(id="field-" + name.replace(".", "-"))
        self.key = name
        self.label = label
        self.hint = hint

    def compose(self) -> ComposeResult:
        yield Static(self.label, classes="title")
        yield from self.control()
        if self.hint:
            yield Static(self.hint, classes="muted")
        yield Static("", classes="problem", markup=False)

    def control(self) -> ComposeResult:
        raise NotImplementedError

    def set_value(self, value: Any) -> None:
        raise NotImplementedError

    def changed(self, value: Any) -> None:
        self.post_message(self.Changed(self.key, value))

    def show_problem(self, text: str) -> None:
        self.set_class(bool(text), "-invalid")
        self.query_one(".problem", Static).update(text)


class ChoiceField(Field):
    """One of a few options, all visible."""

    def __init__(
        self, name: str, label: str, options: list[tuple[Any, str]], hint: str = ""
    ) -> None:
        super().__init__(name, label, hint)
        self.options = options

    def control(self) -> ComposeResult:
        with RadioSet():
            for _value, text in self.options:
                yield RadioButton(text)

    def set_value(self, value: Any) -> None:
        for button, (option, _text) in zip(self.query(RadioButton), self.options, strict=True):
            if option == value and not button.value:
                button.value = True

    @on(RadioSet.Changed)
    def _picked(self, event: RadioSet.Changed) -> None:
        event.stop()
        self.changed(self.options[event.index][0])


class ManyField(Field):
    """Any number of options."""

    def __init__(
        self, name: str, label: str, options: list[tuple[str, str]], hint: str = ""
    ) -> None:
        super().__init__(name, label, hint)
        self.options = options

    def control(self) -> ComposeResult:
        yield SelectionList[str](*(Selection(text, value) for value, text in self.options))

    def set_value(self, value: Any) -> None:
        control = self.query_one(SelectionList)
        for option, _text in self.options:
            if (option in value) != (option in control.selected):
                control.toggle(option)

    @on(SelectionList.SelectedChanged)
    def _picked(self, event: SelectionList.SelectedChanged[str]) -> None:
        event.stop()
        chosen = event.selection_list.selected
        self.changed(tuple(value for value, _text in self.options if value in chosen))


class TextField(Field):
    def __init__(
        self,
        name: str,
        label: str,
        hint: str = "",
        *,
        read: Callable[[str], Any] = str.strip,
        show: Callable[[Any], str] = str,
        placeholder: str = "",
    ) -> None:
        super().__init__(name, label, hint)
        self._read = read
        self._show = show
        self._placeholder = placeholder

    def control(self) -> ComposeResult:
        yield Input(placeholder=self._placeholder)

    def set_value(self, value: Any) -> None:
        control = self.query_one(Input)
        if self._read(control.value) != value:
            control.value = self._show(value)

    @on(Input.Changed)
    def _typed(self, event: Input.Changed) -> None:
        event.stop()
        self.changed(self._read(event.value))
