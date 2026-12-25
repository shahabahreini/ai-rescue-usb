# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Render the README posters: .github/readme/*.html to docs/assets/*.png.

Needs Google Chrome, and a network for the web fonts. Take the screens first:

    uv run python scripts/take_screens.py && python3 .github/readme/render.py
"""

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).parent
ASSETS = HERE.parents[1] / "docs/assets"
CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
# Name: height, scale. GitHub shows a README about 850 pixels wide, so 1280 wide at 1.5 is sharp.
POSTERS = {
    "hero": (640, 1.5),
    "build": (690, 1.5),
    "menu": (740, 1.5),
    "diagnose": (740, 1.5),
    "approve": (740, 1.5),
    "layers": (800, 1.5),
    "social": (640, 1),  # Settings > General > Social preview: 1280 x 640, below 1 MB
}


def screen(match: re.Match[str]) -> str:
    """The SVG without the window frame that Rich draws around it."""
    svg = (HERE / f"screens/{match[1]}.svg").read_text(encoding="utf-8")
    size = re.search(r'-clip-terminal">\s*<rect x="0" y="0" width="([\d.]+)" height="([\d.]+)"', svg)
    assert size
    # The first pixels are left out, because Rich draws no colour there.
    return re.sub(r'viewBox="[^"]+"', f'viewBox="9 42.5 {size[1]} {float(size[2]) - 2}"', svg, count=1)


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        shutil.copy(HERE / "posters.css", folder)
        for poster, (height, scale) in POSTERS.items():
            html = (HERE / f"{poster}.html").read_text(encoding="utf-8")
            page = folder / f"{poster}.html"
            page.write_text(re.sub(r"<!-- screen: (\w+) -->", screen, html), encoding="utf-8")
            target = ASSETS / f"{poster}.png"
            subprocess.run(
                [CHROME, "--headless", "--disable-gpu", "--hide-scrollbars",
                 f"--force-device-scale-factor={scale}", "--virtual-time-budget=10000",
                 f"--window-size=1280,{height}", f"--screenshot={target}", page.as_uri()],
                check=True, capture_output=True,
            )  # fmt: skip
            print(target.name, target.stat().st_size // 1000, "KB")


if __name__ == "__main__":
    main()
