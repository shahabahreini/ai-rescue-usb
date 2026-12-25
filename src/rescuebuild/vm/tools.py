# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""The container with tools for the VM tests."""

import subprocess
from collections.abc import Sequence
from pathlib import Path, PurePosixPath
from typing import IO

from rescuebuild.image.engine import EngineError, find_engine
from rescuebuild.project import load_defaults, model_cache, project_root


def run_tools(
    arguments: Sequence[str], options: Sequence[str] = (), stdin: IO[bytes] | None = None
) -> bytes:
    """Run a command in the tools container, building the container when needed."""
    engine, root, snapshot = find_engine(), project_root(), load_defaults().snapshot
    container, platform = root / "container", "--platform=linux/amd64"
    builder, tools = f"rescue-usb-builder:{snapshot}", f"rescue-usb-tools:{snapshot}"
    date = snapshot.replace("-", "/")

    def build(file: str, tag: str, argument: str) -> list[str]:
        argv = [engine, "build", "--quiet", platform, "--build-arg", argument, "--tag", tag]
        return [*argv, "--file", str(container / file), str(container)]

    steps = (
        build("builder.Dockerfile", builder, f"SNAPSHOT={date}"),
        build("tools.Dockerfile", tools, f"BUILDER={builder}"),
        [engine, "run", "--rm", platform, *options, tools, *arguments],
    )
    output = b""
    for step in steps:
        source = stdin if step is steps[-1] else subprocess.DEVNULL
        done = subprocess.run(
            step, stdin=source or subprocess.DEVNULL, capture_output=True, check=False
        )
        if done.returncode:
            raise EngineError(f"The test tools failed:\n{done.stderr.decode(errors='replace')}")
        output = done.stdout
    return output


def tools_file(name: str) -> Path:
    """A file from the tools container, copied to the cache once per snapshot."""
    copy = model_cache().parent / f"{load_defaults().snapshot}-{PurePosixPath(name).name}"
    if not copy.is_file():
        data = run_tools(["cat", name])
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.write_bytes(data)
    return copy
