# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

import hashlib
import io
import urllib.error
from dataclasses import replace

import pytest

from rescuebuild.models import store
from rescuebuild.models.catalogue import ModelSpec, load_model_catalogue
from rescuebuild.models.store import ModelError, fetch_model
from rescuekit.agents import install
from rescuekit.agents.registry import get_agent
from rescuekit.core.errors import RescueError

DATA = b"model data " * 1000
MODEL = ModelSpec(
    "m", "M", "m.gguf", hashlib.sha256(DATA).hexdigest(), "MIT", len(DATA), "a/b", "c"
)


class Response(io.BytesIO):
    def __init__(self, data, status=200):
        super().__init__(data)
        self.status = status
        self.headers = {"Content-Length": str(len(data))}


@pytest.fixture
def server(monkeypatch):
    """A model server that supports resuming and remembers the requests."""
    seen = []

    def urlopen(request, timeout):
        start = request.get_header("Range")
        seen.append(start)
        if start:
            offset = int(start.removeprefix("bytes=").rstrip("-"))
            if offset >= len(DATA):
                raise urllib.error.HTTPError(request.full_url, 416, "range", {}, None)
            return Response(DATA[offset:], 206)
        return Response(DATA)

    monkeypatch.setattr(store.urllib.request, "urlopen", urlopen)
    return seen


def test_a_model_is_downloaded_once(server, tmp_path):
    first = fetch_model(MODEL, cache=tmp_path)
    assert first.read_bytes() == DATA
    assert fetch_model(MODEL, cache=tmp_path) == first
    assert server == [None]


@pytest.mark.parametrize("already", [100, len(DATA)])
def test_a_partial_download_continues(server, tmp_path, already):
    partial = (tmp_path / f"{MODEL.sha256[:16]}-m.gguf").with_suffix(".part")
    partial.write_bytes(DATA[:already])
    assert fetch_model(MODEL, cache=tmp_path).read_bytes() == DATA
    assert server == [f"bytes={already}-"]


def test_a_wrong_checksum_deletes_the_file(server, tmp_path):
    with pytest.raises(ModelError, match="SHA256"):
        fetch_model(replace(MODEL, sha256="0" * 64), cache=tmp_path)
    assert not list(tmp_path.iterdir())


def test_a_changed_file_in_the_cache_stops_the_build(server, tmp_path):
    path = fetch_model(MODEL, cache=tmp_path)
    path.write_bytes(DATA[:-1] + b"X")
    with pytest.raises(ModelError):
        fetch_model(MODEL, cache=tmp_path)


def test_the_users_own_file_is_never_deleted(tmp_path):
    own = tmp_path / "own.gguf"
    own.write_bytes(DATA)
    with pytest.raises(ModelError):
        fetch_model(replace(MODEL, source=str(own), sha256="0" * 64))
    assert own.exists()


def test_the_catalogue_pins_every_model():
    for model in load_model_catalogue().values():
        assert len(model.sha256) == 64
        assert len(model.revision) == 40
        assert model.size_bytes > 10**9
        assert model.revision in model.url


# Agent download

CLAUDE = get_agent("claude-code")
BINARY = b"binary"


@pytest.fixture
def vendor(monkeypatch):
    checksum = hashlib.sha256(BINARY).hexdigest()
    manifest = (
        '{"version": "9.9.9", "platforms": {"linux-x64": '
        f'{{"binary": "claude", "checksum": "{checksum}", "size": {len(BINARY)}}}}}}}'
    )
    files = {"stable": b"9.9.9\n", "manifest.json": manifest.encode(), "claude": BINARY}
    monkeypatch.setattr(
        install, "_open", lambda url: io.BytesIO(files.get(url.rsplit("/", 1)[1], b"x"))
    )
    monkeypatch.setattr(install, "verify_signature", lambda *_args: None)
    return files


def test_an_agent_is_installed_after_verification(vendor, tmp_path):
    path = install.install_agent(CLAUDE, tmp_path)
    assert path.read_bytes() == BINARY
    assert path.stat().st_mode & 0o777 == 0o755


@pytest.mark.parametrize("data", [b"changed", b"bin", b"binary and more"])
def test_a_changed_agent_is_rejected_and_the_old_one_stays(vendor, tmp_path, data):
    (tmp_path / "claude").write_bytes(b"old version")
    vendor["claude"] = data
    with pytest.raises(RescueError, match="checksum"):
        install.install_agent(CLAUDE, tmp_path)
    assert [path.name for path in tmp_path.iterdir()] == ["claude"]
    assert (tmp_path / "claude").read_bytes() == b"old version"


def test_a_bad_signature_is_rejected(commands, monkeypatch):
    commands.on("gpg", output="[GNUPG:] VALIDSIG " + "A" * 40 + " x " + "A" * 40)
    with pytest.raises(RescueError, match="signature"):
        install.verify_signature(b"m", b"s", b"k", CLAUDE.download.key_fingerprint)


def test_only_the_pinned_key_counts():
    pinned = CLAUDE.download.key_fingerprint
    assert install.signed_by(f"[GNUPG:] VALIDSIG {pinned} 2026 {pinned}", pinned)
    assert not install.signed_by(f"[GNUPG:] GOODSIG {pinned}", pinned)
    assert not install.signed_by(f"[GNUPG:] VALIDSIG {'B' * 40} {pinned} {'B' * 40}", pinned)
