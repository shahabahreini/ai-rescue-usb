# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

import json

import pytest

from rescuebuild.image.engine import EngineError
from rescuebuild.usb import sticks, writer
from rescuebuild.usb.sticks import Stick, UsbError, find_stick, parse_diskutil, parse_lsblk_sticks
from rescuebuild.vm.qemu import read_selftest_result

DISKUTIL = {
    "WholeDisk": True, "Internal": False, "VirtualOrPhysical": "Physical", "BusProtocol": "USB",
    "WritableMedia": True, "Size": 16_000_000_000, "DeviceIdentifier": "disk4",
    "DeviceNode": "/dev/disk4", "MediaName": "Flash",
}  # fmt: skip


def test_a_usb_stick_is_listed():
    assert parse_diskutil(DISKUTIL) == Stick("disk4", "/dev/disk4", "Flash", 16_000_000_000)


@pytest.mark.parametrize(
    "change",
    [
        {"Internal": True},
        {"Internal": None},
        {"WholeDisk": False},
        {"BusProtocol": "PCI-Express"},
        {"VirtualOrPhysical": "Virtual"},
        {"WritableMedia": False},
        {"Size": 0},
        {"Size": 8_000_000_000_000},
    ],
)
def test_other_disks_are_never_listed(change):
    assert parse_diskutil(DISKUTIL | change) is None


def test_linux_lists_only_usb_disks_without_the_running_system():
    def disk(name, tran, mount=None):
        return {
            "name": name, "path": f"/dev/{name}", "type": "disk", "tran": tran, "size": 10**10,
            "model": "M", "ro": False, "mountpoints": [None],
            "children": [{"mountpoints": [mount]}],
        }  # fmt: skip

    data = {"blockdevices": [disk("sda", "sata"), disk("sdb", "usb"), disk("sdc", "usb", "/")]}
    assert [stick.id for stick in parse_lsblk_sticks(data)] == ["sdb"]


def test_a_stick_that_changed_is_refused(monkeypatch):
    monkeypatch.setattr(sticks, "list_sticks", lambda: [Stick("disk4", "/dev/disk4", "x", 5)])
    assert find_stick("disk4", 5)
    with pytest.raises(UsbError):
        find_stick("disk4", 6)


@pytest.mark.parametrize("size", [writer._CHUNK * 2, writer._CHUNK + 700, 100])
def test_the_image_is_written_and_checked(tmp_path, size):
    iso, target = tmp_path / "a.iso", tmp_path / "stick"
    data = bytes(range(256)) * (size // 256 + 1)
    iso.write_bytes(data[:size])
    target.write_bytes(b"\xff" * (size + 4096))
    writer.write_image(iso, target, lambda *_args: None)
    assert target.read_bytes()[:size] == data[:size]


def test_a_stick_that_loses_data_is_reported(tmp_path, monkeypatch):
    iso = tmp_path / "a.iso"
    iso.write_bytes(b"x" * 1000)
    target = tmp_path / "stick"
    target.write_bytes(b"\0" * 4096)
    monkeypatch.setattr(writer.os, "fsync", lambda _fd: target.write_bytes(b"\0" * 4096))
    with pytest.raises(UsbError):
        writer.write_image(iso, target, lambda *_args: None)


def test_the_selftest_result_is_found_between_other_output():
    result = json.dumps({"passed": True})
    log = f"noise RESCUE-SELFTEST-BEGIN\r\nwarning\r\n{result}\r\nRESCUE-SELFTEST-END more"
    assert read_selftest_result(log) == {"passed": True}
    with pytest.raises(EngineError):
        read_selftest_result("kernel panic")


def test_build_output_becomes_stages_and_progress(tmp_path):
    from rescuebuild.config.schema import BuildConfig
    from rescuebuild.image.pipeline import Build, BuildEvents, Stage

    stages, fractions, log = [], [], []
    events = BuildEvents(stages.append, fractions.append, log.append)
    build = Build(BuildConfig(), tmp_path, events)
    for line in (
        "::stage profile",
        "[mkarchiso] INFO: Installing packages to '/work/x/'...",
        "(100/400) installing xz      [###-------]  30%",
        "(100/400) installing xz      [##########] 100%",
        "[mkarchiso] INFO: Creating SquashFS image, this may take some time...",
        "[=====|       ] 1200/4000  30%",
    ):
        build._on_line(line)
    assert stages == [Stage.PROFILE, Stage.PACKAGES, Stage.COMPRESS]
    assert fractions == [0.25, 0.25, 0.3]
    assert len(log) == 4


def test_every_boot_fault_can_be_made():
    from rescuebuild.project import project_root
    from rescuebuild.vm.boot_faults import FAULTS

    source = (project_root() / "container/boot_fixtures.py").read_text()
    for modes in FAULTS.values():
        for faults in modes.values():
            assert len({fault.name for fault in faults}) == len(faults)
            for fault in faults:
                system, _, name = fault.name.rpartition(".")
                assert f'"{name}":' in source
                assert not system or f'"{system}":' in source
                assert fault.is_healthy or fault.repairs


def test_only_proven_repairs_are_called_tested():
    from rescuebuild.vm.boot_faults import FAULTS
    from rescuekit.playbooks import Support, all_playbooks

    proven = {f.playbook for modes in FAULTS.values() for fs in modes.values() for f in fs}
    tested = {b.id for b in all_playbooks().values() if b.support is Support.TESTED}
    assert tested == proven - {""}


@pytest.mark.parametrize(("keep", "expected"), [(False, "snapshot=on"), (True, "snapshot=off")])
def test_a_test_never_changes_the_finished_image(monkeypatch, tmp_path, keep, expected):
    from rescuebuild.vm import qemu

    monkeypatch.setattr(qemu, "_qemu", lambda: "qemu")
    argv = qemu.vm_argv(tmp_path / "x.iso", "bios", [], None, as_stick=True, keep_writes=keep)
    assert expected in " ".join(argv)
