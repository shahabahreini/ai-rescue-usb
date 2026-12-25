# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Reading the menus of the boot loaders. All of them end up as the same kind of entry."""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from rescuekit.systems.files import exists, inside, read_text
from rescuekit.systems.layout import InstalledSystem

GRUB_FOLDERS = ("boot/grub", "boot/grub2")
_EXTLINUX = ("boot/extlinux.conf", "boot/extlinux/extlinux.conf", "boot/syslinux/syslinux.cfg")
_LIMINE = ("limine.conf", "limine/limine.conf", "EFI/limine/limine.conf", "EFI/BOOT/limine.conf")
_GRUB_LINE = re.compile(r"^\s*(menuentry|submenu|linux(?:16|efi)?|initrd(?:16|efi)?)\s+(.+)$")
_QUOTED = re.compile(r"""^(['"])(.*?)\1""")


@dataclass(frozen=True, slots=True)
class MenuEntry:
    loader: str
    source: str  # the file it was read from
    title: str
    base: Path  # where its paths start
    kernel: str = ""
    initramfs: tuple[str, ...] = ()
    options: str = ""

    def file(self, root: Path, name: str, subvolume: str = "") -> Path | None:
        """The file `name` means. GRUB paths can start at /boot or at the Btrfs volume."""
        relative = name.lstrip("/")
        choices = [inside(self.base, relative), inside(root, relative)]
        choices.append(inside(root, f"boot/{relative}"))
        if subvolume and relative.startswith(f"{subvolume}/"):
            choices.append(inside(root, relative[len(subvolume) + 1 :]))
        return next((path for path in choices if path.is_file()), None)


def _clean(name: str) -> str:
    """Drop a device in front of a path, such as ($root)/vmlinuz or boot():/vmlinuz."""
    name = re.sub(r"^\([^)]*\)", "", name.strip("\"'"))
    return re.sub(r"^\w+\([^)]*\):", "", name).split("#", 1)[0]


def parse_grub(text: str, source: str, base: Path) -> list[MenuEntry]:
    entries: list[MenuEntry] = []
    title, kernel, options = "", "", ""
    images: tuple[str, ...] = ()

    def finish() -> None:
        if kernel:
            entries.append(MenuEntry("grub", source, title, base, kernel, images, options))

    for line in text.splitlines():
        match = _GRUB_LINE.match(line)
        if not match:
            continue
        word, rest = match[1], match[2]
        if word in {"menuentry", "submenu"}:
            finish()
            kernel, images, options = "", (), ""
            quoted = _QUOTED.match(rest)
            title = quoted[2] if quoted else rest
        elif word.startswith("linux"):
            name, _, options = rest.partition(" ")
            kernel = _clean(name)
        else:
            images = tuple(_clean(item) for item in rest.split())
    finish()
    return [entry for entry in entries if "$" not in entry.kernel]


def parse_loader_entry(text: str, source: str, base: Path, loader: str) -> MenuEntry | None:
    """One file of the Boot Loader Specification, used by systemd-boot and by Fedora's GRUB."""
    values: dict[str, list[str]] = {}
    for line in text.splitlines():
        key, _, value = line.strip().partition(" ")
        if value and not key.startswith("#"):
            values.setdefault(key, []).append(value.strip())
    kernel = (values.get("linux") or values.get("efi") or values.get("uki") or [""])[0]
    if not kernel:
        return None
    images = tuple(
        item for value in values.get("initrd", []) for item in value.split() if "$" not in item
    )
    title = values.get("title", [source])[0]
    return MenuEntry(
        loader, source, title, base, kernel, images, " ".join(values.get("options", []))
    )


def parse_limine(text: str, source: str, base: Path) -> list[MenuEntry]:
    entries: list[MenuEntry] = []
    title, values, images = "", dict[str, str](), list[str]()

    def finish() -> None:
        kernel = values.get("path") or values.get("kernel_path") or ""
        if kernel and values.get("protocol", "linux") == "linux":
            options = values.get("cmdline") or values.get("kernel_cmdline") or ""
            entries.append(
                MenuEntry("limine", source, title, base, _clean(kernel), tuple(images), options)
            )

    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("/"):
            finish()
            title, values, images = stripped.lstrip("/+ "), {}, []
            continue
        key, colon, value = stripped.partition(":")
        if not colon or key.startswith("#"):
            continue
        if key.strip().lower() == "module_path":
            images.append(_clean(value.strip()))
        else:
            values[key.strip().lower()] = value.strip()
    finish()
    return entries


def parse_extlinux(text: str, source: str, base: Path) -> list[MenuEntry]:
    entries: list[MenuEntry] = []
    title, kernel, options = "", "", ""
    images: tuple[str, ...] = ()

    def finish() -> None:
        if kernel:
            entries.append(MenuEntry("extlinux", source, title, base, kernel, images, options))

    for line in text.splitlines():
        key, _, value = line.strip().partition(" ")
        value = value.strip()
        match key.upper():
            case "LABEL":
                finish()
                title, kernel, images, options = value, "", (), ""
            case "KERNEL" | "LINUX" if not value.endswith((".c32", ".bin")):
                kernel = value
            case "INITRD":
                images = tuple(value.split(","))
            case "APPEND":
                options = value
                found = re.search(r"\binitrd=(\S+)", value)
                images = images or (tuple(found[1].split(",")) if found else ())
    finish()
    return entries


def loader_folders(system: InstalledSystem, efi: list[Path]) -> Iterator[tuple[Path, str]]:
    """Places with entry files, and which loader reads them."""
    root = system.root or Path()
    uses_grub = any(exists(root, folder) for folder in GRUB_FOLDERS)
    seen = set()
    for base in (*efi, root / "boot", root / "efi"):
        folder = base / "loader/entries"
        if not folder.is_dir():
            continue
        # The same partition can be mounted twice while it is checked.
        info = folder.stat()
        if (info.st_dev, info.st_ino) in seen:
            continue
        seen.add((info.st_dev, info.st_ino))
        yield base, "grub" if uses_grub and base == root / "boot" else "systemd-boot"


def read_menus(system: InstalledSystem, efi: list[Path]) -> list[MenuEntry]:
    root = system.root
    if root is None:
        return []
    entries: list[MenuEntry] = []
    for folder in GRUB_FOLDERS:
        name = f"{folder}/grub.cfg"
        entries += parse_grub(read_text(root, name), f"/{name}", root)
    for base, loader in loader_folders(system, efi):
        for path in sorted((base / "loader/entries").glob("*.conf")):
            entry = parse_loader_entry(
                read_text(base, str(path.relative_to(base))), path.name, base, loader
            )
            entries += [entry] if entry else []
    for name in _EXTLINUX:
        entries += parse_extlinux(read_text(root, name), f"/{name}", inside(root, "boot"))
    for base in dict.fromkeys((root / "boot", *efi)):
        for name in _LIMINE:
            entries += parse_limine(read_text(base, name), name, base)
    unique = {(e.loader, e.source, e.title, e.kernel, e.options): e for e in entries}
    return list(unique.values())


def used_loaders(system: InstalledSystem, efi: list[Path], entries: list[MenuEntry]) -> list[str]:
    """Which boot loaders this system is set up for. More than one is possible."""
    root = system.root or Path()
    found = {entry.loader for entry in entries}
    if any(exists(root, folder) for folder in GRUB_FOLDERS):
        found.add("grub")
    for base in efi:
        if (base / "EFI/systemd").is_dir() or (base / "loader/loader.conf").is_file():
            found.add("systemd-boot")
        if (base / "EFI/refind").is_dir():
            found.add("rEFInd")
        if any((base / name).is_file() for name in _LIMINE):
            found.add("limine")
        if any((base / "EFI/Linux").glob("*.efi")):
            found.add("unified kernel image")
    return sorted(found)
