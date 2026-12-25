# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""API keys saved on the encrypted partition. Each agent only ever gets its own."""

from rescuekit.agents.registry import AgentSpec
from rescuekit.core.errors import RescueError
from rescuekit.core.jsonio import read_json, write_json
from rescuekit.core.paths import DATA_ROOT
from rescuekit.disks.mounts import is_mounted

_FILE = DATA_ROOT / "keys.json"


def load_credentials() -> dict[str, str]:
    """Agent ID -> key. Empty when the partition is locked or nothing is saved."""
    if not is_mounted(DATA_ROOT):
        return {}
    try:
        data = read_json(_FILE)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        raise RescueError(f"The saved keys cannot be read: {error}") from error
    return {str(agent): str(key) for agent, key in data.items()}


def save_credential(agent: AgentSpec, key: str) -> None:
    if not is_mounted(DATA_ROOT):
        raise RescueError("Unlock the encrypted partition first.")
    keys = load_credentials()
    if key.strip():
        keys[agent.id] = key.strip()
    else:
        keys.pop(agent.id, None)
    write_json(_FILE, keys)


def environment_for(agent: AgentSpec) -> dict[str, str]:
    key = load_credentials().get(agent.id)
    return {agent.key_variable: key} if key else {}
