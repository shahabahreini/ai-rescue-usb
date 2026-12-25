# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Self-test for installed systems that do not start: find the cause, then repair it."""

import json
import shutil
from collections.abc import Callable
from typing import Any

from rescuekit.core.errors import RescueError
from rescuekit.core.models import BlockDevice, ProposalStatus, Severity
from rescuekit.core.paths import BACKUP_DIR, TARGET_ROOT
from rescuekit.diagnostics.collectors import is_uefi, run_collector
from rescuekit.diagnostics.systems import collect_systems
from rescuekit.disks.devices import descendants, get_device, list_block_devices
from rescuekit.disks.unlock import activate_volumes, is_encrypted, open_encrypted
from rescuekit.systems.files import read_text
from rescuekit.systems.known import load_systems
from rescuekit.systems.layout import ESP_TYPE, parse_fstab, place, resolve_spec
from rescuekit.systems.selection import deselect, select

Approve = Callable[[dict[str, Any]], tuple[ProposalStatus, str]]


def _own_devices(serial: str) -> list[BlockDevice]:
    """Only this disk. The other test disks are attached at the same time."""
    devices = list_block_devices()
    disk = next(device for device in devices if device.serial == serial)
    return [disk, *descendants(disk, devices)]


def _problems(serial: str) -> list[tuple[str, str]]:
    """Title and playbook of everything that needs attention."""
    devices = _own_devices(serial)
    paths = {device.path for device in devices}
    findings = list(collect_systems(uefi=is_uefi(), devices=devices).findings)
    findings += [item for item in run_collector("boot").findings if paths & set(item.title.split())]
    return [(item.title, item.playbook) for item in findings if item.severity is not Severity.INFO]


def _values(serial: str) -> dict[str, str]:
    """What the placeholders in a repair stand for on this disk."""
    devices = _own_devices(serial)
    values = {"DISK": devices[0].path}
    for device in devices:
        if device.partition_type == ESP_TYPE:
            values["ESP"] = device.path
        elif device.label == "BOOT":
            values["BOOT"] = device.path
            values["BOOT_UUID"] = device.uuid
    if not (systems := load_systems()):
        return values
    system = systems[0]
    values["ROOT"] = place(system.device, system.subvolume)
    values["ROOT_UUID"] = get_device(system.device, devices).uuid
    select(get_device(system.device, devices))
    try:
        values["VERSION"] = system.kernels[-1] if system.kernels else ""
        kernel = next(TARGET_ROOT.glob("usr/lib/modules/*/vmlinuz"), None)
        values["KERNEL"] = f"/{kernel.relative_to(TARGET_ROOT)}" if kernel else ""
        lines = read_text(TARGET_ROOT, "etc/fstab").splitlines()
        good = [
            line
            for line in lines
            if not (entries := parse_fstab(line)) or resolve_spec(entries[0].spec, devices)
        ]
        values["FSTAB"] = "\n".join(good) + "\n"
    finally:
        deselect()
    return values


def _unlock(serial: str, passphrase: str) -> None:
    for device in _own_devices(serial):
        if is_encrypted(device) and passphrase:
            open_encrypted(device, passphrase)
            activate_volumes()


def _check(step: dict[str, Any], approve: Approve, passphrase: str) -> str:
    _unlock(step["serial"], passphrase)
    before = _problems(step["serial"])
    if not step["finding"]:
        return f"reported {before}" if before else ""
    playbooks = {book for title, book in before if step["finding"] in title}
    if not playbooks:
        return f"not recognised, reported {before}"
    if step["playbook"] not in playbooks:
        return f"leads to {sorted(playbooks)} instead of {step['playbook']}"
    for repair in step["repairs"]:
        text = json.dumps(repair)
        for key, value in _values(step["serial"]).items():
            text = text.replace(f"{{{key}}}", json.dumps(value)[1:-1])
        status, output = approve(json.loads(text))
        if status is not ProposalStatus.DONE:
            return f"repair {repair.get('argv')}: {output[-700:]}"
    after = _problems(step["serial"])
    return f"still reported after the repair: {after}" if after else ""


def check_boot_faults(steps: list[dict[str, Any]], approve: Approve, passphrase: str = "") -> str:
    problems = []
    for step in steps:
        try:
            problem = _check(step, approve, passphrase)
        except (RescueError, OSError, KeyError, StopIteration) as error:
            problem = f"{type(error).__name__}: {error}"
        finally:
            # A test makes more repairs than anyone would, and these copies are in RAM.
            shutil.rmtree(BACKUP_DIR, ignore_errors=True)
        if problem:
            problems.append(f"{step['name']}: {problem}")
    if problems:
        raise RescueError("\n".join(problems))
    return f"{len(steps)} systems checked"
