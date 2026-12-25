# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""The build from a config file to a checked ISO, used by the TUI and the command line."""

import os
import re
import shutil
import tempfile
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from rescuebuild.config.rules import validate_build_config
from rescuebuild.config.schema import BuildConfig, ModelLocation, Use
from rescuebuild.config.sizes import GB, estimate_build_space
from rescuebuild.config.store import save_build_config
from rescuebuild.image.engine import EngineError, Process, find_engine, mount, named_container
from rescuebuild.models.catalogue import resolve_model
from rescuebuild.models.store import fetch_model, file_sha256
from rescuebuild.project import load_defaults, project_root


class Stage(StrEnum):
    CHECK = "check"
    MODEL = "model"
    BUILDER = "builder"
    PROFILE = "profile"
    PACKAGES = "packages"
    COMPRESS = "compress"
    ISO = "iso"
    VERIFY = "verify"


STAGE_TITLES = {
    Stage.CHECK: "Check options and disk space",
    Stage.MODEL: "Download and verify the model",
    Stage.BUILDER: "Prepare the build container",
    Stage.PROFILE: "Assemble the system profile",
    Stage.PACKAGES: "Install packages",
    Stage.COMPRESS: "Compress the system",
    Stage.ISO: "Write the ISO",
    Stage.VERIFY: "Check size and checksum",
}

# Text in the build output that shows a later stage has started.
_MARKERS = (
    ("::stage profile", Stage.PROFILE),
    ("Installing packages to", Stage.PACKAGES),
    ("Creating SquashFS image", Stage.COMPRESS),
    ("Creating ISO image", Stage.ISO),
)
_PERCENT = re.compile(r"\s(\d{1,3})%")
_UNFINISHED_BAR = re.compile(r"\[[#=|/\\ -]*\]\s+(\d+/\d+\s+)?\d{1,2}%")
_PACKAGE_STEP = re.compile(r"^\(\s*(\d+)/(\d+)\) installing")


class BuildError(RuntimeError):
    """A build that cannot start or whose result is not usable."""


@dataclass(frozen=True, slots=True)
class BuildEvents:
    """Callbacks for whoever shows the build."""

    stage: Callable[[Stage], None] = lambda _stage: None
    progress: Callable[[float], None] = lambda _fraction: None
    log: Callable[[str], None] = lambda _line: None


@dataclass(frozen=True, slots=True)
class BuildResult:
    iso: Path
    sha256: str
    size: int
    packages: Path


def check_iso_size(size: int, config: BuildConfig) -> None:
    limit = load_defaults().public_size_limit
    if config.use is Use.PUBLIC and size > limit:
        raise BuildError(
            f"The image has {size / GB:.2f} GB. A public image must stay below {limit / GB:.1f} GB."
        )


def check_config(config: BuildConfig, output: Path) -> None:
    if problems := validate_build_config(config):
        raise BuildError("\n".join(f"{item.field}: {item.message}" for item in problems))
    needed = estimate_build_space(config)
    free = shutil.disk_usage(output).free
    if free < needed:
        raise BuildError(
            f"About {needed / GB:.0f} GB of free disk space is needed, {free / GB:.0f} GB is free."
        )


class Build:
    """One build. `cancel()` may be called from another thread."""

    def __init__(
        self, config: BuildConfig, output: Path, events: BuildEvents | None = None
    ) -> None:
        self.config = config
        self.output = output.resolve()
        self.events = events or BuildEvents()
        self._process = Process()
        self._stage: Stage | None = None

    def cancel(self) -> None:
        self._process.cancel()

    def _enter(self, stage: Stage) -> None:
        if self._process.cancelled:
            raise EngineError("The build was cancelled.")
        if stage is not self._stage:
            self._stage = stage
            self.events.stage(stage)

    def _on_line(self, line: str) -> None:
        for marker, stage in _MARKERS:
            if marker in line:
                self._enter(stage)
        if step := _PACKAGE_STEP.match(line):
            self.events.progress(int(step[1]) / int(step[2]))
        elif self._stage in {Stage.COMPRESS, Stage.ISO} and (found := _PERCENT.search(line)):
            self.events.progress(min(int(found[1]), 100) / 100)
        if not _UNFINISHED_BAR.search(line):
            self.events.log(line)

    def _on_bytes(self, done: int, total: int) -> None:
        if self._process.cancelled:
            raise EngineError("The build was cancelled. The download continues next time.")
        if total:
            self.events.progress(done / total)

    def run(self) -> BuildResult:
        self._enter(Stage.CHECK)
        self.output.mkdir(parents=True, exist_ok=True)
        check_config(self.config, self.output)
        engine = find_engine()

        model_file: Path | None = None
        if model := resolve_model(self.config):
            self._enter(Stage.MODEL)
            self.events.log(f"{model.name}, {model.license}, {model.url}")
            fetched = fetch_model(model, self._on_bytes)
            if self.config.model_location is ModelLocation.IMAGE:
                model_file = fetched

        snapshot = self.config.snapshot or load_defaults().snapshot
        image = f"rescue-usb-builder:{snapshot}"
        root = project_root()
        self._enter(Stage.BUILDER)
        self._process.run(
            [
                engine, "build", "--platform=linux/amd64", "--tag", image,
                "--build-arg", f"SNAPSHOT={snapshot.replace('-', '/')}",
                "--file", str(root / "container/builder.Dockerfile"), str(root / "container"),
            ],
            self._on_line,
        )  # fmt: skip

        with tempfile.TemporaryDirectory(prefix=".build-", dir=self.output) as folder:
            staging = Path(folder)
            job, result = staging / "job", staging / "result"
            job.mkdir()
            result.mkdir()
            save_build_config(self.config, job / "config.toml")
            mounts = [
                mount(root, "/src", read_only=True),
                mount(job, "/job", read_only=True),
                mount(result, "/out"),
                mount("rescue-usb-work", "/work"),
                mount("rescue-usb-pkgcache", "/cache"),
            ]
            environment = {
                "SNAPSHOT": snapshot,
                "HOST_OWNER": f"{os.getuid()}:{os.getgid()}",
            }
            if model_file and model:
                mounts.append(mount(model_file, f"/model/{model.filename}", read_only=True))
                environment["MODEL_FILE"] = model.filename
            self._run_container(engine, image, mounts, environment)
            return self._finish(result, model_file)

    def _run_container(
        self, engine: str, image: str, mounts: list[str], environment: dict[str, str]
    ) -> None:
        with named_container(engine, f"rescue-usb-{uuid.uuid4().hex[:8]}") as name:
            # With a terminal, pacman and mksquashfs report progress instead of buffering it.
            argv = [engine, "run", "--tty", "--name", name, "--platform=linux/amd64"]
            argv += ["--privileged"]
            argv += [*mounts, *(f"--env={key}={value}" for key, value in environment.items())]
            self._process.run([*argv, image, "bash", "/src/container/build.sh"], self._on_line)

    def _finish(self, result: Path, model_file: Path | None) -> BuildResult:
        self._enter(Stage.VERIFY)
        isos = list(result.glob("*.iso"))
        if len(isos) != 1:
            raise BuildError("The build finished without an ISO file.")
        size = isos[0].stat().st_size
        if model_file and size <= model_file.stat().st_size:
            raise BuildError("The model is missing from the ISO.")
        check_iso_size(size, self.config)
        checksum = file_sha256(isos[0], self._on_bytes)
        final = self.output / isos[0].name
        packages = final.with_suffix(".packages.txt")
        isos[0].replace(final)
        (result / "pkglist.x86_64.txt").replace(packages)
        Path(f"{final}.sha256").write_text(f"{checksum}  {final.name}\n", encoding="utf-8")
        return BuildResult(final, checksum, size, packages)
