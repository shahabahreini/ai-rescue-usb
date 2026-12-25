# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Connection state and the tools to change it."""

from textual import on
from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, Static

from rescuekit.core import network
from rescuekit.core.network import DESCRIPTIONS, Connectivity
from rescuekit.tui.views.base import View


class NetworkView(View):
    TITLE = "Network"

    def compose(self) -> ComposeResult:
        yield Static("", id="state", classes="title")
        yield Static("", id="addresses")
        yield Static("", classes="message")
        with Horizontal(classes="actions"):
            yield Button("Set up Wi-Fi or Ethernet", id="setup")
            yield Button("Sign-in page", id="portal")
            yield Button("Check again", id="check")
        yield Static(
            "\nThe sign-in page opens in a text browser without JavaScript. If it does not work, "
            "connect a phone by USB cable and turn on USB tethering.",
            classes="muted",
        )

    def refresh_data(self) -> None:
        def work() -> tuple[Connectivity, list[str]]:
            return network.get_connectivity(check=True), network.addresses()

        self.in_background("Checking", work, self._show)

    def _show(self, state: tuple[Connectivity, list[str]]) -> None:
        connectivity, addresses = state
        self.query_one("#state", Static).update(DESCRIPTIONS[connectivity])
        self.query_one("#addresses", Static).update("\n".join(addresses))

    @on(Button.Pressed)
    def _pressed(self, event: Button.Pressed) -> None:
        if event.button.id != "check":
            with self.app.suspend():
                if event.button.id == "setup":
                    network.open_network_ui()
                else:
                    network.open_portal()
        self.refresh_data()
