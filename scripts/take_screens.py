# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Take the pictures of the interface that the README posters frame.

Runs the real boot menu and the real builder against the invented PC of the tests, and saves
SVG files in .github/readme/screens/. Nothing here reads a real disk.

    uv run python scripts/take_screens.py && python3 .github/readme/render.py
"""

import asyncio
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
SCREENS = ROOT / ".github/readme/screens"
sys.path.insert(0, str(ROOT / "tests"))

from conftest import FakeCommands  # noqa: E402
from rescuebuild.tui.app import BuilderApp  # noqa: E402
from rescuekit.agents import launcher  # noqa: E402
from rescuekit.core import command, paths  # noqa: E402
from rescuekit.core.models import (  # noqa: E402
    DiagnosticReport,
    Finding,
    ImageManifest,
    ReportSection,
    Severity,
)
from rescuekit.disks.devices import lockdown  # noqa: E402
from rescuekit.repair import approval  # noqa: E402
from rescuekit.repair.proposals import ProposalStore  # noqa: E402
from rescuekit.tui import app as boot  # noqa: E402
from rescuekit.tui.views import assistant, diagnose  # noqa: E402

CONSOLE = (80, 25)  # the size of a bare Linux console

# Titles, details and playbooks as the checks in rescuekit.diagnostics write them.
REPORT = DiagnosticReport(
    "2026-12-24T09:41:00+00:00",
    (
        ReportSection(
            "systems",
            "Installed systems",
            "Arch Linux on /dev/sda2, /dev/sda1 on /boot/efi",
            (
                Finding(
                    Severity.WARNING,
                    "GRUB's files for x86_64-efi are missing",
                    "grub-install restores them.",
                    "ARCH-01",
                ),
            ),
        ),
        ReportSection(
            "health",
            "Disk health",
            "",
            (
                Finding(Severity.OK, "/dev/sda reports good health"),
                Finding(Severity.OK, "/dev/nvme0n1 reports good health"),
            ),
        ),
        ReportSection("firmware", "Firmware", "UEFI, 64-bit"),
        ReportSection("journal", "Last start", "No journal of a failed start"),
    ),
)
REPAIR = {
    "kind": "chroot",
    "target": "/dev/sda2",
    "mounts": ["/dev/sda1=/boot/efi"],
    "devices": ["/dev/sda"],
    "argv": ["grub-install", "--target=x86_64-efi", "--efi-directory=/boot/efi"],
    "reason": "GRUB's own files are missing, so the PC stops at 'grub rescue>'. This installs "
    "them again from the system's own package.",
}


class Clock(datetime):
    """The same time in every picture, so a new one shows only what changed."""

    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 24, 9, 41, tzinfo=tz)


async def settle(pilot) -> None:
    for _ in range(3):
        await pilot.pause()
        await pilot.app.workers.wait_for_complete()
    await pilot.pause()


def save(app, name: str) -> None:
    SCREENS.mkdir(parents=True, exist_ok=True)
    (SCREENS / f"{name}.svg").write_text(app.export_screenshot(), encoding="utf-8")
    print(f"{name}.svg")


async def boot_menu() -> None:
    menu = boot.RescueApp()
    async with menu.run_test(size=CONSOLE) as pilot:
        await settle(pilot)
        menu.query_one(diagnose.DiagnoseView).show_report(REPORT)
        await settle(pilot)
        save(menu, "diagnose")
        for key, name in (("2", "disks"), ("4", "assistant")):
            await pilot.press(key)
            await settle(pilot)
            save(menu, name)
        ProposalStore().submit(REPAIR)
        await pilot.press("5")
        await settle(pilot)
        await pilot.press("enter")
        await settle(pilot)
        save(menu, "approve")


async def builder() -> None:
    app = BuilderApp()
    async with app.run_test(size=(104, 28)) as pilot:
        await settle(pilot)
        save(app, "builder")


def main() -> None:
    fake = FakeCommands()
    original = command.run_command
    manifest = ImageManifest("standard", "", ("codex", "opencode"), ("claude-code",), {})
    with pytest.MonkeyPatch.context() as patch, tempfile.TemporaryDirectory() as folder:
        patch.setenv("TERM", "linux")  # the look on the stick itself
        moved = {k: v for k, v in vars(paths).items() if isinstance(v, Path)}
        for module in list(sys.modules.values()):
            if not getattr(module, "__name__", "").startswith("rescuekit"):
                continue
            if getattr(module, "run_command", None) is original:
                patch.setattr(module, "run_command", fake)
            for name, value in moved.items():
                if isinstance(getattr(module, name, None), Path):
                    patch.setattr(module, name, Path(folder) / str(value).lstrip("/"))
        for module in (boot, assistant, launcher):
            patch.setattr(module, "load_manifest", lambda: manifest)
            patch.setattr(module, "free_memory", lambda: 8 * 1024**3)
        online = assistant.Connectivity.FULL
        for module in (boot, assistant):
            patch.setattr(module, "get_connectivity", lambda: online)
        patch.setattr(launcher, "find_binary", lambda spec: spec.id != "claude-code" and "/bin/x")
        patch.setattr(approval.smart, "read_smart", lambda _path: {})
        patch.setattr(approval, "backup_folder", lambda: (moved["BACKUP_DIR"], False))
        patch.setattr(boot, "datetime", Clock)
        patch.setattr("secrets.token_hex", lambda _size: "4f2a9c")
        paths.RUN_DIR.mkdir(parents=True)
        lockdown()
        asyncio.run(boot_menu())
        patch.delenv("TERM")
        asyncio.run(builder())


if __name__ == "__main__":
    main()
