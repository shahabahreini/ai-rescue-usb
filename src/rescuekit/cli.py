# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Command line of the live system. `rescue init` is the normal entry point."""

import argparse
import json
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any, NoReturn

from rescuekit import __version__
from rescuekit.core.errors import RescueError


def _need_root() -> None:
    if os.geteuid() != 0:
        raise RescueError("Only the operator (root) can do this.")


def _init(_args: argparse.Namespace) -> int:
    _need_root()
    from rescuekit.boot import run_boot_flow

    return run_boot_flow()


def _lockdown(_args: argparse.Namespace) -> int:
    _need_root()
    from rescuekit.disks.devices import lockdown, lockdown_error

    if lockdown():
        return 0
    print(lockdown_error(), file=sys.stderr)
    return 1


def _broker(_args: argparse.Namespace) -> int:
    _need_root()
    from rescuekit.broker.server import serve

    serve()
    return 0


def _read(args: argparse.Namespace) -> int:
    from rescuekit.broker.client import send_request

    if not args.operation or args.operation == "help":
        print(send_request({"action": "operations"}))
        return 0
    argument = " ".join(args.argument)
    if args.operation == "status":
        print(send_request({"action": "status", "id": argument}))
        return 0
    names = {"ls": "path", "cat": "path", "tail": "path", "journal": "priority"}
    names |= {"playbook": "id", "playbooks": "text"}
    values = {names.get(args.operation, "device"): argument} if argument else {}
    print(send_request({"action": "read", "operation": args.operation, "args": values}))
    return 0


def _propose(args: argparse.Namespace) -> int:
    from rescuekit.broker.client import send_request

    proposal: dict[str, Any] = {
        "kind": args.kind,
        "target": args.target,
        "reason": args.reason,
        "mounts": args.mount,
        "devices": args.device,
    }
    if args.kind == "write-file":
        proposal["file_path"] = args.path
        proposal["file_content"] = Path(args.content_from).read_text(encoding="utf-8")
    else:
        proposal["argv"] = args.command
        proposal["network"] = args.network
    print(send_request({"action": "propose", "proposal": proposal}))
    return 0


def _pending(args: argparse.Namespace) -> int:
    _need_root()
    from rescuekit.repair.proposals import ProposalStore

    pending = ProposalStore().pending()
    if args.count:
        print(len(pending))
    else:
        for record in pending:
            print(f"{record.proposal.id}  {record.proposal.target}  {record.proposal.kind}")
    return 0


def _approve(_args: argparse.Namespace) -> int:
    _need_root()
    from rescuekit.tui.app import run_approval_app

    return run_approval_app()


def _diagnose(args: argparse.Namespace) -> int:
    _need_root()
    from rescuekit.diagnostics.report import collect_report, save_symptom, write_report

    if args.seen is not None:
        save_symptom(args.seen)
    report = collect_report()
    write_report(report)
    if not args.quiet:
        for finding in report.findings:
            book = f" ({finding.playbook})" if finding.playbook else ""
            print(f"[{finding.severity}] {finding.title}{book}\n    {finding.detail}".rstrip())
    return 0


def _agent(args: argparse.Namespace) -> int:
    _need_root()
    from rescuekit.agents.launcher import exec_agent

    exec_agent(args.agent, login=args.login)
    return 0


def _selftest(_args: argparse.Namespace) -> int:
    _need_root()
    from rescuekit.selftest import run_selftest

    result = run_selftest()
    print(json.dumps(result))
    return 0 if result["passed"] else 1


PROPOSE_EXAMPLES = """\
Correct forms:
  rescue propose command --target /dev/sda2 --reason "WHY" -- e2fsck -p /dev/sda2
  rescue propose chroot --target /dev/sda2 --reason "WHY" -- mkinitcpio -P
  rescue propose write-file --target /dev/sda2 --path /etc/fstab --content-from drafts/fstab \\
      --reason "WHY"
"""


class CommandParser(argparse.ArgumentParser):
    """Shows the correct forms after a mistake, so an assistant can fix its next try."""

    def error(self, message: str) -> NoReturn:
        help_text = PROPOSE_EXAMPLES if "propose" in self.prog else self.format_usage()
        self.exit(2, f"{self.prog}: {message}\n{help_text}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rescue", description="AI rescue USB")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="name", required=True, parser_class=CommandParser)

    def add(name: str, run: Callable[[argparse.Namespace], int], text: str) -> Any:
        command = commands.add_parser(name, help=text, description=text)
        command.set_defaults(run=run)
        return command

    add("init", _init, "Start the rescue menu")
    add("lockdown", _lockdown, "Set every disk read-only and verify it")
    add("broker", _broker, "Serve agent requests (started by systemd)")
    read = add(
        "read", _read, "Read from the broken computer. Without arguments, list what is available"
    )
    read.add_argument("operation", nargs="?")
    read.add_argument("argument", nargs="*")

    propose = add("propose", _propose, "Ask the operator to approve a repair")
    kinds = propose.add_subparsers(dest="kind", required=True, parser_class=CommandParser)
    for kind, text in (
        ("command", "Run a program from the rescue system on a device"),
        ("chroot", "Run a program inside the broken system"),
        ("write-file", "Replace one file on the broken system"),
    ):
        sub = kinds.add_parser(kind, help=text, description=text)
        sub.add_argument("--target", required=True, help="device to change, such as /dev/sda2")
        sub.add_argument("--reason", required=True, help="what is wrong and why this fixes it")
        sub.add_argument("--device", action="append", default=[], help="another device it opens")
        sub.add_argument("--mount", action="append", default=[], metavar="DEVICE=PATH")
        if kind == "write-file":
            sub.add_argument("--path", required=True, help="file on the target, such as /etc/fstab")
            sub.add_argument(
                "--content-from", required=True, help="local file with the new content"
            )
        else:
            sub.add_argument("--network", action="store_true", help="to install packages (chroot)")
            sub.add_argument("command", nargs="+", metavar="-- COMMAND")

    pending = add("pending", _pending, "List repairs that wait for approval")
    pending.add_argument("--count", action="store_true")
    add("approve", _approve, "Review and approve repairs")
    diagnose = add("diagnose", _diagnose, "Write the diagnostic report")
    diagnose.add_argument("--quiet", action="store_true")
    diagnose.add_argument("--seen", metavar="TEXT", help="what the screen shows when it fails")
    agent = add("agent", _agent, "Run one agent as the unprivileged user")
    agent.add_argument("agent")
    agent.add_argument("--login", action="store_true")
    add("selftest", _selftest, "Check this image (used by the VM tests)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.run(args))
    except RescueError as error:
        print(f"rescue: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


def run() -> None:
    """Entry point of the zipapp, which ignores return values."""
    sys.exit(main())


if __name__ == "__main__":
    sys.exit(main())
