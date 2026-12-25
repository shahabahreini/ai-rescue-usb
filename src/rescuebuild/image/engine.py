# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Running the builder container with Docker or Podman."""

import re
import shutil
import subprocess
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

LineHandler = Callable[[str], None]
_ESCAPES = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b[()][A-Z0-9]|[\x00-\x08\x0e-\x1f]")


class EngineError(RuntimeError):
    """The container engine is missing, not running, or a step in it failed."""


def find_engine() -> str:
    for name in ("docker", "podman"):
        path = shutil.which(name)
        if (
            path
            and subprocess.run([path, "info"], capture_output=True, check=False).returncode == 0
        ):
            return path
    raise EngineError("Docker or Podman must be running to build the image.")


class Process:
    """A running command whose output is read line by line, and that can be stopped."""

    def __init__(self) -> None:
        self._running: subprocess.Popen[str] | None = None
        self.cancelled = False

    def run(self, argv: Sequence[str], on_line: LineHandler) -> None:
        if self.cancelled:
            raise EngineError("The build was cancelled.")
        with subprocess.Popen(
            argv,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
        ) as process:
            self._running = process
            assert process.stdout is not None  # noqa: S101 - narrows the type for mypy
            for line in process.stdout:
                # A progress bar redraws its line, so it arrives as several short lines.
                if text := _ESCAPES.sub("", line).rstrip():
                    on_line(text)
        self._running = None
        if self.cancelled:
            raise EngineError("The build was cancelled.")
        if process.returncode:
            raise EngineError(f"A build step failed with exit code {process.returncode}.")

    def cancel(self) -> None:
        self.cancelled = True
        if self._running:
            self._running.terminate()


@contextmanager
def named_container(engine: str, name: str) -> Iterator[str]:
    """Remove the container afterwards, also when the build is cancelled."""
    try:
        yield name
    finally:
        subprocess.run([engine, "rm", "--force", name], capture_output=True, check=False)


def mount(source: Path | str, target: str, *, read_only: bool = False) -> str:
    kind = "bind" if isinstance(source, Path) else "volume"
    return f"--mount=type={kind},source={source},target={target}" + (
        ",readonly" if read_only else ""
    )
