"""Keep the checked-in Pages HTML navigable and synchronized with Markdown."""
import hashlib
import json
from html.parser import HTMLParser
from pathlib import Path
import re
import unittest

from site_links import Page, check

ROOT = Path(__file__).resolve().parents[1]
SOURCE = re.compile(rb"<!-- Source: ([^\r\n]+) SHA256: ([0-9a-f]{64}) -->")


class PagesTests(unittest.TestCase):
    def test_published_local_links(self):
        check(ROOT / "docs")

    def test_quick_starts_use_curated_installer_not_legacy_bundle(self):
        for path in (ROOT / "README.md", ROOT / "site/src/content/docs/getting-started/install.md",
                     ROOT / "docs/start.html"):
            with self.subTest(path=path.name):
                text = path.read_text()
                for command in ("make plan PROFILE=personal", "make install PROFILE=personal",
                                "make check-profile PROFILE=personal", "make macos-plan"):
                    self.assertIn(command, text)
                for legacy in ("make bootstrap", "make personal", "make dev\n"):
                    self.assertNotIn(legacy, text)
        self.assertIn("(docs/install.md)", (ROOT / "README.md").read_text())
        guide = Page(ROOT / "docs/install.html")
        for anchor in ("curated-macos-preferences", "github-and-agent-sign-in", "renew-expired-credentials"):
            self.assertIn(anchor, guide.ids)

    def test_guides_show_one_initial_step_and_link_to_the_next(self):
        class Steps(HTMLParser):
            def __init__(self):
                super().__init__()
                self.ids = []
                self.open = []
                self.targets = []

            def handle_starttag(self, tag, attrs):
                fields = dict(attrs)
                if tag == "details" and fields.get("class") == "step":
                    self.ids.append(fields["id"])
                    if "open" in fields:
                        self.open.append(fields["id"])
                if tag == "button" and "data-next" in fields:
                    self.targets.append(fields["data-next"])

        for name in ("start", "daily", "recover"):
            with self.subTest(name=name):
                page = Steps()
                page.feed((ROOT / "docs" / (name + ".html")).read_text())
                self.assertGreaterEqual(len(page.ids), 3)
                self.assertEqual(len(page.ids), len(set(page.ids)))
                self.assertEqual(page.open, [page.ids[0]])
                self.assertEqual(page.targets, page.ids[1:])

    def test_search_index_points_to_real_sections_and_contains_commands(self):
        docs = ROOT / "docs"
        entries = json.loads((docs / "assets/search-index.json").read_text())
        self.assertGreater(len(entries), 100)
        pages = {}
        for item in entries:
            route, _, fragment = item["url"].partition("#")
            target = docs / route
            self.assertTrue(target.resolve().is_relative_to(docs))
            self.assertTrue(target.is_file(), route)
            if fragment:
                if route not in pages:
                    pages[route] = Page(target)
                self.assertIn(fragment, pages[route].ids)
        urls = {entry["url"] for entry in entries}
        for guide in ("start", "daily", "recover"):
            self.assertIn(f"{guide}.html#step-2", urls)
        self.assertGreater(len([url for url in urls if url.startswith("guide/herdr.html#")]), 5)
        for needle in ("devctl status", "ha name", "ws list", "clipboard"):
            self.assertTrue(any(needle in entry["text"].lower() for entry in entries), needle)

    def test_maintenance_recovery_has_reference_and_search(self):
        docs = ROOT / "docs"
        page = Page(docs / "maintenance-recovery.html")
        self.assertIn("why-it-is-called-recover", page.ids)
        self.assertIn("recovery-versus-other-tools", page.ids)
        self.assertIn('href="maintenance-recovery.html"', (docs / "index.html").read_text())
        entries = json.loads((docs / "assets/search-index.json").read_text())
        recovery = [entry for entry in entries if entry["url"].startswith("maintenance-recovery.html")]
        for command in ("devctl recover --terminate", "devctl recover --all"):
            self.assertTrue(any(command in entry["text"].lower() for entry in recovery), command)

    def test_plain_command_reference_links_are_relative_to_the_published_site(self):
        docs = ROOT / "docs"
        text = (docs / "commands.md").read_text()
        links = re.findall(r"\[[^\]]+\]\(([^)]+)\)", text)
        self.assertGreater(len(links), 15)
        for link in links:
            path, _, fragment = link.partition("#")
            target = (docs / path).resolve()
            self.assertTrue(target.is_relative_to(docs), link)
            if target.is_dir():
                target /= "index.html"
            self.assertTrue(target.is_file(), link)
            if fragment:
                self.assertIn(fragment, Page(target).ids)

    def test_asset_urls_are_versioned_for_each_release(self):
        docs = ROOT / "docs"
        assets = docs / "assets"
        version = lambda name: hashlib.sha256((assets / name).read_bytes()).hexdigest()[:12]
        for page in docs.glob("*.html"):
            text = page.read_text()
            self.assertIn("assets/docs.css?v=" + version("docs.css"), text)
            self.assertIn("assets/docs.js?v=" + version("docs.js"), text)
            self.assertIn('data-search-version="' + version("search-index.json") + '"', text)

    def test_sidebar_begins_with_installation(self):
        from html.parser import HTMLParser
        class Links(HTMLParser):
            def __init__(self):
                super().__init__()
                self.in_sidebar = False
                self.links = []
            def handle_starttag(self, tag, attrs):
                fields = dict(attrs)
                if tag == "nav" and ("sidebar" in fields.get("class", "").split() or
                                     "nav" in fields.get("class", "").split()):
                    self.in_sidebar = True
                if self.in_sidebar and tag == "a" and "nav-brand" not in fields.get("class", "").split():
                    self.links.append(fields.get("href"))
            def handle_endtag(self, tag):
                if tag == "nav":
                    self.in_sidebar = False
        for path in (ROOT / "docs").rglob("*.html"):
            parser = Links()
            parser.feed(path.read_text())
            if parser.links:
                expected = "../install.html" if path.parent.name == "guide" else "install.html"
                self.assertEqual(parser.links[0], expected, path.name)

    def test_rendered_articles_match_their_sources(self):
        rendered = 0
        for page in (ROOT / "docs").glob("*.html"):
            match = SOURCE.search(page.read_bytes())
            if not match:
                continue
            source = ROOT / match[1].decode()
            self.assertTrue(source.resolve().is_relative_to(ROOT))
            self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), match[2].decode(),
                             f"{page.name} is stale; run python3 scripts/build_docs.py --refresh")
            rendered += 1
        self.assertGreaterEqual(rendered, 10)
