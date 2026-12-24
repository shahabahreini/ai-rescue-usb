"""Prove boot repairs: a broken system does not start, is repaired by the image, then starts."""

import shutil
import subprocess
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from rescuebuild.vm.boot_faults import FAULTS, HEALTHY, boot_scenario
from rescuebuild.vm.qemu import disk_argv, start_vm, vm_argv

_STARTED = "INSTALLED-SYSTEM-STARTED"
_HEALTHY_LIMIT = 400
_SHORTEST_LIMIT = 60
_REPAIR_TIMEOUT = 3600
_AT_ONCE = 3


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
    iso: Path, firmware: str, disks: dict[str, Path], folder: Path, say: Callable[[str], None]
) -> list[str]:
    faults = FAULTS[firmware]
    folder.mkdir(exist_ok=True)

    def attempt(name: str, stage: str, limit: float, saved: Path | None) -> float:
        # A lost firmware entry only exists for the firmware settings it was lost from.
        variables = folder / f"{name}.{stage}.vars"
        if saved and saved.exists():
            shutil.copyfile(saved, variables)
        log = folder / f"{name}.{stage}.log"
        return seconds_to_start(disks[name], firmware, variables, log, limit)

    normal = attempt(HEALTHY.name, "before", _HEALTHY_LIMIT, None)
    if not normal:
        return ["the healthy system does not start, so the test proves nothing"]
    limit = max(_SHORTEST_LIMIT, 3 * normal)
    say(f"{firmware}: the healthy system starts in {normal:.0f} s, limit {limit:.0f} s")
    broken = [fault.name for fault in faults if fault is not HEALTHY]
    problems = []
    with ThreadPoolExecutor(_AT_ONCE) as pool:
        for name, took in zip(
            broken, pool.map(lambda n: attempt(n, "before", limit, None), broken), strict=True
        ):
            if took:
                problems.append(f"{name}: starts although it should be broken")
    say(f"{firmware}: {len(broken) - len(problems)} of {len(broken)} broken systems do not start")

    saved = folder / "rescue.vars"
    attached = [disks[fault.name] for fault in faults]
    argv = vm_argv(iso, firmware, attached, boot_scenario(faults), variables=saved)
    checks = start_vm(argv, folder / "rescue.log", _REPAIR_TIMEOUT).outcome["checks"]
    problems += [f"{key}: {item['detail']}" for key, item in checks.items() if not item["passed"]]

    names = [fault.name for fault in faults]
    with ThreadPoolExecutor(_AT_ONCE) as pool:
        for name, took in zip(
            names, pool.map(lambda n: attempt(n, "after", limit, saved), names), strict=True
        ):
            say(f"{firmware}: {name}: {f'starts in {took:.0f} s' if took else 'DOES NOT START'}")
            if not took:
                problems.append(f"{name}: does not start after the repair")
    return problems
