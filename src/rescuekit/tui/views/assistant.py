# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Choosing, logging in and starting an assistant."""

import shutil

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.widgets import OptionList, Static
from textual.widgets.option_list import Option

from rescuekit.agents.credentials import load_credentials, save_credential
from rescuekit.agents.install import install_agent
from rescuekit.agents.launcher import (
    AgentState,
    Availability,
    available_agents,
    free_memory,
    launch_agent,
)
from rescuekit.agents.local_model import has_enough_memory, memory_needed, start_model_server
from rescuekit.agents.registry import AgentSpec, get_agent
from rescuekit.core.command import run_interactive
from rescuekit.core.manifest import load_manifest
from rescuekit.core.network import Connectivity, clock_is_synchronised, get_connectivity
from rescuekit.core.paths import AGENT_INSTALL_DIR, DATA_ROOT, SHARED_REPORT_FILE
from rescuekit.core.text import human_size
from rescuekit.diagnostics.report import collect_report, write_report
from rescuekit.disks.devices import lockdown_error
from rescuekit.disks.mounts import is_mounted
from rescuekit.tui.dialogs import ConfirmDialog, MessageDialog, TextDialog
from rescuekit.tui.views.base import View

_OFFLINE = "offline"
_CONSENT = """\
{name} sends what it reads to {provider}:

- the diagnostic report, and logs and files it asks for
- what you type

Serial numbers, network addresses, host names and user names are removed from what the
rescue tools give it. Password files and private keys are refused. File contents can still
be personal. The assistant cannot change a disk without your approval."""


class AssistantView(View):
    TITLE = "Assistant"
    BINDINGS = [
        Binding("l", "login", "Log in"),
        Binding("k", "save_key", "Save key"),
        Binding("d", "update", "Download/update"),
    ]
    DEFAULT_CSS = "AssistantView OptionList { height: auto; max-height: 8; margin: 1 0; }"

    def compose(self) -> ComposeResult:
        yield Static("An assistant reads the report and proposes repairs. You approve each one.")
        yield OptionList(id="agents")
        yield Static("", classes="message")
        yield Static("", id="about", classes="muted")

    def on_mount(self) -> None:
        self._states: dict[str, AgentState] = {}

    def refresh_data(self) -> None:
        def work() -> tuple[list[AgentState], bool, str]:
            online = get_connectivity() is Connectivity.FULL
            return available_agents(), online, lockdown_error()

        self.in_background("Checking", work, self._show)

    def _show(self, loaded: tuple[list[AgentState], bool, str]) -> None:
        states, online, problem = loaded
        manifest = load_manifest()
        options = self.query_one("#agents", OptionList)
        options.clear_options()
        self._states = {state.spec.id: state for state in states}
        if problem:
            self.say(f"Assistants are disabled. Disk protection is not active: {problem}", "error")
            return
        if manifest.model:
            enough = has_enough_memory()
            note = (
                "no network needed" if enough else f"needs {human_size(memory_needed())} free RAM"
            )
            title = f"Offline assistant  {manifest.model['name']}, {note}"
            options.add_option(Option(title, id=_OFFLINE, disabled=not enough))
        for state in states:
            download = state.availability is Availability.DOWNLOAD
            little = (
                download
                and state.spec.download is not None
                and free_memory() < state.spec.download.memory_needed
            )
            note = "needs a network" if not online else "downloads first" if download else "ready"
            if little:
                note = "not enough free RAM to download"
            options.add_option(
                Option(
                    f"{state.spec.name:<18} {note}",
                    id=state.spec.id,
                    disabled=not online or little,
                )
            )
        if not options.option_count:
            self.say("This image was built without an assistant.", "muted")
            return
        about = "Enter starts the selected assistant. Log in first unless a key is saved."
        if load_manifest().model:
            about += f"\nOffline model: {manifest.model.get('limits', '')}"
        self.query_one("#about", Static).update(about)
        usable = (n for n, option in enumerate(options.options) if not option.disabled)
        options.highlighted = next(usable, None)

    def _current(self) -> AgentSpec | None:
        options = self.query_one("#agents", OptionList)
        if options.highlighted is None:
            return None
        chosen = options.get_option_at_index(options.highlighted)
        if chosen.disabled or chosen.id in (None, _OFFLINE):
            self.say("Select an online assistant first.", "warning")
            return None
        return get_agent(str(chosen.id))

    @on(OptionList.OptionSelected)
    def _start(self, event: OptionList.OptionSelected) -> None:
        if event.option_id == _OFFLINE:
            self._start_offline()
        else:
            self._with_consent(get_agent(str(event.option_id)), self._launch)

    def _with_consent(self, agent: AgentSpec, then: object) -> None:
        def answered(agreed: bool | None) -> None:
            if agreed and callable(then):
                self._prepare(agent, lambda: then(agent))

        text = _CONSENT.format(name=agent.name, provider=agent.provider)
        self.app.push_screen(ConfirmDialog("What leaves this computer", text, "Continue"), answered)

    def _prepare(self, agent: AgentSpec, then: object, *, update: bool = False) -> None:
        """Clock, download and report, in that order: a wrong clock breaks the download."""
        state = self._states[agent.id]

        def work() -> bool:
            in_time = clock_is_synchronised()
            if state.availability is Availability.DOWNLOAD or update:

                def step(done: int, total: int) -> None:
                    self.progress(f"Downloading {agent.name}: {done * 100 // max(total, 1)}%")

                install_agent(agent, AGENT_INSTALL_DIR, step)
            if not SHARED_REPORT_FILE.exists():
                self.progress("Running the diagnosis")
                write_report(collect_report())
            return in_time

        def done(in_time: bool) -> None:
            if not in_time:
                self.say(
                    "The clock is not synchronised yet. Login can fail until it is.", "warning"
                )
            if callable(then):
                then()

        self.in_background(f"Preparing {agent.name}", work, done)

    def _launch(self, agent: AgentSpec) -> None:
        with self.app.suspend():
            code = launch_agent(agent, shutil.get_terminal_size().columns)
        self.refresh_data()
        if code:
            self.say(f"The workspace closed with exit code {code}.", "warning")

    def _start_offline(self) -> None:
        def work() -> None:
            start_model_server(self.progress)
            if not SHARED_REPORT_FILE.exists():
                write_report(collect_report())

        def done(_result: None) -> None:
            self._launch(get_agent("opencode"))

        self.in_background("Starting the offline assistant", work, done)

    def action_login(self) -> None:
        agent = self._current()
        if agent is None:
            return

        def login(chosen: AgentSpec) -> None:
            with self.app.suspend():
                print(f"\n{chosen.login_help}\n")
                run_interactive(["rescue", "agent", chosen.id, "--login"])
                input("\nPress Enter to go back. ")
            self.refresh_data()

        self._with_consent(agent, login)

    def action_update(self) -> None:
        agent = self._current()
        if agent is None:
            return
        if agent.download is None:
            self.say(f"{agent.name} is part of the image. Build a new image to update it.")
            return
        self._prepare(agent, self.refresh_data, update=True)

    def action_save_key(self) -> None:
        agent = self._current()
        if agent is None:
            return
        if not is_mounted(DATA_ROOT):
            text = "Open 'Saved keys' first to create or unlock the encrypted partition."
            self.app.push_screen(MessageDialog("Keys are saved encrypted", text))
            return
        saved = "A key is saved. " if agent.id in load_credentials() else ""

        def answered(key: str | None) -> None:
            if key:
                self.in_background(
                    "Saving",
                    lambda: save_credential(agent, key),
                    lambda _none: self.say("The key was saved.", "success"),
                )

        text = f"{saved}Enter the API key for {agent.name}. Only {agent.name} will receive it."
        self.app.push_screen(TextDialog("Save key", text, "Save", secret=True), answered)
