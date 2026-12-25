# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Building and storing the diagnostic report."""

from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any

from rescuekit.core.command import run_command
from rescuekit.core.jsonio import read_json, write_json
from rescuekit.core.models import DiagnosticReport, Finding, ReportSection, Severity
from rescuekit.core.paths import REPORT_FILE, SHARED_REPORT_FILE, SYMPTOM_FILE, TARGET_ROOT
from rescuekit.diagnostics.collectors import COLLECTORS, run_collector
from rescuekit.diagnostics.redaction import Redactor, redact_report
from rescuekit.disks.devices import list_block_devices
from rescuekit.systems.selection import select_only_system

_FIRST_USER_ID = 1000
_NOBODY = 65534
_MAX_SYMPTOM = 2000


def _read_target(name: str) -> str:
    try:
        return (TARGET_ROOT / name).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _target_names() -> list[str]:
    """Host and user names of the broken system, so they can be removed from output."""
    names = [_read_target("etc/hostname").strip()]
    for line in _read_target("etc/passwd").splitlines():
        match line.split(":"):
            case [user, _, uid, _, full_name, *_] if uid.isdigit():
                if _FIRST_USER_ID <= int(uid) < _NOBODY:
                    names += [user, full_name.split(",")[0]]
    return names


def current_redactor() -> Redactor:
    serials = [device.serial for device in list_block_devices()]
    for key in ("system-serial-number", "baseboard-serial-number", "system-uuid"):
        result = run_command(["dmidecode", "-s", key])
        if result.ok:
            serials.append(result.stdout.strip())
    placeholders = {"Not Specified", "None", "Default string", "To be filled by O.E.M."}
    return Redactor.create((item for item in serials if item not in placeholders), _target_names())


def collect_report(progress: Callable[[str], None] = lambda _key: None) -> DiagnosticReport:
    # Just after a repair, udev may not know yet what is on the disks.
    run_command(["udevadm", "settle", "--timeout=20"])
    sections = []
    for key in COLLECTORS:
        progress(key)
        sections.append(run_collector(key))
        if key == "systems":
            select_only_system()
    return DiagnosticReport(datetime.now(UTC).isoformat(timespec="seconds"), tuple(sections))


def save_symptom(text: str) -> None:
    """What the person saw. The next report looks for known problems that fit."""
    SYMPTOM_FILE.parent.mkdir(parents=True, exist_ok=True)
    SYMPTOM_FILE.write_text(text.strip()[:_MAX_SYMPTOM], encoding="utf-8")


def write_report(report: DiagnosticReport) -> None:
    """Store the full report for root, and a redacted copy that agents can read."""
    write_json(REPORT_FILE, asdict(report), mode=0o600)
    write_json(SHARED_REPORT_FILE, asdict(redact_report(report, current_redactor())), mode=0o644)


def parse_report(data: dict[str, Any]) -> DiagnosticReport:
    sections = tuple(
        ReportSection(
            item["key"],
            item["title"],
            item["text"],
            tuple(
                Finding(
                    Severity(finding["severity"]),
                    finding["title"],
                    finding["detail"],
                    finding.get("playbook", ""),
                    finding.get("device", ""),
                )
                for finding in item["findings"]
            ),
        )
        for item in data["sections"]
    )
    return DiagnosticReport(data["created"], sections)


def load_report() -> DiagnosticReport | None:
    try:
        return parse_report(read_json(REPORT_FILE))
    except OSError, ValueError, KeyError:
        return None
