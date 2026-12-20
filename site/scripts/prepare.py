#!/usr/bin/env python3
"""Prepare full reference pages from the canonical repo Markdown and legacy URLs."""
import hashlib
import importlib.util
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
    "install": "docs/install.md",
    "commands": "docs/commands.md",
    "dotfiles": "DOTFILES.md",
    "guest-contract": "vm/SPEC.md",
    **{name: f"docs/{name}.md" for name in (
        "agent-workflow", "ai-toolkit", "applications", "development-modes", "desktop-vms",
        "development-reliability", "isolated-development",
        "maintenance-recovery", "mcp", "operating-guide", "reset",
        "workflow-qualification",
    )},
}
BY_SOURCE = {(ROOT / src).resolve(): route for route, src in SOURCES.items()}
BY_OLD = {(DOCS / f"{'index' if route == 'commands' else route}.html").resolve(): route
          for route in SOURCES}
PROFILE_PAGE = SITE / "src/content/docs/mac-setup/profile-contents.md"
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


def profile_contents():
    """Tables of what each machine setup and profile installs, derived from the installer catalogue."""
    spec = importlib.util.spec_from_file_location("profiles", ROOT / "scripts/profiles.py")
    profiles = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(profiles)
    data = profiles.catalogue()

    def modules(machine, names):
        plan = profiles.resolve(data, machine, names, [], True)
        return [m for m in data["modules"] if m in plan["modules"]]

    def table(names, optional=False):
        rows = ["| Software / tool | Purpose |", "|---|---|"]
        for name in names:
            item = data["modules"][name]
            title = item["title"] + (" (optional)" if optional else "")
            rows.append(f"| {title} | {item['purpose']} |")
        return "\n".join(rows) + "\n"

    base = modules("personal", ["developer"])
    out = ["---", 'title: "What each setup installs"',
           'description: "The software each machine setup and developer profile installs."',
           "sidebar:", "  order: 3", "---", "",
           "Generated from the installer catalogue, so it always matches `make setup`. "
           "Everything listed under a machine setup or profile is installed by default; "
           "untick anything you do not want in `make setup`. **(optional)** tools are only installed if you choose them.", "",
           "## Personal", "", data["machines"]["personal"] + ".", "", table(base),
           "## Work", "", data["machines"]["work"] + ".", "",
           table(modules("work", ["developer"])),
           "Work leaves out Seyal, the browser and password manager, and installs no AI agents. "
           "Apps, container tools and agents chosen later need your employer's approval.", "",
           "## Minimal", "", data["machines"]["minimal"] + ".", "", table(modules("personal", ["minimal"])),
           "## Developer profiles", "",
           "Each profile adds the tools below to the Personal or Work setup.", ""]
    for name, info in data["profiles"].items():
        if name in ("minimal", "developer"):
            continue
        extra = [m for m in modules("personal", [name]) if m not in base]
        out += [f"### {info['title']}", "", info["description"] + ".", "", table(extra)]
    rest = [m for names in data["categories"].values() for m in names
            if m not in base and not any(m in modules("personal", [n]) for n in data["profiles"])]
    out += ["## Optional tools", "",
            "Add any of these in the tools step. Lima, UTM, Claude Code and Codex are never installed by default.", "",
            table(rest, True)]
    PROFILE_PAGE.write_text("\n".join(out))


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
    profile_contents()
    print(f"Prepared {len(SOURCES)} canonical reference pages and compatibility routes.")


if __name__ == "__main__":
    main()
