# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Every fixed location in the live system, in one place."""

from pathlib import Path

RUN_DIR = Path("/run/rescue")
REPORT_FILE = RUN_DIR / "report.json"
SHARED_REPORT_FILE = RUN_DIR / "shared" / "report.json"
LOCK_STATE_FILE = RUN_DIR / "lockdown.json"
SOCKET_FILE = RUN_DIR / "broker.sock"
PROPOSAL_DIR = RUN_DIR / "proposals"
BACKUP_DIR = RUN_DIR / "backups"
SYSTEMS_FILE = RUN_DIR / "systems.json"
SELECTION_FILE = RUN_DIR / "selection.json"
SYMPTOM_FILE = RUN_DIR / "symptom.txt"
SCAN_ROOT = RUN_DIR / "scan"
APPROVAL_LOCK = RUN_DIR / "approval.lock"

TARGET_ROOT = Path("/mnt/target")
REPAIR_ROOT = Path("/mnt/repair")
DATA_ROOT = Path("/mnt/rescue-data")
STICK_ROOT = Path("/mnt/rescue-stick")
ISO_ROOT = Path("/run/archiso/bootmnt")

AGENT_HOME = Path("/home/agent")
AGENT_WORKSPACE = AGENT_HOME / "workspace"
AGENT_INSTALL_DIR = Path("/opt/agents")

IMAGE_MANIFEST = Path("/etc/rescue/image.json")

AGENT_USER = "agent"
MODEL_USER = "rescue-model"
