import pytest

from rescuekit.core.errors import RefusedError
from rescuekit.core.models import ExtraMount, Proposal, ProposalKind
from rescuekit.repair.safeguards import check_fits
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
