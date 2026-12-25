# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

import os

import pytest

from rescuekit.broker.readers import list_directory, read_file, resolve_target_path, run_reader
from rescuekit.core.errors import RefusedError, RescueError


@pytest.fixture
def root(tmp_path):
    target = tmp_path / "target"
    (target / "etc").mkdir(parents=True)
    (target / "usr/lib").mkdir(parents=True)
    (target / "etc/fstab").write_text("UUID=bb / ext4\n")
    (target / "usr/lib/os-release").write_text("NAME=Test\n")
    (target / "etc/os-release").symlink_to("../usr/lib/os-release")
    (target / "etc/absolute").symlink_to("/usr/lib/os-release")
    (tmp_path / "outside").write_text("outside")
    return target


def test_reads_with_and_without_the_mount_prefix(root):
    assert "ext4" in read_file("/etc/fstab", root=root)
    assert "ext4" in read_file(f"{root}/etc/fstab", root=root)


def test_links_resolve_inside_the_target(root):
    assert "Test" in read_file("/etc/os-release", root=root)
    assert "Test" in read_file("/etc/absolute", root=root)


@pytest.mark.parametrize("link", ["../../../../outside", "/../outside", "/etc/../../outside"])
def test_links_cannot_leave_the_target(root, link):
    (root / "etc/escape").symlink_to(link)
    resolved = resolve_target_path("/etc/escape", root)
    assert resolved == root / "outside"
    with pytest.raises(RescueError):
        read_file("/etc/escape", root=root)


@pytest.mark.parametrize("path", ["../outside", "/etc/../../outside", "/etc/fstab\0"])
def test_unsafe_paths_are_refused(root, path):
    with pytest.raises(RefusedError):
        resolve_target_path(path, root)


def test_link_loops_end(root):
    (root / "a").symlink_to("b")
    (root / "b").symlink_to("a")
    with pytest.raises(RefusedError, match="too many links"):
        resolve_target_path("/a", root)


@pytest.mark.parametrize(
    "path",
    [
        "/etc/shadow", "/etc/shadow-", "/etc/gshadow", "/root/.ssh/id_ed25519",
        "/home/x/.ssh/config", "/etc/ssh/ssh_host_rsa_key", "/etc/ssl/private/a.crt",
        "/home/x/server.pem", "/Windows/System32/config/SAM",
        "/etc/NetworkManager/system-connections/home.nmconnection", "/home/x/.aws/credentials",
        "/srv/app/.env", "/home/x/.gnupg/trustdb.gpg",
    ],
)  # fmt: skip
def test_secrets_are_refused(root, path):
    with pytest.raises(RefusedError):
        resolve_target_path(path, root)


def test_a_link_to_a_secret_is_refused(root):
    (root / "etc/shadow").write_text("root:hash")
    (root / "etc/harmless").symlink_to("shadow")
    with pytest.raises(RefusedError):
        read_file("/etc/harmless", root=root)


def test_a_private_key_under_another_name_is_refused(root):
    (root / "etc/notes").write_text("-----BEGIN OPENSSH PRIVATE KEY-----\nabc")
    with pytest.raises(RefusedError):
        read_file("/etc/notes", root=root)


def test_public_keys_are_allowed(root):
    assert resolve_target_path("/etc/ssh/ssh_host_rsa_key.pub", root)


def test_a_pipe_is_refused_without_waiting(root):
    os.mkfifo(root / "etc/pipe")
    with pytest.raises(RefusedError, match="regular file"):
        read_file("/etc/pipe", root=root)


def test_directory_listing(root):
    assert "os-release -> ../usr/lib/os-release" in list_directory("/etc", root)


@pytest.mark.parametrize(
    ("name", "args"),
    [
        ("shell", {}),
        ("", {}),
        ("smart", {}),
        ("smart", {"device": "/dev/sda", "extra": "1"}),
        ("journal", {"priority": "err --rotate"}),
    ],
)
def test_unknown_operations_and_arguments_are_refused(commands, name, args):
    with pytest.raises(RescueError):
        run_reader(name, args)


@pytest.mark.parametrize("device", ["/dev/sda;id", "--help", "/etc/passwd", "sda", ""])
def test_only_known_devices_are_accepted(commands, device):
    with pytest.raises(RescueError):
        run_reader("smart", {"device": device})
    assert not commands.ran("smartctl")


def test_output_has_no_terminal_escapes(commands):
    commands.on("dmesg", output="ok\x1b]52;c;ZXZpbA==\x07\u202e")
    text = run_reader("dmesg", {})
    assert "\x1b" not in text
    assert "\u202e" not in text
