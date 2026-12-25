# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Reading files of a broken system. A link in it can never lead outside of it."""

import errno
import os
from pathlib import Path, PurePosixPath

_MAX_LINKS = 40
_MAX_TEXT = 4 * 1024 * 1024


def inside(root: Path, name: str) -> Path:
    """`name` as the system at `root` would see it, following links the way it would."""
    pending = [part for part in reversed(PurePosixPath("/", name).parts) if part != "/"]
    done: list[str] = []
    links = 0
    while pending:
        part = pending.pop()
        if part == "..":
            if done:
                done.pop()
            continue
        here = root.joinpath(*done, part)
        if here.is_symlink():
            links += 1
            if links > _MAX_LINKS:
                raise OSError(errno.ELOOP, "Too many links", name)
            link = PurePosixPath(here.readlink())
            if link.is_absolute():
                done.clear()
            pending.extend(item for item in reversed(link.parts) if item != "/")
        else:
            done.append(part)
    return root.joinpath(*done)


def read_text(root: Path, name: str) -> str:
    """The text of a file, or nothing if there is no such file."""
    try:
        path = inside(root, name)
        if not path.is_file():
            return ""
        with path.open("rb") as file:
            return file.read(_MAX_TEXT).decode("utf-8", errors="replace")
    except OSError:
        return ""


def exists(root: Path, name: str) -> bool:
    try:
        return inside(root, name).exists()
    except OSError:
        return False


def find_any_case(root: Path, name: str) -> Path | None:
    """Windows ignores upper and lower case in names, but Linux does not."""
    here = root
    for part in PurePosixPath(name).parts:
        if (here / part).exists():
            here /= part
            continue
        try:
            with os.scandir(here) as entries:
                match = next((e.name for e in entries if e.name.lower() == part.lower()), None)
        except OSError:
            return None
        if match is None:
            return None
        here /= match
    return here
