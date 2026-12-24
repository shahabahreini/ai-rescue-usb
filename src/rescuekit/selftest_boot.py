"""Self-test for installed systems that do not start: find the cause, then repair it."""

import json
from collections.abc import Callable
from typing import Any

from rescuekit.core.errors import RescueError
from rescuekit.core.models import BlockDevice, ProposalStatus, Severity
from rescuekit.core.paths import TARGET_ROOT
from rescuekit.diagnostics.collectors import ESP_TYPE, check_fstab, run_collector
from rescuekit.disks.devices import list_block_devices
from rescuekit.disks.mounts import mount_read_only, unmount

Approve = Callable[[dict[str, Any]], tuple[ProposalStatus, str]]


def _parts(serial: str) -> dict[str, BlockDevice]:
    devices = list_block_devices()
    disk = next(device for device in devices if device.serial == serial)
    children = [device for device in devices if disk.path in device.parents]
    found = {"DISK": disk}
    for device in children:
        if device.partition_type == ESP_TYPE:
            found["ESP"] = device
        elif device.fstype == "ext4":
            found["ROOT"] = device
    return found


def _titles(parts: dict[str, BlockDevice]) -> list[str]:
    """Findings about this system. Other test disks are attached at the same time."""
    root = parts.get("ROOT")
    if root:
        mount_read_only(root)
    try:
        findings = [f for key in ("boot", "target") for f in run_collector(key).findings]
    finally:
        unmount(TARGET_ROOT)
    others = [device.path for device in list_block_devices()]
    disk = parts["DISK"].path
    own = {disk, *(device.path for device in list_block_devices() if disk in device.parents)}
    return [
        finding.title
        for finding in findings
        if finding.severity is not Severity.INFO
        and not any(path in finding.title.split() for path in others if path not in own)
    ]


def _values(parts: dict[str, BlockDevice]) -> dict[str, str]:
    values = {key: device.path for key, device in parts.items()}
    if "ROOT" in parts:
        mount_read_only(parts["ROOT"])
        try:
            kernel = next(TARGET_ROOT.glob("usr/lib/modules/*/vmlinuz"))
            values["KERNEL"] = f"/{kernel.relative_to(TARGET_ROOT)}"
            lines = (TARGET_ROOT / "etc/fstab").read_text(encoding="utf-8").splitlines()
            good = [line for line in lines if not check_fstab(line, list_block_devices())]
            values["FSTAB"] = "\n".join(good) + "\n"
        finally:
            unmount(TARGET_ROOT)
    return values


def _check(step: dict[str, Any], approve: Approve) -> str:
    before = _titles(_parts(step["serial"]))
    if not step["finding"]:
        return f"reported {before}" if before else ""
    if not any(step["finding"] in title for title in before):
        return f"not recognised, reported {before}"
    for repair in step["repairs"]:
        text = json.dumps(repair)
        for key, value in _values(_parts(step["serial"])).items():
            text = text.replace(f"{{{key}}}", json.dumps(value)[1:-1])
        status, output = approve(json.loads(text))
        if status is not ProposalStatus.DONE:
            return f"repair {repair.get('argv')}: {output[-700:]}"
    after = _titles(_parts(step["serial"]))
    return f"still reported after the repair: {after}" if after else ""


def check_boot_faults(steps: list[dict[str, Any]], approve: Approve) -> str:
    problems = []
    for step in steps:
        try:
            problem = _check(step, approve)
        except (RescueError, OSError, KeyError, StopIteration) as error:
            problem = f"{type(error).__name__}: {error}"
        if problem:
            problems.append(f"{step['name']}: {problem}")
    if problems:
        raise RescueError("\n".join(problems))
    return f"{len(steps)} systems checked"
