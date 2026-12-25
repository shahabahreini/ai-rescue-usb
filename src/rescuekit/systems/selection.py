# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""The system that the person or an assistant looks into. It is mounted read-only and complete."""

from collections.abc import Iterator
from contextlib import contextmanager

from rescuekit.core.errors import RescueError
from rescuekit.core.jsonio import read_json, write_json
from rescuekit.core.models import BlockDevice
from rescuekit.core.paths import SELECTION_FILE, TARGET_ROOT
from rescuekit.disks.devices import get_device, list_block_devices
from rescuekit.disks.mounts import is_mounted, mount_read_only, unmount
from rescuekit.systems.files import inside
from rescuekit.systems.known import load_systems


def select(device: BlockDevice, subvolume: str = "") -> None:
    """Mount a filesystem at the fixed place, with the partitions its system keeps elsewhere."""
    deselect()
    known = next((item for item in load_systems() if item.device == device.path), None)
    subvolume = subvolume or (known.subvolume if known else "")
    mount_read_only(device, TARGET_ROOT, subvolume)
    devices = list_block_devices()
    for path, inner, where in known.mounts if known else ():
        try:
            folder = inside(TARGET_ROOT, where)
            if folder.is_dir():
                mount_read_only(get_device(path, devices), folder, inner)
        except RescueError:
            continue  # the report names what cannot be opened
    write_json(SELECTION_FILE, {"device": device.path, "subvolume": subvolume})


def deselect() -> None:
    unmount(TARGET_ROOT)
    SELECTION_FILE.unlink(missing_ok=True)


def select_only_system() -> None:
    """With one installed system there is nothing to choose."""
    systems = load_systems()
    if len(systems) != 1 or is_mounted(TARGET_ROOT):
        return
    try:
        select(get_device(systems[0].device), systems[0].subvolume)
    except RescueError:
        deselect()


@contextmanager
def deselected() -> Iterator[None]:
    """Close the selected system while a repair writes, and open it again afterwards."""
    try:
        chosen = read_json(SELECTION_FILE) if is_mounted(TARGET_ROOT) else None
    except OSError, ValueError:
        chosen = None
    deselect()
    try:
        yield
    finally:
        if chosen:
            try:
                select(get_device(chosen["device"]), chosen["subvolume"])
            except RescueError:
                deselect()  # the repair can have replaced it
