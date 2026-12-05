"""Keep the checked-in Pages HTML navigable and synchronized with Markdown."""
import hashlib
from pathlib import Path
import re
import unittest

from site_links import check

ROOT = Path(__file__).resolve().parents[1]
SOURCE = re.compile(rb"<!-- Source: ([^\r\n]+) SHA256: ([0-9a-f]{64}) -->")


class PagesTests(unittest.TestCase):
    def test_published_local_links(self):
        check(ROOT / "docs")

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
