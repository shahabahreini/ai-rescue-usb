# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

import pytest
from textual.widgets import Button, Input, OptionList

from rescuebuild.config.schema import CUSTOM_MODEL, Use
from rescuebuild.config.store import load_build_config
from rescuebuild.tui.app import BuilderApp
from rescuebuild.tui.fields import Field


@pytest.fixture
def app():
    return BuilderApp()


async def test_starts_ready_to_build_with_the_standard_preset(app):
    async with app.run_test(size=(120, 36)) as pilot:
        await pilot.pause()
        assert app.config.preset == "standard"
        assert app.config.use is Use.PRIVATE
        assert not app.query_one("#build", Button).disabled


async def test_choosing_a_preset_changes_the_form(app):
    async with app.run_test(size=(120, 36)) as pilot:
        await pilot.press("enter", "down", "enter")
        await pilot.pause()
        assert app.config.preset == "minimal"
        assert app.config.agents == ()


async def test_the_offline_preset_shows_the_model_fields(app):
    async with app.run_test(size=(120, 36)) as pilot:
        await pilot.press("enter", "down", "down", "enter")
        await pilot.pause()
        assert app.config.model == "tmax-4b"
        assert app.query_one("#field-model_location", Field).display
        assert not app.query_one("#field-custom_model-source", Field).display


async def test_a_broken_rule_marks_the_step_and_stops_the_build(app):
    async with app.run_test(size=(120, 36)) as pilot:
        app.query_one("#field-timezone Input", Input).value = "Mars/Base"
        await pilot.pause()
        assert app.query_one("#build", Button).disabled
        assert app.query_one("#field-timezone").has_class("-invalid")
        prompt = app.query_one("#steps", OptionList).get_option("system").prompt
        assert "!" in str(prompt)


async def test_custom_model_fields_reach_the_config(app):
    async with app.run_test(size=(120, 36)) as pilot:
        app.config = app._with("model", CUSTOM_MODEL)
        app.show_config()
        await pilot.pause()
        app.query_one("#field-custom_model-license Input", Input).value = "MIT"
        await pilot.pause()
        assert app.config.custom_model.license == "MIT"


async def test_options_can_be_saved(app, tmp_path):
    path = tmp_path / "mine.toml"
    async with app.run_test(size=(120, 36)) as pilot:
        await pilot.press("ctrl+s")
        await pilot.pause()
        app.screen.query_one("#value", Input).value = str(path)
        await pilot.press("enter")
        await pilot.pause()
    assert load_build_config(path) == app.config


async def test_the_narrow_layout_keeps_the_summary_line(app):
    async with app.run_test(size=(80, 25)) as pilot:
        await pilot.pause()
        assert app.query_one("#brief").display
        assert not app.query_one("#summary").display
