# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""A menu made of plain text, for when the full one cannot start. Standard library only."""

from collections.abc import Callable

from rescuekit.core.command import run_command, run_interactive
from rescuekit.core.errors import RescueError
from rescuekit.core.text import visible
from rescuekit.diagnostics.report import collect_report, write_report
from rescuekit.disks.devices import list_block_devices, lockdown_error


def _diagnose() -> None:
    report = collect_report(lambda key: print(f"  {key}"))
    write_report(report)
    for finding in report.findings:
        print(f"[{finding.severity}] {visible(finding.title)}\n    {visible(finding.detail)}")


def _disks() -> None:
    for device in list_block_devices():
        state = "locked" if device.read_only else "WRITABLE"
        print(f"{device.path:<28}{device.fstype or device.kind:<16}{state}")


def _shell() -> None:
    run_interactive(["zsh", "-i"])


def _network() -> None:
    run_interactive(["nmtui"])


def _power_off() -> None:
    run_command(["systemctl", "poweroff"])


ITEMS: tuple[tuple[str, Callable[[], None]], ...] = (
    ("Run the diagnosis", _diagnose),
    ("Show disks", _disks),
    ("Set up the network", _network),
    ("Open a root shell", _shell),
    ("Switch off", _power_off),
)


def run_plain_menu(reason: str) -> None:
    print(f"\nThe full menu could not start: {reason}")
    while True:
        print("\nAI rescue USB")
        print(f"Disk protection: {lockdown_error() or 'active'}\n")
        for number, (title, _action) in enumerate(ITEMS, 1):
            print(f"  {number}  {title}")
        try:
            choice = input("\nNumber, or Q for the shell: ").strip().lower()
        except EOFError:
            return
        if choice == "q":
            return
        if choice.isdigit() and 1 <= int(choice) <= len(ITEMS):
            try:
                ITEMS[int(choice) - 1][1]()
            except (RescueError, OSError) as error:
                print(f"Failed: {error}")
