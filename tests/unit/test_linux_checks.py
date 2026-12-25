# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

from dataclasses import replace

import pytest
from builders import GZIP, OTHER, VERSION, cpio, initramfs, kernel

from rescuekit.core.models import BlockDevice, Severity
from rescuekit.diagnostics.bootfiles import DamagedError, read_initramfs, read_kernel
from rescuekit.diagnostics.linux import LinuxCheck, check_linux
from rescuekit.diagnostics.menus import read_menus, used_loaders
from rescuekit.systems.identify import Family, Identity
from rescuekit.systems.layout import InstalledSystem

UUID = "3f1c9a52-7d0e-4b1c-9a35-6f2f1f6f0a11"
WRONG = "deadbeef-dead-4bad-8bad-deadbeefdead"
ROOT = BlockDevice("/dev/sda2", "sda2", "part", 1, True, "ext4", uuid=UUID, parents=("/dev/sda",))
DISK = BlockDevice("/dev/sda", "sda", "disk", 1, True)
GRUB = f"""menuentry 'Linux' {{
  search --no-floppy --fs-uuid --set=root {UUID}
  linux /boot/vmlinuz-linux root=UUID={UUID} rw
  initrd /boot/initramfs-linux.img
}}
"""
SYSTEMD = f"""title Linux
linux /vmlinuz-linux
initrd /initramfs-linux.img
options root=UUID={UUID} rw
"""


@pytest.fixture
def root(tmp_path):
    folders = ("bin", "sbin", "lib", "etc", "boot/grub/i386-pc", "boot/grub/x86_64-efi")
    for folder in (*folders, f"usr/lib/modules/{VERSION}"):
        (tmp_path / folder).mkdir(parents=True)
    (tmp_path / "sbin/init").write_bytes(b"x")
    (tmp_path / "etc/fstab").write_text(f"UUID={UUID} / ext4 rw 0 1\n")
    module = tmp_path / f"usr/lib/modules/{VERSION}"
    (module / "modules.dep").write_text("")
    (module / "vmlinuz").write_bytes(kernel())
    (tmp_path / "boot/vmlinuz-linux").write_bytes(kernel())
    (tmp_path / "boot/initramfs-linux.img").write_bytes(initramfs())
    (tmp_path / "boot/grub/grub.cfg").write_text(GRUB)
    for platform in ("i386-pc", "x86_64-efi"):
        (tmp_path / "boot/grub" / platform / "normal.mod").write_bytes(b"x")
    return tmp_path


def check(root, *, uefi=False, drivers=(), family=Family.ARCH, device=ROOT, extra=(), efi=()):
    system = InstalledSystem(Identity(family, "Test"), device, root=root)
    entries = read_menus(system, list(efi))
    loaders = used_loaders(system, list(efi), entries)
    devices = [DISK, device, *extra]
    result = LinuxCheck(system, devices, entries, loaders, uefi, frozenset(drivers))
    found = check_linux(result)
    return " | ".join(item.title for item in found if item.severity is not Severity.INFO)


@pytest.mark.parametrize("uefi", [True, False])
def test_a_healthy_system_has_no_findings(root, uefi):
    assert check(root, uefi=uefi, drivers=["virtio_blk"]) == ""


@pytest.mark.parametrize(
    ("path", "content", "expected"),
    [
        ("boot/grub/grub.cfg", None, "no menu file"),
        ("boot/grub/grub.cfg", b"", "empty or damaged"),
        ("boot/grub/grub.cfg", b'if [ x"${feature_menuentry_id}" = xy ]; then\nfi\n', "damaged"),
        ("boot/grub/grub.cfg", GRUB[:-3].encode(), "cut off"),
        ("boot/grub/grub.cfg", GRUB.replace(UUID, WRONG).encode(), "GRUB looks for a disk"),
        ("boot/grub/grub.cfg", GRUB.replace(" rw", " rw rd.break").encode(), "on purpose"),
        ("boot/grub/grub.cfg", GRUB.replace(" rw", f" resume=UUID={WRONG}").encode(), "resume"),
        ("boot/grub/grub.cfg", GRUB.replace("-linux.img", "-x.img").encode(), "names a file"),
        ("boot/grub/i386-pc/normal.mod", None, "files for i386-pc are missing"),
        ("boot/initramfs-linux.img", None, "no initramfs"),
        ("boot/initramfs-linux.img", b"", "initramfs-linux.img is empty"),
        ("boot/initramfs-linux.img", initramfs()[:-40], "initramfs-linux.img is empty or damaged"),
        ("boot/initramfs-linux.img", initramfs(OTHER), "belongs to another kernel"),
        ("boot/initramfs-linux.img", initramfs(modules=["xfs"]), "lacks support for the ext4"),
        ("boot/vmlinuz-linux", None, "no kernel"),
        ("boot/vmlinuz-linux", b"", "vmlinuz-linux is damaged"),
        ("boot/vmlinuz-linux", kernel()[:-32], "vmlinuz-linux is damaged"),
        ("boot/vmlinuz-linux", kernel(OTHER), "has no modules"),
        ("etc/fstab", f"UUID={WRONG} /home ext4 rw 0 2\n".encode(), "fstab mounts /home"),
        ("etc/fstab", b"", "/etc/fstab is empty"),
        ("etc/crypttab", f"home UUID={WRONG} none\n".encode(), "crypttab opens home"),
        ("sbin/init", None, "first program"),
    ],
)
def test_each_fault_is_named(root, path, content, expected):
    if content is None:
        (root / path).unlink()
    else:
        (root / path).write_bytes(content)
    assert expected in check(root)


def test_a_missing_library_link(root):
    (root / "lib").rmdir()
    assert "/lib does not exist" in check(root)


def test_optional_mounts_and_recovery_entries_are_not_faults(root):
    (root / "etc/fstab").write_text(f"UUID={WRONG} /media/x ext4 rw,nofail 0 2\n")
    config = GRUB.replace("'Linux'", "'Linux (recovery mode)'").replace(" rw", " rescue.target")
    (root / "boot/grub/grub.cfg").write_text(config)
    assert check(root) == ""


def test_a_locked_disk_can_hold_what_seems_missing(root):
    (root / "etc/fstab").write_text(f"UUID={WRONG} /home ext4 rw 0 2\n")
    locked = BlockDevice("/dev/sda3", "sda3", "part", 1, True, "crypto_LUKS")
    assert check(root, extra=[locked]) == ""


def test_the_initramfs_must_reach_this_disk(root):
    assert "disk controller (nvme)" in check(root, drivers=["nvme"])
    (root / f"usr/lib/modules/{VERSION}/modules.builtin").write_text("kernel/drivers/nvme.ko\n")
    assert check(root, drivers=["nvme"]) == ""


def test_an_encrypted_root_needs_its_tools(root):
    luks = BlockDevice("/dev/sda2", "sda2", "part", 1, True, "crypto_LUKS", parents=("/dev/sda",))
    opened = replace(ROOT, path="/dev/mapper/root", kind="crypt", parents=("/dev/sda2",))
    found = check(root, device=opened, extra=[luks])
    assert "lacks support for encryption" in found
    assert "no keyboard driver" in found
    good = initramfs(modules=["ext4", "atkbd"], programs=["cryptsetup"])
    (root / "boot/initramfs-linux.img").write_bytes(good)
    assert check(root, device=opened, extra=[luks]) == ""


def test_systemd_boot(root, tmp_path_factory):
    for path in (root / "boot/grub").rglob("*"):
        if path.is_file():
            path.unlink()
    for path in sorted((root / "boot/grub").rglob("*"), reverse=True):
        path.rmdir()
    (root / "boot/grub").rmdir()
    (root / "boot/loader/entries").mkdir(parents=True)
    (root / "boot/EFI/systemd").mkdir(parents=True)
    entry = root / "boot/loader/entries/linux.conf"
    entry.write_text(SYSTEMD)
    assert check(root, uefi=True, efi=[root / "boot"]) == ""
    entry.write_text(SYSTEMD.replace("/vmlinuz-linux", "/vmlinuz-gone").replace(UUID, WRONG))
    found = check(root, uefi=True, efi=[root / "boot"])
    assert "names a file that does not exist" in found
    assert "told to use a disk that does not exist" in found


def test_limine_and_extlinux(root):
    limine = f"""timeout: 5
/Linux
    protocol: linux
    path: boot():/vmlinuz-linux#abcdef
    cmdline: root=UUID={UUID} rw
    module_path: boot():/initramfs-linux.img
"""
    (root / "boot/limine.conf").write_text(limine)
    assert check(root) == ""
    (root / "boot/limine.conf").write_text(limine.replace("linux#", "gone#"))
    assert "names a file" in check(root)
    (root / "boot/limine.conf").unlink()
    text = f"LABEL x\n KERNEL vmlinuz-gone\n INITRD initramfs-linux.img\n APPEND root=UUID={UUID}\n"
    (root / "boot/extlinux.conf").write_text(text)
    assert "names a file" in check(root)


@pytest.mark.parametrize("pack", [GZIP, bytes])
def test_reading_other_kinds_of_initramfs(tmp_path, pack):
    path = tmp_path / "image"
    path.write_bytes(initramfs(pack=pack))
    assert read_initramfs(path).versions == {VERSION}
    assert read_initramfs(path).has_module("virtio-blk")


@pytest.mark.parametrize("content", [b"", bytes(600), b"text file", cpio(["init"])[:60]])
def test_things_that_are_not_an_initramfs(tmp_path, content):
    path = tmp_path / "image"
    path.write_bytes(content)
    with pytest.raises(DamagedError):
        read_initramfs(path)


def test_the_version_of_a_kernel(tmp_path):
    (tmp_path / "k").write_bytes(kernel())
    assert read_kernel(tmp_path / "k").version == VERSION


def test_full_filesystems(root, monkeypatch):
    space = [5 * 1024**2, 0.001]
    monkeypatch.setattr("rescuekit.diagnostics.linux.free_share", lambda _path: tuple(space))
    assert "is full" in check(root)
    space[0] = 70 * 1024**3  # little of a large disk, but enough
    assert check(root) == ""
