#!/usr/bin/env python3
"""Prepare full reference pages from the canonical repo Markdown and legacy URLs."""
import hashlib
import json
import re
import shutil
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

SITE = Path(__file__).resolve().parents[1]
ROOT = SITE.parent
DOCS = ROOT / "docs"
FULL = SITE / "src/content/docs/reference/full"
PUBLIC = SITE / "public"
BASE = "/system-setup/"
GITHUB = "https://github.com/mahboobmonnamd/system-setup"
SOURCES = {
    "install": "README.md",
    "commands": "docs/commands.md",
    "dotfiles": "DOTFILES.md",
    "monitor": "desktop/macos/README.md",
    "guest-contract": "vm/SPEC.md",
    **{name: f"docs/{name}.md" for name in (
        "agent-workflow", "ai-toolkit", "applications", "development-modes",
        "development-reliability", "guest-workspace", "isolated-development",
        "maintenance-recovery", "mcp", "operating-guide", "reset",
        "workflow-qualification", "ws",
    )},
}
BY_SOURCE = {(ROOT / src).resolve(): route for route, src in SOURCES.items()}
BY_OLD = {(DOCS / f"{'index' if route == 'commands' else route}.html").resolve(): route
          for route in SOURCES}
LINK = re.compile(r"\]\(([^\s)]+)\)")


def rewrite(link, source):
    url = urlsplit(link)
    if url.scheme or url.netloc or not url.path:
        return link
    path = (source.parent / url.path).resolve()
    route = BY_SOURCE.get(path) or BY_OLD.get(path)
    if route:
        path = BASE + "reference/full/" + route + "/"
    elif path.is_relative_to(DOCS) and (DOCS / "guide") in path.parents:
        name = path.stem
        path = BASE + "tools/" + ("" if name == "index" or path.is_dir() else name + "/")
    elif path == DOCS / "guide":
        path = BASE + "tools/"
    elif path.is_relative_to(DOCS) and path.is_file():
        path = BASE + path.relative_to(DOCS).as_posix()
    elif path.is_relative_to(ROOT):
        path = f"{GITHUB}/{'tree' if path.is_dir() else 'blob'}/main/{path.relative_to(ROOT).as_posix()}"
    else:
        return link
    return urlunsplit(("", "", path, url.query, url.fragment)) if not path.startswith("https:") else path + ("?" + url.query if url.query else "") + ("#" + url.fragment if url.fragment else "")


def transform(content, source):
    # Only rewrite Markdown links outside fenced code. Preserve executable examples.
    fence = None
    result = []
    for line in content.splitlines(keepends=True):
        match = re.match(r"^\s*(```+|~~~+)", line)
        if match:
            marker = match[1][0]
            fence = None if fence == marker else marker if fence is None else fence
        if not fence and not match:
            line = LINK.sub(lambda m: "](" + rewrite(m[1], source) + ")", line)
        result.append(line)
    return "".join(result)


def main():
    for folder in (FULL, PUBLIC):
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir(parents=True)
    # Compatibility paths are an unmodified archive except the command-index rename.
    shutil.copytree(DOCS, PUBLIC, dirs_exist_ok=True)
    shutil.copytree(SITE / "static", PUBLIC, dirs_exist_ok=True)
    (PUBLIC / "index.html").rename(PUBLIC / "commands.html")
    for page in PUBLIC.rglob("*.html"):
        data = page.read_text()
        # Match only the old site root, not guide/index.html or other index names.
        if page.parent == PUBLIC:
            data = re.sub(r'(href|action)="index\.html(?=[#"\?])', r'\1="commands.html', data)
        else:
            data = data.replace('href="../index.html', 'href="../commands.html')
        page.write_text(data)
    search = PUBLIC / "assets/search-index.json"
    entries = json.loads(search.read_text())
    for entry in entries:
        if entry["url"] == "index.html" or entry["url"].startswith("index.html#"):
            entry["url"] = entry["url"].replace("index.html", "commands.html", 1)
    search.write_text(json.dumps(entries))
    search_version = hashlib.sha256(search.read_bytes()).hexdigest()[:12]
    for page in PUBLIC.glob("*.html"):
        text = page.read_text()
        text = re.sub(r'data-search-version="[0-9a-f]+"',
                      f'data-search-version="{search_version}"', text)
        # Make the redesigned homepage easy to find from historical bookmarks.
        text = text.replace(
            '</header>', '</header><p class="legacy-notice" style="text-align:center;padding:8px">'
            '<a href="./">Open the new documentation homepage</a></p>', 1)
        page.write_text(text)
    for route, relative in SOURCES.items():
        source = ROOT / relative
        original = source.read_text()
        first, _, body = original.partition("\n")
        if not first.startswith("# "):
            raise ValueError(f"Expected a title in {relative}")
        title = first[2:]
        # Source is maintained in its original location for GitHub and existing local users.
        metadata = f"---\ntitle: {json.dumps(title)}\neditUrl: {json.dumps(GITHUB + '/edit/main/' + relative)}\n---\n"
        (FULL / f"{route}.md").write_text(metadata + transform(body, source))
    print(f"Prepared {len(SOURCES)} canonical reference pages and compatibility routes.")


if __name__ == "__main__":
    main()
