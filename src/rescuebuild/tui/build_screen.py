# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Build progress: stages, a progress bar and the log."""

import time
from pathlib import Path

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import Button, Footer, ProgressBar, RichLog, Static

from rescuebuild.config.schema import BuildConfig, ModelLocation, Output
from rescuebuild.config.sizes import GB
from rescuebuild.image.engine import EngineError
from rescuebuild.image.pipeline import (
    STAGE_TITLES,
    Build,
    BuildError,
    BuildEvents,
    BuildResult,
    Stage,
)
from rescuebuild.models.catalogue import resolve_model
from rescuebuild.models.store import ModelError, fetch_model
from rescuebuild.tui.usb_screen import UsbScreen


class BuildScreen(Screen[None]):
    BINDINGS = [Binding("escape", "leave", "Cancel / back")]
    CSS = """
    BuildScreen #stages { width: 36; height: 1fr; padding: 1; border-right: solid $secondary; }
    BuildScreen #right { width: 1fr; height: 1fr; padding: 1; }
    BuildScreen RichLog { height: 1fr; background: $surface; margin-top: 1; }
    BuildScreen ProgressBar { width: 100%; }
    BuildScreen ProgressBar Bar { width: 1fr; }
    BuildScreen .actions { height: 1; }
    """

    def __init__(self, config: BuildConfig, output: Path) -> None:
        super().__init__()
        self._config = config
        self._output = output
        self._build: Build | None = None
        self._result: BuildResult | None = None
        self._stages: dict[Stage, str] = {}
        self._started: dict[Stage, float] = {}

    def compose(self) -> ComposeResult:
        with Horizontal():
            yield Static("", id="stages")
            with Vertical(id="right"):
                yield Static("", id="status", classes="title", markup=False)
                yield ProgressBar(total=1.0, show_eta=False)
                yield RichLog(max_lines=2000, wrap=True, markup=False)
                with Horizontal(classes="actions"):
                    yield Button("Cancel", id="leave")
                    yield Button("Try again", id="retry", disabled=True)
                    yield Button("Write USB stick", id="usb", disabled=True)
        yield Footer()

    def on_mount(self) -> None:
        self.set_interval(1, self._draw_stages)
        self.start()

    def start(self) -> None:
        self._stages = {
            stage: "todo" for stage in Stage if stage is not Stage.MODEL or self._config.model
        }
        self._started = {}
        self.query_one("#retry", Button).disabled = True
        self.query_one("#leave", Button).label = "Cancel"
        call = self.app.call_from_thread
        events = BuildEvents(
            stage=lambda stage: call(self._enter, stage),
            progress=lambda fraction: call(self._progress, fraction),
            log=lambda line: call(self._log_line, line),
        )
        self._build = build = Build(self._config, self._output, events)

        def work() -> None:
            try:
                result = build.run()
            except (BuildError, EngineError, ModelError, OSError) as error:
                call(self._failed, str(error))
            else:
                call(self._finished, result)

        self.run_worker(work, thread=True)

    def _enter(self, stage: Stage) -> None:
        self._stages = {s: "done" if v == "running" else v for s, v in self._stages.items()}
        self._stages[stage] = "running"
        self._started[stage] = time.monotonic()
        self.query_one("#status", Static).update(STAGE_TITLES[stage])
        self.query_one(ProgressBar).update(total=None)
        self._draw_stages()

    def _log_line(self, line: str) -> None:
        self.query_one(RichLog).write(line)

    def _progress(self, fraction: float) -> None:
        self.query_one(ProgressBar).update(total=1.0, progress=fraction)

    def _draw_stages(self) -> None:
        looks = {
            "todo": ("    ", "$text-muted"),
            "running": (" >> ", "$accent"),
            "done": (" ok ", "$success"),
            "failed": (" !! ", "$error"),
        }
        lines = []
        for stage, state in self._stages.items():
            mark, colour = looks[state]
            line = f"[{colour}]{mark}{STAGE_TITLES[stage]}[/]"
            if state == "running":
                line += f"\n    [$text-muted]{time.monotonic() - self._started[stage]:.0f} s[/]"
            lines.append(line)
        self.query_one("#stages", Static).update("\n".join(lines))

    def _end(self, state: str) -> None:
        self._build = None
        self._stages = {s: state if v == "running" else v for s, v in self._stages.items()}
        self._draw_stages()
        self.query_one(ProgressBar).update(total=1.0, progress=1.0 if state == "done" else 0.0)
        self.query_one("#leave", Button).label = "Back"

    def _failed(self, message: str) -> None:
        self._end("failed")
        self.query_one("#status", Static).update(message)
        self.query_one("#retry", Button).disabled = False
        self.query_one("#retry", Button).focus()

    def _finished(self, result: BuildResult) -> None:
        self._end("done")
        self._result = result
        self.query_one("#status", Static).update(
            f"Ready: {result.iso.name}, {result.size / GB:.2f} GB\nsha256 {result.sha256}"
        )
        self.query_one(RichLog).write(f"Saved to {result.iso}")
        self.query_one("#usb", Button).disabled = False
        self.query_one("#usb", Button).focus()
        if self._config.output is Output.USB:
            self._write_usb()

    @on(Button.Pressed, "#retry")
    def _retry(self) -> None:
        self.start()

    @on(Button.Pressed, "#usb")
    def _write_usb(self) -> None:
        if self._result is None:
            return
        model = None
        if self._config.model_location is ModelLocation.USB and (
            chosen := resolve_model(self._config)
        ):
            model = fetch_model(chosen)
        self.app.push_screen(UsbScreen(self._result.iso, model))

    @on(Button.Pressed, "#leave")
    def action_leave(self) -> None:
        if self._build:
            self._build.cancel()
            self.query_one("#status", Static).update("Stopping")
        else:
            self.dismiss()
