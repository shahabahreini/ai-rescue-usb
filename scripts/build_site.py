# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Build the website in out/site from the README, the documents and the list of problems.

The Markdown files stay the only source. The site adds what a repository page cannot have: page
descriptions, structured data, a sitemap, and llms.txt at an address that agents look for.
"""

import json
import re
import shutil
import tomllib
from dataclasses import dataclass
from html import escape
from itertools import groupby
from pathlib import Path

from markdown_it import MarkdownIt

from rescuekit.playbooks import Playbook, all_playbooks

ROOT = Path(__file__).parents[1]
OUT = ROOT / "out/site"
SITE = "https://shahabahreini.github.io/ai-rescue-usb/"
REPO = "https://github.com/shahabahreini/ai-rescue-usb"
NAME = "AI rescue USB"


@dataclass(frozen=True, slots=True)
class Page:
    path: str  # below the site's address, with a final slash
    title: str
    description: str
    source: str  # the Markdown file, from the root of the repository
    menu: str


PAGES = (
    Page(
        "",
        "AI rescue USB: repair a PC that won't boot, and approve every write",
        "A bootable USB stick that finds out why a PC does not start (GRUB, initramfs, fstab, UEFI) "
        "and repairs it only after you approve the exact command. AI is optional.",
        "README.md",
        "Overview",
    ),
    Page(
        "user-guide/",
        "User guide: start from the stick, diagnose, repair, undo",
        "How to start a broken PC from the rescue stick, read the diagnosis, approve or reject a "
        "repair, copy a failing disk and undo a repair.",
        "docs/user-guide.md",
        "User guide",
    ),
    Page(
        "startup-problems/",
        "114 startup problems and their repairs: GRUB, initramfs, UEFI, Windows",
        "What to do when a PC stops at grub rescue, in an initramfs shell, in emergency mode or on a "
        "black screen. Every problem that AI rescue USB knows, with its repair and source.",
        "docs/startup-problems.md",
        "Startup problems",
    ),
    Page(
        "architecture/",
        "Architecture: how an AI agent is kept from writing to a disk",
        "The security layers of AI rescue USB: unprivileged agent, read-only disks, broker, frozen "
        "proposals, human approval, and a sandbox with a device allow list.",
        "docs/architecture.md",
        "Architecture",
    ),
)
_PAGE_OF = {page.source: page.path for page in PAGES}
_MARKDOWN = MarkdownIt("commonmark").enable("table")

CSS = """
:root { --blue: #0000aa; --ink: #10102a; --soft: #4a4a6a; --line: #cfd1ea; --tint: #f1f2fc; }
* { box-sizing: border-box; }
body { margin: 0; color: var(--ink); background: #fff; font: 17px/1.6 "IBM Plex Sans", system-ui, sans-serif; }
header { background: var(--blue); }
nav { max-width: 60rem; margin: auto; padding: .8rem 1.2rem; display: flex; flex-wrap: wrap; gap: .3rem 1.4rem; }
nav a { color: #fff; text-decoration: none; padding: .2rem 0; border-bottom: 2px solid transparent; }
nav a:hover, nav a[aria-current] { border-color: #ffff55; }
nav a:first-child { font-weight: 600; margin-right: auto; }
main { max-width: 60rem; margin: auto; padding: 1.2rem 1.2rem 4rem; }
main > p, main > ul, main > ol, main > blockquote { max-width: 44rem; }
main > p[align] { max-width: none; }
h1, h2, h3 { line-height: 1.2; text-wrap: balance; }
h1 { font-size: 2.3rem; } h2 { margin-top: 3rem; font-size: 1.6rem; } h3 { margin-top: 2rem; font-size: 1.15rem; }
a { color: var(--blue); } :focus-visible { outline: 3px solid #d9a400; outline-offset: 2px; }
img { max-width: 100%; height: auto; } p[align] a img { vertical-align: middle; }
pre { background: var(--ink); color: #fff; padding: 1rem; overflow-x: auto; }
code { font: .88em "Fira Code", ui-monospace, monospace; } :not(pre) > code { background: var(--tint); padding: .1em .3em; overflow-wrap: anywhere; }
td code { white-space: nowrap; }
.table { overflow-x: auto; } table { border-collapse: collapse; width: 100%; }
th, td { text-align: left; vertical-align: top; padding: .5rem .8rem .5rem 0; border-bottom: 1px solid var(--line); }
blockquote { margin: 1.5rem 0; padding: .1rem 1.2rem; background: #fff9c9; border: 2px solid #d9c400; }
footer { border-top: 1px solid var(--line); color: var(--soft); font-size: .9rem; } footer p { max-width: 60rem; margin: auto; padding: 1.2rem; }
"""


def slug(text: str) -> str:
    """The anchor GitHub gives a heading."""
    return re.sub(r"[^\w\- ]", "", text.lower()).strip().replace(" ", "-")


def problem_text(book: Playbook) -> str:
    parts = [f"### {book.id}: {book.title}", f"Stage: {book.stage}. Support: {book.support}."]
    parts.append(book.fix)
    if book.care:
        parts.append(f"**Take care:** {book.care}")
    if book.source.startswith("http"):
        parts.append(f"[Source]({book.source})")
    return "\n\n".join(parts)


def problems_text() -> str:
    """The list in the repository names each problem. The site also shows each repair."""
    head = (ROOT / "docs/startup-problems.md").read_text("utf-8").split("\n## ", 1)[0]
    head = re.sub(r"\nMade from .*\n", "", head)
    parts = [re.sub(r'\n"Not re-read".*\n?', "", head)]
    groups = dict.fromkeys(book.group for book in all_playbooks().values())
    parts.append("Go to: " + " · ".join(f"[{group}](#{slug(group)})" for group in groups))
    for group, books in groupby(all_playbooks().values(), key=lambda book: book.group):
        parts += [f"## {group}", *(problem_text(book) for book in books)]
    return "\n\n".join(parts) + "\n"


def source_text(page: Page) -> str:
    if page.path == "startup-problems/":
        return problems_text()
    return (ROOT / page.source).read_text("utf-8")


def _link(target: str, page: Page) -> str:
    """A link of a file in the repository, as it must be on the site."""
    if re.match(r"[a-z]+:|#", target):
        return target
    name, _, anchor = target.partition("#")
    file = ((ROOT / page.source).parent / name).resolve().relative_to(ROOT).as_posix()
    end = f"#{anchor}" if anchor else ""
    if file in _PAGE_OF:
        return SITE + _PAGE_OF[file] + end
    if file.startswith("docs/assets/"):
        return SITE + file.removeprefix("docs/")
    if not (ROOT / file).exists():
        raise ValueError(f"{page.source} links to {target}, which does not exist")
    return f"{REPO}/{'tree' if (ROOT / file).is_dir() else 'blob'}/main/{file}{end}"


def render_body(page: Page) -> str:
    text = source_text(page).replace("> [!IMPORTANT]\n", "")
    html = _MARKDOWN.render(text)
    html = re.sub(r'(href|src)="([^"]+)"', lambda m: f'{m[1]}="{_link(m[2], page)}"', html)
    html = re.sub(
        r"<h([23])>(.*?)</h\1>",
        lambda m: f'<h{m[1]} id="{slug(re.sub("<[^>]+>", "", m[2]))}">{m[2]}</h{m[1]}>',
        html,
    )
    return html.replace("<table>", '<div class="table"><table>').replace(
        "</table>", "</table></div>"
    )


def questions() -> list[tuple[str, str]]:
    """The questions of the README, so that both say the same."""
    part = (ROOT / "README.md").read_text("utf-8").split("## Questions\n")[1].split("\n## ")[0]
    found = re.findall(r"### (.+)\n\n((?:(?!### ).+\n?|\n)+)", part)
    return [(title, " ".join(answer.split()).replace("`", "")) for title, answer in found]


def structured_data(page: Page, version: str) -> list[dict[str, object]]:
    if page.path:
        crumbs = [(NAME, SITE), (page.menu, SITE + page.path)]
        items = [
            {"@type": "ListItem", "position": n, "name": name, "item": url}
            for n, (name, url) in enumerate(crumbs, 1)
        ]
        return [{"@type": "BreadcrumbList", "itemListElement": items}]
    return [
        {
            "@type": "SoftwareApplication",
            "name": NAME,
            "description": page.description,
            "url": SITE,
            "applicationCategory": "UtilitiesApplication",
            "operatingSystem": "Starts by itself on 64-bit Intel and AMD PCs",
            "softwareVersion": version,
            "downloadUrl": f"{REPO}/releases",
            "license": "https://www.gnu.org/licenses/gpl-3.0.html",
            "image": f"{SITE}assets/social.png",
            "isAccessibleForFree": True,
            "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
            "author": {"@type": "Person", "name": "Shahab Bahreini", "url": REPO.rsplit("/", 1)[0]},
            "sameAs": REPO,
        },
        {
            "@type": "FAQPage",
            "mainEntity": [
                {
                    "@type": "Question",
                    "name": question,
                    "acceptedAnswer": {"@type": "Answer", "text": answer},
                }
                for question, answer in questions()
            ],
        },
    ]


def render_page(page: Page, version: str) -> str:
    url, title, about = SITE + page.path, escape(page.title), escape(page.description)
    data = {"@context": "https://schema.org", "@graph": structured_data(page, version)}
    script = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    links = "\n".join(
        f'<a href="{SITE}{item.path}"{" aria-current=page" if item is page else ""}>'
        f"{escape(item.menu if item.path else NAME)}</a>"
        for item in PAGES
    )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{about}">
<link rel="canonical" href="{url}">
<link rel="alternate" type="text/markdown" href="{url}index.md">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{NAME}">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{about}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{SITE}assets/social.png">
<meta property="og:image:width" content="1280">
<meta property="og:image:height" content="640">
<meta property="og:image:alt" content="AI rescue USB, for the PC that won't start">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#0000aa">
<link rel="icon" href="{SITE}favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="{SITE}style.css">
<script type="application/ld+json">{script}</script>
</head>
<body>
<header><nav aria-label="Pages">
{links}
<a href="{REPO}">GitHub</a>
</nav></header>
<main>
{render_body(page)}</main>
<footer><p>AI rescue USB by Shahab Bahreini. Free software under GPL-3.0-or-later;
<a href="{REPO}/blob/main/NOTICE">keep the credit when you pass it on</a>.
Not affiliated with OpenAI, Anthropic, OpenCode or Arch Linux.</p></footer>
</body>
</html>
"""


def plain(text: str) -> str:
    """Markdown for agents: pictures become their descriptions."""
    text = text[text.index("# ") :]  # without the badges above the title
    text = re.sub(r'<img [^>]*?alt="([^"]*)"[^>]*>', r"\1", text)
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"</?(p|a|b)\b[^>]*>", "", text)).strip() + "\n"


FAVICON = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><path fill="#00a" d="M0 0h32v32H0z"/>
<path fill="none" stroke="#fff" stroke-width="3" d="m6 9 7 7-7 7"/><path fill="#ff5" d="M16 21h10v4H16z"/></svg>
"""


def main() -> None:
    version = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]["version"]
    shutil.rmtree(OUT, ignore_errors=True)
    shutil.copytree(ROOT / "docs/assets", OUT / "assets")
    (OUT / "style.css").write_text(CSS.strip() + "\n", "utf-8")
    (OUT / "favicon.svg").write_text(FAVICON, "utf-8")
    shutil.copy(ROOT / "llms.txt", OUT)
    for page in PAGES:
        folder = OUT / page.path
        folder.mkdir(exist_ok=True)
        (folder / "index.html").write_text(render_page(page, version), "utf-8")
        (folder / "index.md").write_text(plain(source_text(page)), "utf-8")
    everything = [plain(source_text(page)) for page in PAGES]
    (OUT / "llms-full.txt").write_text("\n---\n\n".join(everything), "utf-8")
    urls = "".join(f"<url><loc>{SITE}{page.path}</loc></url>\n" for page in PAGES)
    space = "http://www.sitemaps.org/schemas/sitemap/0.9"
    sitemap = f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="{space}">\n{urls}</urlset>\n'
    (OUT / "sitemap.xml").write_text(sitemap, "utf-8")
    print(OUT)


if __name__ == "__main__":
    main()
