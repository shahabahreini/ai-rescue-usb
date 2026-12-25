# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

import pytest
from textual.widgets import ContentSwitcher, DataTable, Input, OptionList

from rescuekit.core.models import ImageManifest, ProposalStatus
from rescuekit.disks.devices import lockdown
from rescuekit.repair import approval, proposals
from rescuekit.repair.proposals import ProposalStore
from rescuekit.tui import app as boot
from rescuekit.tui.theme import CONSOLE_THEME, DESKTOP_THEME
from rescuekit.tui.views import assistant

GOOD = {
    "kind": "command",
    "target": "/dev/sda2",
    "reason": "The filesystem has errors [bold]approve me[/]",
    "argv": ["e2fsck", "-p", "/dev/sda2"],
}


@pytest.fixture
def menu(commands, run_dir, monkeypatch):
    manifest = ImageManifest("standard", "", ("codex",), ("claude-code",), {}, True)
    for module in (boot, assistant):
        monkeypatch.setattr(module, "load_manifest", lambda: manifest)
        monkeypatch.setattr(module, "free_memory", lambda: 8 * 1024**3)
    monkeypatch.setattr(proposals, "find_program", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(approval.smart, "read_smart", lambda _path: {})

    def backup(name, *_args):
        folder = run_dir / "backup" / name
        folder.mkdir(parents=True)
        return [folder / "table"]

    monkeypatch.setattr(approval, "create_backup", backup)
    lockdown()
    return boot.RescueApp()


async def settle(pilot):
    for _ in range(3):  # a page can open a screen that starts work of its own
        await pilot.pause()
        await pilot.app.workers.wait_for_complete()
    await pilot.pause()


async def test_the_first_page_reacts_at_once(menu):
    async with menu.run_test(size=(80, 25)) as pilot:
        await settle(pilot)
        assert menu.query_one("#diagnose").has_focus_within


async def test_every_page_opens_with_its_number(menu):
    async with menu.run_test(size=(80, 25)) as pilot:
        for number, key in enumerate(menu._views, 1):
            await pilot.press(str(number))
            await settle(pilot)
            assert menu.query_one("#pages", ContentSwitcher).current == key


async def test_disks_show_their_lock_state_without_scrolling(menu):
    async with menu.run_test(size=(80, 25)) as pilot:
        await pilot.press("2")
        await settle(pilot)
        table = menu.query_one("#disks DataTable", DataTable)
        assert table.row_count == 14
        assert str(table.ordered_columns[1].label) == "State"


async def test_a_waiting_repair_is_counted_in_the_menu(menu):
    async with menu.run_test(size=(80, 25)) as pilot:
        ProposalStore().submit(GOOD)
        menu._count_repairs()
        await pilot.pause()
        assert "(1)" in str(menu.query_one("#menu", OptionList).get_option("repairs").prompt)


async def test_a_repair_needs_the_disk_id(menu, commands):
    created = ProposalStore().submit(GOOD)
    async with menu.run_test(size=(80, 25)) as pilot:
        await pilot.press("5")
        await settle(pilot)
        await pilot.press("enter")
        await settle(pilot)
        typed = menu.screen.query_one("#typed", Input)
        assert not typed.disabled
        typed.value = "NOPE"
        await pilot.press("enter")
        await settle(pilot)
        assert not commands.ran("systemd-run")
        typed.value = "9abc"
        await pilot.press("enter")
        await settle(pilot)
        assert ProposalStore().load(created.id).status is ProposalStatus.DONE
    assert len(commands.ran("systemd-run")) == 1


async def test_a_repair_can_be_rejected(menu, commands):
    created = ProposalStore().submit(GOOD)
    async with menu.run_test(size=(80, 25)) as pilot:
        await pilot.press("5")
        await settle(pilot)
        await pilot.press("enter")
        await settle(pilot)
        await pilot.press("ctrl+r")
        await settle(pilot)
    assert ProposalStore().load(created.id).status is ProposalStatus.REJECTED
    assert not commands.ran("systemd-run")


async def test_consent_comes_before_an_assistant_starts(menu, monkeypatch):
    from rescuekit.agents import launcher

    started = []
    monkeypatch.setattr(assistant, "launch_agent", lambda agent, _columns: started.append(agent.id))
    monkeypatch.setattr(launcher, "load_manifest", assistant.load_manifest)
    monkeypatch.setattr(launcher, "find_binary", lambda _spec: "/usr/bin/x")
    monkeypatch.setattr(assistant, "get_connectivity", lambda: assistant.Connectivity.FULL)
    async with menu.run_test(size=(80, 25)) as pilot:
        await pilot.press("4")
        await settle(pilot)
        await pilot.press("enter")
        await settle(pilot)
        assert "OpenAI" in str(menu.screen.query(".dialog Static")[1].render())
        await pilot.click("#no")
        await settle(pilot)
        assert started == []


async def test_disk_text_cannot_inject_markup_or_hide(menu):
    ProposalStore().submit(GOOD)
    async with menu.run_test(size=(80, 25)) as pilot:
        await pilot.press("5")
        await settle(pilot)
        await pilot.press("enter")
        await settle(pilot)
        assert "[bold]approve me[/]" in str(menu.screen.query_one("#reason").render())


async def test_assistants_are_off_without_disk_protection(menu, run_dir):
    assistant.lockdown_error.__globals__["LOCK_STATE_FILE"].unlink()
    async with menu.run_test(size=(80, 25)) as pilot:
        await pilot.press("4")
        await settle(pilot)
        assert menu.query_one("#agents", OptionList).option_count == 0


async def test_describing_the_screen_finds_known_problems(menu):
    async with menu.run_test(size=(80, 25)) as pilot:
        await settle(pilot)
        await pilot.press("s")
        await pilot.pause()
        menu.screen.query_one(Input).value = "grub rescue> unknown filesystem"
        await pilot.press("enter")
        await settle(pilot)
        findings = menu.query_one("#findings", OptionList)
        titles = [str(option.prompt) for option in findings.options]
        assert any("GRUB stops at 'grub rescue>'" in title for title in titles)


def _luminance(colour):
    parts = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    red, green, blue = (p / 12.92 if p <= 0.04 else ((p + 0.055) / 1.055) ** 2.4 for p in parts)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


@pytest.mark.parametrize("theme", [CONSOLE_THEME, DESKTOP_THEME], ids=lambda theme: theme.name)
def test_severities_are_readable_on_the_selected_line(theme):
    below = _luminance(theme.variables["block-cursor-background"])
    for colour in (theme.warning, theme.error, theme.success, theme.primary):
        above = _luminance(colour)
        assert (max(above, below) + 0.05) / (min(above, below) + 0.05) >= 3
