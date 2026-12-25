# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Running an approved command so that it can open only the devices it was approved for.

A read-only flag does not bind root, so the command runs in its own systemd unit with a
device allow list enforced by the kernel, without network access or module loading.
"""

from collections.abc import Iterable
from pathlib import Path

from rescuekit.core.command import SAFE_PATH, CommandResult, run_command
from rescuekit.core.errors import RescueError
from rescuekit.core.models import BlockDevice
from rescuekit.core.paths import DATA_ROOT, RUN_DIR
from rescuekit.systems.files import exists

RESOLV_CONF = Path("/etc/resolv.conf")
REPAIR_TIMEOUT = 6 * 60 * 60
_CAPABILITIES = "~CAP_SYS_MODULE CAP_SYS_PTRACE CAP_SYS_BOOT CAP_NET_ADMIN CAP_BPF CAP_MKNOD"


def program_inside(root: Path, name: str) -> str:
    """Where the broken system keeps a program. systemd would search the rescue system's folders."""
    choices = [name] if "/" in name else [f"{folder}/{name}" for folder in SAFE_PATH.split(":")]
    for choice in choices:
        if exists(root, choice):
            return choice
    raise RescueError(f"'{name}' is not installed on the broken system.")


def sandbox_argv(
    unit: str,
    argv: Iterable[str],
    devices: Iterable[BlockDevice],
    *,
    root: Path | None = None,
    writable: Iterable[str] = (),
    network: bool = False,
) -> list[str]:
    properties = [
        "DevicePolicy=closed",
        *(f"DeviceAllow={device.path} rw" for device in devices),
        f"PrivateNetwork={'no' if network else 'yes'}",
        "PrivateTmp=yes",
        "NoNewPrivileges=yes",
        # Not ProtectKernelModules: it hides /usr/lib/modules, which mkinitcpio has to read.
        "SystemCallFilter=~@module",
        "ProtectKernelTunables=no",
        f"CapabilityBoundingSet={_CAPABILITIES}",
        "KillMode=control-group",
        f"RuntimeMaxSec={REPAIR_TIMEOUT}",
    ]
    if root is None:
        properties += [
            "ProtectSystem=strict",
            "ProtectHome=yes",
            f"InaccessiblePaths={RUN_DIR} -{DATA_ROOT}",
            *(f"ReadWritePaths={path}" for path in writable),
        ]
    else:
        properties += [f"RootDirectory={root}", "MountAPIVFS=yes"]
        # bootctl and grub-probe ask the device database which disk a partition belongs to.
        properties.append("BindReadOnlyPaths=-/run/udev")
        if network:
            # The system's own file usually points to a service that is not running here.
            properties.append(f"BindReadOnlyPaths={RESOLV_CONF.resolve()}:/etc/resolv.conf")
    command = ["systemd-run", "--quiet", "--collect", "--wait", "--pipe", "--service-type=exec"]
    command += [f"--unit={unit}", "--setenv=LC_ALL=C.UTF-8", f"--setenv=PATH={SAFE_PATH}"]
    command += [f"--property={item}" for item in properties]
    return [*command, "--", *argv]


def run_sandboxed(
    unit: str,
    argv: Iterable[str],
    devices: Iterable[BlockDevice],
    *,
    root: Path | None = None,
    network: bool = False,
) -> CommandResult:
    if root is not None:
        program, *arguments = argv
        argv = [program_inside(root, program), *arguments]
    command = sandbox_argv(unit, argv, devices, root=root, network=network)
    result = run_command(command, timeout=REPAIR_TIMEOUT + 60)
    # If systemd-run itself was interrupted, the unit must not go on writing.
    run_command(["systemctl", "stop", f"{unit}.service"], timeout=60)
    return result
