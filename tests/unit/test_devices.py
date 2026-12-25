# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

import json

import pytest

from conftest import lsblk_json
from rescuekit.core.errors import RescueError
from rescuekit.core.models import DiskIdentity
from rescuekit.disks import devices
from rescuekit.disks.devices import (
    allow_writes,
    disk_id,
    find_boot_device,
    get_device,
    list_block_devices,
    lockdown,
    lockdown_error,
    physical_disks,
    write_set,
)


def paths(found):
    return sorted(device.path for device in found)


def test_raid_volume_is_listed_once_with_both_members(commands):
    array = [device for device in list_block_devices() if device.path == "/dev/md0"]
    assert len(array) == 1
    assert array[0].parents == ("/dev/sdb1", "/dev/sdc1")


def test_loop_devices_are_not_listed(commands):
    assert "/dev/loop0" not in paths(list_block_devices())


def test_physical_disks_of_a_raid_volume(commands):
    pool = list_block_devices()
    assert paths(physical_disks(get_device("/dev/md0", pool), pool)) == ["/dev/sdb", "/dev/sdc"]


def test_write_set_leaves_sibling_partitions_out(commands):
    pool = list_block_devices()
    chosen = write_set([get_device("/dev/sda2", pool)], pool)
    assert paths(chosen) == ["/dev/sda", "/dev/sda2"]


def test_allow_writes_opens_only_the_target_and_locks_everything_again(commands):
    commands.locked = {}
    with allow_writes([get_device("/dev/sda2")]):
        assert {path for path, locked in commands.locked.items() if not locked} == {
            "/dev/sda",
            "/dev/sda2",
        }
    assert all(commands.locked.values())
    assert "/dev/nvme0n1p1" in commands.locked


def test_allow_writes_locks_again_after_an_error(commands):
    with pytest.raises(ZeroDivisionError), allow_writes([get_device("/dev/sda2")]):
        raise ZeroDivisionError
    assert all(commands.locked.values())


def test_a_failed_relock_is_reported(commands):
    with pytest.raises(RescueError, match="Power off now"), allow_writes([get_device("/dev/sda2")]):
        commands.on("blockdev", "--setro", "/dev/sda2", code=1, output="busy")


def test_find_boot_device_by_label_when_the_stick_was_released(commands):
    boot = find_boot_device()
    assert boot is not None
    assert boot.path == "/dev/sdd"


def test_disk_id_uses_the_serial_and_falls_back_to_a_stable_id():
    assert disk_id(DiskIdentity("/dev/sda", "X", "S5Y1-NX0T-9abc", 1)) == "9ABC"
    without = DiskIdentity("/dev/vda", "", "", 100)
    assert disk_id(without) == disk_id(without)
    assert len(disk_id(without)) == 4
    assert disk_id(without) != disk_id(DiskIdentity("/dev/vdb", "", "", 100))


def test_lockdown_records_success_and_failure(commands, run_dir):
    assert "has not run" in lockdown_error()
    assert lockdown()
    assert lockdown_error() == ""
    commands.on("blockdev", "--setro", "/dev/sda", code=1, output="no")
    assert not lockdown()
    assert "/dev/sda" in lockdown_error()


def test_a_damaged_lock_state_counts_as_unprotected(run_dir):
    devices.LOCK_STATE_FILE.write_text("{}")
    assert lockdown_error()
    devices.LOCK_STATE_FILE.write_text('{"locked": "yes", "error": ""}')
    assert lockdown_error()


def test_an_encrypted_volume_is_mapped_writable_without_showing_its_key(commands):
    vault = "/dev/mapper/rescue-sda3"
    commands.on("dmsetup", "table", output="0 100 crypt aes-xts SECRETKEY 0 8:3 0")
    with allow_writes([get_device(vault)]):
        assert commands.locked[vault] is False
    assert commands.ran("dmsetup", "resume", vault)
    reload = commands.calls.index(("dmsetup", "reload", vault))
    assert "SECRETKEY" in commands.stdin[reload]
    assert not any("SECRETKEY" in part for call in commands.calls for part in call)
    assert commands.locked[vault] is True


def test_a_plain_partition_needs_no_mapping(commands):
    with allow_writes([get_device("/dev/sda2")]):
        pass
    assert not commands.ran("dmsetup")


def test_what_the_live_system_opened_is_not_a_disk_of_the_pc(commands):
    tree = json.loads(lsblk_json())
    loop = next(node for node in tree["blockdevices"] if node["name"] == "loop0")
    inner = {"path": "/dev/mapper/rescue-data", "name": "rescue-data", "type": "crypt"}
    loop["children"] = [{**loop, **inner}]
    commands.on("lsblk", output=json.dumps(tree))
    names = {device.name for device in list_block_devices()}
    assert "sda" in names
    assert not names & {"loop0", "rescue-data"}
