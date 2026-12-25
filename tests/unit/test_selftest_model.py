# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

import json
import urllib.request

import pytest

from rescuekit.selftest_model import fake_model


def ask(url, path, request):
    data = json.dumps(request).encode()
    with urllib.request.urlopen(urllib.request.Request(url + path, data), timeout=5) as response:
        return response.read().decode()


@pytest.mark.parametrize(
    ("path", "tool", "first", "second"),
    [
        (
            "/responses",
            {"name": "exec_command"},
            {"input": [{"type": "message"}]},
            {"input": [{"type": "function_call_output"}]},
        ),
        (
            "/chat/completions",
            {"function": {"name": "shell"}},
            {"messages": [{"role": "user"}]},
            {"messages": [{"role": "tool"}]},
        ),
    ],
)
def test_the_fake_model_asks_once_and_then_stops(path, tool, first, second):
    with fake_model("rescue read lsblk") as url:
        assert "rescue read lsblk" in ask(url, path, {**first, "tools": [tool]})
        answer = ask(url, path, {**second, "tools": [tool]})
    assert "done" in answer
    assert "rescue read" not in answer
