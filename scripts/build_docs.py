#!/usr/bin/env python3
"""Build the static documentation site from the repository's Markdown sources."""
import argparse
import hashlib
from html.parser import HTMLParser
import json
import html
from pathlib import Path
import re
import shutil
from urllib.parse import unquote, urlsplit, urlunsplit

from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1]
GITHUB = "https://github.com/mahboobmonnamd/system-setup"
SECTIONS = {
    "Get started": [("README.md", "install.html", "Installation"), ("docs/development-modes.md", "development-modes.html", "Development modes"), ("docs/applications.md", "applications.html", "Applications")],
    "Quick reference": [("docs/commands.md", "index.html", "Command reference")],
    "Workspace management (ws)": [("docs/ws.md", "ws.html", "ws command reference"), ("docs/guest-workspace.md", "guest-workspace.html", "Guest workspace guide")],
    "Daily work": [("docs/operating-guide.md", "operating-guide.html", "Operating guide"), ("docs/agent-workflow.md", "agent-workflow.html", "Agent workflow"), ("docs/mcp.md", "mcp.html", "Optional MCP tools"), ("docs/ai-toolkit.md", "ai-toolkit.html", "AI development toolkit"), ("desktop/macos/README.md", "monitor.html", "Mac monitor"), ("DOTFILES.md", "dotfiles.html", "Dotfiles")],
    "Safety & recovery": [("docs/maintenance-recovery.md", "maintenance-recovery.html", "devctl recover — Maintenance blockers"), ("docs/reset.md", "reset.html", "Backup and recovery"), ("docs/isolated-development.md", "isolated-development.html", "Guest isolation"), ("vm/SPEC.md", "guest-contract.html", "Guest security contract"), ("docs/workflow-qualification.md", "workflow-qualification.html", "Qualification"), ("docs/development-reliability.md", "development-reliability.html", "Reliability checklist")],
}


def escape(value):
    return html.escape(value, quote=True)


def anchor(text):
    return re.sub(r"[^\w\- ]", "", text.lower()).replace(" ", "-")


def source_link(target, branch):
    return f"{GITHUB}/{'tree' if target.is_dir() else 'blob'}/{branch}/{target.relative_to(ROOT).as_posix()}"


def rewrite_link(link, source, routes, branch):
    parts = urlsplit(link)
    if parts.scheme or parts.netloc or not parts.path:
        return link
    if parts.path.startswith("/"):
        return link
    target = (source.parent / unquote(parts.path)).resolve()
    if not target.is_relative_to(ROOT):
        return link
    if target in routes:
        path = routes[target]
    elif target.is_relative_to(ROOT / "docs"):
        path = target.relative_to(ROOT / "docs").as_posix()
        if target.is_dir():
            path += "/"
    else:
        path = source_link(target, branch)
    return urlunsplit(("", "", path, parts.query, parts.fragment)) if not path.startswith("http") else path + (f"?{parts.query}" if parts.query else "") + (f"#{parts.fragment}" if parts.fragment else "")


def render(source, route, sections, routes, branch):
    md = MarkdownIt("commonmark", {"html": False}).enable("table").enable("strikethrough")
    tokens = md.parse(source.read_text(encoding="utf-8"))
    headings = []
    seen = set()
    title = route
    for index, token in enumerate(tokens):
        if token.type == "heading_open":
            heading = tokens[index + 1].content
            slug = anchor(heading)
            if route == "index.html":
                slug = {"Herdr & sessions": "sessions", "Workspaces & agents": "workspaces", "ws — workspace management": "workspaces",
                        "VM & maintenance": "vm", "Terminal shortcuts": "tools"}.get(heading, slug)
            base = slug
            n = 1
            while slug in seen:
                slug = f"{base}-{n}"
                n += 1
            seen.add(slug)
            token.attrSet("id", slug)
            if token.tag == "h1":
                title = heading
            elif token.tag in ("h2", "h3"):
                headings.append((token.tag, heading, slug))
        for child in token.children or ():
            if child.type == "link_open":
                child.attrSet("href", rewrite_link(child.attrGet("href"), source, routes, branch))
            elif child.type == "image":
                child.attrSet("src", rewrite_link(child.attrGet("src"), source, routes, branch))
    navigation = []
    for group, entries in sections.items():
        navigation.append(f'<p class="nav-group">{escape(group)}</p>')
        for _, path, label in entries:
            current = ' aria-current="page"' if path == route else ''
            navigation.append(f'<a href="{escape(path)}"{current}>{escape(label)}</a>')
            if path == "install.html":
                navigation.append('<a href="start.html">Setup walkthrough</a>')
        if group == "Quick reference" and route == "index.html":
            for _, heading, slug in headings:
                navigation.append(f'<a class="nav-child" href="#{escape(slug)}">{escape(heading)}</a>')
    navigation.append('<p class="nav-group">Terminal guide</p><a href="guide/">All tool references</a>')
    toc = "".join(f'<a class="{"sub" if level == "h3" else ""}" href="#{escape(slug)}">{escape(heading)}</a>'
                  for level, heading, slug in headings)
    content = md.renderer.render(tokens, md.options, {})
    content = content.replace("<table>", '<div class="table-scroll" role="region" aria-label="Reference table" tabindex="0"><table>').replace("</table>", "</table></div>")
    is_reference = route == "index.html"
    if is_reference:
        # Preserve table semantics even when the mobile stylesheet stacks rows.
        for tag, role in (("table", "table"), ("thead", "rowgroup"), ("tbody", "rowgroup"),
                          ("tr", "row"), ("th", "columnheader"), ("td", "cell")):
            content = content.replace(f"<{tag}>", f'<{tag} role="{role}">')
        search = '''<form class="global-search" role="search" action="index.html">
<label class="sr-only" for="global-search">Search all documentation</label>
<input id="global-search" name="q" type="search" autocomplete="off" placeholder="Search commands and docs (Alt+K)" aria-controls="search-results" aria-keyshortcuts="Alt+K">
<button type="submit">Search</button></form>
<p id="search-status" class="search-status" role="status" aria-live="polite">Search all documentation or browse the commands below.</p>
<div id="search-results" class="search-results" hidden></div>
<p class="plain-link"><a href="commands.md">Plain Markdown (curl-friendly)</a> · <a href="start.html">Setup walkthrough</a> · <a href="guide/">All keyboard shortcuts</a></p>'''
        split = content.find("</h1>") + len("</h1>")
        content = content[:split] + search + content[split:]
    layout = "docs-layout command-reference" if is_reference else "docs-layout"
    toc_markup = "" if is_reference else f'<aside class="toc" aria-label="On this page"><h2>On this page</h2>{toc}</aside>'
    crumb = "" if is_reference else f'<p class="breadcrumb"><a href="index.html">Documentation</a> / {escape(title)}</p>'
    filter_markup = "" if is_reference else '<label for="doc-filter">Find a document</label><input type="search" id="doc-filter" placeholder="Filter topics…">'
    return f'''<!doctype html>
<!-- Generated by scripts/build_docs.py --refresh. Edit the Markdown source instead. -->
<!-- Source: {source.relative_to(ROOT).as_posix()} SHA256: {hashlib.sha256(source.read_bytes()).hexdigest()} -->
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)} — System Setup</title><link rel="stylesheet" href="assets/docs.css"></head>
<body><a class="skip" href="#main">Skip to content</a>
<header class="topbar"><a class="brand" href="index.html"><span class="brand-mark" aria-hidden="true">&gt;_</span> system-setup <span class="brand-tag">DOCS</span></a><nav aria-label="Primary navigation"><a href="index.html#global-search">Search &amp; commands</a><a href="start.html">Setup guide</a><a href="guide/">Terminal keys</a><a href="{GITHUB}">GitHub ↗</a></nav></header>
<div class="{layout}">
<div><button type="button" class="nav-toggle" aria-controls="docs-nav" aria-expanded="false">Browse documentation</button>
<nav id="docs-nav" class="sidebar" aria-label="Documentation">{filter_markup}{"".join(navigation)}</nav></div>
<main id="main" class="article">{crumb}
{content}
<p class="breadcrumb"><a href="{escape(source_link(source, branch))}">View source on GitHub ↗</a></p></main>
{toc_markup}
</div><script src="assets/docs.js" defer></script></body></html>'''


class SearchPage(HTMLParser):
    """Index visible article/guide sections and command snippets without navigation."""

    def __init__(self, route):
        super().__init__(convert_charrefs=True)
        self.route = route
        self.in_main = False
        self.heading = None
        self.step_id = None
        self.title = route
        self.section = ""
        self.fragment = ""
        self.words = []
        self.entries = []

    def flush(self):
        text = " ".join(" ".join(self.words).split())
        if text:
            self.entries.append({"title": self.title, "section": self.section or self.title,
                                 "url": self.route + ("#" + self.fragment if self.fragment else ""),
                                 "text": text})
        self.words = []

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == "main":
            self.in_main = True
        if self.in_main and tag == "details" and fields.get("id"):
            self.step_id = fields["id"]
        if self.in_main and (tag in ("h1", "h2", "h3") or (tag == "summary" and self.step_id)):
            self.flush()
            self.heading = (tag, fields.get("id", "") if tag != "summary" else self.step_id, [])

    def handle_data(self, text):
        if not self.in_main:
            return
        if self.heading:
            self.heading[2].append(text)
        else:
            self.words.append(text)

    def handle_endtag(self, tag):
        if self.heading and tag == self.heading[0]:
            kind, fragment, words = self.heading
            label = " ".join(" ".join(words).split())
            if kind == "h1":
                self.title = label
            self.section = label
            self.fragment = fragment
            self.heading = None
        if tag == "details" and self.step_id:
            self.flush()
            self.step_id = None
            self.section = self.title
            self.fragment = ""
        if tag == "main":
            self.flush()
            self.in_main = False


def write_search_index(output, routes):
    entries = []
    paths = [output / route for route in routes]
    paths += sorted((output / "guide").glob("*.html"))
    paths += [output / name for name in ("start.html", "daily.html", "recover.html")]
    for page in paths:
        if not page.is_file():
            continue
        parser = SearchPage(page.relative_to(output).as_posix())
        parser.feed(page.read_text(encoding="utf-8"))
        entries.extend(parser.entries)
    (output / "assets/search-index.json").write_text(
        json.dumps(entries, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8"
    )


def version_assets(output):
    """Bust browser/CDN caches for site assets when each release changes them."""
    assets = output / "assets"
    version = lambda name: hashlib.sha256((assets / name).read_bytes()).hexdigest()[:12]
    css, js, index = (version(name) for name in ("docs.css", "docs.js", "search-index.json"))
    for page in output.glob("*.html"):
        content = page.read_text(encoding="utf-8")
        content = re.sub(r'href="assets/docs\.css(?:\?v=[^"]*)?"',
                         f'href="assets/docs.css?v={css}"', content)
        content = re.sub(r'src="assets/docs\.js(?:\?v=[^"]*)?"(?: data-search-version="[^"]*")?',
                         f'src="assets/docs.js?v={js}" data-search-version="{index}"', content)
        page.write_text(content, encoding="utf-8")


def render_pages(output, branch):
    sections = {group: [entry for entry in entries if (ROOT / entry[0]).is_file()]
                for group, entries in SECTIONS.items()}
    routes = {(ROOT / source).resolve(): route for entries in sections.values() for source, route, _ in entries}
    for source, route in routes.items():
        (output / route).write_text(render(source, route, sections, routes, branch), encoding="utf-8")
    write_search_index(output, routes.values())
    version_assets(output)


def build(output, branch):
    if output.exists():
        raise ValueError("Output must be a new directory; use a fresh destination.")
    shutil.copytree(ROOT / "docs", output)
    render_pages(output, branch)
    (output / ".nojekyll").touch()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, nargs="?", help="new destination directory")
    parser.add_argument("--refresh", action="store_true", help="refresh checked-in HTML from Markdown")
    parser.add_argument("--ref", default="main", help="GitHub source link branch or commit")
    args = parser.parse_args()
    if args.refresh == (args.output is not None):
        parser.error("choose an output directory or --refresh")
    if args.refresh:
        render_pages(ROOT / "docs", args.ref)
    else:
        build(args.output, args.ref)


if __name__ == "__main__":
    main()
