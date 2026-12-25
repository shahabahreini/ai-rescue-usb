# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

import json
from dataclasses import replace

import pytest

from rescuekit.core.errors import RefusedError, RescueError
from rescuekit.core.models import ProposalStatus
from rescuekit.disks.devices import get_device, list_block_devices, lockdown
from rescuekit.repair import approval, backup, proposals
from rescuekit.repair.approval import approve_proposal, review
from rescuekit.repair.proposals import ProposalStore, build_proposal, is_interpreter
from rescuekit.repair.sandbox import sandbox_argv

GOOD = {
    "kind": "command",
    "target": "/dev/sda2",
    "reason": "The filesystem has errors",
    "argv": ["e2fsck", "-p", "/dev/sda2"],
}


@pytest.fixture
def store(commands, run_dir, monkeypatch):
    monkeypatch.setattr(proposals, "find_program", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(approval.smart, "read_smart", lambda _path: {})
    lockdown()
    return ProposalStore(run_dir / "queue")


@pytest.fixture
def backups(monkeypatch, run_dir):
    made = []

    def create(name, targets, _devices):
        folder = run_dir / "backups" / name
        folder.mkdir(parents=True)
        made.append([target.path for target in targets])
        return [folder / "table"]

    monkeypatch.setattr(approval, "create_backup", create)
    return made


def approve(store, typed="9ABC", **changes):
    created = store.submit({**GOOD, **changes})
    digest = store.load(created.id).digest
    return approve_proposal(store, created.id, typed, digest)


@pytest.mark.parametrize(
    "changes",
    [
        {"argv": []},
        {"argv": "e2fsck -p"},
        {"argv": ["e2fsck", 1]},
        {"argv": ["e2fsck", "a\0b"]},
        {"argv": ["bash", "-c", "true"]},
        {"argv": ["/usr/bin/python3.14", "x"]},
        {"argv": ["env", "bash"]},
        {"argv": ["x"] * 100},
        {"reason": ""},
        {"reason": "x" * 5000},
        {"target": "/dev/nope"},
        {"target": ""},
        {"target": "/dev/sdd1"},
        {"devices": ["/dev/sdd"]},
        {"kind": "shell"},
        {"kind": "write-file"},
        {"kind": "write-file", "argv": [], "file_path": "../etc/fstab"},
        {"mounts": ["/dev/sda1=/boot"]},
        {"kind": "chroot", "mounts": ["/dev/sda1=/../x"]},
        {"surprise": 1},
    ],
)
def test_unsafe_proposals_are_refused(store, changes):
    with pytest.raises(RescueError):
        build_proposal({**GOOD, **changes})


@pytest.mark.parametrize("name", ["sh", "/bin/bash", "python3", "python3.14", "PERL", "lua5.4"])
def test_interpreters_are_recognised(name):
    assert is_interpreter(name)


def test_repair_tools_are_not_interpreters():
    assert not any(is_interpreter(name) for name in ("e2fsck", "fsck.ext4", "sfdisk", "dd"))


def test_the_queue_has_a_limit(store):
    for _ in range(proposals.MAX_PENDING):
        store.submit(GOOD)
    with pytest.raises(RefusedError, match="Too many"):
        store.submit(GOOD)


def test_a_changed_proposal_is_detected(store):
    created = store.submit(GOOD)
    path = store.folder / f"{created.id}.json"
    data = json.loads(path.read_text())
    data["proposal"]["argv"] = ["dd", "of=/dev/sda"]
    path.write_text(json.dumps(data))
    with pytest.raises(RefusedError, match="changed"):
        store.load(created.id)


@pytest.mark.parametrize("proposal_id", ["../x", "", "a/b", "."])
def test_proposal_ids_cannot_be_paths(store, proposal_id):
    with pytest.raises(RescueError):
        store.load(proposal_id)


def test_approval_backs_up_first_then_runs_and_locks(store, backups, commands):
    record = approve(store)
    assert record.status is ProposalStatus.DONE
    assert backups == [["/dev/sda2"]]
    run = commands.ran("systemd-run")[0]
    assert run[-3:] == ("/usr/bin/e2fsck", "-p", "/dev/sda2")
    assert all(commands.locked.values())


@pytest.mark.parametrize("typed", ["", "9AB", "WD-9", "9ABC 9ABC"])
def test_a_wrong_disk_id_does_nothing(store, backups, commands, typed):
    with pytest.raises(RefusedError):
        approve(store, typed)
    assert not backups
    assert not commands.ran("systemd-run")


def test_a_different_proposal_than_the_one_shown_does_not_run(store, backups, commands):
    created = store.submit(GOOD)
    with pytest.raises(RefusedError, match="not the proposal"):
        approve_proposal(store, created.id, "9ABC", "0" * 64)
    assert not commands.ran("systemd-run")


def test_a_failed_backup_blocks_the_repair(store, commands, monkeypatch):
    def broken(*_args):
        raise RescueError("no space")

    monkeypatch.setattr(approval, "create_backup", broken)
    with pytest.raises(RescueError, match="no space"):
        approve(store)
    assert not commands.ran("systemd-run")
    assert not commands.ran("blockdev", "--setrw")


def test_a_failed_command_is_recorded_and_disks_are_locked(store, backups, commands):
    commands.on("systemd-run", code=4, output="bad superblock")
    record = approve(store)
    assert record.status is ProposalStatus.FAILED
    assert record.returncode == 4
    assert all(commands.locked.values())


def test_a_repair_runs_once(store, backups):
    record = approve(store)
    with pytest.raises(RefusedError, match="already done"):
        approve_proposal(store, record.proposal.id, "9ABC", record.digest)


def test_a_replaced_disk_blocks_the_repair(store, backups, monkeypatch):
    created = store.submit(GOOD)
    changed = [
        replace(device, serial="OTHER123") if device.path == "/dev/sda" else device
        for device in list_block_devices()
    ]
    monkeypatch.setattr(approval, "list_block_devices", lambda: changed)
    assert "disks have changed" in review(store, created.id).blocked


def test_a_mounted_target_blocks_the_repair(store, monkeypatch):
    created = store.submit(GOOD)
    mounted = [
        replace(device, mountpoints=("/mnt/target",)) if device.path == "/dev/sda2" else device
        for device in list_block_devices()
    ]
    monkeypatch.setattr(approval, "list_block_devices", lambda: mounted)
    assert "is mounted" in review(store, created.id).blocked


def test_missing_lockdown_blocks_the_repair(store, run_dir):
    created = store.submit(GOOD)
    approval.lockdown_error.__globals__["LOCK_STATE_FILE"].unlink()
    assert "not active" in review(store, created.id).blocked


def test_a_raid_repair_asks_for_every_disk(store):
    created = store.submit({**GOOD, "target": "/dev/md0", "argv": ["e2fsck", "-p", "/dev/md0"]})
    assert review(store, created.id).confirmation == "0001 0002"


def test_the_sandbox_allows_only_the_target(commands):
    argv = sandbox_argv("unit", ["e2fsck"], [get_device("/dev/sda2")])
    allowed = [item for item in argv if "DeviceAllow" in item]
    assert allowed == ["--property=DeviceAllow=/dev/sda2 rw"]
    assert "--property=DevicePolicy=closed" in argv
    assert "--property=PrivateNetwork=yes" in argv


def test_backup_stops_when_the_table_cannot_be_read(commands, run_dir):
    commands.on("sfdisk", code=1, output="Input/output error")
    devices = list_block_devices()
    with pytest.raises(RescueError, match="partition table"):
        backup.create_backup("x", [get_device("/dev/sda2", devices)], devices)


@pytest.mark.parametrize("program", ["mkinitcpio", "grub-install", "/usr/bin/dracut"])
def test_boot_tools_must_run_inside_the_broken_system(store, program):
    with pytest.raises(RefusedError, match="chroot"):
        store.submit({**GOOD, "argv": [program, "-P"]})
    devices = ["/dev/sda"]
    assert store.submit({**GOOD, "kind": "chroot", "argv": [program, "-P"], "devices": devices})


def test_grub_install_needs_the_whole_disk(store):
    with pytest.raises(RefusedError, match="--device /dev/sda"):
        store.submit({**GOOD, "kind": "chroot", "argv": ["grub-install", "--target=x86_64-efi"]})


def test_a_file_needs_a_filesystem_as_target(store):
    change = {"kind": "write-file", "argv": [], "file_path": "/etc/fstab", "file_content": "x"}
    assert store.submit({**GOOD, **change})
    with pytest.raises(RefusedError, match="Cannot mount"):
        store.submit({**GOOD, **change, "target": "/dev/sda"})


@pytest.mark.parametrize(
    ("argv", "erases"),
    [
        (["sgdisk", "--move-second-header", "/dev/sda"], True),
        (["dd", "if=/root/boot-sector", "of=/dev/sda"], True),
        (["e2fsck", "-p", "/dev/sda2"], False),
    ],
)
def test_erasing_commands_get_a_warning(store, argv, erases):
    shown = review(store, store.submit({**GOOD, "argv": argv}).id)
    assert any("ERASE" in warning for warning in shown.warnings) is erases


def test_an_erasing_command_needs_an_extra_word(store, backups):
    argv = ["sgdisk", "--move-second-header", "/dev/sda2"]
    with pytest.raises(RefusedError, match="does not match"):
        approve(store, argv=argv)
    assert approve(store, "erase 9abc", argv=argv).status is ProposalStatus.DONE


def test_a_repair_has_a_network_only_when_asked(commands):
    device = [get_device("/dev/sda2")]
    argv = ["apt-get", "update"]
    root = backup.Path("/mnt/target")
    assert "--property=PrivateNetwork=yes" in sandbox_argv("u", argv, device, root=root)
    assert "--property=PrivateNetwork=no" in sandbox_argv(
        "u", argv, device, root=root, network=True
    )


def test_system_files_are_saved_once_until_they_change(tmp_path):
    root = tmp_path / "root"
    (root / "etc").mkdir(parents=True)
    (root / "etc/fstab").write_text("one")

    def save(name):
        (tmp_path / "backups" / name).mkdir(parents=True)
        made = backup.backup_system_files(root, tmp_path / "backups" / name)
        return [path.name for path in made]

    assert save("1") == ["etc.tar.gz"]
    assert save("2") == ["etc.unchanged-since.txt"]
    assert (tmp_path / "backups/2/etc.unchanged-since.txt").read_text() == "1\n"
    (root / "etc/fstab").write_text("changed")
    assert save("3") == ["etc.tar.gz"]


def test_a_failed_backup_never_counts_as_saved(tmp_path, monkeypatch):
    root = tmp_path / "root"
    (root / "etc").mkdir(parents=True)
    for name in ("1", "2"):
        (tmp_path / name).mkdir()

    def broken(*_args, **_options):
        raise OSError("no space")

    with monkeypatch.context() as patch:
        patch.setattr(backup.tarfile, "open", broken)
        with pytest.raises(OSError, match="no space"):
            backup.backup_system_files(root, tmp_path / "1")
    made = backup.backup_system_files(root, tmp_path / "2")
    assert [path.name for path in made] == ["etc.tar.gz"]
