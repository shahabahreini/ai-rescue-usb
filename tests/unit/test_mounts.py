# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

from dataclasses import replace

import pytest

from rescuekit.core.command import CommandResult
from rescuekit.core.errors import RefusedError, RescueError
from rescuekit.disks import unlock
from rescuekit.disks.devices import get_device
from rescuekit.disks.mounts import FILESYSTEMS, mount_options_for, mount_read_only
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


@pytest.mark.parametrize(("busy", "opens"), [(2, True), (9, False)])
def test_a_device_that_is_busy_for_a_moment_is_opened(commands, monkeypatch, busy, opens):
    monkeypatch.setattr(unlock.time, "sleep", lambda _seconds: None)
    tries = []

    def answer(argv):
        tries.append(argv)
        text = "Cannot use device /dev/sda3 which is in use (already mapped or mounted)."
        return CommandResult(argv, 5, "", text) if len(tries) <= busy else ""

    commands.on("cryptsetup", "open", handler=answer)
    if opens:
        open_encrypted(get_device("/dev/sda3"), "correct horse")
    else:
        with pytest.raises(RescueError, match="in use"):
            open_encrypted(get_device("/dev/sda3"), "correct horse")
    assert len(tries) == (busy + 1 if opens else 5)


def test_a_wrong_passphrase_is_tried_once(commands):
    commands.on("cryptsetup", "open", output="No key available with this passphrase.", code=2)
    with pytest.raises(RescueError, match="No key"):
        open_encrypted(get_device("/dev/sda3"), "wrong")
    assert len(commands.ran("cryptsetup", "open")) == 1
