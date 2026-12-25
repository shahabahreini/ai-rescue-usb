# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""The boot menu: a status bar, the pages on the left and the open page on the right."""

from datetime import UTC, datetime

from rescuekit.tui.theme import (
    BASE_CSS,
    CONSOLE_THEME,
    DESKTOP_THEME,
    on_bare_console,
    prepare_console,
)

prepare_console()

from textual import on, work  # noqa: E402 - Textual reads its settings on import
from textual.app import App, ComposeResult  # noqa: E402
from textual.binding import Binding  # noqa: E402
from textual.containers import Horizontal  # noqa: E402
from textual.widgets import ContentSwitcher, Footer, OptionList, Static  # noqa: E402
from textual.widgets.option_list import Option  # noqa: E402

from rescuekit.agents.launcher import free_memory  # noqa: E402
from rescuekit.core.errors import RescueError  # noqa: E402
from rescuekit.core.manifest import load_manifest  # noqa: E402
from rescuekit.core.network import Connectivity, get_connectivity  # noqa: E402
from rescuekit.core.text import human_size  # noqa: E402
from rescuekit.disks.devices import lockdown_error, unlocked_devices  # noqa: E402
from rescuekit.repair.proposals import ProposalStore  # noqa: E402
from rescuekit.tui.views.assistant import AssistantView  # noqa: E402
from rescuekit.tui.views.base import View  # noqa: E402
from rescuekit.tui.views.diagnose import DiagnoseView  # noqa: E402
from rescuekit.tui.views.disks import DisksView  # noqa: E402
from rescuekit.tui.views.network import NetworkView  # noqa: E402
from rescuekit.tui.views.repairs import RepairsView  # noqa: E402
from rescuekit.tui.views.storage import StorageView  # noqa: E402
from rescuekit.tui.views.system import SystemView  # noqa: E402

_STATUS_SECONDS = 5


class ThemedApp(App[None]):
    """Picks the theme that the terminal can show."""

    CSS = BASE_CSS
    ENABLE_COMMAND_PALETTE = False

    def on_mount(self) -> None:
        self.register_theme(CONSOLE_THEME)
        self.register_theme(DESKTOP_THEME)
        self.theme = CONSOLE_THEME.name if on_bare_console() else DESKTOP_THEME.name


class StatusBar(Static):
    DEFAULT_CSS = "StatusBar { height: 1; background: $panel; color: $foreground; padding: 0 1; }"

    def on_mount(self) -> None:
        self.set_interval(_STATUS_SECONDS, self.collect)
        self.collect()

    @work(thread=True, exclusive=True)
    def collect(self) -> None:
        try:
            unlocked = unlocked_devices()
        except RescueError:
            unlocked = []
        if lockdown_error():
            disks = "[bold $error]DISKS NOT PROTECTED[/]"
        elif unlocked:
            disks = f"[bold $warning]WRITABLE: {', '.join(unlocked)}[/]"
        else:
            disks = "[$success]Disks locked[/]"
        online = get_connectivity() is Connectivity.FULL
        network = "[$success]Online[/]" if online else "[$warning]Offline[/]"
        clock = datetime.now(UTC).strftime("%H:%M UTC")
        parts = [disks, network, f"{human_size(free_memory())} RAM free", clock]
        self.app.call_from_thread(self.update, " | ".join(parts))


class RescueApp(ThemedApp):
    TITLE = "AI rescue USB"
    BINDINGS = [
        Binding("f1", "menu", "Menu"),
        Binding("escape", "menu", "Menu", show=False),
        Binding("ctrl+q", "quit", "Close menu", show=False),
    ]
    CSS = (
        BASE_CSS
        + """
    #menu { width: 18; height: 1fr; border-right: solid $secondary; padding: 0; }
    #menu:focus { border-right: solid $primary; }
    #pages { width: 1fr; height: 1fr; }
    """
    )

    def __init__(self) -> None:
        super().__init__()
        self._views: dict[str, View] = {
            "diagnose": DiagnoseView(id="diagnose"),
            "disks": DisksView(id="disks"),
            "network": NetworkView(id="network"),
            "assistant": AssistantView(id="assistant"),
            "repairs": RepairsView(id="repairs"),
        }
        if load_manifest().saved_credentials:
            self._views["storage"] = StorageView(id="storage")
        self._views["system"] = SystemView(id="system")
        self._waiting = -1

    def compose(self) -> ComposeResult:
        yield StatusBar()
        with Horizontal():
            yield OptionList(
                *(
                    Option(f"{number} {view.TITLE}", id=key)
                    for number, (key, view) in enumerate(self._views.items(), 1)
                ),
                id="menu",
            )
            with ContentSwitcher(initial="diagnose", id="pages"):
                yield from self._views.values()
        yield Footer()

    def on_mount(self) -> None:
        super().on_mount()
        # The first page has the focus, so the key it asks for works at once.
        self.call_after_refresh(self._focus_first_page)
        self.set_interval(2, self._count_repairs)

    def _focus_first_page(self) -> None:
        # A key pressed before this moment has already opened another page.
        on_menu = self.focused is None or self.focused.id == "menu"
        if on_menu and self.query_one("#pages", ContentSwitcher).current == "diagnose":
            self._views["diagnose"].focus_first()

    def _count_repairs(self) -> None:
        """Show on every page that a repair waits for approval."""
        try:
            waiting = len(ProposalStore().pending())
        except RescueError, OSError, ValueError, KeyError:
            return
        if waiting != self._waiting:
            self._waiting = waiting
            number = list(self._views).index("repairs") + 1
            label = f"{number} Repairs" + (f" ({waiting})" if waiting else "")
            self.query_one("#menu", OptionList).replace_option_prompt("repairs", label)

    def open_page(self, key: str, *, focus: bool) -> None:
        self.query_one("#pages", ContentSwitcher).current = key
        self._views[key].refresh_data()
        if focus:
            self._views[key].focus_first()

    @on(OptionList.OptionHighlighted, "#menu")
    def _preview(self, event: OptionList.OptionHighlighted) -> None:
        self.open_page(str(event.option_id), focus=False)

    @on(OptionList.OptionSelected, "#menu")
    def _enter(self, event: OptionList.OptionSelected) -> None:
        self.open_page(str(event.option_id), focus=True)

    def on_key(self, event: object) -> None:
        key = str(getattr(event, "key", ""))
        if key.isdigit() and 1 <= int(key) <= len(self._views):
            self.query_one("#menu", OptionList).highlighted = int(key) - 1
            self.open_page(list(self._views)[int(key) - 1], focus=True)

    def action_menu(self) -> None:
        self.query_one("#menu", OptionList).focus()


class ApprovalApp(ThemedApp):
    """The operator pane next to an assistant: only the approval queue."""

    TITLE = "Approve repairs"

    def compose(self) -> ComposeResult:
        yield RepairsView(id="repairs")
        yield Footer()

    def on_mount(self) -> None:
        super().on_mount()
        self.query_one(RepairsView).focus_first()


def run_approval_app() -> int:
    app = ApprovalApp()
    app.run()
    return app.return_code or 0


def run_rescue_app() -> int:
    app = RescueApp()
    app.run()
    return app.return_code or 0
