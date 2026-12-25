# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Network state from NetworkManager."""

from enum import StrEnum

from rescuekit.core.command import run_command, run_interactive

_PORTAL_PAGE = "http://ping.archlinux.org/"


class Connectivity(StrEnum):
    FULL = "full"
    LIMITED = "limited"
    PORTAL = "portal"
    NONE = "none"
    UNKNOWN = "unknown"


DESCRIPTIONS = {
    Connectivity.FULL: "Connected to the internet.",
    Connectivity.LIMITED: "Connected to a network, but not to the internet.",
    Connectivity.PORTAL: "This network needs a sign-in page.",
    Connectivity.NONE: "Not connected.",
    Connectivity.UNKNOWN: "The network state is not known.",
}


def get_connectivity(*, check: bool = False) -> Connectivity:
    argv = ["nmcli", "networking", "connectivity", *(["check"] if check else [])]
    result = run_command(argv, timeout=15)
    try:
        return Connectivity(result.stdout.strip())
    except ValueError:
        return Connectivity.UNKNOWN


def addresses() -> list[str]:
    """One line per connected interface, such as 'wlan0  192.168.1.20/24'."""
    result = run_command(["ip", "-brief", "address", "show", "up", "scope", "global"])
    lines = (line.split() for line in result.stdout.splitlines())
    return [f"{fields[0]}  {'  '.join(fields[2:])}" for fields in lines if len(fields) > 2]  # noqa: PLR2004


def open_network_ui() -> int:
    return run_interactive(["nmtui"])


def open_portal() -> int:
    return run_interactive(["lynx", "-accept_all_cookies", _PORTAL_PAGE])


def clock_is_synchronised() -> bool:
    """A wrong clock makes every TLS certificate look invalid."""
    result = run_command(["timedatectl", "show", "--property=NTPSynchronized", "--value"])
    return result.stdout.strip() == "yes"
