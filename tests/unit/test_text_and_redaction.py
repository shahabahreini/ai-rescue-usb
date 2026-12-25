# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

from rescuekit.core.models import DiagnosticReport, Finding, ReportSection, Severity
from rescuekit.core.text import human_size, show_command, visible
from rescuekit.diagnostics.redaction import Redactor, redact_report


def test_hidden_characters_become_visible():
    assert visible("a\x1b[2Jb") == r"a\x1b[2Jb"
    assert "\u202e" not in visible("abc\u202egpj")
    assert "\u200b" not in visible("a\u200bb")
    assert visible("a\nb") == r"a\nb"
    assert visible("a\nb", keep_newlines=True) == "a\nb"


def test_arguments_are_shown_with_clear_borders():
    assert show_command(("dd", "of=/dev/sda", "a b")) == "dd of=/dev/sda 'a b'"
    assert show_command(("rm", "")) == "rm ''"
    assert "\n" not in show_command(("echo", "ok\nrm -rf /"))


def test_sizes():
    assert human_size(500) == "500 B"
    assert human_size(5 * 1024**4) == "5.0 TiB"


def test_known_values_and_patterns_are_removed():
    redactor = Redactor.create(["S5Y1NX0T9ABC", ""], ["my-laptop", "anna"])
    text = redactor.text(
        "disk S5Y1NX0T9ABC on my-laptop\n"
        "Serial Number:    ZZ-UNKNOWN-1\n"
        "link/ether aa:bb:cc:dd:ee:ff\n"
        "/home/anna/file /home/bob/x C:\\Users\\Carl\\y mail a.b@example.org\n"
        "/dev/disk/by-id/ata-Samsung_S5Y1\n"
        "savannah stays"
    )
    for secret in ("S5Y1NX0T9ABC", "my-laptop", "ZZ-UNKNOWN", "aa:bb", "bob", "Carl", "example"):
        assert secret not in text
    assert "/home/anna" not in text
    assert "savannah stays" in text


def test_uuids_survive_because_repairs_need_them():
    uuid = "3e6be9de-8139-11d1-9106-a43f08d823a6"
    assert uuid in Redactor.create([], []).text(f"UUID={uuid} / ext4")


def test_findings_are_redacted_too():
    finding = Finding(Severity.OK, "disk SERIAL99", "SERIAL99")
    report = DiagnosticReport("now", (ReportSection("a", "A", "SERIAL99", (finding,)),))
    assert "SERIAL99" not in repr(redact_report(report, Redactor.create(["SERIAL99"], [])))
