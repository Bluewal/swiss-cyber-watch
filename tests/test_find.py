"""The search of the dashboard (site/js/find.js), run by Node on the page's own scripts: python3 -m unittest tests.test_find"""
import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# The scripts share one scope, as on the page; what they touch of the browser at load is stubbed.
RUN = """
const { readFileSync } = require("node:fs"), { root, files, items, queries } = JSON.parse(readFileSync(0, "utf8"));
globalThis.window = { matchMedia: () => ({ matches: false, addEventListener() {} }) };
globalThis.document = { documentElement: { classList: { add() {} } }, title: "", addEventListener() {} };
globalThis.fetch = async (path) => ({ ok: path in files, json: async () => files[path] });
const code = ["core", "map", "incidents", "find"].map((n) => readFileSync(`${root}/site/js/${n}.js`, "utf8")).join("\\n");
(0, eval)(`(async () => {${code}
  setPlaces(${JSON.stringify(files["data/places.json"])}); ITEMS = ${JSON.stringify(items)};
  await loadIncidents();
  const out = {};
  for (const q of ${JSON.stringify(queries)}) out[q] = findIncidents(q).map((c) => c.items[0].org);
  const why = (q) => { FIND = q; return findIncidents(q).map((c) => explained(c).latest.title); };
  console.log(JSON.stringify({ why: Object.fromEntries(${JSON.stringify(queries)}.map((q) => [q, why(q)])), total: INCIDENTS && INCIDENTS.length, out, places: (INCIDENTS || []).map((c) => [...storyPlaces(c)]) }));
})()`);
"""


def entry(i, org, place, canton, title, when="2026-12-20T10:00:00Z", **more):
    art = {"id": i * 16, "published": when, "source": "x", "source_name": "X", "lang": "fr", "category": "incident", "title": title,
           "link": f"https://x.ch/{i}", **more}
    return {"id": i * 16, "start": when, "org": org, "place": place, "canton": canton, "head_office": True, "fixes": "", "articles": [art]}


REGISTER = [
    entry("a", "FMEP", "Sion", "VS", "Une cyberattaque chez un prestataire", "2026-12-22T10:00:00Z"),
    entry("b", "Zoo Zürich", "Zurich", "ZH", "Le zoo victime d'une cyberattaque", "2026-12-21T10:00:00Z"),
    entry("c", "Vaudoise", "Lausanne", "VD", "Au tour d'Ikea et de la Vaudoise", recap=True),
    entry("d", "Abacus", "Wittenbach", "SG", "Hubernetes angegriffen: so reagiert die Firma", "2026-12-09T10:00:00Z"),
]


def ask(queries, items=(), files=None):
    data = {"data/places.json": json.loads((ROOT / "site/data/places.json").read_text("utf-8")), "data/register-2026.json": {"year": 2026, "incidents": REGISTER}}
    done = subprocess.run(["node", "-e", RUN], capture_output=True, text=True, timeout=60,
                          input=json.dumps({"root": str(ROOT), "files": data if files is None else files, "items": list(items), "queries": queries}))
    if done.returncode:
        raise AssertionError(done.stderr[-2000:])
    return json.loads(done.stdout)


class Find(unittest.TestCase):
    def test_words(self):
        got = ask(["valais", "Wallis", "VS", "zürich", "ZURICH", "zoo zurich", "st. gallen", "sitten", "bern", "ikea", "so", "zzz", "?"])["out"]
        for q in ("valais", "Wallis", "VS", "sitten"):  # a canton in every language, by its letters, a town's other name
            self.assertEqual(got[q], ["FMEP"], q)
        for q in ("zürich", "ZURICH", "zoo zurich"):  # accents and capitals do not count, every word must be there
            self.assertEqual(got[q], ["Zoo Zürich"], q)
        self.assertEqual(got["st. gallen"], ["Abacus"])
        self.assertEqual(got["bern"], [])  # the start of a word, not its middle ("Hubernetes")
        self.assertEqual(got["ikea"], [])  # a recap's headline names others
        self.assertEqual(got["zzz"] + got["?"], [])

    def test_every_incident_of_the_register(self):
        got = ask(["cyberattaque"])
        self.assertEqual(got["total"], len(REGISTER))  # the page has no article any more: the register is enough
        self.assertEqual(got["out"]["cyberattaque"], ["FMEP", "Zoo Zürich"])  # the latest first
        self.assertEqual(got["places"][0], ["Sion"])

    def test_the_point_on_the_map_comes_from_the_page(self):
        item = {**REGISTER[3]["articles"][0], "swiss": True, "cluster": "x", "org": "Abacus", "town": "Wittenbach", "places": ["St. Gallen"]}
        self.assertEqual(ask([], [item])["places"][3], ["St. Gallen"])

    def test_the_headline_shown_has_the_word(self):
        two = entry("e", "Interdiscount", "Jegenstorf", "BE", "Interdiscount victime d'une cyberattaque")
        two["articles"].append({**two["articles"][0], "id": "f" * 16, "published": "2026-12-19T10:00:00Z", "title": "Une filiale de la Coop visée"})
        files = {"data/places.json": json.loads((ROOT / "site/data/places.json").read_text("utf-8")), "data/register-2026.json": {"year": 2026, "incidents": [two]}}
        why = ask(["vis", "interdiscount", "jegenstorf"], files=files)["why"]
        self.assertEqual(why["vis"], ["Une filiale de la Coop visée"])
        for q in ("interdiscount", "jegenstorf"):  # the name or the place says it: the usual headline stays
            self.assertEqual(why[q], ["Interdiscount victime d'une cyberattaque"], q)

    def test_register_not_read(self):
        self.assertIsNone(ask([], files={"data/places.json": {}})["total"])  # said on the page, never "nothing found"


if __name__ == "__main__":
    unittest.main()
