from dataclasses import replace

import pytest

from rescuekit.core.errors import RefusedError
from rescuekit.core.models import DiskIdentity, ExtraMount, Proposal, ProposalKind
from rescuekit.playbooks import search
from rescuekit.repair.safeguards import check_fits, check_linux_target, check_whole_disk
from rescuekit.systems.known import KnownSystem

ESP = ("/dev/sda1", "", "/boot/efi")


def fits(argv, *, family="debian", loaders=("grub",), subvolume="", mounted=True, inner=""):
    system = KnownSystem(
        "Test", family, "/dev/sda2", subvolume, (ESP,), loaders, ("6.1.0-9",), ("/dev/sda1",)
    )
    mounts = (ExtraMount("/dev/sda1", "/boot/efi"),) if mounted else ()
    proposal = Proposal(
        "1", "", ProposalKind.CHROOT, "/dev/sda2", "x", (), tuple(argv), mounts, subvolume=inner
    )
    check_fits(proposal, [system])


def test_commands_that_fit():
    fits(["grub-install", "--target=x86_64-efi"])
    fits(["update-initramfs", "-c", "-k", "6.1.0-9"])
    fits(["grub-mkconfig", "-o", "/boot/grub/grub.cfg"])
    fits(["mkinitcpio", "-P"], family="arch")
    fits(["dracut", "--regenerate-all", "--force"], family="fedora")
    fits(["passwd"], family="nixos")


@pytest.mark.parametrize(
    ("argv", "options", "message"),
    [
        (["update-initramfs", "-u"], {}, "6.1.0-9"),
        (["dracut", "--force"], {"family": "fedora"}, "rescue stick"),
        (["mkinitfs"], {"family": "alpine"}, "rescue stick"),
        (["grub-mkconfig"], {"mounted": False}, "--mount /dev/sda1=/boot/efi"),
        (["grub-install"], {"loaders": ("systemd-boot",)}, "not with GRUB"),
        (["grub2-install", "/dev/sda"], {"family": "fedora"}, "RPM-03"),
        (["grub2-mkconfig", "-o", "/boot/efi/EFI/fedora/grub.cfg"], {"family": "fedora"}, "RPM-02"),
        (["dracut", "-f"], {"family": "ostree"}, "OST-01"),
        (["grub-install"], {"family": "nixos"}, "NIX-03"),
        (["passwd"], {"subvolume": "@"}, r"/dev/sda2\[@\]"),
    ],
)
def test_commands_that_do_harm(argv, options, message):
    with pytest.raises(RefusedError, match=message):
        fits(argv, **options)


def test_no_repair_runs_inside_windows():
    proposal = Proposal("1", "", ProposalKind.CHROOT, "/dev/sda1", "x", (), ("bcdboot",))
    with pytest.raises(RefusedError, match="own recovery"):
        check_linux_target(proposal, "ntfs")
    check_linux_target(proposal, "ext4")


def test_a_playbook_can_be_found_with_words():
    from rescuekit.broker.readers import READ_OPERATIONS

    read = READ_OPERATIONS["playbook"].run
    assert read({"id": "lx-14"}).startswith("LX-14")
    assert "LX-14" in read({"id": "no space left on device"})


@pytest.mark.parametrize("name", ["grub-install", "bootctl"])
def test_boot_loader_installers_need_the_whole_disk(name):
    disk = DiskIdentity("/dev/sda", "m", "s", 1)
    proposal = Proposal("1", "", ProposalKind.CHROOT, "/dev/sda2", "x", (), (name, "install"))
    with pytest.raises(RefusedError, match="--device /dev/sda"):
        check_whole_disk(proposal, (disk,))
    check_whole_disk(replace(proposal, devices=("/dev/sda",)), (disk,))


@pytest.mark.parametrize(
    ("words", "expected"),
    [("no space left", "LX-14"), ("grub rescue", "ARCH-01"), ("kernel panic", "LX-02")],
)
def test_a_few_words_find_a_playbook(words, expected):
    assert expected in [book.id for book in search(words)]
