# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""The catalogue of known startup problems: how to recognise each one, and what to do.

It is data, in the TOML files next to this one. To add a problem, add an entry to a file.
"""

import re
import tomllib
from dataclasses import dataclass
from enum import StrEnum
from functools import cache
from importlib import resources

from rescuekit.core.errors import RescueError

_WORD = re.compile(r"[a-z0-9_]{3,}")
_COMMON = {
    "the", "and", "not", "boot", "with", "for", "from", "after", "does", "system", "this", "that",
    "start", "starts", "error", "screen", "says", "computer", "can", "cannot", "linux", "when",
}  # fmt: skip
_MIN_SCORE = 2


class Support(StrEnum):
    """How much this tool does itself."""

    TESTED = "tested"  # found and repaired in the VM tests
    ASSISTED = "assisted"  # found or explained, with a repair that has not been tested
    DIAGNOSE = "diagnose"  # found or explained, and the repair is up to the person
    HANDOFF = "handoff"  # must be repaired with the system's own recovery


@dataclass(frozen=True, slots=True)
class Playbook:
    id: str
    group: str
    title: str
    stage: str
    support: Support
    fix: str
    care: str
    seen: tuple[str, ...]  # patterns for messages on the screen or in a log
    source: str
    reviewed: str  # when the source was read for this entry, or "not re-read"
    families: tuple[str, ...]

    def text(self) -> str:
        lines = [
            f"{self.id}  {self.title}",
            f"Stage: {self.stage}. Support: {self.support}.",
            f"\n{self.fix}",
            f"\nTake care: {self.care}" if self.care else "",
            f"\nSource: {self.source} (read: {self.reviewed})",
        ]
        return "\n".join(line for line in lines if line)


def _load(name: str, text: str) -> list[Playbook]:
    data = tomllib.loads(text)
    books = []
    for item in data["problem"]:
        books.append(
            Playbook(
                id=item["id"],
                group=data["group"],
                title=item["title"],
                stage=item["stage"],
                support=Support(item["support"]),
                fix=item["fix"].strip(),
                care=item.get("care", ""),
                seen=tuple(item.get("seen", ())),
                source=item["source"],
                reviewed=item["reviewed"],
                families=tuple(data.get("families", ())),
            )
        )
    if not books:
        raise ValueError(f"{name} is empty")
    return books


@cache
def all_playbooks() -> dict[str, Playbook]:
    folder = resources.files(__name__)
    files = sorted(
        (item for item in folder.iterdir() if item.name.endswith(".toml")),
        key=lambda item: item.name,
    )
    books = [book for file in files for book in _load(file.name, file.read_text(encoding="utf-8"))]
    return {book.id: book for book in books}


def get_playbook(name: str) -> Playbook:
    book = all_playbooks().get(name.strip().upper())
    if book is None:
        raise RescueError(f"There is no playbook '{name}'. `rescue read playbooks` lists them.")
    return book


def match_text(text: str, families: tuple[str, ...] = ()) -> list[Playbook]:
    """Playbooks whose messages appear in `text`, those for these systems first."""
    found = [
        book
        for book in all_playbooks().values()
        if any(re.search(pattern, text, re.I) for pattern in book.seen)
    ]
    # The same loaders and messages exist everywhere, so other families stay in the list.
    return sorted(
        found, key=lambda book: bool(book.families) and not set(book.families) & set(families)
    )


def search(text: str, families: tuple[str, ...] = (), limit: int = 8) -> list[Playbook]:
    """Exact messages first, then playbooks that share words with a description."""
    exact = match_text(text, families)
    words = set(_WORD.findall(text.lower())) - _COMMON

    def score(book: Playbook) -> int:
        # The title and the known messages say what a person sees. The repair text says less.
        visible = set(_WORD.findall(" ".join((book.title, *book.seen)).lower()))
        return 2 * len(words & visible) + len(words & set(_WORD.findall(book.fix.lower())))

    enough = min(_MIN_SCORE, 2 * len(words)) if words else _MIN_SCORE

    others = [
        book
        for book in all_playbooks().values()
        if book not in exact
        and score(book) >= enough
        and (not book.families or not families or set(book.families) & set(families))
    ]
    return [*exact, *sorted(others, key=score, reverse=True)][:limit]
