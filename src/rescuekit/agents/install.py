# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Verified download of an agent.

The vendor signs a manifest with the checksum of each binary. The signing key is accepted
only if it has the fingerprint in the registry, so a changed server is not enough.
"""

import hashlib
import json
import re
import tempfile
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from rescuekit.agents.registry import AgentSpec, DownloadSpec
from rescuekit.core.command import run_command
from rescuekit.core.errors import RescueError

Progress = Callable[[int, int], None]
_SMALL_FILE = 1024 * 1024
_CHUNK = 1024 * 1024
_TIMEOUT = 60
_VERSION = re.compile(r"\d+\.\d+\.\d+\Z")


def _open(url: str) -> Any:
    if not url.startswith("https://"):
        raise RescueError("Agents are only downloaded over https.")
    request = urllib.request.Request(url, headers={"User-Agent": "rescue-usb"})  # noqa: S310
    return urllib.request.urlopen(request, timeout=_TIMEOUT)  # noqa: S310 - https checked above


def _fetch_small(url: str) -> bytes:
    try:
        with _open(url) as response:
            data: bytes = response.read(_SMALL_FILE + 1)
    except OSError as error:
        raise RescueError(f"Could not download {url}: {error}") from error
    if len(data) > _SMALL_FILE:
        raise RescueError(f"{url} is larger than expected.")
    return data


def signed_by(status_output: str, fingerprint: str) -> bool:
    """Read gpg's machine output. VALIDSIG names the signing key and its primary key."""
    for line in status_output.splitlines():
        fields = line.split()
        if fields[:2] == ["[GNUPG:]", "VALIDSIG"] and fingerprint in (fields[2], fields[-1]):
            return True
    return False


def verify_signature(manifest: bytes, signature: bytes, key: bytes, fingerprint: str) -> None:
    with tempfile.TemporaryDirectory() as folder:
        home = Path(folder)
        files = {"manifest": manifest, "manifest.sig": signature, "key.asc": key}
        for name, data in files.items():
            (home / name).write_bytes(data)
        gpg = ["gpg", "--homedir", folder, "--batch", "--status-fd", "1"]
        run_command([*gpg, "--import", str(home / "key.asc")], check=True)
        result = run_command(
            [*gpg, "--verify", str(home / "manifest.sig"), str(home / "manifest")], timeout=60
        )
        run_command(["gpgconf", "--homedir", folder, "--kill", "all"])
    if not result.ok or not signed_by(result.stdout, fingerprint):
        raise RescueError("The signature of the download is not valid. Nothing was installed.")


def latest_version(spec: DownloadSpec) -> str:
    version = _fetch_small(f"{spec.base_url}/{spec.channel}").decode("ascii", "replace").strip()
    if not _VERSION.match(version):
        raise RescueError("The download server sent an unexpected version.")
    return version


def _save_verified(url: str, target: Path, checksum: str, size: int, progress: Progress) -> None:
    partial = target.with_suffix(".part")
    digest = hashlib.sha256()
    done = 0
    try:
        with _open(url) as response, partial.open("wb") as file:
            while chunk := response.read(_CHUNK):
                done += len(chunk)
                if done > size:
                    break
                digest.update(chunk)
                file.write(chunk)
                progress(done, size)
        if done != size or digest.hexdigest() != checksum:
            raise RescueError("The download does not match its checksum. Nothing was installed.")
        partial.chmod(0o755)
        partial.replace(target)
    except OSError as error:
        raise RescueError(f"The download stopped: {error}") from error
    finally:
        partial.unlink(missing_ok=True)


def install_agent(
    agent: AgentSpec, folder: Path, progress: Progress = lambda _done, _total: None
) -> Path:
    """Download the newest release into `folder` and return the path of the binary."""
    spec = agent.download
    if spec is None:
        raise RescueError(f"{agent.name} is part of the image and is not downloaded.")
    version = latest_version(spec)
    base = f"{spec.base_url}/{version}"
    manifest = _fetch_small(f"{base}/manifest.json")
    signature = _fetch_small(f"{base}/manifest.json.sig")
    verify_signature(manifest, signature, _fetch_small(spec.key_url), spec.key_fingerprint)
    try:
        data = json.loads(manifest)
        entry = data["platforms"][spec.platform]
        name, checksum, size = str(entry["binary"]), str(entry["checksum"]), int(entry["size"])
    except (ValueError, KeyError, TypeError) as error:
        raise RescueError("The release manifest has an unexpected format.") from error
    if data.get("version") != version or "/" in name:
        raise RescueError("The release manifest is for another version.")
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / agent.binary
    _save_verified(f"{base}/{spec.platform}/{name}", target, checksum, size, progress)
    return target
