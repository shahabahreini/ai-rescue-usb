# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Entry point inside the build container. Standard library only."""

import argparse
import sys
from pathlib import Path

from rescuebuild.config.store import load_build_config
from rescuebuild.image.profile import prepare_profile
from rescuebuild.project import load_defaults, project_root
from rescuekit.agents.install import install_agent
from rescuekit.agents.registry import get_agent

RELENG = Path("/usr/share/archiso/configs/releng")
PREINSTALLED = "usr/lib/rescue-agents"


def main() -> int:
    parser = argparse.ArgumentParser(description="Write a complete Archiso profile")
    parser.add_argument("config", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    config = load_build_config(args.config)
    prepare_profile(RELENG, project_root(), config, load_defaults(), args.destination)
    if "claude-code" in config.installed_agents:
        folder = args.destination / "airootfs" / PREINSTALLED
        binary = install_agent(get_agent("claude-code"), folder)
        inside = f"/{binary.relative_to(args.destination / 'airootfs')}"
        with (args.destination / "profiledef.sh").open("a", encoding="utf-8") as file:
            file.write(f'file_permissions+=(["{inside}"]="0:0:755")\n')
    return 0


if __name__ == "__main__":
    sys.exit(main())
