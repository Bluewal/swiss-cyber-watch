"""A link out of the site opens in a new tab, so the dashboard stays where the reader left it."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGES = [*sorted((ROOT / "site").glob("*.html")), ROOT / "functions" / "_lib" / "register.mjs"]
OUT = re.compile(r'<a [^>]*href="(?:https?://|\$\{esc\(safeUrl)[^>]*>')


class LinksOut(unittest.TestCase):
    def test_pages(self):
        found = [(p.name, a) for p in PAGES for a in OUT.findall(p.read_text("utf-8"))]
        self.assertGreater(len(found), 20)
        self.assertEqual([f for f in found if 'target="_blank"' not in f[1]], [])

    def test_scripts(self):
        for p in sorted((ROOT / "site" / "js").glob("*.js")):
            for n, line in enumerate(p.read_text("utf-8").splitlines(), 1):
                if 'rel: "noopener noreferrer"' in line:
                    self.assertIn('target: "_blank"', line, f"{p.name}:{n}")


if __name__ == "__main__":
    unittest.main()
