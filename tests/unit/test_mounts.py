# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

import json
from dataclasses import replace

import pytest
from conftest import lsblk_json

from rescuekit.core.errors import RefusedError
from rescuekit.disks.devices import get_device
from rescuekit.disks.mounts import FILESYSTEMS, mount_options_for, mount_read_only
from rescuekit.disks.storage import find_storage
from rescuekit.disks.unlock import open_encrypted


@pytest.mark.parametrize(
    ("fstype", "option"),
    [
        ("ext4", "noload"),
        ("ext3", "noload"),
        ("xfs", "norecovery"),
        ("btrfs", "rescue=nologreplay"),
    ],
)
def test_journals_are_never_replayed(fstype, option):
    options = mount_options_for(fstype).split(",")
    assert options[0] == "ro"
    assert option in options


@pytest.mark.parametrize("fstype", sorted(FILESYSTEMS))
def test_every_mount_is_hardened(fstype):
    assert {"ro", "nosuid", "nodev", "noexec"} <= set(mount_options_for(fstype).split(","))


@pytest.mark.parametrize("fstype", ["crypto_LUKS", "BitLocker", "LVM2_member", "zfs_member", ""])
def test_unsupported_contents_are_refused(fstype):
    with pytest.raises(RefusedError):
        mount_options_for(fstype)


def test_a_writable_device_is_not_mounted(commands):
    device = replace(get_device("/dev/sda2"), read_only=False)
    with pytest.raises(RefusedError):
        mount_read_only(device)
    assert not commands.ran("mount")


def test_a_passphrase_never_appears_in_arguments(commands):
    open_encrypted(get_device("/dev/sda3"), "correct horse")
    assert not any("correct horse" in " ".join(call) for call in commands.calls)
    assert "correct horse" in commands.stdin
    assert "--readonly" in commands.ran("cryptsetup")[0]


def test_the_stick_partition_is_found_while_udev_is_busy(commands):
    tree = json.loads(lsblk_json())
    stick = next(node for node in tree["blockdevices"] if node["name"] == "sdd")
    new = {"path": "/dev/sdd3", "name": "sdd3", "label": None, "fstype": None}
    stick["children"].append({**stick["children"][0], **new})
    commands.on("lsblk", output=json.dumps(tree))
    assert find_storage() is None
    commands.on("blkid", "--probe", output="RESCUE-DATA\n")
    found = find_storage()
    assert found is not None
    assert found.path == "/dev/sdd3"
    assert all(call[-1] == "/dev/sdd3" for call in commands.ran("blkid"))
