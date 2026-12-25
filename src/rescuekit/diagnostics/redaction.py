# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Removing identifying details before anything is shown to a cloud agent."""

import re
from collections.abc import Iterable
from dataclasses import dataclass, replace

from rescuekit.core.models import DiagnosticReport

_MAC = re.compile(r"\b[0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{2}){5}\b")
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
_HOME = re.compile(r"(/home/|/Users/|\\Users\\)([^/\\\s:'\"]+)")
_SERIAL_LINE = re.compile(
    r"^(\s*.*\b(?:serial(?: number)?|LU WWN Device Id|wwn)\s*[:=]\s*)(\S.*)$",
    re.IGNORECASE | re.MULTILINE,
)
_BY_ID = re.compile(r"(/dev/disk/by-id/)\S+")
_KEPT_HOMES = {"agent", "Public", "Default"}
_MIN_LENGTH = 4


@dataclass(frozen=True, slots=True)
class Redactor:
    """Replaces known values everywhere, and patterns such as MAC addresses."""

    serials: tuple[str, ...] = ()
    names: tuple[str, ...] = ()

    @classmethod
    def create(cls, serials: Iterable[str], names: Iterable[str]) -> Redactor:
        def usable(values: Iterable[str]) -> tuple[str, ...]:
            kept = {value.strip() for value in values if len(value.strip()) >= _MIN_LENGTH}
            return tuple(sorted(kept, key=lambda value: (-len(value), value)))

        return cls(usable(serials), usable(names))

    def text(self, text: str) -> str:
        for serial in self.serials:
            text = re.sub(re.escape(serial), "[serial]", text, flags=re.IGNORECASE)
        text = _SERIAL_LINE.sub(r"\1[serial]", text)
        text = _BY_ID.sub(r"\1[serial]", text)
        text = _MAC.sub("[mac]", text)
        text = _EMAIL.sub("[email]", text)
        text = _HOME.sub(self._home, text)
        for name in self.names:
            text = re.sub(rf"(?<![\w-]){re.escape(name)}(?![\w-])", "[name]", text)
        return text

    @staticmethod
    def _home(match: re.Match[str]) -> str:
        return match[0] if match[2] in _KEPT_HOMES else f"{match[1]}[user]"


def redact_report(report: DiagnosticReport, redactor: Redactor) -> DiagnosticReport:
    sections = tuple(
        replace(
            section,
            text=redactor.text(section.text),
            findings=tuple(
                replace(
                    finding,
                    title=redactor.text(finding.title),
                    detail=redactor.text(finding.detail),
                )
                for finding in section.findings
            ),
        )
        for section in report.sections
    )
    return replace(report, sections=sections)
