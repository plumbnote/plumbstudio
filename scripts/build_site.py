"""Build the docs website (GitHub Pages) from docs/ into a folder of static HTML.

    pip install markdown
    python scripts/build_site.py dist/site

Every docs/*.md becomes a page, docs/blog/*.md the blog, and the README the home page. Links
between Markdown files are rewritten to the generated .html pages; links to other repository
files go to GitHub. Standard library plus the `markdown` package.
"""

from __future__ import annotations

import html
import re
import shutil
import sys
from pathlib import Path

import markdown

REPO = Path(__file__).resolve().parent.parent
DOCS = REPO / "docs"
GITHUB = "https://github.com/plumbnote/plumbstudio/blob/main/"
SKIP = {"RELEASE_CHECKLIST.md", "MICROSOFT_STORE.md"}  # maintainer notes stay on GitHub
NAV = [("index.html", "Home"), ("QUICKSTART.html", "Quickstart"), ("CONNECT_YOUR_AGENT.html", "Connect your agent"),
       ("BRIEFS_AND_DRAFTS.html", "Briefs & drafts"), ("REVIEW_AND_SCHEDULE.html", "Review & schedule"),
       ("REPORTS_AND_CI.html", "Reports & CI"), ("TROUBLESHOOTING.html", "Troubleshooting"),
       ("BENCHMARK.html", "Benchmark"), ("blog/index.html", "Blog"), ("PRIVACY.html", "Privacy")]
CSS = """body{font:16px/1.6 system-ui,-apple-system,Segoe UI,sans-serif;margin:0;color:#1f2937;background:#fff}
header{background:#1e1b4b;color:#fff;padding:.8rem 1.2rem}header a{color:#e0e7ff;margin-right:1rem;text-decoration:none}
header a.brand{font-weight:700;color:#fff}main{max-width:52rem;margin:0 auto;padding:1rem 1.2rem 3rem}
pre{background:#f3f4f6;padding:.8rem;overflow:auto;border-radius:6px}code{font-size:.92em}
table{border-collapse:collapse;display:block;overflow:auto}td,th{border:1px solid #e5e7eb;padding:.35rem .6rem;vertical-align:top}
img{max-width:100%}a{color:#4f46e5}footer{color:#6b7280;font-size:.9em;text-align:center;padding:2rem}
@media(prefers-color-scheme:dark){body{background:#0f1117;color:#e5e7eb}pre{background:#1f2330}td,th{border-color:#374151}a{color:#a5b4fc}}"""


def _link(match: re.Match, source: Path) -> str:
    """Rewrite one href/src (as written in ``source``'s Markdown) for the generated site."""
    attr, target = match.group(1), html.unescape(match.group(2))
    if re.match(r"^[a-z]+:|^#|^mailto:", target):
        return match.group(0)
    path, _, anchor = target.partition("#")
    resolved = (source.parent / path).resolve()
    try:
        rel_docs = resolved.relative_to(DOCS)
    except ValueError:
        rel_docs = None
    if rel_docs is not None and resolved.suffix == ".md" and resolved.name not in SKIP:
        page = _page_for(resolved)
        here = _page_for(source).parent
        new = Path(_relpath(page, here)).as_posix()
    elif (REPO / "assets") in resolved.parents or any(DOCS / d in resolved.parents for d in ("benchmark", "design")):
        copied = resolved.relative_to(REPO / "assets" if (REPO / "assets") in resolved.parents else DOCS)
        new = _relpath(Path("assets") / copied if (REPO / "assets") in resolved.parents else copied,
                       _page_for(source).parent)
    elif resolved == REPO / "README.md":
        new = _relpath(Path("index.html"), _page_for(source).parent)
    else:
        try:
            new = GITHUB + resolved.relative_to(REPO).as_posix()
        except ValueError:
            return match.group(0)
    return f'{attr}="{html.escape(new + ("#" + anchor if anchor else ""))}"'


def _page_for(source: Path) -> Path:
    if source == REPO / "README.md":
        return Path("index.html")
    return source.relative_to(DOCS).with_suffix(".html")


def _relpath(target: Path, here: Path) -> str:
    depth = len(here.parts)
    return "/".join([".."] * depth + list(target.parts))


def render(source: Path, text: str, out: Path) -> str:
    body = markdown.markdown(text, extensions=["tables", "fenced_code", "toc", "sane_lists"])
    body = re.sub(r'\b(href|src)="([^"]+)"', lambda m: _link(m, source), body)
    title = re.search(r"^# (.+)$", text, re.M)
    page = _page_for(source)
    up = "../" * (len(page.parts) - 1)
    nav = "".join(f'<a href="{up}{href}"{" class=brand" if i == 0 else ""}>{"PlumbStudio" if i == 0 else label}</a>'
                  for i, (href, label) in enumerate(NAV))
    target = out / page
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        f"<!DOCTYPE html><html lang=en><head><meta charset=utf-8>"
        f"<meta name=viewport content='width=device-width, initial-scale=1'>"
        f"<title>{html.escape(title.group(1) if title else 'PlumbStudio')} · PlumbStudio</title>"
        f"<style>{CSS}</style></head><body><header>{nav}</header><main>{body}</main>"
        f"<footer>PlumbStudio is MIT-licensed open source by Nikolas Stepan / Plumbnote · "
        f"<a href='https://github.com/plumbnote/plumbstudio'>GitHub</a></footer></body></html>\n",
        encoding="utf-8")
    return page.as_posix()


def build(out: Path) -> list:
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    pages = [render(REPO / "README.md", (REPO / "README.md").read_text(encoding="utf-8"), out)]
    for source in sorted(DOCS.glob("*.md")):
        if source.name not in SKIP:
            pages.append(render(source, source.read_text(encoding="utf-8"), out))
    posts = sorted((DOCS / "blog").glob("*.md"), reverse=True)
    index = ["# Blog", ""]
    for post in posts:
        pages.append(render(post, post.read_text(encoding="utf-8"), out))
        heading = re.search(r"^# (.+)$", post.read_text(encoding="utf-8"), re.M).group(1)
        index.append(f"- {post.name[:10]}: [{heading}]({post.name})")
    pages.append(render(DOCS / "blog" / "index.md", "\n".join(index) + "\n", out))
    for folder in ("benchmark", "images", "design"):  # design: before/after screenshots
        if (DOCS / folder).is_dir():
            shutil.copytree(DOCS / folder, out / folder)
    shutil.copytree(REPO / "assets", out / "assets")  # README screenshots
    (out / ".nojekyll").write_text("", encoding="utf-8")
    return pages


if __name__ == "__main__":
    built = build(Path(sys.argv[1] if len(sys.argv) > 1 else "dist/site"))
    print(f"Built {len(built)} pages")
