"""Every colour comes from a palette variable in style.css (--name: value): one place to read and change
the palette, and charts in the same colours as the page. Colour literals are allowed on variable lines only.
The site is dark only since 19.12.2026 (the light theme was removed): no page may load a theme switch."""
import re
import unittest
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent / "site"
LITERAL = re.compile(r"#[0-9A-Fa-f]{3,8}\b|rgba?\(")


class ColoursComeFromThePalette(unittest.TestCase):
    def test_stylesheet(self):
        bad = []
        for sheet in ("style.css", "find.css"):
            for n, line in enumerate((SITE / sheet).read_text("utf-8").splitlines(), 1):
                code = re.sub(r"/\*.*?\*/", "", line).strip()
                if not LITERAL.search(code):
                    continue
                # A mask only uses opacity, not colour: black in a mask means "shown", in any theme.
                if code.startswith(("--", "mask", "-webkit-mask")):
                    continue
                bad.append(f"{sheet}:{n}: {code[:100]}")
        self.assertEqual(bad, [], "colour written straight into a rule: use a palette variable")

    def test_charts(self):
        for script in sorted((SITE / "js").glob("*.js")):
            text = script.read_text("utf-8")
            found = [m.group(0) for m in re.finditer(r"[\"']#[0-9A-Fa-f]{3,8}[\"']|rgba?\(", text)]
            self.assertEqual(found, [], f"colour written straight into js/{script.name}: read it from the palette (C.*)")

    def test_dark_only(self):
        for page in ("index.html", "about.html", "a-propos.html", "changelog.html", "404.html"):
            html = (SITE / page).read_text("utf-8")
            self.assertNotIn("theme.js", html, page)
            self.assertNotIn("theme-switch", html, page)
            self.assertIn('<meta name="color-scheme" content="dark">', html, page)
        self.assertNotIn('data-theme="light"', (SITE / "style.css").read_text("utf-8"))
        self.assertFalse((SITE / "theme.js").exists())

if __name__ == "__main__":
    unittest.main()
