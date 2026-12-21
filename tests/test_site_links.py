"""Documentation has one source: Markdown. The Pages build (site/scripts/check.py) checks the rendered site."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
MARKDOWN = [*sorted((ROOT / "docs").glob("*.md")), ROOT / "README.md", ROOT / "DOTFILES.md", ROOT / "vm/SPEC.md"]


class DocumentationTests(unittest.TestCase):
    def test_quick_starts_use_the_guided_installer(self):
        for path in (ROOT / "README.md", ROOT / "site/src/content/docs/getting-started/install.md"):
            with self.subTest(path=path.name):
                text = path.read_text()
                for command in ("make setup", "make verify"):
                    self.assertIn(command, text)
                for removed in ("make bootstrap\n", "make personal", "make dev\n", "make dotfiles"):
                    self.assertNotIn(removed, text)
        self.assertIn("(docs/install.md)", (ROOT / "README.md").read_text())

    def test_no_generated_html_is_committed(self):
        self.assertEqual(list((ROOT / "docs").rglob("*.html")), [])
        self.assertFalse((ROOT / "scripts/build_docs.py").exists())

    def test_relative_markdown_links_resolve(self):
        for source in MARKDOWN:
            for link in re.findall(r"\]\(([^)\s]+)\)", source.read_text()):
                path = link.partition("#")[0]
                if not path or re.match(r"[a-z]+:", path) or path.startswith("/"):
                    continue
                with self.subTest(source=source.name, link=link):
                    self.assertTrue((source.parent / path).resolve().exists())

    def test_retired_pages_have_redirects(self):
        config = (ROOT / "site/astro.config.mjs").read_text()
        for route in ("start", "daily", "recover", "commands", "install", "tools"):
            self.assertIn(route, config)


if __name__ == "__main__":
    unittest.main()
