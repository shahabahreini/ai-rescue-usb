# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""How far the last startup of the installed system got, from its own log."""

import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from rescuekit.core.command import run_command
from rescuekit.core.models import Finding, Severity
from rescuekit.playbooks import match_text
from rescuekit.systems.files import inside, read_text

# In the order a PC goes through them.
STAGES = {
    "firmware": "The firmware finds no system to start",
    "loader": "The boot loader starts but cannot load the kernel",
    "kernel": "The kernel or its initramfs stops before the system disk is opened",
    "services": "The system disk is opened, but the system does not come up",
    "desktop": "The system runs, but the screen or the login does not work",
}
_LINES = 3000
_KEPT = 40
_UP = re.compile(r"Startup finished in|Reached target (?:multi-user|graphical)|login:")
_EMERGENCY = re.compile(r"emergency mode|rescue mode|Emergency Shell|emergency\.target", re.I)
_FAILED = re.compile(r"Failed to (?:start|mount)|Dependency failed|panic|Timed out waiting", re.I)


@dataclass(frozen=True, slots=True)
class LastStart:
    when: str
    stage: str  # empty when it came up
    lines: tuple[str, ...]  # the ones that matter


def _journal_lines(root: Path) -> list[tuple[int, str]]:
    folder = inside(root, "var/log/journal")
    if not folder.is_dir():
        return []
    argv = ["journalctl", "-D", str(folder), "-b", "-0", "-n", str(_LINES), "-o", "json"]
    argv += ["--output-fields=MESSAGE,PRIORITY", "--no-pager"]
    lines = []
    for raw in run_command(argv, timeout=60).stdout.splitlines():
        try:
            item = json.loads(raw)
        except ValueError:
            continue
        message = item.get("MESSAGE")
        if isinstance(message, str):
            lines.append((int(item.get("__REALTIME_TIMESTAMP", 0)), message))
    return lines


def last_start(root: Path) -> LastStart | None:
    lines = _journal_lines(root)
    if not lines:
        text = read_text(root, "var/log/boot.log") or read_text(root, "var/log/messages")
        lines = [(0, line) for line in text.splitlines()[-_LINES:]]
    if not lines:
        return None
    stamp = lines[-1][0]
    when = datetime.fromtimestamp(stamp / 1_000_000, UTC).isoformat(" ", "minutes") if stamp else ""
    up = any(_UP.search(text) for _, text in lines)
    stuck = any(_EMERGENCY.search(text) for _, text in lines)
    problems = [text for _, text in lines if _FAILED.search(text) or _EMERGENCY.search(text)]
    stage = "services" if stuck or not up else ""
    return LastStart(when, stage, tuple(dict.fromkeys(problems))[-_KEPT:])


def check_last_start(root: Path, where: str) -> tuple[str, list[Finding]]:
    """The text for the report, and what the log says about known faults."""
    last = last_start(root)
    if last is None:
        text = "It has no log. It may never have come far enough to write one, or it keeps none."
        return text, []
    text = f"Last start in the log: {last.when or 'unknown time'}. "
    text += STAGES["services"] if last.stage else "It came up normally."
    text += " A later start that failed earlier leaves no trace here."
    findings = []
    if last.stage and last.lines:
        title = f"The last logged start of {where} failed"
        books = match_text("\n".join(last.lines))
        playbook = books[0].id if books else "LX-12"
        detail = "; ".join(last.lines[-3:])
        findings.append(Finding(Severity.WARNING, title, detail, playbook))
    return "\n  ".join([text, *last.lines[-10:]]), findings
