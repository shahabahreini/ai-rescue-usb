"""Reading what the build put into this image."""

from rescuekit.core.jsonio import read_json
from rescuekit.core.models import ImageManifest
from rescuekit.core.paths import IMAGE_MANIFEST


def load_manifest() -> ImageManifest:
    try:
        data = read_json(IMAGE_MANIFEST)
        return ImageManifest(
            preset=str(data["preset"]),
            snapshot=str(data["snapshot"]),
            agents=tuple(data["agents"]),
            downloadable_agents=tuple(data["downloadable_agents"]),
            model=dict(data["model"]),
            saved_credentials=bool(data["saved_credentials"]),
        )
    except OSError, ValueError, KeyError, TypeError:
        return ImageManifest()
