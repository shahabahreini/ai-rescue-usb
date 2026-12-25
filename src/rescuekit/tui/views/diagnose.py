# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Findings first, details on demand."""

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.widgets import OptionList, Static
from textual.widgets.option_list import Option

from rescuekit.core.models import DiagnosticReport, Finding, Severity
from rescuekit.core.text import visible
from rescuekit.diagnostics.collectors import COLLECTORS
from rescuekit.diagnostics.report import (
    collect_report,
    load_report,
    save_symptom,
    write_report,
)
from rescuekit.playbooks import all_playbooks
from rescuekit.tui.dialogs import TextDialog
from rescuekit.tui.views.base import View

_LABELS = {
    Severity.CRITICAL: "[bold $error]CRITICAL[/]",
    Severity.WARNING: "[$warning]WARNING [/]",
    Severity.INFO: "[$primary]NOTE    [/]",
    Severity.OK: "[$success]OK      [/]",
}


def _plain(text: str) -> str:
    """Text from a disk: hidden characters escaped, and never read as markup."""
    return visible(text, keep_newlines=True).replace("[", r"\[")


def _explain(finding: Finding) -> str:
    """The finding, and what the catalogue says about repairing it."""
    text = f"{finding.title}\n\n{finding.detail}"
    book = all_playbooks().get(finding.playbook)
    return f"{text}\n\n{book.text()}" if book else text


class DiagnoseView(View):
    TITLE = "Diagnose"
    BINDINGS = [
        Binding("r", "run", "Run diagnosis"),
        Binding("s", "describe", "What do you see?"),
    ]
    DEFAULT_CSS = """
    DiagnoseView OptionList { height: 1fr; }
    DiagnoseView VerticalScroll { height: 1fr; border-top: solid $secondary; }
    """

    def compose(self) -> ComposeResult:
        yield Static("", classes="message")
        yield OptionList(id="findings")
        with VerticalScroll(can_focus=True):
            yield Static(
                "Press R to run the diagnosis. It changes nothing.\n"
                "Press S to describe what the screen shows when the PC fails.",
                id="detail",
            )

    def on_mount(self) -> None:
        self._details: list[str] = []
        if report := load_report():
            self.show_report(report)

    def show_report(self, report: DiagnosticReport) -> None:
        findings = self.query_one("#findings", OptionList)
        findings.clear_options()
        self._details = []
        for finding in report.findings:
            findings.add_option(Option(f"{_LABELS[finding.severity]} {_plain(finding.title)}"))
            self._details.append(_plain(_explain(finding)))
        for section in report.sections:
            findings.add_option(Option(f"[$text-muted]Details [/] {section.title}"))
            self._details.append(_plain(section.text))
        findings.highlighted = 0

    @on(OptionList.OptionHighlighted)
    def _highlighted(self, event: OptionList.OptionHighlighted) -> None:
        self.query_one("#detail", Static).update(self._details[event.option_index])
        self.query_one(VerticalScroll).scroll_home(animate=False)

    def action_run(self) -> None:
        keys = list(COLLECTORS)

        def work() -> DiagnosticReport:
            def step(key: str) -> None:
                self.progress(f"Step {keys.index(key) + 1} of {len(keys)}: {key}")

            report = collect_report(step)
            write_report(report)
            return report

        self.in_background("Starting the diagnosis", work, self.show_report)

    def action_describe(self) -> None:
        def answered(text: str | None) -> None:
            if text is not None:
                save_symptom(text)
                self.action_run()

        question = (
            "What does the screen show when the PC fails? Type the message as exactly as you can, "
            "or describe it: a black screen, a menu that comes back, a restart."
        )
        self.app.push_screen(TextDialog("What do you see?", question, "Diagnose"), answered)
