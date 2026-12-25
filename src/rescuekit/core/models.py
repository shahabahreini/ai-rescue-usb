# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Frozen dataclasses shared by all modules."""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


@dataclass(frozen=True, slots=True)
class BlockDevice:
    """One block device. RAID and LVM volumes can have several parents."""

    path: str
    name: str
    kind: str  # disk, part, crypt, lvm, raid1, loop, rom ...
    size: int
    read_only: bool
    fstype: str = ""
    label: str = ""
    uuid: str = ""
    partition_type: str = ""
    mountpoints: tuple[str, ...] = ()
    model: str = ""
    serial: str = ""
    transport: str = ""
    parents: tuple[str, ...] = ()
    partition_uuid: str = ""

    @property
    def is_physical(self) -> bool:
        return self.kind == "disk" and not self.name.startswith(("zram", "ram"))


class Severity(StrEnum):
    OK = "ok"
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


@dataclass(frozen=True, slots=True)
class Finding:
    severity: Severity
    title: str
    detail: str = ""
    playbook: str = ""  # entry of the catalogue that describes the repair
    device: str = ""  # the installed system or partition this is about


def warning(title: str, detail: str = "", playbook: str = "") -> Finding:
    return Finding(Severity.WARNING, title, detail, playbook)


def info(title: str, detail: str = "", playbook: str = "") -> Finding:
    return Finding(Severity.INFO, title, detail, playbook)


@dataclass(frozen=True, slots=True)
class ReportSection:
    key: str
    title: str
    text: str
    findings: tuple[Finding, ...] = ()


@dataclass(frozen=True, slots=True)
class DiagnosticReport:
    created: str
    sections: tuple[ReportSection, ...]

    @property
    def findings(self) -> tuple[Finding, ...]:
        order = [Severity.CRITICAL, Severity.WARNING, Severity.INFO, Severity.OK]
        found = [finding for section in self.sections for finding in section.findings]
        return tuple(sorted(found, key=lambda finding: order.index(finding.severity)))


class ProposalKind(StrEnum):
    COMMAND = "command"  # a program from the live system, given the target device
    CHROOT = "chroot"  # a program from the broken system, run inside it
    WRITE_FILE = "write-file"  # new content for one file on the target filesystem


class ProposalStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    REJECTED = "rejected"


@dataclass(frozen=True, slots=True)
class DiskIdentity:
    """What the approver sees, and what is checked again just before the command runs."""

    path: str
    model: str
    serial: str
    size: int


@dataclass(frozen=True, slots=True)
class ExtraMount:
    device: str
    path: str
    subvolume: str = ""  # Btrfs only


@dataclass(frozen=True, slots=True)
class Proposal:
    """A repair request. Everything here is fixed at submission and covered by the digest."""

    id: str
    created: str
    kind: ProposalKind
    target: str
    reason: str
    disks: tuple[DiskIdentity, ...]
    argv: tuple[str, ...] = ()
    mounts: tuple[ExtraMount, ...] = ()
    devices: tuple[str, ...] = ()  # raw access beyond the target, e.g. the disk for grub-install
    file_path: str = ""
    file_content: str = ""
    subvolume: str = ""  # Btrfs subvolume of the target that holds the system
    network: bool = False


@dataclass(frozen=True, slots=True)
class ProposalRecord:
    proposal: Proposal
    digest: str
    status: ProposalStatus
    result: str = ""
    returncode: int | None = None
    backups: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ImageManifest:
    """What the build put into this image. Written by the builder, read at boot."""

    preset: str = "minimal"
    snapshot: str = ""
    agents: tuple[str, ...] = ()
    downloadable_agents: tuple[str, ...] = ()
    model: dict[str, Any] = field(default_factory=dict)
    saved_credentials: bool = False
