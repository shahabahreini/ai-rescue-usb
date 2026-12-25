# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Damage that has no name: files that an installed package should have, and half-done updates.

A power cut during an update leaves empty or missing files anywhere. The package database says
what must be there, so this finds faults that no list of known problems contains.
"""

import gzip
import re
from collections.abc import Iterable, Iterator
from pathlib import Path

from rescuekit.core.command import run_command
from rescuekit.core.models import Finding, warning
from rescuekit.systems.files import inside, read_text

# Only what a system needs to start. People delete manuals and translations on purpose.
_WATCHED = re.compile(
    r"^(usr/)?(bin|sbin|lib|lib64)/(?!python|locale|debug|firmware|games)(?!.*README)"
)
_EMPTY_MD5 = "d41d8cd98f00b204e9800998ecf8427e"
_EMPTY_APK = "Q12jmj7l5rSw0yVb/vlWAYkK/YBwk="
_SHOWN = 8
_HALF = re.compile(r"^Status: \S+ \S+ (half-\w+|unpacked|triggers-\w+)$", re.M)
_LOGS = (
    "var/log/pacman.log", "var/log/dpkg.log", "var/log/dnf5.log", "var/log/dnf.rpm.log",
    "var/log/zypp/history", "var/log/emerge.log",
)  # fmt: skip
_CHANGE = re.compile(
    r"\b(installed|upgraded|removed|downgraded|upgrade|install|remove|Installed|Upgraded|Erase"
    r"|Upgrade|Removed|::: completed)\b"
)
_RECENT = 25

Expected = tuple[str, str, bool]  # package, path, and whether it must have content


def _pacman(root: Path) -> Iterator[Expected]:
    for path in inside(root, "var/lib/pacman/local").glob("*/mtree"):
        package = path.parent.name.rsplit("-", 2)[0]
        try:
            text = gzip.decompress(path.read_bytes()).decode("utf-8", errors="replace")
        except OSError, EOFError, ValueError:
            continue
        for line in text.splitlines():
            if line.startswith("./") and "size=" in line and "type=link" not in line:
                name = line.split(" ", 1)[0][2:]
                name = re.sub(r"\\(\d{3})", lambda code: chr(int(code[1], 8)), name)
                yield package, name, " size=0" not in line


def _dpkg(root: Path) -> Iterator[Expected]:
    diverted = set(read_text(root, "var/lib/dpkg/diversions").splitlines())
    for path in inside(root, "var/lib/dpkg/info").glob("*.md5sums"):
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            checksum, _, name = line.partition("  ")
            if name and f"/{name}" not in diverted:
                yield path.stem.split(":")[0], name, checksum != _EMPTY_MD5


def _apk(root: Path) -> Iterator[Expected]:
    text = read_text(root, "lib/apk/db/installed") or read_text(root, "usr/lib/apk/db/installed")
    package = folder = name = ""
    for line in text.splitlines():
        key, _, value = line.partition(":")
        if key == "P":
            package = value
        elif key == "F":
            folder = value
        elif key == "R":
            name = f"{folder}/{value}"
        elif key == "Z" and name:
            yield package, name, value != _EMPTY_APK
            name = ""


def _rpm(root: Path) -> Iterator[Expected]:
    if not any(inside(root, name).is_dir() for name in ("usr/lib/sysimage/rpm", "var/lib/rpm")):
        return
    # %{FILEMODES:perms} starts with '-' for a normal file.
    form = "[%{=NAME}\\t%{FILEMODES:perms}\\t%{FILESIZES}\\t%{FILEFLAGS:fflags}\\t%{FILENAMES}\\n]"
    argv = ["rpm", "--root", str(root), "--query", "--all", "--queryformat", form]
    for line in run_command(argv, timeout=180).stdout.splitlines():
        fields = line.split("\t")
        if len(fields) == 5 and fields[1].startswith("-") and not set("gd") & set(fields[3]):  # noqa: PLR2004
            yield fields[0], fields[4].lstrip("/"), fields[2] != "0"


def damaged_files(root: Path) -> dict[str, list[str]]:
    """Missing and empty files for each package, as far as startup needs them."""
    damaged: dict[str, list[str]] = {}
    for source in (_pacman, _dpkg, _apk, _rpm):
        for package, name, has_content in source(root):
            if not _WATCHED.match(name):
                continue
            path = inside(root, name)
            try:
                size = path.lstat().st_size
            except OSError:
                damaged.setdefault(package, []).append(f"/{name} is missing")
                continue
            if has_content and not size:
                damaged.setdefault(package, []).append(f"/{name} is empty")
    return damaged


def check_packages(root: Path, where: str) -> list[Finding]:
    findings = []
    damaged = damaged_files(root)
    if damaged:
        files = [name for names in damaged.values() for name in names]
        packages = ", ".join(sorted(damaged)[:_SHOWN])
        more = f" and {len(files) - _SHOWN} more" if len(files) > _SHOWN else ""
        title = f"{len(files)} system files on {where} are missing or empty"
        detail = f"Reinstall: {packages}. Files: {'; '.join(files[:_SHOWN])}{more}"
        findings.append(warning(title, detail, "LX-11"))
    status = read_text(root, "var/lib/dpkg/status")
    if half := _HALF.findall(status):
        title = f"A package update on {where} was interrupted"
        detail = f"{len(half)} packages are half installed. Finish with: dpkg --configure --pending"
        findings.append(warning(title, detail, "LX-10"))
    if inside(root, "var/lib/pacman/db.lck").exists():
        title = f"A package update on {where} was interrupted"
        detail = "/var/lib/pacman/db.lck still exists. Install the affected packages again."
        findings.append(warning(title, detail, "LX-10"))
    return findings


def recent_changes(root: Path) -> list[str]:
    """The last package changes. What changed last is the best clue to an unknown fault."""
    lines: list[str] = []
    for name in _LOGS:
        found = [line for line in read_text(root, name).splitlines() if _CHANGE.search(line)]
        lines += found[-_RECENT:]
    return lines[-_RECENT:]


def describe_damage(root: Path) -> str:
    """Everything that is missing, for `rescue read packages`."""
    damaged = damaged_files(root)
    lines: Iterable[str] = (
        f"{package}: {name}" for package in sorted(damaged) for name in damaged[package]
    )
    return "\n".join(lines) or "No missing or empty system files."
