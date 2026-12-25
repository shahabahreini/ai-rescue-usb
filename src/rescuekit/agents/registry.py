# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""The agents this project knows. To add one, add an AgentSpec here and its policy file."""

from dataclasses import dataclass

from rescuekit.core.errors import RescueError


@dataclass(frozen=True, slots=True)
class DownloadSpec:
    """A vendor release that is downloaded after boot and verified before use."""

    base_url: str
    channel: str
    platform: str
    key_url: str
    key_fingerprint: str
    memory_needed: int  # bytes of free RAM below which the download is not offered


@dataclass(frozen=True, slots=True)
class AgentSpec:
    id: str
    name: str
    binary: str
    provider: str
    key_variable: str
    login: tuple[str, ...]  # arguments after the binary
    login_help: str
    start: tuple[str, ...] = ()
    environment: tuple[tuple[str, str], ...] = ()
    download: DownloadSpec | None = None


AGENTS: tuple[AgentSpec, ...] = (
    AgentSpec(
        id="codex",
        name="Codex",
        binary="codex",
        provider="OpenAI",
        key_variable="OPENAI_API_KEY",
        login=("login", "--device-auth"),
        login_help=(
            "Open the address on your phone and enter the code. "
            "Device login must first be allowed in the ChatGPT security settings."
        ),
    ),
    AgentSpec(
        id="opencode",
        name="OpenCode",
        binary="opencode",
        provider="the provider you choose in OpenCode",
        key_variable="OPENCODE_API_KEY",
        login=("auth", "login"),
        login_help="Choose a provider, then paste its key or follow its login steps.",
        start=("--standalone",),
    ),
    AgentSpec(
        id="claude-code",
        name="Claude Code",
        binary="claude",
        provider="Anthropic",
        key_variable="ANTHROPIC_API_KEY",
        login=("auth", "login"),
        login_help="Open the address on your phone, sign in, and type the code shown there.",
        environment=(("DISABLE_UPDATES", "1"),),
        download=DownloadSpec(
            base_url="https://downloads.claude.ai/claude-code-releases",
            channel="stable",
            platform="linux-x64",
            key_url="https://downloads.claude.ai/keys/claude-code.asc",
            key_fingerprint="31DDDE24DDFAB679F42D7BD2BAA929FF1A7ECACE",
            memory_needed=2 * 1024**3,
        ),
    ),
)


def get_agent(agent_id: str) -> AgentSpec:
    for agent in AGENTS:
        if agent.id == agent_id:
            return agent
    raise RescueError(f"Unknown agent '{agent_id}'.")
