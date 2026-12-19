"""The site has two themes (dark by default, light by choice). Every colour must come from a theme
variable, so a new element looks right in both: a colour written straight into a rule would be fine in
one theme and wrong in the other, unseen. Colour literals are allowed only where a theme is defined:
on a variable line (--name: value) or in a rule written for the light theme."""
import re
import unittest
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent / "site"
LITERAL = re.compile(r"#[0-9A-Fa-f]{3,8}\b|rgba?\(")


class ColoursComeFromTheTheme(unittest.TestCase):
    def test_stylesheet(self):
        bad = []
        for n, line in enumerate((SITE / "style.css").read_text("utf-8").splitlines(), 1):
            code = re.sub(r"/\*.*?\*/", "", line).strip()
            if not LITERAL.search(code):
                continue
            # A mask only uses opacity, not colour: black in a mask means "shown", in any theme.
            if code.startswith("--") or code.startswith(':root[data-theme="light"]') or code.startswith("mask"):
                continue
            bad.append(f"style.css:{n}: {code[:100]}")
        self.assertEqual(bad, [], "colour written straight into a rule: use a theme variable")

    def test_charts(self):
        text = (SITE / "app.js").read_text("utf-8")
        start = text.index("function readColors()")
        end = text.index("readColors();", start)
        outside = text[:start] + text[end:]
        found = [m.group(0) for m in re.finditer(r"[\"']#[0-9A-Fa-f]{3,8}[\"']|rgba?\(", outside)]
        self.assertEqual(found, [], "colour written straight into app.js: read it from the theme (C.*)")

    def test_every_page_has_the_switch(self):
        for page in ("index.html", "about.html", "changelog.html", "404.html"):
            html = (SITE / page).read_text("utf-8")
            self.assertIn("theme.js", html, page)
            self.assertIn('class="theme-switch"', html, page)
            # theme.js must run before the page is painted: in <head>, not deferred.
            head = html[:html.index("</head>")]
            self.assertRegex(head, r'<script src="/?theme\.js"></script>', page)


if __name__ == "__main__":
    unittest.main()
