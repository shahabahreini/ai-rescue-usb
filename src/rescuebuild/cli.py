# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Command line of the builder. Without a command it opens the TUI."""

import argparse
import signal
import sys
import time
from pathlib import Path

from rescuebuild.config.presets import PRESETS, load_preset
from rescuebuild.config.rules import validate_build_config
from rescuebuild.config.schema import BuildConfig, Output
from rescuebuild.config.sizes import GB, estimate_iso_size, smallest_stick
from rescuebuild.config.store import ConfigError, load_build_config
from rescuebuild.image.engine import EngineError
from rescuebuild.image.pipeline import STAGE_TITLES, Build, BuildError, BuildEvents, Stage
from rescuebuild.models.store import ModelError
from rescuebuild.project import project_root


def _load(args: argparse.Namespace) -> BuildConfig:
    if args.config:
        return load_build_config(args.config)
    return load_preset(args.preset)


def _build(args: argparse.Namespace) -> int:
    config = _load(args)
    started = time.monotonic()

    def show_stage(stage: Stage) -> None:
        print(f"[{time.monotonic() - started:5.0f}s] {STAGE_TITLES[stage]}", flush=True)

    log = print if args.verbose else (lambda _line: None)
    tail: list[str] = []

    def keep(line: str) -> None:
        tail.append(line)
        del tail[:-25]
        log(line)

    try:
        result = Build(config, args.output, BuildEvents(stage=show_stage, log=keep)).run()
    except EngineError:
        if not args.verbose:
            print("\n".join(tail), file=sys.stderr)
        raise
    print(f"{result.iso}\n{result.size / GB:.2f} GB\nsha256 {result.sha256}")
    if config.output is Output.USB:
        print("Write it to a stick with: rescue-build")
    return 0


def _check(args: argparse.Namespace) -> int:
    config = _load(args)
    problems = validate_build_config(config)
    for problem in problems:
        print(f"{problem.field}: {problem.message}", file=sys.stderr)
    size = estimate_iso_size(config) / GB
    print(f"About {size:.2f} GB, needs a stick of {smallest_stick(config)} GB or more")
    return 1 if problems else 0


def _test(args: argparse.Namespace) -> int:
    from rescuebuild.vm.runner import run_vm_tests

    return run_vm_tests(args.iso, firmware=args.firmware, suite=args.suite, keep=args.keep)


def _run(args: argparse.Namespace) -> int:
    from rescuebuild.vm.runner import run_in_window

    return run_in_window(args.iso, args.firmware)


def _tui(_args: argparse.Namespace) -> int:
    from rescuebuild.tui.app import BuilderApp

    BuilderApp().run()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rescue-build", description="Build a rescue USB image")
    parser.set_defaults(run=_tui)
    commands = parser.add_subparsers()
    for name, run, text in (
        ("build", _build, "Build an ISO without questions"),
        ("check", _check, "Check a config and show the estimated size"),
    ):
        command = commands.add_parser(name, help=text, description=text)
        command.set_defaults(run=run)
        source = command.add_mutually_exclusive_group(required=True)
        source.add_argument("--config", type=Path, help="TOML file saved by the wizard")
        source.add_argument("--preset", choices=[p.key for p in PRESETS if p.key != "custom"])
        if name == "build":
            command.add_argument("--output", type=Path, default=project_root() / "out")
            command.add_argument("--verbose", action="store_true", help="show the full build log")
    window = commands.add_parser("run", help="Try an ISO in a virtual machine window")
    window.set_defaults(run=_run)
    window.add_argument("iso", type=Path)
    window.add_argument("--firmware", choices=["uefi", "bios"], default="uefi")
    test = commands.add_parser("test", help="Boot an ISO in virtual machines and check it")
    test.set_defaults(run=_test)
    test.add_argument("iso", type=Path)
    test.add_argument("--firmware", choices=["uefi", "bios", "both"], default="both")
    test.add_argument(
        "--suite",
        choices=["boot", "disks", "stick", "offline", "grub", "systems", "all"],
        default="all",
    )
    test.add_argument("--keep", action="store_true", help="keep the test disks and logs")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    # Leave through the usual cleanup, which removes the build container.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    try:
        return int(args.run(args))
    except (BuildError, ConfigError, EngineError, ModelError) as error:
        print(f"rescue-build: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
