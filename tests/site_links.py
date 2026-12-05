#!/usr/bin/env python3
"""Verify local links, assets and fragments in the generated Pages artifact."""
from html.parser import HTMLParser
from pathlib import Path
import sys
from urllib.parse import unquote, urlsplit


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.links = []
        self.ids = set()
        self.feed(path.read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if "id" in fields:
            self.ids.add(fields["id"])
        for key in ("href", "src"):
            if key in fields:
                self.links.append(fields[key])


def check(root):
    root = root.resolve()
    pages = {path: Page(path) for path in root.rglob("*.html")}
    failures = []
    for path, page in pages.items():
        for link in page.links:
            url = urlsplit(link)
            if url.scheme or url.netloc:
                continue
            target = (path.parent / unquote(url.path)).resolve() if url.path else path
            if target.is_dir():
                target /= "index.html"
            missing = not target.is_relative_to(root) or not target.is_file()
            if not missing and url.fragment and target in pages:
                missing = unquote(url.fragment) not in pages[target].ids
            if missing:
                failures.append(f"{path.relative_to(root)}: {link}")
    if failures:
        raise SystemExit("Broken local links:\n" + "\n".join(failures))
    print(f"Checked {len(pages)} HTML pages; no broken local links.")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
