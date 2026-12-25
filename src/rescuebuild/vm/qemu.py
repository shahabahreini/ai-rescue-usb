# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Starting the ISO in QEMU through its real boot loader."""

import json
import platform
import re
import shutil
import subprocess
import sys
from base64 import b64encode
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from rescuebuild.image.engine import EngineError
from rescuebuild.vm.tools import tools_file

_RESULT = re.compile(r"RESCUE-SELFTEST-BEGIN\s*(.*?)\s*RESCUE-SELFTEST-END", re.DOTALL)
_FLASH_SIZE = 4 * 1024 * 1024  # code and storage together
_FIRMWARE = (
    "/opt/homebrew/share/qemu/edk2-x86_64-code.fd",
    "/usr/local/share/qemu/edk2-x86_64-code.fd",
    "/usr/share/edk2/x64/OVMF_CODE.4m.fd",
    "/usr/share/OVMF/OVMF_CODE_4M.fd",
    "/usr/share/OVMF/OVMF_CODE.fd",
)


@dataclass(frozen=True, slots=True)
class VmResult:
    outcome: dict[str, Any]
    log: Path


def find_firmware() -> Path:
    for name in _FIRMWARE:
        if Path(name).is_file():
            return Path(name)
    raise EngineError("No UEFI firmware for QEMU was found. Install edk2-ovmf (Arch) or ovmf.")


def create_variable_store(code: Path, target: Path) -> Path:
    """Storage for the firmware's settings.

    Without it, the firmware saves them as a file on the first EFI partition it finds, which
    is a test disk that has to stay unchanged.
    """
    template = code.with_name(code.name.replace("CODE", "VARS"))
    if template == code or not template.is_file():
        # Homebrew's QEMU has the firmware but not the formatted storage that belongs to it.
        template = tools_file("/usr/share/edk2/x64/OVMF_VARS.4m.fd")
    if code.stat().st_size + template.stat().st_size != _FLASH_SIZE:
        raise EngineError(f"{template} does not belong to the firmware {code}.")
    shutil.copyfile(template, target)
    return target


def accelerator() -> str:
    if sys.platform == "linux" and Path("/dev/kvm").exists() and platform.machine() == "x86_64":
        return "kvm"
    return "tcg,thread=multi"


def disk_argv(disk: Path, firmware: str, variables: Path) -> list[str]:
    """Start an installed system from its own disk. Its writes are thrown away afterwards."""
    accel = accelerator()
    argv = [_qemu(), "-machine", "q35", "-accel", accel, "-m", "1536", "-smp", "2"]
    argv += ["-cpu", "host" if accel == "kvm" else "max", "-display", "none", "-no-reboot"]
    if firmware == "uefi":
        if not variables.exists():
            create_variable_store(find_firmware(), variables)
        argv += ["-drive", f"if=pflash,format=raw,readonly=on,file={find_firmware()}"]
        argv += ["-drive", f"if=pflash,format=raw,file={variables}"]
    argv += ["-drive", f"if=none,id=disk0,format=raw,snapshot=on,file={disk}"]
    return [*argv, "-device", "virtio-blk-pci,drive=disk0,bootindex=0", "-nic", "none"]


def _qemu() -> str:
    qemu = shutil.which("qemu-system-x86_64")
    if not qemu:
        raise EngineError("qemu-system-x86_64 is not installed.")
    return qemu


DEFAULT_MEMORY = 3072  # MiB: too little for Archiso to copy itself to RAM


def vm_argv(
    iso: Path,
    firmware: str,
    disks: Iterable[Path],
    scenario: dict[str, Any] | None,
    *,
    variables: Path | None = None,
    as_stick: bool = False,
    network: bool = True,
    memory: int = DEFAULT_MEMORY,
    display: str = "none",
    keep_writes: bool = False,
) -> list[str]:
    accel = accelerator()
    argv = [_qemu(), "-machine", "q35", "-accel", accel, "-m", str(memory), "-smp", "4"]
    argv += ["-cpu", "host" if accel == "kvm" else "max", "-display", display, "-no-reboot"]
    if firmware == "uefi":
        argv += ["-drive", f"if=pflash,format=raw,readonly=on,file={find_firmware()}"]
        if variables:
            store = create_variable_store(find_firmware(), variables)
            argv += ["-drive", f"if=pflash,format=raw,file={store}"]
    if as_stick:
        # The boot loader saves a random seed on the stick, which would change a finished image.
        keep = "off" if keep_writes else "on"
        drive = f"if=none,id=stick,format=raw,snapshot={keep},file={iso}"
        argv += ["-drive", drive, "-device", "qemu-xhci"]
        argv += ["-device", "usb-storage,drive=stick,removable=on,bootindex=0"]
    else:
        argv += ["-drive", f"if=none,id=cd,media=cdrom,readonly=on,format=raw,file={iso}"]
        argv += ["-device", "ide-cd,drive=cd,bootindex=0"]
    for number, disk in enumerate(disks):
        argv += ["-drive", f"if=none,id=disk{number},format=raw,file={disk}"]
        device = f"virtio-blk-pci,drive=disk{number},serial=TESTDISK{number:04d}"
        argv += ["-device", device]
    argv += ["-nic", "user,model=virtio-net-pci" if network else "none"]
    if scenario is not None:
        encoded = b64encode(json.dumps(scenario).encode()).decode()
        value = f"io.systemd.credential.binary:rescue.selftest={encoded}"
        argv += ["-smbios", f"type=11,value={value}"]
    return argv


def read_selftest_result(text: str) -> dict[str, Any]:
    match = _RESULT.search(text)
    if not match:
        raise EngineError("The VM stopped without a self-test result.")
    # Other programs can write to the serial port too, so only the JSON line counts.
    for line in match[1].splitlines():
        if line.lstrip().startswith("{"):
            result: dict[str, Any] = json.loads(line)
            return result
    raise EngineError(f"The self-test printed no result:\n{match[1][-2000:]}")


def start_vm(argv: list[str], log: Path, timeout: float) -> VmResult:
    """Run the VM until it powers off, then read the result from its serial port."""
    log.unlink(missing_ok=True)
    try:
        done = subprocess.run(
            [*argv, "-serial", f"file:{log}"],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise EngineError(f"The VM did not finish in {timeout:.0f} s. Log: {log}") from error
    if done.returncode:
        raise EngineError(f"QEMU failed: {done.stderr.strip()}")
    return VmResult(read_selftest_result(log.read_text(errors="replace")), log)
