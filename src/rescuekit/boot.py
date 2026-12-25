# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""What happens on tty1 after boot."""

import contextlib
import os
import traceback
from pathlib import Path

from rescuekit.core.paths import RUN_DIR
from rescuekit.plain_menu import run_plain_menu

_CRASH_LOG = RUN_DIR / "menu-crash.log"


def _hide_kernel_messages() -> None:
    """Kernel messages would be drawn over the menu. They stay in dmesg and the report."""
    with contextlib.suppress(OSError):
        Path("/proc/sys/kernel/printk").write_text("1 4 1 7", encoding="ascii")


def run_boot_flow() -> int:
    """Open the menu. If it fails, a plain one takes over, so the PC is never stuck."""
    _hide_kernel_messages()
    os.environ.setdefault("LANG", "C.UTF-8")
    try:
        from rescuekit.tui.app import run_rescue_app  # noqa: PLC0415 - may fail to import

        code = run_rescue_app()
        reason = f"it closed with code {code}" if code else ""
    except Exception as error:  # any failure must end in the plain menu
        RUN_DIR.mkdir(parents=True, exist_ok=True)
        _CRASH_LOG.write_text(traceback.format_exc(), encoding="utf-8")
        reason = f"{type(error).__name__}: {error}"
    if reason:
        run_plain_menu(reason)
    return 0
