# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Turning releng plus this repository plus a config into a complete Archiso profile."""

import json
import re
import shutil
import zipapp
from dataclasses import asdict
from pathlib import Path

from rescuebuild.config.schema import BuildConfig, Compression
from rescuebuild.image.packages import merge_packages, read_list
from rescuebuild.image.policies import policy_files
from rescuebuild.models.catalogue import resolve_model
from rescuebuild.project import BuildDefaults
from rescuekit.core.models import ImageManifest

_COMPRESSION = {
    Compression.SMALL: "'-comp' 'xz' '-Xbcj' 'x86' '-b' '1M' '-Xdict-size' '1M'",
    Compression.FAST: "'-comp' 'zstd' '-Xcompression-level' '6' '-b' '1M'",
}
# Paths whose owner or mode differs from root:root 644 (755 for folders).
_PERMISSIONS = {
    "/usr/local/bin/rescue": "0:0:755",
    "/usr/local/lib/rescue/selftest": "0:0:755",
    "/etc/ssh/sshd_config.d/10-rescue.conf": "0:0:600",
    "/etc/polkit-1/rules.d": "0:0:755",
}
_REMOVED_PERMISSIONS = ("/root/.automated_script.sh", "/usr/local/bin/Installation_guide")
_TITLE = "AI rescue USB"
_COW_SPACE = "cow_spacesize=1G"  # RAM limit for changes to the live system, used only on demand


def archive_url(snapshot: str) -> str:
    return f"https://archive.archlinux.org/repos/{snapshot.replace('-', '/')}/$repo/os/$arch"


def write_pacman_config(path: Path, snapshot: str, cache: str) -> None:
    """Point every repository at the dated archive, so equal configs give equal versions."""
    text = path.read_text("utf-8")
    text, count = re.subn(
        r"^Include\s*=\s*/etc/pacman\.d/mirrorlist$",
        f"Server = {archive_url(snapshot)}",
        text,
        flags=re.MULTILINE,
    )
    if not count:
        raise ValueError("releng's pacman.conf has no mirrorlist line to replace")
    # The download sandbox cannot start under x86_64 emulation. Signatures are still checked.
    options = f"[options]\nCacheDir = {cache}\nDisableSandboxSyscalls"
    path.write_text(text.replace("[options]", options, 1), "utf-8")


def _remove_paths(airootfs: Path, listed: list[str]) -> None:
    for name in listed:
        path = airootfs / name
        if path.is_symlink() or path.is_file():
            path.unlink()
        elif path.is_dir():
            shutil.rmtree(path)
        else:
            raise ValueError(f"paths.remove names a file releng lacks: {name}")


def _write_profiledef(path: Path, config: BuildConfig, defaults: BuildDefaults) -> None:
    snapshot = config.snapshot or defaults.snapshot
    text = path.read_text("utf-8")
    for name in _REMOVED_PERMISSIONS:
        text = re.sub(rf'^\s*\["{re.escape(name)}"\].*\n', "", text, flags=re.MULTILINE)
    lines = [
        "",
        "# Added by rescue-build.",
        f'iso_name="{defaults.iso_name}-{config.preset}"',
        f'iso_label="{defaults.iso_label_prefix}{snapshot.replace("-", "")}"',
        f'iso_publisher="{defaults.iso_name}"',
        f'iso_application="{_TITLE}"',
        f'iso_version="{snapshot.replace("-", ".")}"',
        f"airootfs_image_tool_options=({_COMPRESSION[config.compression]})",
        "file_permissions+=(",
        *(f'  ["{name}"]="{mode}"' for name, mode in _PERMISSIONS.items()),
        ")",
    ]
    path.write_text(text + "\n".join(lines) + "\n", "utf-8")


def _write_boot_menus(profile: Path) -> None:
    """Our name in both boot menus, more room for changes, and an entry that saves RAM."""
    entries = profile / "efiboot/loader/entries"
    main = entries / "01-archiso-linux.conf"
    text = main.read_text("utf-8").replace("%KERNEL_PARAMS%", f"{_COW_SPACE} %KERNEL_PARAMS%")
    text = re.sub(r"^title.*$", f"title    {_TITLE}", text, flags=re.MULTILINE)
    main.write_text(text, "utf-8")
    low = text.replace(_TITLE, f"{_TITLE} (little RAM: keep the stick in)")
    low = low.replace(_COW_SPACE, f"{_COW_SPACE} copytoram=n").replace("sort-key 01", "sort-key 02")
    (entries / "02-rescue-lowmem.conf").write_text(low, "utf-8")
    (entries / "02-archiso-speech-linux.conf").unlink()

    menu = profile / "syslinux/archiso_sys-linux.cfg"
    block = (
        "LABEL {label}\nTEXT HELP\n{help}\nENDTEXT\nMENU LABEL {title}\n"
        "LINUX /%INSTALL_DIR%/boot/%ARCH%/vmlinuz-linux\n"
        "INITRD /%INSTALL_DIR%/boot/%ARCH%/initramfs-linux.img\n"
        "APPEND archisobasedir=%INSTALL_DIR% archisosearchuuid=%ARCHISO_UUID% "
        f"{_COW_SPACE}{{extra}} %KERNEL_PARAMS%\n"
    )
    main_help = "Diagnose and repair this computer. All disks start read-only."
    low_help = "For computers with little memory. Leave the stick plugged in."
    menu.write_text(
        block.format(label="arch", help=main_help, title=_TITLE, extra="")
        + "\n"
        + block.format(
            label="lowmem", help=low_help, title=f"{_TITLE} (little RAM)", extra=" copytoram=n"
        ),
        "utf-8",
    )
    head = profile / "syslinux/archiso_head.cfg"
    head.write_text(head.read_text("utf-8").replace("Arch Linux", _TITLE), "utf-8")


def _write_text(root: Path, name: str, text: str) -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    path.write_text(text, "utf-8")


def _write_locale(airootfs: Path, config: BuildConfig) -> None:
    _write_text(airootfs, "etc/vconsole.conf", f"KEYMAP={config.keymap}\n")
    _write_text(airootfs, "etc/locale.conf", f"LANG={config.locale}\n")
    if config.locale != "C.UTF-8":
        _write_text(airootfs, "etc/locale.gen", f"{config.locale} UTF-8\n")
        hook = (
            "[Trigger]\nOperation = Install\nType = Package\nTarget = glibc\n\n"
            "[Action]\nDescription = Generating locales\nWhen = PostTransaction\n"
            "Depends = glibc\nExec = /usr/bin/locale-gen\n"
        )
        _write_text(airootfs, "etc/pacman.d/hooks/40-locale-gen.hook", hook)
    clock = airootfs / "etc/localtime"
    clock.unlink(missing_ok=True)
    clock.symlink_to(f"/usr/share/zoneinfo/{config.timezone}")


def _write_remote_access(airootfs: Path, config: BuildConfig) -> None:
    if not config.ssh_key:
        return
    _write_text(airootfs, "root/.ssh/authorized_keys", config.ssh_key.strip() + "\n")
    link = airootfs / "etc/systemd/system/multi-user.target.wants/sshd.service"
    link.symlink_to("/usr/lib/systemd/system/sshd.service")


def build_manifest(config: BuildConfig, defaults: BuildDefaults) -> ImageManifest:
    model = resolve_model(config)
    details = {}
    if model:
        details = {
            "name": model.name,
            "filename": model.filename,
            "sha256": model.sha256,
            "size_bytes": model.size_bytes,
            "limits": model.limits,
        }
    return ImageManifest(
        preset=config.preset,
        snapshot=config.snapshot or defaults.snapshot,
        agents=config.installed_agents,
        downloadable_agents=config.downloadable_agents,
        model=details,
        saved_credentials=config.saved_credentials,
    )


def write_runtime(source: Path, target: Path) -> None:
    """Pack rescuekit as one zipapp."""
    staging = target.with_suffix(".staging")
    shutil.copytree(source, staging / "rescuekit", ignore=shutil.ignore_patterns("__pycache__"))
    target.parent.mkdir(parents=True, exist_ok=True)
    zipapp.create_archive(staging, target, main="rescuekit.cli:run", compressed=True)
    shutil.rmtree(staging)


def prepare_profile(
    releng: Path,
    project: Path,
    config: BuildConfig,
    defaults: BuildDefaults,
    destination: Path,
    *,
    cache: str = "/cache",
) -> None:
    """Copy releng, then apply every difference. releng itself is never changed."""
    shutil.copytree(releng, destination, symlinks=True)
    source, airootfs = project / "profile", destination / "airootfs"
    _remove_paths(airootfs, read_list(source / "paths.remove"))
    shutil.copytree(source / "airootfs", airootfs, symlinks=True, dirs_exist_ok=True)

    package_file = destination / "packages.x86_64"
    packages = merge_packages(
        read_list(package_file),
        read_list(source / "packages.add"),
        read_list(source / "packages.remove"),
        config,
    )
    package_file.write_text("\n".join(packages) + "\n", "utf-8")

    write_pacman_config(destination / "pacman.conf", config.snapshot or defaults.snapshot, cache)
    _write_profiledef(destination / "profiledef.sh", config, defaults)
    _write_boot_menus(destination)
    _write_locale(airootfs, config)
    _write_remote_access(airootfs, config)
    write_runtime(project / "src/rescuekit", airootfs / "usr/local/lib/rescue/rescuekit.pyz")

    for name in ("LICENSE", "NOTICE"):
        text = (project / name).read_text("utf-8")
        _write_text(airootfs, f"usr/share/licenses/rescue-usb/{name}", text)

    manifest = build_manifest(config, defaults)
    _write_text(airootfs, "etc/rescue/image.json", json.dumps(asdict(manifest), indent=2) + "\n")
    policies = policy_files(config.effective_agents, manifest.model.get("name", ""))
    for name, text in policies.items():
        _write_text(airootfs, name, text)
