# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""The model catalogue in models.toml."""

import re
import tomllib
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from urllib.parse import quote, urlsplit

from rescuebuild.config.schema import CUSTOM_MODEL, BuildConfig
from rescuebuild.project import project_root


@dataclass(frozen=True, slots=True)
class ModelSpec:
    key: str
    name: str
    filename: str
    sha256: str
    license: str
    size_bytes: int = 0  # 0 means unknown until the download starts
    repository: str = ""
    revision: str = ""
    source: str = ""
    summary: str = ""
    limits: str = ""

    @property
    def url(self) -> str:
        if self.source:
            return self.source
        path = quote(f"{self.repository}/resolve/{self.revision}/{self.filename}")
        return f"https://huggingface.co/{path}"


@cache
def load_model_catalogue() -> dict[str, ModelSpec]:
    data = tomllib.loads((project_root() / "models.toml").read_text(encoding="utf-8"))
    return {key: ModelSpec(key=key, **entry) for key, entry in data.items()}


def resolve_model(config: BuildConfig) -> ModelSpec | None:
    """The model a config selects, or None if there is none or it is not known."""
    if config.model != CUSTOM_MODEL:
        return load_model_catalogue().get(config.model)
    custom = config.custom_model
    is_url = "://" in custom.source
    name = Path(urlsplit(custom.source).path if is_url else custom.source).name
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", name) or "model"
    local = None if is_url or not custom.source else Path(custom.source).expanduser()
    return ModelSpec(
        key=CUSTOM_MODEL,
        name=Path(safe).stem,
        filename=safe if safe.endswith(".gguf") else f"{safe}.gguf",
        sha256=custom.sha256,
        license=custom.license,
        size_bytes=local.stat().st_size if local and local.is_file() else 0,
        source=custom.source,
    )
