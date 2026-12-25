# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Exceptions that carry a message meant for the person at the keyboard."""


class RescueError(Exception):
    """An expected failure. The message is shown to the user as is."""


class RefusedError(RescueError):
    """A request that the safety rules do not allow."""
