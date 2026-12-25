# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Recorded devices and a replacement for the command runner."""

import json
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest

from rescuekit.core import command
from rescuekit.core.command import CommandResult

Handler = Callable[[tuple[str, ...]], CommandResult | str | None]


def lsblk_json() -> str:
    """A PC with a Linux disk, a Windows disk, a RAID pair and the rescue stick."""

    def node(name: str, kind: str, size: int, **extra: Any) -> dict[str, Any]:
        base: dict[str, Any] = {
            "path": f"/dev/{name}", "name": name, "type": kind, "size": size, "ro": True,
            "fstype": None, "label": None, "uuid": None, "parttype": None,
            "mountpoints": [None], "model": None, "serial": None, "tran": None,
        }  # fmt: skip
        return base | extra

    gib = 1024**3
    esp = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"
    array = node("md0", "raid1", 90 * gib, fstype="ext4", label="ARRAY", uuid="ra-id")
    vault = node("mapper/rescue-sda3", "crypt", 40 * gib, fstype="ext4", label="HOME", uuid="cc")
    vault["name"] = "rescue-sda3"
    return json.dumps(
        {
            "blockdevices": [
                node("loop0", "loop", 900_000_000, fstype="squashfs"),
                node(
                    "sda", "disk", 500 * gib, model="Samsung SSD 870", serial="S5Y1NX0T9ABC",
                    children=[
                        node("sda1", "part", gib, fstype="vfat", parttype=esp, uuid="AAAA-1111"),
                        node("sda2", "part", 400 * gib, fstype="ext4", label="ROOT", uuid="bb"),
                        node("sda3", "part", 40 * gib, fstype="crypto_LUKS", children=[vault]),
                    ],
                ),
                node(
                    "nvme0n1", "disk", 250 * gib, model="WD Blue", serial="WD-9",
                    children=[node("nvme0n1p1", "part", 249 * gib, fstype="ntfs", label="WIN")],
                ),
                node("sdb", "disk", 91 * gib, serial="RAID0001",
                     children=[node("sdb1", "part", 90 * gib, fstype="linux_raid_member",
                                    children=[array])]),
                node("sdc", "disk", 91 * gib, serial="RAID0002",
                     children=[node("sdc1", "part", 90 * gib, fstype="linux_raid_member",
                                    children=[array])]),
                node(
                    "sdd", "disk", 16 * gib, model="Flash Drive", serial="STICK001", tran="usb",
                    fstype="iso9660", label="RESCUE_20261223",
                    children=[node("sdd1", "part", 2 * gib, fstype="iso9660",
                                   label="RESCUE_20261223")],
                ),
            ]
        }
    )  # fmt: skip


class FakeCommands:
    """Answers commands from a list of rules and remembers every call."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.stdin: list[str | None] = []
        self.rules: list[tuple[tuple[str, ...], Handler]] = []
        self.locked: dict[str, bool] = {}

    def on(self, *prefix: str, output: str = "", code: int = 0, handler: Handler | None = None):
        def answer(argv: tuple[str, ...]) -> CommandResult:
            return CommandResult(argv, code, output, "" if code == 0 else output or "failed")

        self.rules.insert(0, (prefix, handler or answer))

    def __call__(
        self,
        argv: Sequence[str],
        *,
        timeout: float = 30,
        check: bool = False,
        stdin: str | None = None,
        env: Any = None,
    ) -> CommandResult:
        args = tuple(argv)
        self.calls.append(args)
        self.stdin.append(stdin)
        result = self._answer(args)
        if check and not result.ok:
            raise command.CommandError(result)
        return result

    def _answer(self, args: tuple[str, ...]) -> CommandResult:
        for prefix, handler in self.rules:
            if args[: len(prefix)] == prefix:
                made = handler(args)
                if isinstance(made, CommandResult):
                    return made
                if isinstance(made, str):
                    return CommandResult(args, 0, made, "")
        if args[0] == "blockdev":
            if args[1] == "--getro":
                return CommandResult(args, 0, "1" if self.locked.get(args[2], True) else "0", "")
            self.locked[args[2]] = args[1] == "--setro"
            return CommandResult(args, 0, "", "")
        if args[0] == "lsblk":
            data = json.loads(lsblk_json())

            def update(node: dict[str, Any]) -> None:
                node["ro"] = self.locked.get(node["path"], True)
                for child in node.get("children", ()):
                    update(child)

            for item in data["blockdevices"]:
                update(item)
            return CommandResult(args, 0, json.dumps(data), "")
        if args[0] in {"findmnt", "mountpoint"}:
            return CommandResult(args, 1, "", "")
        return CommandResult(args, 0, "", "")

    def ran(self, *prefix: str) -> list[tuple[str, ...]]:
        return [call for call in self.calls if call[: len(prefix)] == prefix]


@pytest.fixture
def commands(monkeypatch: pytest.MonkeyPatch) -> FakeCommands:
    """Replace run_command everywhere it was imported."""
    import sys

    fake = FakeCommands()
    original = command.run_command
    for module in list(sys.modules.values()):
        if getattr(module, "__name__", "").startswith("rescuekit") and (
            getattr(module, "run_command", None) is original
        ):
            monkeypatch.setattr(module, "run_command", fake)
    return fake


@pytest.fixture
def run_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Move every runtime path of the live system into a temporary folder."""
    import sys

    from rescuekit.core import paths

    moved = {
        name: tmp_path / str(value).lstrip("/")
        for name, value in vars(paths).items()
        if isinstance(value, Path)
    }
    for module in list(sys.modules.values()):
        if not getattr(module, "__name__", "").startswith("rescuekit"):
            continue
        for name, value in moved.items():
            if isinstance(getattr(module, name, None), Path):
                monkeypatch.setattr(module, name, value)
    paths.RUN_DIR.mkdir(parents=True, exist_ok=True)
    return tmp_path
