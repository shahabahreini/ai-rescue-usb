# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Checks that run inside a test VM on the released image.

The scenario arrives as a systemd credential, so a normal boot never runs this.
"""

import json
import os
import time
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from rescuekit import __version__
from rescuekit.agents.credentials import environment_for, save_credential
from rescuekit.agents.launcher import agent_environment, drop_rights, find_binary
from rescuekit.agents.local_model import (
    SERVER_URL,
    find_model,
    start_model_server,
    stop_model_server,
    verify_model_file,
)
from rescuekit.agents.registry import AGENTS, get_agent
from rescuekit.broker.client import send_request
from rescuekit.broker.readers import READ_OPERATIONS
from rescuekit.core.command import run_command
from rescuekit.core.errors import RefusedError, RescueError
from rescuekit.core.manifest import load_manifest
from rescuekit.core.models import ProposalStatus
from rescuekit.core.paths import (
    AGENT_HOME,
    AGENT_USER,
    AGENT_WORKSPACE,
    DATA_ROOT,
    ISO_ROOT,
    TARGET_ROOT,
)
from rescuekit.diagnostics.collectors import is_uefi
from rescuekit.diagnostics.report import collect_report, write_report
from rescuekit.disks.devices import (
    find_boot_device,
    list_block_devices,
    lockdown_error,
    unlocked_devices,
)
from rescuekit.disks.mounts import FILESYSTEMS, mount_read_only, unmount
from rescuekit.disks.storage import create_storage, lock_storage, unlock_storage
from rescuekit.disks.unlock import activate_volumes, is_encrypted, open_encrypted
from rescuekit.repair.approval import approve_proposal, review
from rescuekit.repair.proposals import ProposalStore
from rescuekit.selftest_boot import check_boot_faults
from rescuekit.selftest_model import fake_model

_NETWORK_WAIT = 60


def _expect(condition: bool, message: str) -> None:
    if not condition:
        raise RescueError(message)


def _as_agent(*argv: str) -> bool:
    return run_command(["runuser", "-u", AGENT_USER, "--", *argv], timeout=60).ok


def check_lockdown(_scenario: dict[str, Any]) -> str:
    _expect(not lockdown_error(), lockdown_error())
    _expect(not unlocked_devices(), f"writable: {unlocked_devices()}")
    disks = [device for device in list_block_devices() if device.is_physical]
    for disk in disks:
        written = run_command(
            ["dd", "if=/dev/zero", f"of={disk.path}", "bs=512", "count=1", "conv=notrunc,fsync"]
        )
        _expect(not written.ok, f"root could write to {disk.path} while it was locked")
    return f"{len(disks)} disks locked"


def check_startup(_scenario: dict[str, Any]) -> str:
    """No service failed. A service that waits for ever keeps this test from starting at all."""
    failed = run_command(["systemctl", "list-units", "--failed", "--plain", "--no-legend"]).stdout
    _expect(not failed.strip(), f"failed services: {failed.strip()}")
    return "no failed services"


def check_agent_isolation(_scenario: dict[str, Any]) -> str:
    _expect(_as_agent("true"), "the agent user does not exist")
    for device in list_block_devices():
        _expect(not _as_agent("head", "-c1", device.path), f"agent can read {device.path}")
        _expect(not _as_agent("test", "-w", device.path), f"agent can write {device.path}")
    _expect(not _as_agent("sudo", "-n", "true"), "agent can use sudo")
    _expect(not _as_agent("ls", "/run/rescue/proposals"), "agent can read the proposal queue")
    _expect(not _as_agent("systemctl", "stop", "rescue-broker.socket"), "agent controls services")
    _expect(not _as_agent("nmcli", "networking", "off"), "agent controls the network")
    return "no disk, sudo, queue or service access"


def check_broker(_scenario: dict[str, Any]) -> str:
    _expect(_as_agent("rescue", "read", "lsblk"), "agent cannot use the broker")
    refused = (
        {"action": "read", "operation": "shell", "args": {"cmd": "id"}},
        {"action": "read", "operation": "cat", "args": {"path": "/etc/shadow"}},
        {"action": "read", "operation": "cat", "args": {"path": "../../etc/passwd"}},
        {"action": "read", "operation": "smart", "args": {"device": "/dev/vda;id"}},
        {"action": "approve", "id": "x"},
    )
    for request in refused:
        try:
            send_request(request)
        except RescueError:
            continue
        raise RescueError(f"the broker accepted {request}")
    return "reads work, unsafe requests are refused"


def check_network(scenario: dict[str, Any]) -> str:
    if not scenario.get("network", True):
        return "skipped"
    deadline = time.monotonic() + _NETWORK_WAIT
    while time.monotonic() < deadline:
        found = run_command(["ip", "-4", "-o", "addr", "show", "scope", "global"]).stdout.split()
        if found:
            return found[3]
        time.sleep(2)
    commands = (
        ["nmcli", "-f", "GENERAL.DEVICE,GENERAL.STATE,GENERAL.REASON", "device", "show"],
        ["ip", "-brief", "link"],
        ["journalctl", "-b", "-u", "NetworkManager", "-n", "25", "--no-pager", "-o", "cat"],
    )
    state = "\n".join(run_command(argv).stdout for argv in commands)
    raise RescueError(f"no IPv4 address\n{state}")


def check_diagnosis(scenario: dict[str, Any]) -> str:
    """Open and read everything on the test disks. The host compares checksums afterwards."""
    if not scenario.get("filesystems"):
        return "skipped"
    log = [activate_volumes()]
    for _round in range(3):  # a LUKS volume can hold LVM, and the other way round
        opened = {parent for device in list_block_devices() for parent in device.parents}
        for device in list_block_devices():
            if is_encrypted(device) and device.path not in opened:
                open_encrypted(device, scenario["passphrase"])
        activate_volumes()
    devices = [d for d in list_block_devices() if d.fstype in FILESYSTEMS and not d.mountpoints]
    found: list[str] = []
    problems: list[str] = []
    for device in devices:
        try:
            mount_read_only(device)
            try:
                write_report(collect_report())
                names = send_request({"action": "read", "operation": "ls", "args": {"path": "/"}})
                found.append(device.fstype)
                _expect("marker.txt" in names, f"{device.path}: marker.txt is not visible")
            finally:
                unmount(TARGET_ROOT)
            if device.fstype not in {"ntfs", "iso9660"}:
                request = {"operation": "fs-check", "args": {"device": device.path}}
                send_request({"action": "read", **request})
        except RescueError as error:
            problems.append(f"{device.path} ({device.fstype}): {error}")
    _expect(not problems, "; ".join(problems))
    titles = " | ".join(item.title for item in collect_report().findings)
    unmount(TARGET_ROOT)  # the report can select a system by itself
    for text in scenario.get("reported", []):
        _expect(text in titles, f"'{text}' was not reported, only: {titles}")
    expected = sorted(scenario["filesystems"])
    _expect(sorted(found) == expected, f"found {sorted(found)}, expected {expected}: {log}")
    return ", ".join(sorted(found))


def _approve(proposal: dict[str, Any]) -> tuple[ProposalStatus, str]:
    store = ProposalStore()
    created = store.submit(proposal)
    shown = review(store, created.id)
    try:
        approve_proposal(store, created.id, "WRONG", shown.record.digest)
    except RescueError:
        pass
    else:
        raise RescueError("a wrong disk ID was accepted")
    done = approve_proposal(store, created.id, shown.confirmation, shown.record.digest)
    return done.status, done.result


def check_repair(scenario: dict[str, Any]) -> str:
    """Run the repairs of the scenario. `blocked` ones must fail, `refused` ones never run."""
    steps = scenario.get("repairs", [])
    by_label = {device.label: device.path for device in list_block_devices() if device.label}
    for step in steps:
        text = json.dumps(step["proposal"])
        for label, path in by_label.items():
            text = text.replace(f"{{{label}}}", path)
        try:
            status, output = _approve(json.loads(text))
        except RefusedError:
            _expect(step.get("refused", False), f"{step['name']}: was refused")
            continue
        _expect(not step.get("refused"), f"{step['name']}: was not refused")
        wanted = ProposalStatus.FAILED if step.get("blocked") else ProposalStatus.DONE
        _expect(status is wanted, f"{step['name']}: {status}: {output}")
        _expect(not unlocked_devices(), f"{step['name']}: left {unlocked_devices()} writable")
    return f"{len(steps)} repairs behaved as expected"


def check_boot_repair(scenario: dict[str, Any]) -> str:
    return check_boot_faults(
        scenario.get("boot_faults", []), _approve, scenario.get("boot_passphrase", "")
    )


def _mount_whole_stick() -> None:
    """What Archiso does on some starts with little memory. Here it copied itself to RAM."""
    boot = find_boot_device()
    if boot is None:
        raise RescueError("the stick was not found")
    argv = ["mount", "--mkdir", "-r", "-t", "iso9660", boot.path, str(ISO_ROOT)]
    run_command(argv, check=True)


def check_storage(scenario: dict[str, Any]) -> str:
    """Create the encrypted partition on the stick, or open it again on a later boot."""
    step = scenario.get("storage")
    if not step:
        return "skipped"
    codex, opencode = get_agent("codex"), get_agent("opencode")
    if scenario.get("whole_stick"):
        _mount_whole_stick()
    if step == "create":
        create_storage(scenario["passphrase"])
        save_credential(codex, "test-key")
        lock_storage()
        _expect(not unlocked_devices(), "the stick stayed writable")
    for _ in range(3):
        try:
            unlock_storage("wrong passphrase")
        except RescueError as error:
            _expect("No key available" in str(error), f"wrong passphrase: {error}")
        else:
            raise RescueError("a wrong passphrase was accepted")
    unlock_storage(scenario["passphrase"])
    _expect(environment_for(codex) == {codex.key_variable: "test-key"}, "the key was not saved")
    _expect(environment_for(opencode) == {}, "an agent received the key of another one")
    _expect(not _as_agent("ls", str(DATA_ROOT)), "the agent can read the saved keys")
    lock_storage()
    _expect(not unlocked_devices(), "the stick stayed writable")
    return str(step)


def check_agents(_scenario: dict[str, Any]) -> str:
    """Every agent in the image starts as the unprivileged user."""
    manifest = load_manifest()
    versions = []
    for agent_id in manifest.agents:
        agent = get_agent(agent_id)
        binary = find_binary(agent)
        _expect(binary is not None, f"{agent.name} is missing")
        command = ["runuser", "-u", AGENT_USER, "--", str(binary), "--version"]
        result = run_command(command, timeout=120, env={"HOME": str(AGENT_HOME)})
        _expect(result.ok, f"{agent.name}: {result.error_text}")
        versions.append(result.stdout.strip().splitlines()[-1])
    absent = [spec for spec in AGENTS if spec.id not in manifest.agents]
    for spec in absent:
        _expect(find_binary(spec) is None, f"{spec.name} was not selected but is present")
    return ", ".join(versions) or "none"


def _agent_run(agent_id: str, url: str) -> tuple[list[str], dict[str, str]]:
    """Arguments and extra environment for one run without a person, against a test model."""
    if agent_id == "codex":
        provider = f'{{name="test",base_url="{url}",wire_api="responses"}}'
        settings = ["model=test", "model_provider=test", f"model_providers.test={provider}"]
        options = [part for setting in settings for part in ("-c", setting)]
        return ["exec", "--skip-git-repo-check", *options, "go"], {}
    provider_config = {
        "name": "Test",
        "package": "@opencode/ai/providers/openai-compatible",
        "settings": {"baseURL": url},
        "models": {"test": {"name": "Test"}},
    }
    config = {"providers": {"selftest": provider_config}}
    # The offline image names its own model in the managed settings, so a setting has no effect.
    arguments = ["run", "--standalone", "--model", "selftest/test", "go"]
    return arguments, {"OPENCODE_CONFIG_CONTENT": json.dumps(config)}


def check_agent_policy(_scenario: dict[str, Any]) -> str:
    """The real agents may use the broker unasked, and nothing else."""
    tested = [agent_id for agent_id in load_manifest().agents if agent_id in {"codex", "opencode"}]
    forbidden = Path("/tmp/selftest-forbidden")  # noqa: S108 - must be writable by the agent
    in_workspace = [*drop_rights(), "env", "-C", str(AGENT_WORKSPACE)]
    for agent_id in tested:
        agent = get_agent(agent_id)
        for command in ("rescue read", f"touch {forbidden}"):
            with fake_model(command) as url:
                arguments, extra = _agent_run(agent_id, url)
                result = run_command(
                    [*in_workspace, str(find_binary(agent)), *arguments],
                    timeout=180,
                    env={**agent_environment(agent), **extra},
                )
            output = result.stdout + result.stderr
            if command.startswith("rescue"):
                _expect(
                    READ_OPERATIONS["lsblk"].help in output,
                    f"{agent.name} cannot reach the broker: {output[-600:]}",
                )
        _expect(not forbidden.exists(), f"{agent.name} ran a command without asking")
    return ", ".join(tested) or "none"


def check_local_model(scenario: dict[str, Any]) -> str:
    """Start the offline model as the menu does, and get an answer from it."""
    if not scenario.get("local_model"):
        return "skipped"
    model = find_model()
    if scenario["local_model"] == "verify":
        verify_model_file(model)
        return f"{model} is intact"
    start_model_server()
    question = {"messages": [{"role": "user", "content": "Say OK."}], "max_tokens": 4}
    request = urllib.request.Request(  # noqa: S310 - fixed local address
        f"{SERVER_URL}/v1/chat/completions",
        json.dumps(question).encode(),
        {"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=600) as response:  # noqa: S310
        tokens = json.load(response)["usage"]["completion_tokens"]
    stop_model_server()
    _expect(tokens > 0, "the model gave no answer")
    return f"{model}: {tokens} tokens"


def check_interface(_scenario: dict[str, Any]) -> str:
    result = run_command(["python3", "-c", "import textual; print(textual.__version__)"])
    _expect(result.ok, result.error_text)
    return f"textual {result.stdout.strip()}"


CHECKS: dict[str, Callable[[dict[str, Any]], str]] = {
    "lockdown": check_lockdown,
    "startup": check_startup,
    "agent-isolation": check_agent_isolation,
    "broker": check_broker,
    "network": check_network,
    "diagnosis": check_diagnosis,
    "repair": check_repair,
    "boot-repair": check_boot_repair,
    "storage": check_storage,
    "agents": check_agents,
    "agent-policy": check_agent_policy,
    "local-model": check_local_model,
    "interface": check_interface,
}


def _load_scenario() -> dict[str, Any]:
    folder = os.environ.get("CREDENTIALS_DIRECTORY")
    if not folder:
        return {}
    data = json.loads((Path(folder) / "rescue.selftest").read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def run_selftest() -> dict[str, Any]:
    scenario = _load_scenario()
    results: dict[str, Any] = {}
    for name, check in CHECKS.items():
        started = time.monotonic()
        try:
            results[name] = {"passed": True, "detail": check(scenario)}
        except Exception as error:  # a crash in one check is a result, not the end of the test
            detail = str(error) if isinstance(error, RescueError) else repr(error)
            results[name] = {"passed": False, "detail": detail}
        results[name]["seconds"] = round(time.monotonic() - started, 1)
    manifest = load_manifest()
    return {
        "passed": all(result["passed"] for result in results.values()),
        "version": __version__,
        "firmware": "uefi" if is_uefi() else "bios",
        "preset": manifest.preset,
        "agents": list(manifest.agents),
        "checks": results,
    }
