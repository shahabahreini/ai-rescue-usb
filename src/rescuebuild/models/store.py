# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Downloading and verifying models."""

import hashlib
import shutil
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

from rescuebuild.models.catalogue import ModelSpec
from rescuebuild.project import model_cache

Progress = Callable[[int, int], None]  # bytes done, bytes in total (0 if unknown)
_CHUNK = 4 * 1024 * 1024
_TIMEOUT = 60
_PARTIAL_CONTENT = 206
_RANGE_ERROR = 416


class ModelError(RuntimeError):
    """A model that could not be fetched or does not match its checksum."""


def file_sha256(path: Path, progress: Progress = lambda _done, _total: None) -> str:
    digest = hashlib.sha256()
    total = path.stat().st_size
    done = 0
    with path.open("rb") as file:
        while chunk := file.read(_CHUNK):
            digest.update(chunk)
            done += len(chunk)
            progress(done, total)
    return digest.hexdigest()


def verify_model(
    path: Path, model: ModelSpec, progress: Progress = lambda _done, _total: None
) -> None:
    """Compare size and SHA256. A file that does not match is deleted."""
    size = path.stat().st_size
    if model.size_bytes and size != model.size_bytes:
        problem = f"has {size} bytes instead of {model.size_bytes}"
    elif file_sha256(path, progress) != model.sha256:
        problem = "does not match its SHA256 checksum"
    else:
        return
    path.unlink()
    raise ModelError(f"{model.name} {problem}. The file was deleted.")


def _download(url: str, partial: Path, progress: Progress) -> None:
    """Download to `partial`, continuing where an earlier attempt stopped."""
    done = partial.stat().st_size if partial.exists() else 0
    headers = {"User-Agent": "rescue-usb"}
    if done:
        headers["Range"] = f"bytes={done}-"
    if not url.startswith("https://"):
        raise ModelError("Models are only downloaded over https.")
    request = urllib.request.Request(url, headers=headers)  # noqa: S310 - https checked above
    try:
        with urllib.request.urlopen(request, timeout=_TIMEOUT) as response:  # noqa: S310
            resumed = response.status == _PARTIAL_CONTENT
            if not resumed:
                done = 0
            total = done + int(response.headers.get("Content-Length") or 0)
            if total and shutil.disk_usage(partial.parent).free < total - done:
                raise ModelError("There is not enough free disk space for the model.")
            with partial.open("ab" if resumed else "wb") as file:
                while chunk := response.read(_CHUNK):
                    file.write(chunk)
                    done += len(chunk)
                    progress(done, total)
    except urllib.error.HTTPError as error:
        if error.code == _RANGE_ERROR and done:
            return  # the earlier attempt already had every byte; the checksum decides
        raise ModelError(f"The model server answered {error.code} {error.reason}.") from error
    except OSError as error:
        raise ModelError(f"The download stopped: {error}. Start again to continue it.") from error


def fetch_model(
    model: ModelSpec,
    progress: Progress = lambda _done, _total: None,
    cache: Path | None = None,
) -> Path:
    """Return a verified local copy of the model, downloading it only when needed."""
    if model.source and "://" not in model.source:
        path = Path(model.source).expanduser()
        if not path.is_file():
            raise ModelError(f"{path} does not exist.")
        # The user's own file is never deleted, even when the checksum is wrong.
        if file_sha256(path, progress) != model.sha256:
            raise ModelError(f"{path} does not match the SHA256 checksum in the config.")
        return path
    folder = cache or model_cache()
    folder.mkdir(parents=True, exist_ok=True)
    final = folder / f"{model.sha256[:16]}-{model.filename}"
    if not final.exists():
        partial = final.with_suffix(".part")
        _download(model.url, partial, progress)
        verify_model(partial, model, progress)
        partial.replace(final)
        return final
    verify_model(final, model, progress)
    return final
