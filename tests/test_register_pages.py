"""The register's pages (functions/_lib/register.mjs), run by Node: python3 -m unittest tests.test_register_pages"""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "collector"))
import events  # noqa: E402
import register as rg  # noqa: E402

RUN = """
import { pathToFileURL } from "node:url";
import { readFileSync } from "node:fs";
const { root, files, paths } = JSON.parse(readFileSync(0, "utf8"));
const load = (f) => import(pathToFileURL(root + "/functions/" + f).href);
const pages = await load("register/[[path]].js".replaceAll("[", "%5B").replaceAll("]", "%5D")).catch(() => load("register/[[path]].js"));
const map = await load("sitemap.xml.js");
const env = { DATA: { get: async (key) => files[key] ? JSON.stringify(files[key]) : null } };
const out = {};
for (const path of paths) {
  const context = { request: new Request("https://swisscyberwat.ch" + path), env, next: () => new Response("next") };
  const res = await (path === "/sitemap.xml" ? map : pages).onRequest(context);
  out[path] = { status: res.status, to: res.headers.get("Location"), headers: Object.fromEntries(res.headers), body: await res.text() };
}
console.log(JSON.stringify(out));
"""


def article(i, title="A headline", when="2026-12-22T14:19:07Z", **more):
    return {"id": i, "published": when, "source": "x", "source_name": "X (News)", "lang": "fr", "category": "incident",
            "title": title, "link": f"https://x.ch/{i}", **more}


def entry(i, org, *articles, **more):
    articles = list(articles) or [article(i)]
    return {"id": i, "start": articles[0]["published"], "org": org, "place": "Sion", "canton": "VS", "head_office": True,
            "fixes": "", "articles": articles, **more}


def ask(files, *paths):
    with tempfile.TemporaryDirectory() as folder:  # Node reads .js as a module only where a package.json says so
        (Path(folder) / "package.json").write_text('{"type": "module"}')
        subprocess.run(["cp", "-r", str(ROOT / "functions"), folder], check=True)
        (Path(folder) / "run.mjs").write_text(RUN)
        done = subprocess.run(["node", "run.mjs"], cwd=folder, capture_output=True, text=True, timeout=60,
                              input=json.dumps({"root": folder, "files": files, "paths": paths}))
    if done.returncode:
        raise AssertionError(done.stderr[-2000:])
    return json.loads(done.stdout)


A, B, C, D = "aaaaaaaa11111111", "bbbbbbbb22222222", "cccccccc33333333", "dddddddd44444444"


class Pages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        year = {"year": 2026, "incidents": [
            entry(A, "Ikea", article(A), article(B, "Ikea, Vaudoise…", "2026-12-22T18:00:00Z", recap=True, lang="en", source_name="Y")),
            entry(C, '<b onclick="x">Evil & "Co"', article(C, "=1+1;<script>alert(1)</script>", "2026-12-20T00:00:00Z", link="javascript:alert(1)")),
            entry(D, "IKEA", article(D, when="2026-10-08T05:46:13Z"), attack="leak", route="supplier"),
            entry("ffffffff66666666", "Warned", article("ffffffff66666666", ""), in_title=False),
            entry("eeeeeeee55555555", "", article("eeeeeeee55555555", "Minister among alleged victims"))]}
        cls.r = ask({"data/register-2026.json": year}, "/register", "/register/", "/register/2026", "/register/2026.csv", "/sitemap.xml",
                    "/register/2026/ikea-aaaaaaaa", "/register/2026/ikea-dddddddd", "/register/2026/old-name-bbbbbbbb", "/register/2026/b-onclick-x-evil-co-cccccccc",
                    "/register/incident-bbbbbbbb", "/register/2026/warned-ffffffff", "/register/2026/ikea-99999999", "/register/2031", "/register/2026/a/b")

    def test_addresses(self):
        r = self.r
        self.assertEqual((r["/register"]["status"], r["/register"]["to"]), (302, "/register/2026"))
        self.assertEqual((r["/register/"]["status"], r["/register/"]["to"]), (301, "/register"))
        self.assertEqual(r["/register/2026/ikea-aaaaaaaa"]["status"], 200)
        # Another name, or the id of another of its articles: the incident's address, for good.
        self.assertEqual((r["/register/2026/old-name-bbbbbbbb"]["status"], r["/register/2026/old-name-bbbbbbbb"]["to"]), (301, "/register/2026/ikea-aaaaaaaa"))
        self.assertEqual(r["/register/incident-bbbbbbbb"]["to"], "/register/2026/ikea-aaaaaaaa")
        for path in ("/register/2026/ikea-99999999", "/register/2031", "/register/2026/a/b"):
            self.assertEqual(r[path]["status"], 404, path)
            self.assertIn("noindex", r[path]["body"])

    def test_nothing_from_a_headline_runs(self):
        for path in ("/register/2026", "/register/2026/b-onclick-x-evil-co-cccccccc"):
            self.assertEqual(self.r[path]["status"], 200)
            body = self.r[path]["body"]
            for bad in ("<b onclick", "<script>alert", 'href="javascript:'):
                self.assertNotIn(bad, body, path)
        self.assertIn("\"'=1+1;<script>", self.r["/register/2026.csv"]["body"])  # no formula, and one cell

    def test_content(self):
        year, one = self.r["/register/2026"]["body"], self.r["/register/2026/ikea-aaaaaaaa"]["body"]
        self.assertNotIn("Minister", year)  # no organisation named: not listed
        self.assertIn('<b class="hot">4</b>', year)
        self.assertIn("covers several incidents", one)
        self.assertIn("Also in the register: <a href=\"/register/2026/ikea-dddddddd\">8 October 2026</a>", one)
        self.assertIn("22 Dec 15:19", one)  # Swiss time
        self.assertNotIn("(News)", one)
        self.assertIn("20 Dec by X", self.r["/register/2026/b-onclick-x-evil-co-cccccccc"]["body"])  # a day without a time gets none
        for path in ("/register/2026", "/register/2026/ikea-aaaaaaaa"):
            self.assertIn(f"<loc>https://swisscyberwat.ch{path}</loc>", self.r["/sitemap.xml"]["body"])
            self.assertIn(f'<link rel="canonical" href="https://swisscyberwat.ch{path}">', self.r[path]["body"])

    def test_type_of_attack(self):
        year, one, other = (self.r[p]["body"] for p in ("/register/2026", "/register/2026/ikea-dddddddd", "/register/2026/ikea-aaaaaaaa"))
        self.assertIn('<option value="leak" data-name="data leak">data leak (1)</option><option value="unknown" data-name="type not said">type not said (3)</option>', year)
        self.assertIn('data-k="leak"', year)
        self.assertIn("<b>data leak</b> · <b>via a supplier</b>", year)
        self.assertIn("<dt>way in</dt><dd>via a supplier</dd>", one)
        self.assertIn("<dt>type of attack</dt><dd>not said</dd>", other)  # an entry written before the types
        self.assertNotIn("way in", other)
        rows = self.r["/register/2026.csv"]["body"].split("\r\n")
        self.assertTrue(rows[0].endswith(";page;attack_type;way_in"))
        self.assertTrue(any(r.endswith(";data leak;supplier") for r in rows))

    def test_period(self):
        year = self.r["/register/2026"]["body"]
        self.assertIn('<optgroup label="2026"><option value="2026" selected>all of 2026 (4)</option><option value="2026-12">December 2026 (3)</option>'
                      '<option value="2026-10">October 2026 (1)</option></optgroup>', year)
        # The figures of each period are on the page, those of the year shown: it reads without JavaScript.
        self.assertEqual(re.findall(r'class="reg-fig" data-p="([\d-]+)"( hidden)?>\n<p class="reg-sum"><b class="hot">(\d+)', year),
                         [("2026", "", "4"), ("2026-12", " hidden", "3"), ("2026-10", " hidden", "1")])

    def test_what_search_engines_get(self):
        """An organisation no headline names is on the site, not offered to search engines; nor is a single new report."""
        page = self.r["/register/2026/warned-ffffffff"]
        self.assertEqual(page["status"], 200)
        self.assertIn('content="noindex"', page["body"])
        self.assertIn("title not kept", page["body"])
        self.assertNotIn("warned", self.r["/sitemap.xml"]["body"])
        self.assertNotIn("noindex", self.r["/register/2026/ikea-aaaaaaaa"]["body"])
        code = """import { settled } from "./functions/_lib/register.mjs";
const e = (n, more) => ({ start: "2026-12-22T00:00:00Z", articles: Array.from({ length: n }, (_, i) => ({ source_name: "O" + i })), ...more });
const day = (d) => Date.parse("2026-12-22T00:00:00Z") + d * 86400e3;
console.log(JSON.stringify([settled(e(1), day(1)), settled(e(1), day(4)), settled(e(2), day(0)), settled(e(2, { in_title: false }), day(9))]));"""
        done = subprocess.run(["node", "--input-type=module", "-e", code], cwd=ROOT, capture_output=True, text=True, timeout=30)
        self.assertEqual(json.loads(done.stdout or "null"), [False, True, True, False], done.stderr[-500:])

    def test_same_headers_as_the_other_pages(self):
        """_headers does not apply to a Function: its rules are written twice, and must not drift apart."""
        rules = re.search(r"^/\*\n((?:  .+\n)+)", (ROOT / "site" / "_headers").read_text(), re.M).group(1)
        got = self.r["/register/2026"]["headers"]
        for line in rules.strip().splitlines():
            name, value = line.strip().split(": ", 1)
            self.assertEqual(got.get(name.lower()), value, name)

    def test_no_data_is_not_an_empty_register(self):
        r = ask({}, "/register/2026", "/register")
        self.assertEqual([r[p]["status"] for p in ("/register/2026", "/register")], [503, 503])


class Names(unittest.TestCase):
    def test_most_used(self):
        for names, want in ((["Ikea Schweiz", "Ikea", "Ikea Suisse", "IKEA", "Ikea"], "Ikea"),
                            (["Vaudoise Assurances", "Vaudoise", "Vaudoise"], "Vaudoise"),
                            (["Crédit Suisse", "Crédit Suisse"], "Crédit Suisse"), (["Mobiliar", "La Mobilière"], "Mobiliar"), ([], "")):
            self.assertEqual(rg.org_name(names), want)

    def test_by_hand_wins(self):
        registry = events.Registry({"z": {"name": "Zoo Zürich", "aliases": ["Zoo de Zurich"]}})
        story = [{"category": "incident", "ai_target": "Zoo de Zurich", "title": "t"}]
        self.assertEqual(rg.describe(story, rg.Gazetteer({}, {}), registry)["org"], "Zoo Zürich")


if __name__ == "__main__":
    unittest.main()
