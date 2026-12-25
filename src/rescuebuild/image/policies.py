# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Root-owned policy files for the agents. They are a second layer, not the boundary."""

import json
from typing import Any

READ, PROPOSE = "rescue read", "rescue propose"

CLAUDE_SETTINGS: dict[str, Any] = {
    "permissions": {
        "allow": [f"Bash({READ} *)", f"Bash({PROPOSE} *)"],
        "disableBypassPermissionsMode": "disable",
    },
    "allowManagedPermissionRulesOnly": True,
    "env": {"DISABLE_UPDATES": "1"},
}

CODEX_REQUIREMENTS = """\
allowed_approval_policies = ["on-request"]
allowed_sandbox_modes = ["read-only", "workspace-write"]
"""

# Codex's sandbox blocks Unix sockets, so without this rule no command could reach the broker.
CODEX_RULES = """\
prefix_rule(pattern=["rescue", ["read", "propose"]], decision="allow")
"""


def opencode_config(model_name: str) -> dict[str, Any]:
    """OpenCode's managed config, with the local model as default when there is one."""
    config: dict[str, Any] = {
        "$schema": "https://opencode.ai/config.json",
        "update": "disable",
        "permissions": [
            {"action": "shell", "resource": "*", "effect": "ask"},
            {"action": "edit", "resource": "*", "effect": "ask"},
            {"action": "shell", "resource": f"{READ} *", "effect": "allow"},
            {"action": "shell", "resource": f"{PROPOSE} *", "effect": "allow"},
        ],
    }
    if model_name:
        config["model"] = "local/rescue"
        config["providers"] = {
            "local": {
                "name": "Offline assistant",
                "package": "@opencode/ai/providers/openai-compatible",
                "settings": {"baseURL": "http://127.0.0.1:8080/v1"},
                "models": {"rescue": {"name": model_name}},
            }
        }
    return config


def policy_files(agents: tuple[str, ...], model_name: str) -> dict[str, str]:
    """Path in the image -> content, only for the agents this image can run."""
    files: dict[str, str] = {}
    if "claude-code" in agents:
        text = json.dumps(CLAUDE_SETTINGS, indent=2) + "\n"
        files["etc/claude-code/managed-settings.json"] = text
    if "codex" in agents:
        files["etc/codex/requirements.toml"] = CODEX_REQUIREMENTS
        files["etc/codex/rules/rescue.rules"] = CODEX_RULES
    if "opencode" in agents:
        text = json.dumps(opencode_config(model_name), indent=2) + "\n"
        files["etc/opencode/opencode.json"] = text
    return files
