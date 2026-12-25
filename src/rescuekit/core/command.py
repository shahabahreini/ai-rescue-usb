# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""The only module that starts processes. Argument lists only, always with a timeout."""

import os
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from rescuekit.core.errors import RescueError

SAFE_PATH = "/usr/local/sbin:/usr/local/bin:/usr/bin:/usr/sbin:/bin:/sbin"
DEFAULT_TIMEOUT = 30.0
_NOT_FOUND = 127
_TIMED_OUT = 124


@dataclass(frozen=True, slots=True)
class CommandResult:
    argv: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str

    @property
    def ok(self) -> bool:
        return self.returncode == 0

    @property
    def error_text(self) -> str:
        """The most useful single description of a failure."""
        return (self.stderr or self.stdout).strip() or f"exit code {self.returncode}"


class CommandError(RescueError):
    """A command that had to succeed did not."""

    def __init__(self, result: CommandResult) -> None:
        super().__init__(f"{result.argv[0]} failed: {result.error_text}")
        self.result = result


def clean_environment(extra: Mapping[str, str] | None = None) -> dict[str, str]:
    """A minimal environment, so nothing from the caller leaks into a child process."""
    env = {"PATH": SAFE_PATH, "LC_ALL": "C.UTF-8", "HOME": "/root"}
    if term := os.environ.get("TERM"):
        env["TERM"] = term
    env.update(extra or {})
    return env


def run_command(
    argv: Sequence[str],
    *,
    timeout: float = DEFAULT_TIMEOUT,
    check: bool = False,
    stdin: str | None = None,
    env: Mapping[str, str] | None = None,
) -> CommandResult:
    """Run a command and capture its output.

    A missing program or a timeout is reported as a failed result, not an exception,
    because a diagnosis must continue when one tool is unavailable.
    """
    if isinstance(argv, str) or not argv:
        raise ValueError("argv must be a non-empty list of strings")
    args = tuple(argv)
    try:
        done = subprocess.run(
            args,
            input=stdin,
            stdin=subprocess.DEVNULL if stdin is None else None,
            capture_output=True,
            timeout=timeout,
            check=False,
            encoding="utf-8",
            errors="replace",
            env=clean_environment(env),
        )
        result = CommandResult(args, done.returncode, done.stdout, done.stderr)
    except FileNotFoundError:
        result = CommandResult(args, _NOT_FOUND, "", f"{args[0]}: not installed")
    except subprocess.TimeoutExpired:
        result = CommandResult(args, _TIMED_OUT, "", f"timed out after {timeout:.0f} s")
    if check and not result.ok:
        raise CommandError(result)
    return result


def run_interactive(argv: Sequence[str], *, env: Mapping[str, str] | None = None) -> int:
    """Run a full-screen program such as nmtui on the current terminal."""
    try:
        return subprocess.run(tuple(argv), check=False, env=clean_environment(env)).returncode
    except FileNotFoundError:
        return _NOT_FOUND
