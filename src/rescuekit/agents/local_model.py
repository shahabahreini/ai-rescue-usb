# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""The offline assistant: finding the model on the stick and serving it on localhost."""

import hashlib
import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from rescuekit.agents.launcher import free_memory
from rescuekit.core.command import run_command
from rescuekit.core.errors import RescueError
from rescuekit.core.manifest import load_manifest
from rescuekit.core.paths import ISO_ROOT, MODEL_USER, STICK_ROOT
from rescuekit.disks.devices import find_boot_device, list_block_devices
from rescuekit.disks.mounts import is_mounted, mount_read_only

MODEL_LABEL = "RESCUE-MODEL"
_UNIT = "rescue-model"
_PORT = 8080
SERVER_URL = f"http://127.0.0.1:{_PORT}"
_CONTEXT = 8192
_OVERHEAD = 1_500_000_000  # context memory, runtime and room for the system itself
_START_TIMEOUT = 300


def _candidates(filename: str) -> list[Path]:
    return [
        ISO_ROOT / "rescue/models" / filename,
        STICK_ROOT / "rescue/models" / filename,
        STICK_ROOT / filename,
    ]


def find_model() -> Path:
    """Find the model file. Archiso releases the stick after copying itself to RAM, so it
    may have to be mounted again, read-only."""
    details = load_manifest().model
    if not details:
        raise RescueError("This image has no local model.")
    filename = str(details["filename"])

    def present() -> Path | None:
        return next((path for path in _candidates(filename) if path.is_file()), None)

    if found := present():
        return found
    devices = list_block_devices()
    boot = find_boot_device(devices)
    on_stick = [d for d in devices if boot and (d.path == boot.path or boot.path in d.parents)]
    usable = [d for d in on_stick if d.fstype == "iso9660" or d.label == MODEL_LABEL]
    # An ISO on a stick shows on the disk and on its first partition. The partition is preferred.
    for device in sorted(usable, key=lambda d: (d.label != MODEL_LABEL, d.kind != "part")):
        if is_mounted(STICK_ROOT):
            run_command(["umount", str(STICK_ROOT)], check=True)
        try:
            mount_read_only(device, STICK_ROOT)
        except RescueError:
            continue
        if found := present():
            return found
    raise RescueError("The model was not found. Plug the rescue stick back in.")


def verify_model_file(
    path: Path, progress: Callable[[int, int], None] = lambda _done, _total: None
) -> None:
    expected = str(load_manifest().model["sha256"])
    digest = hashlib.sha256()
    total, done = path.stat().st_size, 0
    with path.open("rb") as file:
        while chunk := file.read(4 * 1024 * 1024):
            digest.update(chunk)
            done += len(chunk)
            progress(done, total)
    if digest.hexdigest() != expected:
        raise RescueError("The model file is damaged. Write the stick again.")


def memory_needed(details: dict[str, Any] | None = None) -> int:
    data = load_manifest().model if details is None else details
    return int(data.get("size_bytes", 0)) + _OVERHEAD


def has_enough_memory() -> bool:
    return free_memory() >= memory_needed()


def server_argv(model: Path) -> list[str]:
    properties = [
        f"User={MODEL_USER}",
        "ProtectSystem=strict",
        "ProtectHome=yes",
        "PrivateTmp=yes",
        "PrivateDevices=yes",
        "NoNewPrivileges=yes",
        "IPAddressDeny=any",
        "IPAddressAllow=localhost",
        "CapabilityBoundingSet=",
    ]
    command = ["systemd-run", "--quiet", "--collect", f"--unit={_UNIT}"]
    command += [f"--property={item}" for item in properties]
    command += ["--", "/usr/bin/llama-server", "--host", "127.0.0.1", "--port", str(_PORT)]
    return [*command, "--model", str(model), "--ctx-size", str(_CONTEXT), "--jinja"]


def is_ready() -> bool:
    try:
        with urllib.request.urlopen(f"{SERVER_URL}/health", timeout=3) as response:  # noqa: S310
            return bool(json.loads(response.read(4096)).get("status") == "ok")
    except OSError, ValueError, urllib.error.URLError:
        return False


def start_model_server(progress: Callable[[str], None] = lambda _step: None) -> None:
    if is_ready():
        return
    if not has_enough_memory():
        needed = memory_needed() / 1024**3
        raise RescueError(f"The offline assistant needs {needed:.1f} GiB of free memory.")
    progress("Looking for the model")
    model = find_model()
    progress("Checking the model file")
    verify_model_file(model)
    progress("Loading the model")
    run_command(["systemctl", "stop", f"{_UNIT}.service"])
    run_command(server_argv(model), check=True)
    deadline = time.monotonic() + _START_TIMEOUT
    while time.monotonic() < deadline:
        if is_ready():
            return
        if not run_command(["systemctl", "is-active", "--quiet", f"{_UNIT}.service"]).ok:
            break
        time.sleep(1)
    log = run_command(["journalctl", "-u", _UNIT, "-n", "5", "--no-pager", "-o", "cat"]).stdout
    raise RescueError(f"The model server did not start.\n{log}")


def stop_model_server() -> None:
    run_command(["systemctl", "stop", f"{_UNIT}.service"])
