"""The interface in French (site/lang/fr.js): no text of the pages is left in English, and the page written in French
keeps the sections of its English twin: python3 -m unittest tests.test_lang"""
import json
import re
import subprocess
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
RUN = """
const { readFileSync } = require("node:fs"), { file, texts } = JSON.parse(readFileSync(0, "utf8"));
globalThis.window = {};
globalThis.document = { documentElement: { nodeType: 0 } };
globalThis.MutationObserver = class { observe() {} };
(0, eval)(`(() => {${readFileSync(file, "utf8")}})()`);
console.log(JSON.stringify(texts.map((t) => window.SAY(t))));
"""
SAME = {"Swiss Cyber Watch", "swiss-cyber-watch", "Lucien Pannatier", "Sources", "Source", "OFCS", "Cloudflare Radar", "(CC BY-NC 4.0)", "Ransomware.live",
        "x", "rss", "rss (", "zsh", "~/watch", "· zsh", "esc", "grep", "Pages", "CSV", "JSON", "swisscyberwat.ch", "Read the site in English"}

# The same word in French, the command line, and what is only read without JavaScript.
NEVER_FRENCH = ("incidents", "ransomware", "Swiss Cyber Watch: incidents", "watch", "cyber", "This dashboard needs JavaScript to render the data.")


class Texts(HTMLParser):
    """The texts a reader sees or hears, as js/lang.js meets them."""
    def __init__(self):
        super().__init__()
        self.found, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        a = dict(attrs)
        if a.get("translate") != "no":
            self.found += [a[k] for k in ("title", "aria-label", "placeholder") if a.get(k)]

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip and re.search(r"[A-Za-z]{2}", data):
            self.found.append(data.strip())


def say(texts):
    out = subprocess.run(["node", "-e", RUN], input=json.dumps({"file": str(SITE / "lang/fr.js"), "texts": texts}), capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


class French(unittest.TestCase):
    def test_every_text_of_the_pages(self):
        for page in ("index.html", "404.html"):
            reader = Texts()
            reader.feed((SITE / page).read_text("utf-8"))
            left = [t for t, fr in zip(reader.found, say(reader.found)) if t == fr and t not in SAME and not re.match(r"(watch |blueteam|--|-n )", t)]
            self.assertEqual([t for t in left if t not in NEVER_FRENCH], [], f"{page}: add them to site/lang/fr.js")

    def test_french_page(self):
        """/fr is index.html with the French of fr.js: written by tools/french_page.mjs, and stable when the browser reads it again."""
        made = subprocess.run(["node", "tools/french_page.mjs", "--print"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True).stdout
        page, en = (SITE / "fr.html").read_text("utf-8"), (SITE / "index.html").read_text("utf-8")
        self.assertEqual(page, made, "site/fr.html is behind index.html or fr.js: run node tools/french_page.mjs")
        self.assertEqual(re.findall(r'\bid="([\w-]+)"', en), re.findall(r'\bid="([\w-]+)"', page))
        reader = Texts()
        reader.feed(page)
        self.assertEqual([(t, again) for t, again in zip(reader.found, say(reader.found)) if t != again], [])
        for lang, url in (("en", "/"), ("fr", "/fr"), ("x-default", "/")):
            for html in (en, page):
                self.assertIn(f'<link rel="alternate" hreflang="{lang}" href="https://swisscyberwat.ch{url}">', html)
        self.assertIn('<link rel="canonical" href="https://swisscyberwat.ch/fr">', page)
        self.assertNotIn("/fr ", (SITE / "_redirects").read_text("utf-8") if (SITE / "_redirects").exists() else "")

    def test_numbers_dates_and_places(self):
        cases = {"3 h ago": "il y a 3 h", "back in the news · first reported 28 Dec": "de retour dans l'actu · signalé le 28 déc.", "1st": "1er", "18th": "18e", "1.13 %": "1,13\u00a0%",
                 "Sion VS": "Sion VS", "Geneva GE": "Genève GE", "2 of 52": "2 sur 52", "December 2026": "Décembre 2026", "Mon 28 Dec": "lun. 28 déc.",
                 "Week of 7 Dec · unusual: 20 claims": "Semaine du 7 déc. · inhabituel\u00a0: 20 revendications", "Some headline as written": "Some headline as written"}
        self.assertEqual(dict(zip(cases, say(list(cases)))), cases)

    def test_about_page(self):
        en, fr = (SITE / "about.html").read_text("utf-8"), (SITE / "a-propos.html").read_text("utf-8")
        self.assertIn('data-fr="/a-propos"', en)
        self.assertIn('<html lang="fr">', fr)
        self.assertEqual(re.findall(r'\bid="([\w-]+)"', en), re.findall(r'\bid="([\w-]+)"', fr))
        self.assertEqual(en.count("<h2>"), fr.count("<h2>"))


if __name__ == "__main__":
    unittest.main()
