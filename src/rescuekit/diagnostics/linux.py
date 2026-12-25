# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Why an installed Linux does not start: its menu, kernels, initramfs images and settings."""

import re
from dataclasses import dataclass, field
from pathlib import Path

from rescuekit.core.models import BlockDevice, Finding, info, warning
from rescuekit.diagnostics.bootfiles import (
    DamagedError,
    Initramfs,
    read_initramfs,
    read_kernel,
)
from rescuekit.diagnostics.menus import GRUB_FOLDERS, MenuEntry
from rescuekit.disks.unlock import is_encrypted
from rescuekit.systems.files import exists, inside, read_text
from rescuekit.systems.identify import Family
from rescuekit.systems.layout import (
    InstalledSystem,
    free_share,
    parse_fstab,
    resolve_spec,
    storage_chain,
)

_REBUILD = {
    Family.DEBIAN: "update-initramfs -c -k {version}",
    Family.POP: "update-initramfs -c -k {version}",
    Family.FEDORA: "dracut --force /boot/initramfs-{version}.img {version}",
    Family.SUSE: "dracut --force /boot/initrd-{version} {version}",
    Family.ARCH: "mkinitcpio -P",
    Family.ALPINE: "mkinitfs {version}",
    Family.GENTOO: "dracut --force --kver {version}",
}
_MENU = {
    Family.DEBIAN: "grub-mkconfig -o /boot/grub/grub.cfg",
    Family.POP: "grub-mkconfig -o /boot/grub/grub.cfg",
    Family.FEDORA: "grub2-mkconfig -o /boot/grub2/grub.cfg",
    Family.SUSE: "grub2-mkconfig -o /boot/grub2/grub.cfg",
}
_IMAGES = ("initramfs*", "initrd*", "booster*")
_IMAGE_ENDING = re.compile(r"\.(old|bak|dpkg-bak|png|txt)$|kdump")
_STOPS = re.compile(
    r"(?:^|\s)(rd\.break\S*|break(?:=\S+)?|init=/bin/\w*sh"
    r"|(?:systemd\.unit=)?(?:emergency|rescue)\.target)(?=\s|$)"
)
_RECOVERY = re.compile(r"recovery|rescue|fallback|emergency|single", re.I)
_MIN_FREE = 0.02
_ENOUGH_FREE = 1024**3  # 2% of a large disk is still a lot of space
_NO_BOOT_FILES = {Family.NIXOS, Family.OSTREE}  # their kernels are found through the menu


@dataclass(slots=True)
class LinuxCheck:
    system: InstalledSystem
    devices: list[BlockDevice]
    entries: list[MenuEntry]
    loaders: list[str]
    uefi: bool
    drivers: frozenset[str] = frozenset()  # that this PC needs to reach the system's disk
    findings: list[Finding] = field(default_factory=list)

    @property
    def root(self) -> Path:
        assert self.system.root is not None  # noqa: S101 - only mounted systems get here
        return self.system.root

    @property
    def family(self) -> Family:
        return self.system.identity.family

    def add(self, finding: Finding) -> None:
        if finding not in self.findings:
            self.findings.append(finding)

    def rebuild(self, version: str) -> str:
        command = _REBUILD.get(self.family, "Build it again with the system's own tool")
        return command.format(version=version or "KERNEL_VERSION")

    def menu_command(self) -> str:
        return _MENU.get(self.family, "grub-mkconfig -o /boot/grub/grub.cfg")


def _known(check: LinuxCheck, spec: str) -> bool:
    """Whether a device exists. Unknown is not missing while something is still locked."""
    return resolve_spec(spec, check.devices) is not None


def _something_locked(check: LinuxCheck) -> bool:
    parents = {parent for device in check.devices for parent in device.parents}
    return any(is_encrypted(item) and item.path not in parents for item in check.devices)


def _missing(check: LinuxCheck, title: str, detail: str, playbook: str) -> None:
    if _something_locked(check):
        note = f"{detail} It may be on a disk that is still locked."
        check.add(info(title, note, playbook))
    else:
        check.add(warning(title, detail, playbook))


def _device_options(options: str) -> list[tuple[str, str]]:
    """Every device that a kernel command line names, with the option that names it."""
    found = []
    for word in options.split():
        key, equals, value = word.partition("=")
        if not equals or "$" in value:
            continue
        if key in {"root", "resume"} and value.startswith(("UUID=", "PARTUUID=", "LABEL=", "/dev")):
            found.append((key, value))
        elif key == "cryptdevice":
            found.append((key, value.rsplit(":", 1)[0] if value.count(":") else value))
        elif key in {"rd.luks.uuid", "rd.luks.name"}:
            found.append((key, "UUID=" + value.split("=")[0].removeprefix("luks-")))
        elif key == "rd.lvm.lv" and "/" in value:
            found.append((key, f"/dev/{value}"))
    return found


def check_menu(check: LinuxCheck) -> None:
    for entry in check.entries:
        for name in (entry.kernel, *entry.initramfs):
            if not entry.file(check.root, name, check.system.subvolume):
                title = "The boot menu names a file that does not exist"
                detail = f"{name} in {entry.source} ({entry.title})"
                playbook = "ARCH-08" if "limine" in str(entry.source) else "ARCH-07"
                check.add(warning(title, detail, playbook))
        for option, spec in _device_options(entry.options):
            if not _known(check, spec):
                detail = f"{option}={spec} in {entry.source} ({entry.title})"
                if option == "resume":
                    title = "The kernel is told to resume from a missing device"
                    _missing(check, title, detail, "RPM-05")
                else:
                    title = "The kernel is told to use a disk that does not exist"
                    _missing(check, title, detail, "LX-01")
        stops = _STOPS.search(entry.options)
        if stops and not _RECOVERY.search(entry.title):
            title = f"The boot menu stops startup on purpose with '{stops[1]}'"
            check.add(warning(title, f"{entry.title} in {entry.source}", "RPM-06"))
        stateroot = re.search(r"\bostree=(\S+)", entry.options)
        if stateroot and not exists(check.root, stateroot[1]):
            title = "The boot menu names a deployment that does not exist"
            check.add(warning(title, stateroot[1], "OST-04"))


_SEARCH = re.compile(
    r"--set=\S+\s+(?:--\S+\s+)*([0-9a-fA-F]{4}-[0-9a-fA-F]{4}|[0-9a-fA-F-]{16,36})"
)
_GRUB_START = re.compile(r"^\s*(menuentry|blscfg|configfile|source)\b", re.M)


def check_grub(check: LinuxCheck) -> None:
    root, command = check.root, check.menu_command()
    folder = next((name for name in GRUB_FOLDERS if exists(root, name)), None)
    if folder is None:
        return
    text = read_text(root, f"{folder}/grub.cfg")
    if not inside(root, f"{folder}/grub.cfg").is_file():
        if check.loaders == ["grub"]:
            check.add(warning("GRUB has no menu file", f"Write it again: {command}", "RPM-01"))
        return
    if not _GRUB_START.search(text):
        title = "GRUB's menu file is empty or damaged"
        check.add(warning(title, f"Write it again: {command}", "RPM-01"))
        return
    if text.count("{") != text.count("}"):
        title = "GRUB's menu file is cut off"
        check.add(warning(title, f"Its brackets do not match. Write it again: {command}", "RPM-01"))
    for value in sorted(set(_SEARCH.findall(text))):
        if not _known(check, f"UUID={value}"):
            title = "GRUB looks for a disk that does not exist"
            detail = f"{folder}/grub.cfg names UUID {value}. Write it again: {command}"
            _missing(check, title, detail, "ARCH-05")
    if "blscfg" in text and not check.entries:
        title = "GRUB's menu has no entries"
        detail = "They are files in /boot/loader/entries, and none is there."
        check.add(warning(title, detail, "RPM-01"))
    _check_grub_files(check, folder)


def _check_grub_files(check: LinuxCheck, folder: str) -> None:
    platform = "x86_64-efi" if check.uefi else "i386-pc"
    if exists(check.root, f"{folder}/{platform}/normal.mod"):
        return
    # Signed GRUB programs have their modules built in, so many UEFI systems have no such folder.
    if check.uefi and check.family in {Family.FEDORA, Family.DEBIAN, Family.POP, Family.SUSE}:
        return
    other = "i386-pc" if check.uefi else "x86_64-efi"
    if exists(check.root, f"{folder}/{other}/normal.mod"):
        mode = "BIOS" if check.uefi else "UEFI"
        title = f"GRUB is installed for {mode} mode, but this PC started in the other mode"
        detail = f"If it always started in {mode} mode, restart this stick in {mode} mode."
        check.add(info(title, detail, "FW-03"))
        if (check.root / folder / platform).is_dir() or not check.uefi:
            title = f"GRUB's files for {platform} are missing"
            check.add(warning(title, "grub-install restores them.", "ARCH-01"))
        return
    title = f"GRUB's files for {platform} are missing"
    check.add(warning(title, "grub-install restores them.", "ARCH-01"))


def _boot_files(check: LinuxCheck, patterns: tuple[str, ...]) -> list[Path]:
    boot = check.root / "boot"
    found = {path for pattern in patterns for path in boot.glob(pattern) if path.is_file()}
    return sorted(path for path in found if not _IMAGE_ENDING.search(path.name))


def modules_folder(root: Path, version: str) -> Path | None:
    choices = (inside(root, f"{base}/modules/{version}") for base in ("usr/lib", "lib"))
    return next((path for path in choices if path.is_dir()), None)


def installed_versions(root: Path) -> list[str]:
    found = {
        path.name
        for base in ("usr/lib/modules", "lib/modules")
        for path in inside(root, base).glob("*")
        if (path / "modules.dep").is_file() or (path / "kernel").is_dir()
    }
    return sorted(found)


def check_kernels(check: LinuxCheck) -> dict[Path, str]:
    """Check each kernel, and return the versions of the good ones."""
    root = check.root
    kernels = {path: path for path in _boot_files(check, ("vmlinuz*", "kernel-*", "bzImage*"))}
    for entry in check.entries:
        path = entry.file(root, entry.kernel, check.system.subvolume)
        if path and path.suffix != ".efi":
            kernels.setdefault(path, path)
    if not kernels:
        copies = [f"/{p.relative_to(root)}" for p in root.glob("usr/lib/modules/*/vmlinuz")]
        unified = "unified kernel image" in check.loaders
        if not unified and check.family not in _NO_BOOT_FILES:
            detail = f"A copy is in {copies[-1]}." if copies else "Reinstall the kernel package."
            check.add(warning("There is no kernel in /boot", detail, "LX-02"))
        return {}
    versions: dict[Path, str] = {}
    installed = installed_versions(root)
    for path in kernels:
        try:
            version = read_kernel(path).version
        except (DamagedError, OSError) as error:
            detail = f"{error} Restore it, or reinstall the kernel package."
            check.add(warning(f"The kernel {path.name} is damaged", detail, "LX-02"))
            continue
        versions[path] = version
        if version and check.family not in _NO_BOOT_FILES and not modules_folder(root, version):
            have = ", ".join(installed) or "none"
            title = f"The kernel {path.name} has no modules"
            detail = f"It is version {version}. Modules are installed for: {have}."
            check.add(warning(title, detail, "RPM-07"))
    if len(set(versions.values())) > 1:
        names = ", ".join(sorted(path.name for path in versions))
        title = f"{check.system.title} has more than one kernel"
        check.add(info(title, f"If one fails, choose another in the boot menu: {names}", "DEB-02"))
    return versions


def _image_for(check: LinuxCheck, kernel: Path, version: str) -> list[Path]:
    """The initramfs images that the menu, or else the file names, pair with this kernel."""
    found: list[Path] = []
    for entry in check.entries:
        if entry.file(check.root, entry.kernel, check.system.subvolume) == kernel:
            files = (entry.file(check.root, n, check.system.subvolume) for n in entry.initramfs)
            found += [path for path in files if path and "ucode" not in path.name]
    if not found:
        flavour = re.sub(r"^(vmlinuz|kernel)-?", "", kernel.name)
        for path in _boot_files(check, _IMAGES):
            if (version and version in path.name) or (
                flavour and re.fullmatch(rf"init\w+-{re.escape(flavour)}(\.img)?", path.name)
            ):
                found.append(path)
    return list(dict.fromkeys(found))


def _built_in(root: Path, version: str) -> set[str]:
    folder = modules_folder(root, version)
    text = read_text(folder, "modules.builtin") if folder else ""
    return {Path(line).name.split(".ko")[0].replace("-", "_") for line in text.splitlines()}


def _storage_needs(check: LinuxCheck) -> list[tuple[str, tuple[str, ...]]]:
    """What the root filesystem needs before it can be mounted, with any of the parts that do."""
    chain = storage_chain(check.system, check.devices)
    kinds = {device.kind for device in chain}
    types = {device.fstype for device in chain}
    needs: list[tuple[str, tuple[str, ...]]] = [
        (f"the {check.system.device.fstype} filesystem", (check.system.device.fstype,))
    ]
    if "crypto_LUKS" in types:
        needs.append(("encryption", ("cryptsetup", "systemd-cryptsetup")))
    if "lvm" in kinds:
        needs.append(("LVM", ("lvm",)))
    if any(kind.startswith("raid") for kind in kinds):
        needs.append(("RAID", ("mdadm",)))
    needs += [(f"this PC's disk controller ({name})", (name,)) for name in sorted(check.drivers)]
    return needs


def check_initramfs(check: LinuxCheck, kernels: dict[Path, str]) -> None:
    images = _boot_files(check, _IMAGES)
    named = any(
        entry.file(check.root, name, check.system.subvolume)
        for entry in check.entries
        for name in entry.initramfs
    )
    if kernels and not images and not named and check.family not in _NO_BOOT_FILES:
        text = check.rebuild(next(iter(kernels.values())))
        finding = warning if check.family is not Family.GENTOO else info
        check.add(finding("There is no initramfs in /boot", f"Build it: {text}", "GEN-03"))
        return
    read: dict[Path, Initramfs] = {}
    checked: set[Path] = set()
    for kernel, version in kernels.items():
        paired = _image_for(check, kernel, version)
        if images and not paired and version and check.family not in _NO_BOOT_FILES:
            title = f"The kernel {kernel.name} has no initramfs"
            check.add(warning(title, f"Build it: {check.rebuild(version)}", "GEN-03"))
        for path in paired:
            if path in checked:
                continue
            checked.add(path)
            try:
                read[path] = read_initramfs(path)
            except (DamagedError, OSError) as error:
                title = f"{path.name} is empty or damaged"
                detail = f"{error} Build it again: {check.rebuild(version)}"
                check.add(warning(title, detail, "GEN-03"))
                continue
            _check_contents(check, path, read[path], version)


def _check_contents(check: LinuxCheck, path: Path, image: Initramfs, version: str) -> None:
    again = f"Build it again: {check.rebuild(version)}"
    if version and image.versions and version not in image.versions:
        title = f"{path.name} belongs to another kernel"
        detail = f"It holds modules for {', '.join(sorted(image.versions))}, not {version}. {again}"
        check.add(warning(title, detail, "LX-02"))
        return
    built_in = _built_in(check.root, version)
    if not image.modules and not built_in:
        return  # it cannot be told which drivers are missing
    have = image.modules | image.programs | built_in
    for what, parts in _storage_needs(check):
        if not any(part.replace("-", "_") in have or part in have for part in parts):
            title = f"{path.name} lacks support for {what}"
            detail = f"Without it the root filesystem cannot be found. {again}"
            playbook = "LX-04" if what == "encryption" else "DEB-04"
            check.add(warning(title, detail, playbook))
    keyboards = {"usbhid", "hid_generic", "atkbd"}
    encrypted = any(i.fstype == "crypto_LUKS" for i in storage_chain(check.system, check.devices))
    if encrypted and not keyboards & have:
        title = f"{path.name} has no keyboard driver"
        detail = f"The passphrase of the encrypted disk cannot be typed. {again}"
        check.add(warning(title, detail, "ARCH-04"))


def check_mounts(check: LinuxCheck) -> None:
    """Entries that name a device this PC does not have stop many systems at startup."""
    text = read_text(check.root, "etc/fstab")
    for entry in parse_fstab(text):
        named = entry.spec.startswith(("UUID=", "LABEL=", "PARTUUID=", "/dev/disk/by-uuid/"))
        if not named or _known(check, entry.spec):
            continue
        title = f"fstab mounts {entry.path} from a missing device"
        if entry.is_optional:
            check.add(info(title, f"{entry.spec}. It is marked as optional.", "LX-03"))
        else:
            _missing(check, title, f"{entry.spec} in /etc/fstab", "LX-03")
    for line in read_text(check.root, "etc/crypttab").splitlines():
        fields = line.split()
        if len(fields) < 2 or line.lstrip().startswith("#"):  # noqa: PLR2004
            continue
        if fields[1].startswith("UUID=") and not _known(check, fields[1]) and "nofail" not in line:
            title = f"crypttab opens {fields[0]} from a missing device"
            check.add(warning(title, f"{fields[1]} in /etc/crypttab", "LX-04"))


def check_essentials(check: LinuxCheck) -> None:
    """Faults without a name of their own that still stop every Linux."""
    root, problem = check.root, "LX-09"
    if check.family in _NO_BOOT_FILES:
        return
    missing = [name for name in ("bin", "sbin", "lib") if not exists(root, name)]
    if missing:
        names = ", ".join(f"/{name}" for name in missing)
        detail = "Most systems have links there to folders in /usr. Nothing can run without them."
        check.add(warning(f"{names} does not exist", detail, problem))
    inits = ("sbin/init", "usr/lib/systemd/systemd", "lib/systemd/systemd", "usr/sbin/init")
    if not any(exists(root, name) for name in inits):
        title = "The first program of the system is missing"
        check.add(warning(title, "There is no /sbin/init. Reinstall systemd or OpenRC.", problem))
    target = inside(root, "etc/systemd/system") / "default.target"
    if target.is_symlink() and not inside(root, "etc/systemd/system/default.target").exists():
        title = "The default startup target does not exist"
        check.add(
            warning(title, f"/etc/systemd/system/default.target -> {target.readlink()}", problem)
        )
    elif re.search(
        r"(emergency|rescue)\.target", str(target.readlink() if target.is_symlink() else "")
    ):
        title = "The system is set to start in rescue mode"
        check.add(warning(title, f"default.target -> {target.readlink()}", "RPM-06"))
    for name in ("etc/passwd", "etc/fstab"):
        path = inside(root, name)
        if path.is_file() and not path.stat().st_size:
            check.add(warning(f"/{name} is empty", "Restore it from a backup.", problem))
    for name in ("", "boot", "boot/efi", "efi"):
        path = inside(root, name)
        if (name == "" or path.is_mount()) and path.is_dir():
            free, share = free_share(path)
            if share < _MIN_FREE and free < _ENOUGH_FREE:
                detail = f"{free // (1024 * 1024)} MiB are free. Updates and new kernels fail."
                playbook = "FW-08" if name else "LX-14"
                check.add(warning(f"/{name} of {check.system.place} is full", detail, playbook))


def check_boot_mount(check: LinuxCheck) -> None:
    """/boot can be empty because its partition is not in fstab any more."""
    boot = check.root / "boot"
    if check.family in _NO_BOOT_FILES or not boot.is_dir() or any(boot.iterdir()):
        return
    mounted = {item.path for item in check.system.mounts}
    if "/boot" not in mounted and check.system.identity.family is not Family.OSTREE:
        title = f"/boot of {check.system.place} is empty"
        detail = "Its partition is missing from fstab, or the boot files were deleted."
        check.add(warning(title, detail, "LX-05"))


def check_linux(check: LinuxCheck) -> list[Finding]:
    boot = check.root / "boot"
    check_boot_mount(check)
    if boot.is_dir() and any(boot.iterdir()):
        check_grub(check)
        check_menu(check)
        check_initramfs(check, check_kernels(check))
    check_mounts(check)
    check_essentials(check)
    return check.findings
