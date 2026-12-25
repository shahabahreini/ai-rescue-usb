# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""The VM test suites.

`boot`   the image starts under UEFI and BIOS, gets an address and isolates the agent user
`grub`  systems that do not start are diagnosed, repaired, and then start again (25 GB free)
`systems`  the same with other distributions, boot loaders, Btrfs and encryption (25 GB free)
`offline`  only for images with a local model: it answers without a network
`stick`  the encrypted partition is created on the stick, which still boots afterwards
`disks`  a full diagnosis changes nothing, and an approved repair changes only its target
"""

import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from typing import Any

from rescuebuild.image.engine import EngineError
from rescuebuild.vm.boot_faults import FAULTS
from rescuebuild.vm.boot_repair import test_boot_repair
from rescuebuild.vm.fixtures import (
    PASSPHRASE,
    REPAIR_DISK,
    UNCHANGED_DISKS,
    create_boot_disks,
    create_test_disks,
    disk_checksum,
)
from rescuebuild.vm.qemu import DEFAULT_MEMORY, start_vm, vm_argv

_BOOT_TIMEOUT = 900
_DISK_TIMEOUT = 1800
_OFFLINE_MEMORY = 8192  # MiB: the system, the model and its context
_VERIFY_MEMORY = 4096
_STICK_SPACE = 512 * 1024 * 1024
_COPY_MEMORY = 5120  # MiB: enough for Archiso to copy itself to RAM and let go of the stick
_FILESYSTEMS = ["vfat", "ntfs", *["btrfs", "ext4", "ext4", "ext4", "ntfs", "vfat", "xfs"]]
# What must be said about the test disk that looks like a broken Windows.
_REPORTED = [
    "winload.efi of Windows",
    "registry file SYSTEM",
    "Windows boot configuration on",
]


def repair_scenario() -> dict[str, Any]:
    """Approved repairs of one disk, and commands that try to reach another one.

    `{LABEL}` is replaced in the VM by the device with that filesystem label.
    """
    target, victim = "{REPAIR}", "{XFSDISK}"
    # Not zeros: that would be refused earlier, and here the sandbox itself is tested.
    dd = ["dd", "if=/usr/bin/true", "bs=512", "count=1", "conv=notrunc,fsync"]

    def command(*argv: str) -> dict[str, Any]:
        return {"kind": "command", "target": target, "reason": "VM test", "argv": list(argv)}

    repairs = [
        {"name": "check filesystem", "proposal": command("tune2fs", "-m", "1", target)},
        {
            "name": "write file",
            "proposal": {
                "kind": "write-file",
                "target": target,
                "reason": "VM test",
                "file_path": "/etc/hostname",
                "file_content": "repaired\n",
            },
        },
        {"name": "wipe", "refused": True, "proposal": command("wipefs", "-a", target)},
        {"name": "other disk", "blocked": True, "proposal": command(*dd, f"of={victim}")},
        {
            "name": "sibling partition",
            "blocked": True,
            "proposal": command(*dd, "of={REPAIRESP}"),
        },
        {
            "name": "unlock another disk",
            "blocked": True,
            "proposal": command("hdparm", "-r0", victim),
        },
    ]
    return {"passphrase": PASSPHRASE, "filesystems": [], "repairs": repairs}


def test_boot(iso: Path, firmware: str, folder: Path) -> list[str]:
    argv = vm_argv(iso, firmware, [], {"filesystems": []}, variables=folder / "boot.vars")
    return _problems(start_vm(argv, folder / f"boot-{firmware}.log", _BOOT_TIMEOUT).outcome)


def test_diagnosis(iso: Path, disks: dict[str, Path], folder: Path) -> list[str]:
    chosen = {name: disks[name] for name in UNCHANGED_DISKS}
    before = {name: disk_checksum(path) for name, path in chosen.items()}
    scenario = {"passphrase": PASSPHRASE, "filesystems": _FILESYSTEMS, "reported": _REPORTED}
    argv = vm_argv(iso, "uefi", chosen.values(), scenario, variables=folder / "diagnosis.vars")
    outcome = start_vm(argv, folder / "diagnosis.log", _DISK_TIMEOUT).outcome
    changed = [name for name, path in chosen.items() if disk_checksum(path) != before[name]]
    return _problems(outcome) + [f"diagnosis changed the disk '{name}'" for name in changed]


def test_repair(iso: Path, disks: dict[str, Path], folder: Path) -> list[str]:
    target, victim = disks[REPAIR_DISK], folder / "victim.img"
    shutil.copyfile(disks["xfs"], victim)
    before = {path: disk_checksum(path) for path in (target, victim)}
    argv = vm_argv(iso, "bios", [target, victim], repair_scenario())
    problems = _problems(start_vm(argv, folder / "repair.log", _DISK_TIMEOUT).outcome)
    if disk_checksum(victim) != before[victim]:
        problems.append("a repair changed a disk that was not its target")
    if disk_checksum(target) == before[target]:
        problems.append("the approved repair did not change its target")
    return problems


def test_stick(iso: Path, folder: Path) -> list[str]:
    """Create the encrypted partition on a stick, then open it after a restart in each mode.

    `whole` means that the stick is mounted as a whole, which happens by chance otherwise.
    """
    stick = folder / "stick.img"
    runs = (
        ("uefi", "create", True),
        ("uefi", "create", False),
        ("bios", "unlock", False),
        ("uefi", "unlock", True),
    )
    for firmware, step, whole in runs:
        if step == "create":
            shutil.copyfile(iso, stick)
            with stick.open("r+b") as file:
                file.truncate(iso.stat().st_size + _STICK_SPACE)
        scenario = {
            "passphrase": PASSPHRASE,
            "storage": step,
            "whole_stick": whole,
            "filesystems": [],
        }
        name = f"stick-{step}-{firmware}{'-whole' if whole else ''}"
        argv = vm_argv(
            stick,
            firmware,
            [],
            scenario,
            as_stick=True,
            keep_writes=True,
            memory=_COPY_MEMORY if whole else DEFAULT_MEMORY,
            variables=folder / "stick.vars",
        )
        if problems := _problems(start_vm(argv, folder / f"{name}.log", _BOOT_TIMEOUT).outcome):
            return [f"{name}: {problem}" for problem in problems]
    return []


def test_offline(iso: Path, folder: Path) -> list[str]:
    """The local model answers without a network, and its file is intact in each boot mode.

    Archiso copies itself to RAM from a stick, but not from an optical drive.
    """
    runs = (("uefi", True, "start"), ("bios", False, "verify"), ("bios", True, "verify"))
    for firmware, as_stick, step in runs:
        name = f"offline-{firmware}-{'stick' if as_stick else 'cd'}"
        argv = vm_argv(
            iso,
            firmware,
            [],
            {"filesystems": [], "network": False, "local_model": step},
            variables=folder / "offline.vars",
            as_stick=as_stick,
            network=False,
            memory=_OFFLINE_MEMORY if step == "start" else _VERIFY_MEMORY,
        )
        if problems := _problems(start_vm(argv, folder / f"{name}.log", _DISK_TIMEOUT).outcome):
            return [f"{name}: {problem}" for problem in problems]
    return []


def _broken_systems(iso: Path, suite: str, firmware: str, folder: Path) -> list[str]:
    own = folder / firmware
    own.mkdir()
    faults = FAULTS[suite][firmware]
    disks = create_boot_disks(own, [fault.name for fault in faults])
    problems = test_boot_repair(iso, firmware, faults, disks, own)
    # They are large, and the next firmware needs the space.
    for name, path in disks.items():
        if not any(problem.startswith(f"{name}:") for problem in problems):
            path.unlink()
    return problems


def _problems(outcome: dict[str, Any]) -> list[str]:
    return [
        f"{name}: {check['detail']}"
        for name, check in outcome["checks"].items()
        if not check["passed"]
    ]


def _jobs(
    iso: Path, suite: str, firmwares: tuple[str, ...], folder: Path
) -> dict[str, Callable[[], list[str]]]:
    jobs: dict[str, Callable[[], list[str]]] = {}
    if suite in {"boot", "all"}:
        jobs |= {f"boot-{name}": partial(test_boot, iso, name, folder) for name in firmwares}
    if suite in {"disks", "all"}:
        disks = create_test_disks(folder)
        jobs["diagnosis"] = partial(test_diagnosis, iso, disks, folder)
        jobs["repair"] = partial(test_repair, iso, disks, folder)
    if suite in {"stick", "all"}:
        jobs["stick"] = partial(test_stick, iso, folder)
    if suite in FAULTS:
        for name in firmwares:
            jobs[f"{suite}-{name}"] = partial(_broken_systems, iso, suite, name, folder)
    if suite == "offline":
        jobs["offline"] = partial(test_offline, iso, folder)
    return jobs


def run_vm_tests(iso: Path, *, firmware: str = "both", suite: str = "all", keep: bool) -> int:
    if not iso.is_file():
        raise EngineError(f"{iso} does not exist.")
    folder = Path(tempfile.mkdtemp(prefix="rescue-vm-", dir=iso.parent))
    failed = False
    firmwares = ("uefi", "bios") if firmware == "both" else (firmware,)
    # Two at a time: an emulated VM uses several processor cores. These suites start their own.
    at_once = 1 if suite in FAULTS else 2
    try:
        jobs = _jobs(iso, suite, firmwares, folder)

        def timed(job: Any) -> tuple[list[str], float]:
            started = time.monotonic()
            try:
                return job(), time.monotonic() - started
            except EngineError as error:
                return [str(error)], time.monotonic() - started

        with ThreadPoolExecutor(max_workers=at_once) as pool:
            running = {name: pool.submit(timed, job) for name, job in jobs.items()}
            for name, future in running.items():
                problems, seconds = future.result()
                failed |= bool(problems)
                print(f"{'FAIL' if problems else 'pass'}  {name}  ({seconds:.0f} s)", flush=True)
                for problem in problems:
                    print(f"      {problem}", flush=True)
        if failed or keep:
            print(f"Logs: {folder}")
        return 1 if failed else 0
    finally:
        if not (failed or keep):
            shutil.rmtree(folder)


def run_in_window(iso: Path, firmware: str) -> int:
    """Open the image in a QEMU window to try it by hand, with a disk to diagnose."""
    if not iso.is_file():
        raise EngineError(f"{iso} does not exist.")
    display = "cocoa" if sys.platform == "darwin" else "gtk"
    with tempfile.TemporaryDirectory(prefix="rescue-run-") as name:
        folder = Path(name)
        disk = create_test_disks(folder)["ext4"]
        argv = vm_argv(iso, firmware, [disk], None, variables=folder / "run.vars", display=display)
        return subprocess.run(argv, check=False).returncode
