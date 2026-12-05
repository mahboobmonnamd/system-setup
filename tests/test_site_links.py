"""Keep the checked-in Pages HTML navigable and synchronized with Markdown."""
import hashlib
from html.parser import HTMLParser
from pathlib import Path
import re
import unittest

from site_links import check

ROOT = Path(__file__).resolve().parents[1]
SOURCE = re.compile(rb"<!-- Source: ([^\r\n]+) SHA256: ([0-9a-f]{64}) -->")


class PagesTests(unittest.TestCase):
    def test_published_local_links(self):
        check(ROOT / "docs")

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
