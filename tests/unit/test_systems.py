# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

import gzip

import pytest

from rescuekit.core.models import BlockDevice, ExtraMount
from rescuekit.diagnostics.packages import check_packages, recent_changes
from rescuekit.playbooks import Support, all_playbooks, search
from rescuekit.systems.files import find_any_case, inside
from rescuekit.systems.identify import Family, identify, identify_partition
from rescuekit.systems.layout import parse_fstab, plan_mounts, resolve_spec, split_place


@pytest.mark.parametrize(
    ("release", "database", "family"),
    [
        ('ID=linuxmint\nID_LIKE="ubuntu debian"\n', "var/lib/dpkg/status", Family.DEBIAN),
        ("ID=pop\nID_LIKE=ubuntu\n", "var/lib/dpkg/status", Family.POP),
        ('ID="rocky"\nID_LIKE="rhel centos fedora"\n', "var/lib/rpm/x", Family.FEDORA),
        ("ID=endeavouros\nID_LIKE=arch\n", "var/lib/pacman/local/x", Family.ARCH),
        ('ID="opensuse-leap"\nID_LIKE="suse opensuse"\n', "x", Family.SUSE),
        ("ID=alpine\n", "lib/apk/db/installed", Family.ALPINE),
        ("ID=mystery\n", "var/lib/dpkg/status", Family.DEBIAN),
        ("ID=mystery\n", "x", Family.LINUX),
    ],
)
def test_families(tmp_path, release, database, family):
    for name, text in (("etc/os-release", release), (database, "")):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text)
    assert identify(tmp_path).family is family


def test_other_systems(tmp_path):
    assert identify(tmp_path) is None
    (tmp_path / "WINDOWS/system32").mkdir(parents=True)
    assert identify(tmp_path).family is Family.WINDOWS
    mac = "7c3457ef-0000-11aa-aa11-00306543ecac"
    device = BlockDevice("/dev/sda2", "sda2", "part", 1, True, partition_type=mac)
    assert identify_partition(device).family is Family.MACOS


def test_an_image_based_system_is_not_an_ordinary_one(tmp_path):
    folder = tmp_path / "ostree/deploy/fedora/deploy/abc.0/usr/lib"
    folder.mkdir(parents=True)
    (folder / "os-release").write_text("ID=fedora\nPRETTY_NAME='Silverblue'\n")
    assert identify(tmp_path).family is Family.OSTREE


def test_links_stay_inside(tmp_path):
    (tmp_path / "etc").mkdir()
    (tmp_path / "etc/a").symlink_to("/../../etc/b")
    assert inside(tmp_path, "etc/a") == tmp_path / "etc/b"
    assert find_any_case(tmp_path, "ETC/nothing") is None


ROOT = BlockDevice("/dev/sda3", "sda3", "part", 1, True, "btrfs", uuid="aaaa")
BOOT = BlockDevice("/dev/sda2", "sda2", "part", 1, True, "ext4", uuid="bbbb")
ESP = BlockDevice("/dev/sda1", "sda1", "part", 1, True, "vfat", uuid="C-C", partition_uuid="dd")
FSTAB = """# comment
UUID=aaaa / btrfs subvol=/@ 0 0
UUID=aaaa /home btrfs subvol=/@home 0 0
UUID=aaaa /var btrfs rw,subvol=@var 0 0
PARTUUID=DD /boot/efi vfat umask=0077 0 2
UUID=bbbb /boot ext4 defaults 0 2
"""


def test_putting_a_system_together():
    assert plan_mounts(FSTAB, ROOT, [ROOT, BOOT, ESP]) == (
        ExtraMount("/dev/sda3", "/var", "@var"),
        ExtraMount("/dev/sda2", "/boot"),
        ExtraMount("/dev/sda1", "/boot/efi"),
    )
    assert parse_fstab(FSTAB)[0].subvolume == "@"
    assert split_place("/dev/sda3[@/x]") == ("/dev/sda3", "@/x")


def test_names_of_volumes():
    volume = BlockDevice("/dev/mapper/my--vg-root", "my--vg-root", "lvm", 1, True)
    assert resolve_spec("/dev/my-vg/root", [volume]) == volume
    assert resolve_spec("UUID=", [volume]) is None


def test_damage_after_a_power_cut(tmp_path):
    local = tmp_path / "var/lib/pacman/local/glibc-2.43-1"
    local.mkdir(parents=True)
    lines = (
        "./usr/lib/libc.so.6 size=20 type=file\n./usr/lib/gone.so size=5\n./usr/share/doc size=5\n"
    )
    (local / "mtree").write_bytes(gzip.compress(lines.encode()))
    (tmp_path / "usr/lib").mkdir(parents=True)
    (tmp_path / "usr/lib/libc.so.6").write_bytes(b"")
    found = check_packages(tmp_path, "sda1")
    assert found[0].title == "2 system files on sda1 are missing or empty"
    assert "glibc" in found[0].detail
    (tmp_path / "var/lib/dpkg").mkdir(parents=True)
    (tmp_path / "var/lib/dpkg/status").write_text(
        "Package: x\nStatus: install ok half-configured\n"
    )
    assert "interrupted" in check_packages(tmp_path, "sda1")[1].title
    (tmp_path / "var/log").mkdir(parents=True)
    (tmp_path / "var/log/pacman.log").write_text("[x] [ALPM] upgraded linux (1 -> 2)\nnoise\n")
    assert recent_changes(tmp_path) == ["[x] [ALPM] upgraded linux (1 -> 2)"]


def test_the_catalogue():
    books = all_playbooks()
    assert len(books) == 114
    for book in books.values():
        assert book.stage in {"firmware", "loader", "kernel", "services", "any"}, book.id
        assert book.support in Support
        assert book.fix
        assert book.source


@pytest.mark.parametrize(
    ("seen", "expected"),
    [
        ("error: unknown filesystem.\nEntering rescue mode...\ngrub rescue>", "ARCH-01"),
        ("BOOTMGR is missing. Press Ctrl+Alt+Del to restart", "WIN-02"),
        ("Your PC needs to be repaired 0xc000000e", "WIN-06"),
        ("Stop code: INACCESSIBLE_BOOT_DEVICE", "WIN-07"),
        ("ALERT! UUID=12 does not exist. Dropping to a shell!", "DEB-04"),
        (
            "Kernel panic - not syncing: VFS: Unable to mount root fs on unknown-block(0,0)",
            "GEN-01",
        ),
        ("You are in emergency mode. After logging in, type journalctl -xb", "LX-03"),
        ("Verification failed: (0x1A) Security Violation", "FW-06"),
        ("No bootable device found", "FW-01"),
        ("ChromeOS is missing or damaged", "CHR-01"),
    ],
)
def test_messages_on_the_screen(seen, expected):
    assert expected in [book.id for book in search(seen)][:4]


def test_the_list_of_problems_is_up_to_date():
    import runpy

    script = runpy.run_path("scripts/list_problems.py")
    assert script["TARGET"].read_text() == script["render"]()


def test_the_stick_finds_what_the_list_of_messages_promises():
    import runpy

    for text, expected in runpy.run_path("scripts/list_problems.py")["MESSAGES"]:
        assert expected in [book.id for book in search(text)][:4], text


def test_missing_documentation_is_not_damage():
    from rescuekit.diagnostics.packages import _WATCHED

    assert _WATCHED.match("usr/lib/systemd/systemd")
    assert not _WATCHED.match("usr/lib/tmpfiles.d/README")
    assert not _WATCHED.match("usr/share/man/man1/ls.1")


def test_programs_are_found_where_the_broken_system_keeps_them(tmp_path):
    from rescuekit.core.errors import RescueError
    from rescuekit.repair.sandbox import program_inside

    (tmp_path / "usr/sbin").mkdir(parents=True)
    (tmp_path / "usr/sbin/update-initramfs").touch()
    assert program_inside(tmp_path, "update-initramfs") == "/usr/sbin/update-initramfs"
    with pytest.raises(RescueError, match="not installed on the broken system"):
        program_inside(tmp_path, "dracut")


@pytest.mark.parametrize(("fstype", "found"), [("ntfs", 2), ("ext4", 2), ("btrfs", 1)])
def test_a_copied_disk_is_checked_too(commands, tmp_path, monkeypatch, fstype, found):
    """Copies have the same ID. Only Btrfs lists one filesystem once for each of its disks."""
    from rescuekit.systems import layout

    def mount(_device, folder, _subvolume=""):
        (folder / "Windows/System32").mkdir(parents=True)

    monkeypatch.setattr(layout, "mount_read_only", mount)
    devices = [
        BlockDevice(f"/dev/{name}", name, "disk", 1, True, fstype, uuid="same")
        for name in ("sda", "sdb")
    ]
    with layout.opened_systems(devices, tmp_path) as (systems, problems):
        assert len(systems) == found
        assert not problems
