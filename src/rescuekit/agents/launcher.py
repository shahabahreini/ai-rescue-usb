# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Starting an agent as the unprivileged user."""

import os
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from rescuekit.agents.credentials import environment_for
from rescuekit.agents.registry import AGENTS, AgentSpec, get_agent
from rescuekit.core.command import run_command, run_interactive
from rescuekit.core.errors import RefusedError
from rescuekit.core.manifest import load_manifest
from rescuekit.core.paths import AGENT_HOME, AGENT_INSTALL_DIR, AGENT_USER, AGENT_WORKSPACE
from rescuekit.disks.devices import lockdown_error

PREINSTALLED = Path("/usr/lib/rescue-agents")
SESSION = "rescue"
_WIDE_ENOUGH = 200  # columns that leave two readable panes side by side


class Availability(StrEnum):
    READY = "ready"
    DOWNLOAD = "download"


@dataclass(frozen=True, slots=True)
class AgentState:
    spec: AgentSpec
    availability: Availability


def find_binary(agent: AgentSpec) -> Path | None:
    for folder in (AGENT_INSTALL_DIR, PREINSTALLED, Path("/usr/bin")):
        path = folder / agent.binary
        if path.is_file():
            return path
    return None


def available_agents() -> list[AgentState]:
    """The agents chosen at build time. Others are not shown."""
    manifest = load_manifest()
    states = []
    for spec in AGENTS:
        if spec.id not in (*manifest.agents, *manifest.downloadable_agents):
            continue
        if find_binary(spec):
            states.append(AgentState(spec, Availability.READY))
        elif spec.download:
            states.append(AgentState(spec, Availability.DOWNLOAD))
    return states


def free_memory() -> int:
    for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) * 1024
    return 0


def agent_environment(agent: AgentSpec) -> dict[str, str]:
    """Built from nothing, so no other key or root setting can reach the agent."""
    env = {
        "HOME": str(AGENT_HOME),
        "USER": AGENT_USER,
        "LOGNAME": AGENT_USER,
        "SHELL": "/usr/bin/bash",
        "PATH": f"{AGENT_INSTALL_DIR}:{PREINSTALLED}:/usr/local/bin:/usr/bin",
        "LANG": os.environ.get("LANG", "C.UTF-8"),
        "TERM": os.environ.get("TERM", "linux"),
    }
    env.update(dict(agent.environment))
    env.update(environment_for(agent))
    return env


def drop_rights() -> list[str]:
    """no_new_privs: not even a setuid program can give rights back."""
    drop = ["setpriv", f"--reuid={AGENT_USER}", f"--regid={AGENT_USER}", "--init-groups"]
    return [*drop, "--inh-caps=-all", "--no-new-privs", "--"]


def exec_agent(agent_id: str, *, login: bool = False) -> None:
    """Replace this process with the agent. Root rights are gone before it starts."""
    agent = get_agent(agent_id)
    if problem := lockdown_error():
        raise RefusedError(f"Agents are disabled because disk protection is not active: {problem}")
    binary = find_binary(agent)
    if binary is None:
        raise RefusedError(f"{agent.name} is not installed.")
    env = agent_environment(agent)
    os.chdir(AGENT_WORKSPACE)
    os.closerange(3, 256)
    arguments = agent.login if login else agent.start
    os.execve("/usr/bin/setpriv", [*drop_rights(), str(binary), *arguments], env)  # noqa: S606 - no shell


def session_commands(agent: AgentSpec, columns: int) -> list[list[str]]:
    """The tmux session: agent and approval side by side, or as two windows when narrow."""
    run_agent = ["rescue", "agent", agent.id]
    commands = [["new-session", "-d", "-s", SESSION, "-n", agent.name, *run_agent]]
    if columns >= _WIDE_ENOUGH:
        commands.append(["split-window", "-h", "-l", "45%", "-t", SESSION, "rescue", "approve"])
        commands.append(["select-pane", "-t", f"{SESSION}:.0"])
    else:
        commands.append(["new-window", "-d", "-t", SESSION, "-n", "Approve", "rescue", "approve"])
    return commands


def launch_agent(agent: AgentSpec, columns: int) -> int:
    """Open the workspace and return when it is closed."""
    tmux = ["tmux", "-L", SESSION, "-f", "/etc/rescue/tmux.conf"]
    run_command([*tmux, "kill-server"])
    for command in session_commands(agent, columns):
        run_command([*tmux, *command], check=True)
    return run_interactive([*tmux, "attach", "-t", SESSION])
