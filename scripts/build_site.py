# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Build the website in out/site from the README, the documents and the list of problems.

The Markdown files stay the only source. The site adds what a repository page cannot have: page
descriptions, structured data, a sitemap, and llms.txt at an address that agents look for.
"""

import hashlib
import json
import re
import shutil
import tomllib
from dataclasses import dataclass
from html import escape
from pathlib import Path

from list_problems import (
    MESSAGES,
    STAGES,
    SUPPORT,
    grouped,
    source_name,
    was_read,
)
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
.lead { font-size: 1.2rem; }
.jump[hidden] { display: none !important; }
.messages, .jump { list-style: none; padding: 0; } main > .messages { max-width: none; columns: 2; column-gap: 2rem; }
.messages li { break-inside: avoid; border-bottom: 1px solid var(--line); }
.messages a { display: block; padding: .6rem 0; text-decoration: none; } .messages a:hover span { text-decoration: underline; }
.messages code { display: block; background: none; padding: 0; color: var(--ink); font-weight: 500; } .messages span { font-size: .95rem; }
.kinds { display: grid; grid-template-columns: repeat(auto-fit, minmax(13rem, 1fr)); gap: .8rem; margin: 1.5rem 0; }
.kinds button { font: inherit; text-align: left; color: var(--ink); background: #fff; border: 2px solid var(--line); padding: .7rem .9rem; cursor: pointer; display: flex; flex-wrap: wrap; align-content: start; align-items: baseline; gap: 0 .5rem; }
.kinds button:hover { border-color: var(--blue); } .kinds [aria-pressed=true] { background: var(--blue); border-color: var(--blue); color: #fff; }
.kinds b { font-size: 1.6rem; line-height: 1.3; } .kinds span { flex-basis: 100%; font-size: .9rem; line-height: 1.4; }
.search { position: sticky; top: 0; z-index: 1; background: #fff; padding: .8rem 0; border-bottom: 2px solid var(--blue); display: flex; flex-wrap: wrap; align-items: center; gap: .3rem 1rem; }
.search[hidden], article[hidden], .group[hidden] { display: none; } .search label { font-weight: 600; } .search p { margin: 0; min-width: 8rem; color: var(--soft); }
.search input { flex: 1 1 14rem; min-width: 0; font: inherit; padding: .5rem .7rem; border: 2px solid var(--soft); }
main > .jump { max-width: none; display: flex; flex-wrap: wrap; gap: .3rem 1.4rem; color: var(--soft); }
article { display: grid; grid-template-columns: 11rem minmax(0, 44rem); gap: 0 1.6rem; padding: 1.3rem 0; border-top: 1px solid var(--line); }
article, .group h2 { scroll-margin-top: 5rem; } article:target { box-shadow: -.8rem 0 0 #fff, -1.1rem 0 0 var(--blue); }
article h3 { margin: 0 0 .5rem; } article p { margin: .5rem 0; } article pre { margin: .5rem 0; }
.facts { display: flex; flex-direction: column; align-items: start; gap: .35rem; font-size: .9rem; color: var(--soft); }
.facts a { font-weight: 600; } .help { padding: .05rem .5rem; border: 1.5px solid var(--soft); color: var(--ink); }
.help.tested { background: var(--blue); border-color: var(--blue); color: #fff; } .help.assisted { border-color: var(--blue); color: var(--blue); }
.source { font-size: .9rem; color: var(--soft); }
@media (max-width: 44rem) { main > .messages { columns: 1; } article { grid-template-columns: 1fr; } .facts { flex-direction: row; flex-wrap: wrap; align-items: center; margin-bottom: .6rem; gap: .3rem .8rem; } }
footer { border-top: 1px solid var(--line); color: var(--soft); font-size: .9rem; } footer p { max-width: 60rem; margin: auto; padding: 1.2rem; }
"""


PROBLEMS_SCRIPT = """
const box = document.querySelector(".search"), words = document.querySelector("#words");
const kinds = [...document.querySelectorAll(".kinds button")];
const items = [...document.querySelectorAll("article")].map(node => ({
  node, text: (node.closest("section").querySelector("h2").textContent + " " + node.textContent).toLowerCase()}));
function show() {
  const parts = words.value.toLowerCase().split(/\\s+/).filter(Boolean);
  const chosen = kinds.filter(b => b.ariaPressed === "true").map(b => b.dataset.support);
  let count = 0;
  for (const {node, text} of items) {
    const fits = parts.every(p => text.includes(p)) && (!chosen.length || chosen.includes(node.dataset.support));
    node.hidden = !fits;
    count += fits;
  }
  for (const group of document.querySelectorAll(".group")) group.hidden = !group.querySelector("article:not([hidden])");
  document.querySelector(".jump").hidden = parts.length > 0 || chosen.length > 0;
  box.querySelector("p").textContent = count ? `${count} of ${items.length}` : "Nothing fits. Try fewer words.";
}
box.hidden = false;
words.addEventListener("input", show);
for (const b of kinds) b.addEventListener("click", () => { b.ariaPressed = String(b.ariaPressed !== "true"); show(); });
// A link to a problem must work while a filter hides it.
document.querySelector(".messages").addEventListener("click", () => {
  words.value = ""; kinds.forEach(b => b.ariaPressed = "false"); show();
});
show();
"""


def style_version() -> str:
    """Browsers keep the old styles for some minutes, unless the address changes with them."""
    return hashlib.sha256(CSS.encode()).hexdigest()[:10]


def slug(text: str) -> str:
    """The anchor GitHub gives a heading."""
    return re.sub(r"[^\w\- ]", "", text.lower()).strip().replace(" ", "-")


PROBLEMS = "startup-problems/"
_ADVICE = (
    "Commands such as `grub-install` or `update-initramfs` belong inside the broken system, not on "
    "the rescue stick. The stick does that for you when you approve a repair."
)


def problem_text(book: Playbook) -> str:
    """One problem for agents, with the words that the catalogue itself uses."""
    parts = [f"### {book.id}: {book.title}"]
    parts.append(f"{STAGES[book.stage]}. {SUPPORT[book.support][0]}.")
    parts.append(book.fix)
    if book.care:
        parts.append(f"**Take care:** {book.care}")
    parts.append(f"Source: {book.source}")
    return "\n\n".join(parts)


def problems_text() -> str:
    books = all_playbooks()
    parts = ["# Startup problems", _ADVICE, "## What does the screen show?"]
    parts.append("\n".join(f"- `{text}`: {key}, {books[key].title}" for text, key in MESSAGES))
    parts.append("## How far the stick can help")
    parts.append("\n".join(f"- {name}: {text}" for name, text in SUPPORT.values()))
    for group, items in grouped():
        parts += [f"## {group}", *(problem_text(book) for book in items)]
    return "\n\n".join(parts) + "\n"


def _problem(book: Playbook) -> str:
    source = escape(source_name(book))
    if book.source.startswith("http"):
        source = f'<a href="{escape(book.source)}">{source}</a>'
    if not was_read(book):
        source += " (not opened again when this was written)"
    care = _MARKDOWN.renderInline(book.care)
    care = f'<p class="care"><strong>Take care:</strong> {care}</p>' if care else ""
    return f"""<article id="{book.id}" data-support="{book.support}">
<div class="facts"><a href="#{book.id}">{book.id}</a>
<span class="help {book.support}">{SUPPORT[book.support][0]}</span>
<span>{STAGES[book.stage]}</span></div>
<div><h3>{escape(book.title)}</h3>
{_MARKDOWN.render(book.fix)}{care}
<p class="source">Source: {source}</p></div>
</article>"""


def problems_body() -> str:
    books = all_playbooks()
    messages = "\n".join(
        f'<li><a href="#{key}"><code>{escape(text)}</code><span>{escape(books[key].title)}</span></a></li>'
        for text, key in MESSAGES
    )
    kinds = "\n".join(
        f'<button type="button" aria-pressed="false" data-support="{kind}">'
        f"<b>{sum(book.support is kind for book in books.values())}</b> "
        f"<strong>{name}</strong> <span>{escape(text)}</span></button>"
        for kind, (name, text) in SUPPORT.items()
    )
    groups = "\n".join(
        f'<section class="group" aria-labelledby="{slug(name)}">\n'
        f'<h2 id="{slug(name)}">{escape(name)}</h2>\n'
        + "\n".join(_problem(book) for book in items)
        + "\n</section>"
        for name, items in grouped()
    )
    jump = "\n".join(
        f'<li><a href="#{slug(name)}">{escape(name)}</a> {len(items)}</li>'
        for name, items in grouped()
    )
    return f"""<h1>Why does the PC not start?</h1>
<p class="lead">Find the message your PC stops at, or search all {len(books)} problems that the rescue
stick knows. Each one has its repair, and says how well that repair is proven.</p>
<h2 id="messages">What does the screen show?</h2>
<ul class="messages">
{messages}
</ul>
<h2 id="all">All problems</h2>
<p>{_MARKDOWN.renderInline(_ADVICE)}</p>
<div class="kinds">
{kinds}
</div>
<div class="search" hidden><label for="words">Search the problems</label>
<input id="words" type="search" placeholder="grub, fstab, black screen, Fedora" autocomplete="off">
<p role="status"></p></div>
<ul class="jump">
{jump}
</ul>
{groups}
<script>{PROBLEMS_SCRIPT}</script>
"""


def source_text(page: Page) -> str:
    if page.path == PROBLEMS:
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
    if page.path == PROBLEMS:
        return problems_body()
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
<link rel="stylesheet" href="{SITE}style.css?v={style_version()}">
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
