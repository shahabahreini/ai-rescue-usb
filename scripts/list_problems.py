# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Write docs/startup-problems.md from the catalogue. A test fails if it is out of date."""

from itertools import groupby
from pathlib import Path

from rescuekit.playbooks import Support, all_playbooks

TARGET = Path(__file__).parents[1] / "docs/startup-problems.md"
MEANING = {
    Support.TESTED: "at least one form was found and repaired in a virtual machine, "
    "and the system then started",
    Support.ASSISTED: "found or explained, with a repair that was not tested",
    Support.DIAGNOSE: "found or explained; you do the repair",
    Support.HANDOFF: "explained; the system's own recovery repairs it",
}


def render() -> str:
    books = list(all_playbooks().values())
    lines = [
        "# Startup problems",
        "",
        "Made from `src/rescuekit/playbooks/` by `scripts/list_problems.py`. Do not edit it here.",
        "",
        "| Support | Meaning | Problems |",
        "| --- | --- | --- |",
    ]
    for support, meaning in MEANING.items():
        count = sum(book.support is support for book in books)
        lines.append(f"| {support} | {meaning} | {count} |")
    lines += [
        "",
        '"Not re-read" means that the source could not be opened when the entry was written.',
    ]
    for group, items in groupby(books, key=lambda book: book.group):
        lines += [
            "",
            f"## {group}",
            "",
            "| | Problem | Support | Source |",
            "| --- | --- | --- | --- |",
        ]
        for book in items:
            source = f"[link]({book.source})" if book.source.startswith("http") else book.source
            source += "" if book.reviewed[:1].isdigit() else ", not re-read"
            lines.append(f"| {book.id} | {book.title} | {book.support} | {source} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    TARGET.write_text(render(), encoding="utf-8")
