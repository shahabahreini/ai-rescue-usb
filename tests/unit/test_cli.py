# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

import pytest

from rescuekit.cli import build_parser


@pytest.mark.parametrize(
    "arguments",
    [
        ["propose", "e2fsck", "-p", "/dev/sda2"],
        ["propose", "command", "--target", "/dev/sda2", "--", "e2fsck"],
    ],
)
def test_a_wrong_proposal_shows_the_right_form(arguments, capsys):
    with pytest.raises(SystemExit):
        build_parser().parse_args(arguments)
    assert "rescue propose command --target" in capsys.readouterr().err
