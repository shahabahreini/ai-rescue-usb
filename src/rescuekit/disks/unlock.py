# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Opening encrypted, LVM and RAID devices without changing the disks below them."""

import re
from pathlib import Path

from rescuekit.core.command import run_command
from rescuekit.core.errors import RefusedError, RescueError
from rescuekit.core.models import BlockDevice
from rescuekit.disks.devices import lock_all

_KINDS = {"crypto_LUKS": "luks", "BitLocker": "bitlk"}


def is_encrypted(device: BlockDevice) -> bool:
    return device.fstype in _KINDS


def mapper_name(device: BlockDevice) -> str:
    return "rescue-" + re.sub(r"[^A-Za-z0-9]+", "-", device.name)


def open_encrypted(device: BlockDevice, passphrase: str) -> str:
    """Open LUKS or BitLocker read-only. The passphrase goes through stdin, never argv."""
    if not is_encrypted(device):
        raise RefusedError(f"{device.path} is not an encrypted device this system can open.")
    name = mapper_name(device)
    argv = ["cryptsetup", "open", "--readonly", "--type", _KINDS[device.fstype]]
    # The key stays in the mapping, where only root can read it. An approved repair needs it to
    # make the volume writable without asking for the passphrase again.
    argv += ["--disable-keyring", "--key-file=-", device.path, name]
    run_command(argv, stdin=passphrase, timeout=180, check=True)
    _lock_new_volumes()
    return str(Path("/dev/mapper") / name)


def _lock_new_volumes() -> None:
    run_command(["udevadm", "settle", "--timeout=20"])
    if failed := lock_all():
        raise RescueError(f"Could not lock: {', '.join(failed)}")


def close_encrypted(name: str) -> None:
    run_command(["cryptsetup", "close", name], check=True)


def activate_volumes() -> str:
    """Assemble RAID arrays and LVM volumes read-only. Returns what the tools reported."""
    steps = (
        ["mdadm", "--assemble", "--scan", "--readonly"],
        ["vgchange", "--activate", "y", "--config", 'activation{read_only_volume_list=["@*","*"]}'],
    )
    output = [run_command(step, timeout=60).error_text for step in steps]
    _lock_new_volumes()
    return "\n".join(output)
