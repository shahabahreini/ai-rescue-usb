# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""The approval queue and the review screen."""

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.screen import Screen
from textual.widgets import Button, DataTable, Footer, Input, Static

from rescuekit.core.errors import RescueError
from rescuekit.core.models import ProposalKind, ProposalRecord, ProposalStatus, Severity
from rescuekit.core.text import human_size, visible
from rescuekit.diagnostics.report import collect_report, write_report
from rescuekit.repair.approval import (
    Review,
    approve_proposal,
    describe_action,
    preview_file,
    review,
)
from rescuekit.repair.proposals import ProposalStore
from rescuekit.tui.views.base import View

_REFRESH_SECONDS = 2


class ReviewScreen(Screen[None]):
    """Everything about one repair on one screen. It runs only after the disk ID is typed."""

    BINDINGS = [
        Binding("escape", "close", "Back"),
        Binding("ctrl+r", "reject", "Reject"),
    ]
    CSS = """
    ReviewScreen VerticalScroll { height: 1fr; padding: 0 1; }
    ReviewScreen #command { border: solid $accent; padding: 0 1; height: auto; }
    ReviewScreen #confirm { height: auto; padding: 0 1; border-top: solid $secondary; }
    ReviewScreen Horizontal { height: auto; }
    ReviewScreen Input { width: 24; }
    """

    def __init__(self, store: ProposalStore, proposal_id: str) -> None:
        super().__init__()
        self._store = store
        self._proposal_id = proposal_id
        self._review: Review | None = None
        self._repairing = False

    def compose(self) -> ComposeResult:
        with VerticalScroll(can_focus=True):
            yield Static("Checking the disks", id="head", classes="title", markup=False)
            yield Static("", id="command", markup=False)
            yield Static("", id="disks", markup=False)
            yield Static("", id="warnings", classes="warning", markup=False)
            yield Static("", id="reason", markup=False)
            yield Static("", id="output", markup=False)
        with VerticalScroll(id="confirm", can_focus=False):
            yield Static("", id="question", markup=False)
            with Horizontal():
                yield Input(id="typed", disabled=True)
                yield Button("Reject", id="reject", disabled=True)
                yield Button("Back", id="back")
        yield Footer()

    def on_mount(self) -> None:
        self.run_worker(self._load, thread=True)

    def _load(self) -> None:
        try:
            checked = review(self._store, self._proposal_id)
            preview = ""
            proposal = checked.record.proposal
            if proposal.kind is ProposalKind.WRITE_FILE and not checked.blocked:
                preview = preview_file(proposal)
        except (RescueError, OSError) as error:
            self.app.call_from_thread(self._fail, str(error))
        else:
            self.app.call_from_thread(self._show, checked, preview)

    def _text(self, selector: str, text: str) -> None:
        self.query_one(selector, Static).update(text)

    def _fail(self, message: str) -> None:
        self._text("#head", "This repair cannot be reviewed")
        self._text("#warnings", message)

    def _show(self, checked: Review, preview: str) -> None:
        self._review = checked
        proposal = checked.record.proposal
        pending = checked.record.status is ProposalStatus.PENDING
        self._text("#head", f"Repair {proposal.id}: {checked.record.status}")
        self._text("#command", checked.action + (f"\n\n{preview}" if preview else ""))
        disks = "\n".join(
            f"{name}  {disk.path}  {human_size(disk.size)}  {visible(disk.model) or 'no model'}  "
            f"serial {visible(disk.serial) or 'none'}"
            for name, disk in zip(checked.disk_ids, proposal.disks, strict=True)
        )
        self._text("#disks", f"Writes to:\n{disks}\nBackup first: {checked.backup_plan}")
        warnings = [checked.blocked, *checked.warnings] if pending else []
        self._text("#warnings", "\n".join(f"! {text}" for text in warnings if text))
        said = visible(proposal.reason, keep_newlines=True)
        self._text("#reason", f"The agent's reason (not verified):\n{said}")
        self._text("#output", checked.record.result)
        can_run = pending and not checked.blocked
        self.query_one("#typed", Input).disabled = not can_run
        self.query_one("#reject", Button).disabled = not pending
        if can_run:
            many = "IDs, separated by spaces" if len(checked.disk_ids) > 1 else "ID"
            self._text("#question", f"To approve, type the disk {many}: {checked.confirmation}")
            self.query_one("#typed", Input).focus()
        else:
            self._text("#question", "Nothing will run." if pending else "This repair is finished.")

    @on(Input.Submitted)
    def _approve(self, event: Input.Submitted) -> None:
        checked = self._review
        if checked is None or self._repairing:
            return
        if event.value.strip().upper().split() != checked.confirmation.split():
            self._text("#question", f"That is not the disk ID. Type: {checked.confirmation}")
            return
        self._repairing = True
        event.input.disabled = True
        self.query_one("#reject", Button).disabled = True

        def step(text: str) -> None:
            self.app.call_from_thread(self._text, "#question", f"{text}. Do not switch off.")

        def work() -> None:
            digest = checked.record.digest
            try:
                record = approve_proposal(self._store, self._proposal_id, event.value, digest, step)
            except (RescueError, OSError) as error:
                self.app.call_from_thread(self._finished, None, str(error))
            else:
                self.app.call_from_thread(self._finished, record, "")

        self.run_worker(work, thread=True)

    def _finished(self, record: ProposalRecord | None, error: str) -> None:
        self._repairing = False
        if record is None:
            self._text("#head", f"Repair {self._proposal_id}: failed")
            self._text("#question", error)
            return
        ok = record.status is ProposalStatus.DONE
        self._text("#head", f"Repair {self._proposal_id}: {record.status}")
        self._text("#output", record.result or "(no output)")
        end = "finished" if ok else f"failed with exit code {record.returncode}"
        self._text("#question", f"The command {end}. All disks are locked again.")
        if ok:
            self._recheck()
        self.query_one("#back", Button).focus()

    def _recheck(self) -> None:
        """A command that succeeded is not yet a system that starts, so look again."""
        done = "The command finished and all disks are locked again."
        self._text("#question", f"{done} Checking the system.")

        def work() -> None:
            try:
                report = collect_report()
                write_report(report)
            except (RescueError, OSError) as error:
                self.app.call_from_thread(self._text, "#question", f"{done} {error}")
                return
            serious = {Severity.CRITICAL, Severity.WARNING}
            left = [item.title for item in report.findings if item.severity in serious]
            if left:
                text = f"{done} Still reported: {'; '.join(visible(item) for item in left[:3])}"
            else:
                text = f"{done} No known problem is left. Restart to see whether the PC starts."
            self.app.call_from_thread(self._text, "#question", text)

        self.run_worker(work, thread=True)

    @on(Button.Pressed, "#back")
    def action_close(self) -> None:
        if not self._repairing:
            self.dismiss()

    @on(Button.Pressed, "#reject")
    def action_reject(self) -> None:
        if self._repairing or self._review is None:
            return
        try:
            self._store.reject(self._proposal_id)
        except RescueError as error:
            self._text("#question", str(error))
        else:
            self.dismiss()


class RepairsView(View):
    TITLE = "Repairs"
    BINDINGS = [Binding("a", "toggle_all", "Show finished")]
    DEFAULT_CSS = "RepairsView DataTable { height: 1fr; }"

    def __init__(self, store: ProposalStore | None = None, *, id: str | None = None) -> None:
        super().__init__(id=id)
        self._store = store or ProposalStore()
        self._all = False
        self._shown: list[ProposalRecord] = []

    def compose(self) -> ComposeResult:
        yield Static("Repairs that an assistant asks for. Press Enter to review one.")
        yield Static("", classes="message")
        yield DataTable(cursor_type="row")

    def on_mount(self) -> None:
        self.query_one(DataTable).add_columns("ID", "State", "Target", "Action")
        self.set_interval(_REFRESH_SECONDS, self.refresh_data)
        self.refresh_data()

    def refresh_data(self) -> None:
        try:
            records = self._store.all() if self._all else self._store.pending()
        except (RescueError, OSError, ValueError, KeyError) as error:
            self.say(str(error), "error")
            return
        if records == self._shown and self.query_one(DataTable).row_count:
            return
        self._shown = records
        table = self.query_one(DataTable)
        row = table.cursor_row
        table.clear()
        for record in records:
            action = describe_action(record.proposal).splitlines()[0]
            table.add_row(
                record.proposal.id,
                str(record.status),
                record.proposal.target,
                action,
                key=record.proposal.id,
            )
        table.move_cursor(row=row)
        self.say("" if records else "Nothing is waiting for approval.", "muted")

    def action_toggle_all(self) -> None:
        self._all = not self._all
        self.refresh_data()

    @on(DataTable.RowSelected)
    def _open(self, event: DataTable.RowSelected) -> None:
        def closed(_result: None) -> None:
            self.refresh_data()

        self.app.push_screen(ReviewScreen(self._store, str(event.row_key.value)), closed)
