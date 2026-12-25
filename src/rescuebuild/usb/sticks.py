# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Finding USB sticks. Internal disks are never listed."""

import json
import plistlib
import subprocess
import sys
from dataclasses import dataclass

MAX_STICK = 2_100_000_000_000  # anything larger is a backup disk, not a stick


class UsbError(RuntimeError):
    """A stick that cannot be used, with a message for the user."""


@dataclass(frozen=True, slots=True)
class Stick:
    id: str  # disk4 or sdb: what the user types to confirm
    path: str
    name: str
    size: int


def parse_diskutil(info: dict[str, object]) -> Stick | None:
    """One `diskutil info -plist` answer. None unless it is a removable external disk."""
    usable = (
        info.get("WholeDisk") is True
        and info.get("Internal") is False
        and info.get("VirtualOrPhysical") != "Virtual"
        and info.get("BusProtocol") in {"USB", "Secure Digital"}
        and info.get("WritableMedia", True) is True
        and not info.get("SystemImage")
    )
    size = info.get("Size", 0)
    if not usable or not isinstance(size, int) or not 0 < size <= MAX_STICK:
        return None
    return Stick(
        str(info["DeviceIdentifier"]), str(info["DeviceNode"]), str(info.get("MediaName", "")), size
    )


def parse_lsblk_sticks(data: dict[str, list[dict[str, object]]]) -> list[Stick]:
    sticks = []
    for item in data["blockdevices"]:
        size = int(str(item["size"]))
        mounted = {
            point
            for part in (item, *item.get("children", []))  # type: ignore[misc]
            for point in part.get("mountpoints") or []  # type: ignore[union-attr]
        }
        system = mounted & {"/", "/boot", "/boot/efi", "/home", "/usr", "[SWAP]"}
        is_stick = item["type"] == "disk" and item["tran"] == "usb" and not item["ro"]
        if is_stick and not system and 0 < size <= MAX_STICK:
            name = str(item["model"] or "").strip()
            sticks.append(Stick(str(item["name"]), str(item["path"]), name, size))
    return sticks


def _output(argv: list[str]) -> bytes:
    done = subprocess.run(argv, capture_output=True, check=False, timeout=30)
    if done.returncode:
        raise UsbError(f"{argv[0]} failed: {done.stderr.decode(errors='replace').strip()}")
    return done.stdout


def list_sticks() -> list[Stick]:
    if sys.platform == "darwin":
        found = plistlib.loads(_output(["diskutil", "list", "-plist", "external", "physical"]))
        details = (
            plistlib.loads(_output(["diskutil", "info", "-plist", name]))
            for name in found["WholeDisks"]
        )
        return [stick for info in details if (stick := parse_diskutil(info))]
    if sys.platform == "linux":
        columns = "NAME,PATH,TYPE,TRAN,SIZE,MODEL,RO,MOUNTPOINTS"
        return parse_lsblk_sticks(json.loads(_output(["lsblk", "-J", "-b", "-o", columns])))
    raise UsbError("Writing a stick is supported on macOS and Linux.")


def find_stick(stick_id: str, size: int) -> Stick:
    """Look the stick up again just before writing, because device names can move."""
    for stick in list_sticks():
        if stick.id == stick_id and stick.size == size:
            return stick
    raise UsbError(f"{stick_id} is not the USB stick that was selected. Nothing was written.")
