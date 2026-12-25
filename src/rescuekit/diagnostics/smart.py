# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Disk health from smartctl."""

import json
from typing import Any

from rescuekit.core.command import run_command
from rescuekit.core.models import BlockDevice, Finding, Severity

_WORN_PERCENT = 90
_COUNTERS = {5: "reallocated", 197: "pending", 198: "uncorrectable"}


def read_smart(path: str) -> dict[str, Any]:
    # smartctl uses its exit code as a bit field, so only the JSON decides.
    result = run_command(["smartctl", "--json", "--all", path], timeout=45)
    try:
        data = json.loads(result.stdout)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def is_failing(data: dict[str, Any]) -> bool:
    nvme = data.get("nvme_smart_health_information_log") or {}
    passed = (data.get("smart_status") or {}).get("passed")
    return passed is False or bool(nvme.get("critical_warning"))


def bad_sectors(data: dict[str, Any]) -> dict[str, int]:
    table = (data.get("ata_smart_attributes") or {}).get("table") or []
    counters = {
        _COUNTERS[row["id"]]: int((row.get("raw") or {}).get("value") or 0)
        for row in table
        if row.get("id") in _COUNTERS
    }
    return {name: count for name, count in counters.items() if count}


def assess(device: BlockDevice, data: dict[str, Any]) -> Finding:
    name = f"{device.path} ({device.model or 'unknown model'})"
    if is_failing(data):
        return Finding(
            Severity.CRITICAL,
            f"{name} reports that it is failing",
            "Copy it with ddrescue to another disk before any repair or full scan.",
        )
    if bad := bad_sectors(data):
        listing = ", ".join(f"{count} {kind}" for kind, count in bad.items())
        return Finding(
            Severity.WARNING, f"{name} has bad sectors", f"{listing}. Back it up before a repair."
        )
    worn = (data.get("nvme_smart_health_information_log") or {}).get("percentage_used") or 0
    if worn >= _WORN_PERCENT:
        return Finding(
            Severity.WARNING, f"{name} is near the end of its rated life", f"{worn}% used"
        )
    if "smart_status" not in data:
        return Finding(Severity.INFO, f"{name} does not report its health")
    return Finding(Severity.OK, f"{name} reports good health")
