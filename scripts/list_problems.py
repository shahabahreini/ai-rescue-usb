# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Write docs/startup-problems.md from the catalogue. A test fails if it is out of date.

The website's page is made from the same names and messages, in scripts/build_site.py.
"""

from collections.abc import Iterable
from pathlib import Path
from urllib.parse import urlsplit

from rescuekit.playbooks import Playbook, Support, all_playbooks

TARGET = Path(__file__).parents[1] / "docs/startup-problems.md"
PAGE = "https://shahabahreini.github.io/ai-rescue-usb/startup-problems/"

# What a person reads, and what it means.
SUPPORT = {
    Support.TESTED: (
        "Repair proven",
        "At least one form was broken, repaired and started again in a virtual machine.",
    ),
    Support.ASSISTED: ("Repair not tested", "The stick explains it and has a repair to propose."),
    Support.DIAGNOSE: ("You repair it", "The stick explains it and tells you what to do."),
    Support.HANDOFF: ("Its own recovery", "The system's own recovery repairs it. You get the way."),
}
STAGES = {
    "firmware": "Firmware",
    "loader": "Boot loader",
    "kernel": "Kernel and initramfs",
    "services": "Services and login",
    "any": "Any stage",
}
# Common messages. A test checks that the stick's own search finds the problem from each one.
MESSAGES = (
    ("No bootable device found", "FW-01"),
    ("Verification failed: (0x1A) Security Violation", "FW-06"),
    ("grub rescue>", "ARCH-01"),
    ("error: file '/boot/grub/i386-pc/normal.mod' not found", "ARCH-01"),
    ("grub>", "RPM-01"),
    ("error: you need to load the kernel first", "ARCH-07"),
    ("Kernel panic - not syncing: VFS: Unable to mount root fs on unknown-block(0,0)", "GEN-01"),
    ("ALERT! UUID=... does not exist. Dropping to a shell!", "DEB-04"),
    ("dracut-initqueue timeout", "RPM-04"),
    ("You are in emergency mode", "LX-03"),
    ("A start job is running for /dev/disk/by-uuid/...", "LX-03"),
    ("No space left on device", "LX-14"),
    ("Black screen after an update", "LX-12"),
    ("BOOTMGR is missing", "WIN-02"),
    ("INACCESSIBLE_BOOT_DEVICE", "WIN-07"),
    ("Your PC needs to be repaired, 0xc000000e", "WIN-06"),
    ("Automatic Repair couldn't repair your PC", "WIN-10"),
    ("A folder with a question mark (Mac)", "MAC-01"),
    ("ChromeOS is missing or damaged", "CHR-01"),
)
_FIRST = ("Firmware and shared startup", "Every Linux")
_LAST = ("Windows", "macOS", "ChromeOS", "FreeBSD")


def grouped() -> list[tuple[str, list[Playbook]]]:
    """What every PC shares comes first, and systems that are only explained come last."""
    groups: dict[str, list[Playbook]] = {}
    for book in all_playbooks().values():
        groups.setdefault(book.group, []).append(book)

    def order(name: str) -> tuple[int, int | str]:
        if name in _FIRST:
            return 0, _FIRST.index(name)
        return (2, _LAST.index(name)) if name in _LAST else (1, name.lower())

    return [(name, groups[name]) for name in sorted(groups, key=order)]


def source_name(book: Playbook) -> str:
    return urlsplit(book.source).netloc.removeprefix("www.") or book.source


def was_read(book: Playbook) -> bool:
    return not book.source.startswith("http") or book.reviewed[:1].isdigit()


def _source(book: Playbook) -> str:
    name = source_name(book)
    link = f"[{name}]({book.source})" if book.source.startswith("http") else name
    return link if was_read(book) else f"{link} \\*"


def _table(head: str, rows: Iterable[str]) -> list[str]:
    return ["", head, "|" + " --- |" * (head.count("|") - 1), *rows]


def render() -> str:
    books = all_playbooks()
    lines = [
        "# Startup problems",
        "",
        "<!-- Made by scripts/list_problems.py from src/rescuekit/playbooks/. Do not edit. -->",
        "",
        f"The {len(books)} problems that the rescue stick knows. **[The website]({PAGE}) shows the "
        "repair for each one** and can search them. On the stick, press S on the page Diagnose and "
        "type what the PC shows.",
        "",
        "## What does the screen show?",
    ]
    lines += _table(
        "| Message | Most likely |",
        (f"| `{text}` | [{books[key].title}]({PAGE}#{key}) |" for text, key in MESSAGES),
    )
    lines += ["", "## How far the stick can help"]
    counts = {kind: sum(book.support is kind for book in books.values()) for kind in SUPPORT}
    lines += _table(
        "| | Meaning | Problems |",
        (f"| **{name}** | {text} | {counts[kind]} |" for kind, (name, text) in SUPPORT.items()),
    )
    lines += ["", "\\* The source could not be opened again when the entry was written."]
    for group, items in grouped():
        lines += ["", f"## {group}"]
        lines += _table(
            "| | Problem | Help | Source |",
            (
                f"| [{book.id}]({PAGE}#{book.id}) | {book.title} | {SUPPORT[book.support][0]} "
                f"| {_source(book)} |"
                for book in items
            ),
        )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    TARGET.write_text(render(), encoding="utf-8")
