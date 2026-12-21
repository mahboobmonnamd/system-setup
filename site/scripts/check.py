#!/usr/bin/env python3
"""Check the exact GitHub Pages artifact: links, fragments, redirects from retired URLs and search."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit
import json
import subprocess
from prepare import BASE, SITE, SOURCES


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.links = []
        self.ids = set()
        self.feed(path.read_text())

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if "id" in fields:
            self.ids.add(fields["id"])
        for key in ("href", "src"):
            if key in fields and fields[key]:
                self.links.append(fields[key])


def retired_routes():
    """The redirect table declared in astro.config.mjs (single source)."""
    script = "import('./astro.config.mjs').then(m => console.log(JSON.stringify(m.default.redirects)))"
    out = subprocess.run(["node", "--input-type=module", "-e", script], cwd=SITE, capture_output=True,
                         text=True, check=True).stdout
    return json.loads(out)


def check():
    root = SITE / "dist"
    pages = {p: Page(p) for p in root.rglob("*.html") if p.is_file()}
    errors = []
    for path, page in pages.items():
        for link in page.links:
            u = urlsplit(link)
            if u.scheme or u.netloc:
                continue
            if u.path.startswith("/"):
                if not u.path.startswith(BASE):
                    errors.append(f"{path.relative_to(root)}: outside Pages base: {link}")
                    continue
                target = root / unquote(u.path[len(BASE):])
            else:
                target = (path.parent / unquote(u.path)).resolve() if u.path else path
            if target.is_dir():
                target /= "index.html"
            if not target.is_relative_to(root) or not target.is_file() or (
                u.fragment and target in pages and unquote(u.fragment) not in pages[target].ids
            ):
                errors.append(f"{path.relative_to(root)}: {link}")
    for old, new in retired_routes().items():
        if not (root / new.removeprefix(BASE) / "index.html").is_file():
            errors.append(f"Redirect target missing for {old}: {new}")
        if not (root / old.lstrip("/")).is_file() and not (root / old.lstrip("/") / "index.html").is_file():
            errors.append(f"Retired route has no redirect page: {old}")
    for route in SOURCES:
        if root / f"reference/full/{route}/index.html" not in pages:
            errors.append(f"Missing full reference: {route}")
    if not list((root / "pagefind").glob("wasm.*.pagefind")):
        errors.append("Pagefind search index missing")
    if errors:
        raise SystemExit("Broken documentation artifact:\n" + "\n".join(errors))
    print(f"Checked {len(pages)} HTML pages, retired-URL redirects, full references and search index.")


if __name__ == "__main__":
    check()
