# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""The builder: steps on the left, the form in the middle, a live summary on the right."""

from dataclasses import replace
from pathlib import Path
from typing import Any

from rescuekit.tui.theme import prepare_console

prepare_console()

from textual import on  # noqa: E402 - Textual reads its settings on import
from textual.app import ComposeResult  # noqa: E402
from textual.binding import Binding  # noqa: E402
from textual.containers import Horizontal, Vertical, VerticalScroll  # noqa: E402
from textual.widgets import Button, ContentSwitcher, Footer, OptionList, Static  # noqa: E402
from textual.widgets.option_list import Option  # noqa: E402

from rescuebuild.config.presets import DEFAULT_PRESET, load_preset  # noqa: E402
from rescuebuild.config.rules import Violation, validate_build_config  # noqa: E402
from rescuebuild.config.schema import BuildConfig, Use  # noqa: E402
from rescuebuild.config.sizes import (  # noqa: E402
    GB,
    estimate_build_space,
    estimate_iso_size,
    smallest_stick,
)
from rescuebuild.config.store import ConfigError, load_build_config, save_build_config  # noqa: E402
from rescuebuild.models.catalogue import resolve_model  # noqa: E402
from rescuebuild.project import load_defaults, project_root  # noqa: E402
from rescuebuild.tui.build_screen import BuildScreen  # noqa: E402
from rescuebuild.tui.fields import Field  # noqa: E402
from rescuebuild.tui.steps import STEPS, applies, get_value  # noqa: E402
from rescuekit.tui.app import ThemedApp  # noqa: E402
from rescuekit.tui.dialogs import ConfirmDialog, TextDialog  # noqa: E402

_NAMES = {"codex": "Codex", "opencode": "OpenCode", "claude-code": "Claude Code"}


def step_of(field: str) -> str:
    """The step that holds a field, so a broken rule can be found from any step."""
    for step in STEPS:
        if any(item.key.split(".")[0] == field for item in step.fields()):
            return step.key
    return STEPS[0].key


class BuilderApp(ThemedApp):
    TITLE = "Rescue USB builder"
    HORIZONTAL_BREAKPOINTS = [(0, "-narrow"), (100, "-wide")]
    BINDINGS = [
        Binding("ctrl+n", "next", "Next step"),
        Binding("ctrl+b", "build", "Build"),
        Binding("ctrl+s", "save", "Save"),
        Binding("ctrl+o", "open", "Open"),
        Binding("escape", "steps", "Steps", show=False),
        Binding("ctrl+q", "quit", "Quit"),
    ]
    CSS = (
        ThemedApp.CSS
        + """
    #header { height: 1; background: $panel; padding: 0 1; text-style: bold; }
    #steps { width: 20; height: 1fr; border-right: solid $secondary; }
    #form { width: 1fr; height: 1fr; }
    #form VerticalScroll { padding: 0 2; }
    #form .intro { margin-bottom: 1; color: $text-muted; }
    #summary { width: 34; height: 1fr; padding: 0 1; border-left: solid $secondary; }
    #summary Button { width: 100%; margin: 1 0 0 0; }
    #brief { height: 1; padding: 0 1; display: none; }
    .-narrow #summary { display: none; }
    .-narrow #brief { display: block; }
    .-narrow #steps { width: 15; }
    .-narrow #form VerticalScroll { padding: 0 1; }
    """
    )

    def __init__(self, config: BuildConfig | None = None) -> None:
        super().__init__()
        self.config = config or replace(load_preset(DEFAULT_PRESET), use=Use.PRIVATE)
        self.violations: list[Violation] = []

    def compose(self) -> ComposeResult:
        yield Static("Rescue USB builder", id="header")
        with Horizontal():
            yield OptionList(*(Option(step.title, id=step.key) for step in STEPS), id="steps")
            with ContentSwitcher(initial=STEPS[0].key, id="form"):
                for step in STEPS:
                    with VerticalScroll(id=step.key, can_focus=False):
                        yield Static(step.intro, classes="intro")
                        yield from step.fields()
            with Vertical(id="summary"):
                yield Static("", id="facts")
                yield Button("Build", id="build")
        yield Static("", id="brief")
        yield Footer()

    def on_mount(self) -> None:
        super().on_mount()
        self.show_config()
        self.query_one("#steps", OptionList).focus()

    # Config <-> form

    def show_config(self) -> None:
        """Copy the config into every field. `_edited` ignores values that are already set."""
        for field in self.query(Field):
            field.set_value(get_value(self.config, field.key))
        self.update_summary()

    @on(Field.Changed)
    def _edited(self, event: Field.Changed) -> None:
        if get_value(self.config, event.name) == event.value:
            return
        if event.name == "preset":
            self._load_preset(event.value)
            return
        self.config = self._with(event.name, event.value)
        self.update_summary()

    def _with(self, key: str, value: Any) -> BuildConfig:
        first, _, rest = key.partition(".")
        if rest:
            return replace(
                self.config, custom_model=replace(self.config.custom_model, **{rest: value})
            )
        return replace(self.config, **{first: value})

    def _load_preset(self, key: str) -> None:
        self.config = replace(load_preset(key), use=self.config.use)
        self.show_config()

    # Summary

    def update_summary(self) -> None:
        config = self.config
        self.violations = validate_build_config(config)
        broken = {item.field: item.message for item in self.violations}
        for field in self.query(Field):
            field.display = applies(config, field.key)
            name = field.key.split(".")[0]
            only_first = not field.key.startswith("custom_model.") or field.key.endswith("source")
            field.show_problem(broken.get(name, "") if only_first else "")

        marked = {step_of(item.field) for item in self.violations}
        steps = self.query_one("#steps", OptionList)
        for step in STEPS:
            prompt = f"[$error]! {step.title}[/]" if step.key in marked else f"  {step.title}"
            steps.replace_option_prompt(step.key, prompt)

        self.query_one("#facts", Static).update(self._facts(config))
        self.query_one("#brief", Static).update(self._brief(config))
        self.query_one("#build", Button).disabled = bool(self.violations)

    def _brief(self, config: BuildConfig) -> str:
        """The summary in one line, for terminals too narrow for the full one."""
        if self.violations:
            return f"[$error]! {self.violations[0].message}[/]"
        size = f"{estimate_iso_size(config) / GB:.2f} GB"
        return f"[$success]Ready to build[/]  about {size}, {smallest_stick(config)} GB stick"

    def _facts(self, config: BuildConfig) -> str:
        agents = [
            _NAMES[agent] + (" (download)" if agent in config.downloadable_agents else "")
            for agent in config.effective_agents
        ]
        model = resolve_model(config)
        lines = [
            "[bold $accent]Summary[/]",
            f"[$text-muted]Image[/]    about {estimate_iso_size(config) / GB:.2f} GB",
            f"[$text-muted]Stick[/]    {smallest_stick(config)} GB or larger",
            f"[$text-muted]Needs[/]    {estimate_build_space(config) / GB:.0f} GB free disk",
            f"[$text-muted]Arch[/]     {config.snapshot or load_defaults().snapshot}",
            f"[$text-muted]For[/]      {config.use.value} use",
            "",
            "[$text-muted]Assistants[/]",
            *(f"  {name}" for name in agents or ["none"]),
            "[$text-muted]Local model[/]",
            f"  {model.name if model else 'none'}",
            "[$text-muted]Remote access[/]",
            f"  {'SSH key' if config.ssh_key else 'off'}",
        ]
        if self.violations:
            count = len(self.violations)
            lines += ["", f"[$error]{count} problem{'s' if count > 1 else ''} to solve[/]"]
            lines += [f"[$error]- {item.message}[/]" for item in self.violations[:3]]
        else:
            lines += ["", "[$success]Ready to build[/]"]
        return "\n".join(lines)

    # Navigation and actions

    @on(OptionList.OptionHighlighted, "#steps")
    def _show_step(self, event: OptionList.OptionHighlighted) -> None:
        self.query_one("#form", ContentSwitcher).current = event.option_id

    @on(OptionList.OptionSelected, "#steps")
    def _enter_step(self) -> None:
        self._focus_form()

    def _focus_form(self) -> None:
        current = self.query_one("#form", ContentSwitcher).visible_content
        if current:
            for widget in current.query("RadioSet, SelectionList, Input"):
                if widget.display and widget.parent and widget.parent.display:
                    widget.focus()
                    return

    def action_next(self) -> None:
        steps = self.query_one("#steps", OptionList)
        steps.highlighted = ((steps.highlighted or 0) + 1) % len(STEPS)
        self.call_after_refresh(self._focus_form)

    def action_steps(self) -> None:
        self.query_one("#steps", OptionList).focus()

    @on(Button.Pressed, "#build")
    def action_build(self) -> None:
        if self.violations:
            self.notify(self.violations[0].message, severity="error")
            return
        model = resolve_model(self.config)
        if model is None:
            self._start_build()
            return

        def answered(agreed: bool | None) -> None:
            if agreed:
                self._start_build()

        size = f"{model.size_bytes / GB:.2f} GB" if model.size_bytes else "size not known"
        text = (
            f"{model.name}, {size}, licence {model.license}\n{model.url}\n\n"
            f"{model.limits or 'You chose this file yourself.'}"
        )
        self.push_screen(ConfirmDialog("Download this model?", text, "Continue"), answered)

    def _start_build(self) -> None:
        self.push_screen(BuildScreen(self.config, project_root() / "out"))

    def _ask_path(self, title: str, action: str, use: Any) -> None:
        def answered(text: str | None) -> None:
            if not text:
                return
            path = Path(text).expanduser()
            try:
                use(path if path.is_absolute() else project_root() / path)
            except (ConfigError, OSError) as error:
                self.notify(str(error), severity="error")

        self.push_screen(TextDialog(title, "File, such as configs/my-usb.toml", action), answered)

    def action_save(self) -> None:
        def save(path: Path) -> None:
            if path.exists() and path.parent == project_root() / "configs":
                presets = {"minimal", "standard", "offline"}
                if path.stem in presets:
                    raise ConfigError("That name belongs to a preset. Choose another one.")
            save_build_config(self.config, path)
            self.notify(f"Saved to {path}")

        self._ask_path("Save these options", "Save", save)

    def action_open(self) -> None:
        def load(path: Path) -> None:
            self.config = load_build_config(path)
            self.show_config()

        self._ask_path("Open saved options", "Open", load)
