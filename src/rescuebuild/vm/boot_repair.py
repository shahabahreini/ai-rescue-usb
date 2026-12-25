# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Prove boot repairs: a broken system does not start, is repaired by the image, then starts."""

import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from rescuebuild.vm.boot_faults import BootFault, boot_scenario
from rescuebuild.vm.fixtures import PASSPHRASE
from rescuebuild.vm.qemu import disk_argv, start_vm, vm_argv

_STARTED = "INSTALLED-SYSTEM-STARTED"
_HEALTHY_LIMIT = 400
_SHORTEST_LIMIT = 60
_REPAIR_TIMEOUT = 3600
_AT_ONCE = 3
_MEMORY = 4096


def seconds_to_start(disk: Path, firmware: str, variables: Path, log: Path, limit: float) -> float:
    """Start only this disk. Returns 0 if its system did not come up within the limit."""
    log.unlink(missing_ok=True)
    argv = [*disk_argv(disk, firmware, variables), "-serial", f"file:{log}"]
    started = time.monotonic()
    process = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        while time.monotonic() - started < limit:
            if log.is_file() and _STARTED in log.read_text(errors="replace"):
                return time.monotonic() - started
            if process.poll() is not None:
                return 0
            time.sleep(1)
        return 0
    finally:
        process.kill()
        process.wait()


def test_boot_repair(
    iso: Path, firmware: str, faults: tuple[BootFault, ...], disks: dict[str, Path], folder: Path
) -> list[str]:
    def attempt(name: str, stage: str, limit: float, saved: Path | None) -> float:
        # A lost firmware entry only exists for the firmware settings it was lost from.
        variables = folder / f"{name}.{stage}.vars"
        if saved and saved.exists():
            shutil.copyfile(saved, variables)
        log = folder / f"{name}.{stage}.log"
        return seconds_to_start(disks[name], firmware, variables, log, limit)

    def attempt_all(chosen: list[str], stage: str, limit: float, saved: Path | None) -> list[float]:
        with ThreadPoolExecutor(_AT_ONCE) as pool:
            return list(pool.map(lambda name: attempt(name, stage, limit, saved), chosen))

    good = [fault.name for fault in faults if fault.is_healthy]
    broken = [fault.name for fault in faults if not fault.is_healthy]
    normal = attempt_all(good, "before", _HEALTHY_LIMIT, None)
    if not all(normal):
        failed = ", ".join(name for name, took in zip(good, normal, strict=True) if not took)
        return [f"{failed} should start before anything is broken, so the test proves nothing"]
    limit = max(_SHORTEST_LIMIT, 3 * max(normal))
    print(f"{firmware}: healthy systems start in {max(normal):.0f} s or less", flush=True)
    problems = [
        f"{name}: starts although it should be broken"
        for name, took in zip(broken, attempt_all(broken, "before", limit, None), strict=True)
        if took
    ]
    count = len(broken) - len(problems)
    print(f"{firmware}: {count} of {len(broken)} broken systems do not start", flush=True)

    saved = folder / "rescue.vars"
    attached = [disks[fault.name] for fault in faults]
    scenario = boot_scenario(faults, PASSPHRASE)
    argv = vm_argv(iso, firmware, attached, scenario, variables=saved, memory=_MEMORY)
    checks = start_vm(argv, folder / "rescue.log", _REPAIR_TIMEOUT).outcome["checks"]
    problems += [f"{key}: {item['detail']}" for key, item in checks.items() if not item["passed"]]

    names = [fault.name for fault in faults]
    for name, took in zip(names, attempt_all(names, "after", limit, saved), strict=True):
        result = f"starts in {took:.0f} s" if took else "DOES NOT START"
        print(f"{firmware}: {name}: {result}", flush=True)
        if not took:
            problems.append(f"{name}: does not start after the repair")
    return problems
