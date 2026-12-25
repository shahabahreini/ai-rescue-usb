# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""The read operations an agent can ask for. There is no way to pass a shell string.

To add an operation, write a function that validates its arguments and list it in
READ_OPERATIONS.
"""

import os
import stat
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from rescuekit.core.command import run_command
from rescuekit.core.errors import RefusedError, RescueError
from rescuekit.core.models import BlockDevice
from rescuekit.core.paths import SHARED_REPORT_FILE, TARGET_ROOT
from rescuekit.core.text import human_size, visible
from rescuekit.diagnostics.packages import describe_damage, recent_changes
from rescuekit.disks.devices import get_device, list_block_devices
from rescuekit.disks.mounts import is_mounted
from rescuekit.playbooks import all_playbooks, get_playbook, search
from rescuekit.systems.files import inside

MAX_OUTPUT = 200_000
_MAX_ENTRIES = 2000

_SECRET_NAMES = {
    "shadow", "shadow-", "gshadow", "gshadow-", "sam", "security", "system.sav", "ntds.dit",
    ".env", ".netrc", ".pgpass", ".git-credentials", "credentials", "credentials.json",
    "auth.json", ".credentials.json", "login.keyring", "logins.json", "key4.db", "cookies",
    "wpa_supplicant.conf", "crypttab.key",
}  # fmt: skip
_SECRET_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".kdbx", ".jks", ".keyring", ".nmconnection"}
_SECRET_FOLDERS = {".ssh", ".gnupg", ".aws", ".password-store", "system-connections", "private"}
_SECRET_CONTENT = (b"PRIVATE KEY-----", b"PuTTY-User-Key-File")


def is_secret(path: PurePosixPath) -> bool:
    name = path.name.lower()
    folders = {part.lower() for part in path.parts[:-1]}
    if name.endswith(".pub") and name.startswith(("id_", "ssh_host_")):
        return False
    return (
        name in _SECRET_NAMES
        or PurePosixPath(name).suffix in _SECRET_SUFFIXES
        or name.startswith("id_")
        or (name.startswith("ssh_host_") and name.endswith("_key"))
        or bool(folders & _SECRET_FOLDERS)
    )


def resolve_target_path(raw: str, root: Path = TARGET_ROOT) -> Path:
    """Resolve a path inside the broken system, following links as that system would.

    An absolute link starts again at `root`, and `..` stops there, so no path can leave it.
    """
    if "\0" in raw:
        raise RefusedError("The path contains a null byte.")
    root_text = str(root)
    if raw == root_text or raw.startswith(root_text + "/"):
        raw = raw[len(root_text) :]
    if ".." in PurePosixPath(raw).parts:
        raise RefusedError("The path may not contain '..'.")
    try:
        path = inside(root, raw)
    except OSError as error:
        raise RefusedError("The path has too many links.") from error
    resolved = path.relative_to(root)
    if is_secret(PurePosixPath("/", resolved)) or is_secret(PurePosixPath("/", raw)):
        raise RefusedError("This file can hold passwords or private keys, so it is not shared.")
    return path


def read_file(raw: str, *, tail: bool = False, root: Path = TARGET_ROOT) -> str:
    path = resolve_target_path(raw, root)
    try:
        handle = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as error:
        raise RescueError(f"Cannot open {raw}: {error.strerror}") from error
    with os.fdopen(handle, "rb") as file:
        info = os.fstat(file.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise RefusedError(f"{raw} is not a regular file.")
        cut = info.st_size > MAX_OUTPUT
        if cut and tail:
            file.seek(-MAX_OUTPUT, os.SEEK_END)
        data = file.read(MAX_OUTPUT)
    if any(marker in data for marker in _SECRET_CONTENT):
        raise RefusedError("This file contains a private key, so it is not shared.")
    note = f"\n[{human_size(info.st_size)} in total, {human_size(MAX_OUTPUT)} shown]" if cut else ""
    return data.decode("utf-8", errors="replace") + note


def list_directory(raw: str, root: Path = TARGET_ROOT) -> str:
    path = resolve_target_path(raw, root)
    if not path.is_dir():
        raise RescueError(f"{raw} is not a folder.")
    lines = []
    for entry in sorted(path.iterdir())[:_MAX_ENTRIES]:
        info = entry.lstat()
        link = f" -> {entry.readlink()}" if stat.S_ISLNK(info.st_mode) else ""
        mode = stat.filemode(info.st_mode)
        lines.append(f"{mode} {info.st_uid}:{info.st_gid} {info.st_size:>12} {entry.name}{link}")
    return "\n".join(lines) or "(empty)"


def _run(*argv: str, timeout: float = 60) -> str:
    result = run_command(argv, timeout=timeout)
    text = "\n".join(part for part in (result.stdout.strip(), result.stderr.strip()) if part)
    return f"{text}\n[exit code {result.returncode}]"


def _device(args: Mapping[str, str]) -> BlockDevice:
    return get_device(args["device"])


def _check_filesystem(args: Mapping[str, str]) -> str:
    device = _device(args)
    checks = {
        "ext2": ("e2fsck", "-fn"),
        "ext3": ("e2fsck", "-fn"),
        "ext4": ("e2fsck", "-fn"),
        "xfs": ("xfs_repair", "-n"),
        "btrfs": ("btrfs", "check", "--readonly"),
        "vfat": ("fsck.fat", "-n"),
        "exfat": ("fsck.exfat", "-n"),
    }
    if device.fstype not in checks:
        raise RescueError(f"There is no read-only check for '{device.fstype or 'unknown'}'.")
    if not device.read_only:
        raise RefusedError(f"{device.path} is not locked, so it was not checked.")
    return _run(*checks[device.fstype], device.path, timeout=900)


def _filesystem_info(args: Mapping[str, str]) -> str:
    device = _device(args)
    if device.fstype.startswith("ext"):
        return _run("dumpe2fs", "-h", device.path)
    if device.fstype == "crypto_LUKS":
        return _run("cryptsetup", "luksDump", device.path)
    if device.fstype == "btrfs":
        return _run("btrfs", "inspect-internal", "dump-super", device.path)
    return _run("blkid", "--probe", device.path)


def _journal(args: Mapping[str, str]) -> str:
    if not is_mounted(TARGET_ROOT):
        raise RescueError("No system is selected.")
    folder = resolve_target_path("/var/log/journal")
    priority = args.get("priority", "err")
    if priority not in {"emerg", "alert", "crit", "err", "warning", "notice", "info"}:
        raise RefusedError("Unknown priority.")
    argv = ["journalctl", "-D", str(folder), "-p", priority, "-n", "400", "--no-pager"]
    return _run(*argv)


def _report(_args: Mapping[str, str]) -> str:
    try:
        return SHARED_REPORT_FILE.read_text(encoding="utf-8")
    except FileNotFoundError as error:
        raise RescueError("There is no report yet. Ask the operator to run Diagnose.") from error


def _list_devices(_args: Mapping[str, str]) -> str:
    return "\n".join(
        f"{item.path}\t{item.kind}\t{human_size(item.size)}\t{item.fstype or '-'}\t"
        f"{item.label or '-'}\t{item.uuid or '-'}\t{','.join(item.mountpoints) or '-'}"
        for item in list_block_devices()
    )


def _selected_root() -> Path:
    if not is_mounted(TARGET_ROOT):
        raise RescueError("No system is selected. Ask the operator to select one under Disks.")
    return TARGET_ROOT


def _changes(_args: Mapping[str, str]) -> str:
    return "\n".join(recent_changes(_selected_root())) or "No package log was found."


def _packages(_args: Mapping[str, str]) -> str:
    return describe_damage(_selected_root())


def _playbook(args: Mapping[str, str]) -> str:
    """One playbook by its ID. Assistants also try words here, so those are searched."""
    name = args["id"]
    if name.strip().upper() in all_playbooks():
        return get_playbook(name).text()
    return f"'{name}' is not an ID. These fit the words:\n{_playbooks({'text': name})}"


def _playbooks(args: Mapping[str, str]) -> str:
    text = args.get("text", "")
    books = search(text) if text else list(all_playbooks().values())
    return "\n".join(f"{book.id}  {book.title}" for book in books) or (
        "Nothing fits. Read `rescue read playbook LX-13` for unknown problems."
    )


@dataclass(frozen=True, slots=True)
class ReadOperation:
    help: str
    run: Callable[[Mapping[str, str]], str]
    required: tuple[str, ...] = ()
    optional: tuple[str, ...] = ()


READ_OPERATIONS: dict[str, ReadOperation] = {
    "report": ReadOperation("The diagnostic report", _report),
    "lsblk": ReadOperation("Disks, partitions and volumes", _list_devices),
    "smart": ReadOperation(
        "Health data of one disk",
        lambda args: _run("smartctl", "--all", _device(args).path),
        ("device",),
    ),
    "partitions": ReadOperation(
        "Partition table of one disk",
        lambda args: _run("sfdisk", "--dump", _device(args).path),
        ("device",),
    ),
    "fs-info": ReadOperation("Filesystem or LUKS header", _filesystem_info, ("device",)),
    "fs-check": ReadOperation("Filesystem check without changes", _check_filesystem, ("device",)),
    "efi": ReadOperation("Firmware boot entries", lambda _args: _run("efibootmgr", "--verbose")),
    "dmesg": ReadOperation("Kernel messages of this session", lambda _args: _run("dmesg")),
    "journal": ReadOperation("Log of the broken system", _journal, (), ("priority",)),
    "playbooks": ReadOperation(
        "Known problems. Add a message or words to search", _playbooks, (), ("text",)
    ),
    "playbook": ReadOperation("How to handle one known problem", _playbook, ("id",)),
    "changes": ReadOperation("The last package changes of the broken system", _changes),
    "packages": ReadOperation("System files that are missing or empty", _packages),
    "ls": ReadOperation(
        "List a folder of the broken system",
        lambda args: list_directory(args["path"]),
        ("path",),
    ),
    "cat": ReadOperation(
        "Read a file of the broken system", lambda args: read_file(args["path"]), ("path",)
    ),
    "tail": ReadOperation(
        "Read the end of a file", lambda args: read_file(args["path"], tail=True), ("path",)
    ),
}


def run_reader(name: str, args: Mapping[str, str]) -> str:
    operation = READ_OPERATIONS.get(name)
    if operation is None:
        raise RefusedError(f"Unknown read operation '{name}'.")
    if missing := set(operation.required) - args.keys():
        raise RefusedError(f"'{name}' needs: {', '.join(sorted(missing))}")
    if unknown := args.keys() - set(operation.required) - set(operation.optional):
        raise RefusedError(f"'{name}' does not accept: {', '.join(sorted(unknown))}")
    text = operation.run(args)
    if len(text) > MAX_OUTPUT:
        text = text[:MAX_OUTPUT] + "\n[cut]"
    return visible(text, keep_newlines=True)
