"""The X digest (site/digest.js): incidents sorted into new and developing with the dashboard's rules, and a
post that always fits X's 280 characters, counted the way X counts them. Run with node, like the page."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")


def item(cluster, day, category="incident", org="", source="Blick", lang="fr", swiss=True, places=()):
    return {"id": f"{cluster}-{day}-{source}", "cluster": cluster, "published": f"{day}T09:00:00Z", "category": category,
            "ai_target": org, "source_name": source, "lang": lang, "swiss": swiss, "places": list(places),
            "title": f"Cyberattaque contre {org or cluster}", "link": f"https://example.ch/{cluster}/{source}"}


def run(script):
    out = subprocess.run([NODE, "-e", f"const D = require({json.dumps(str(ROOT / 'site/digest.js'))});\n{script}"],
                         capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class Digest(unittest.TestCase):
    def test_days(self):
        days = run('console.log(JSON.stringify([D.defaultDays("2026-12-21"), D.defaultDays("2026-12-22")]))')
        self.assertEqual(days, [["2026-12-18", "2026-12-19", "2026-12-20"], ["2026-12-21"]])

    def test_new_and_developing(self):
        items = [item("a", "2026-12-18", org="Galaxus", places=["Zurich"]),
                 item("a", "2026-12-18", org="Galaxus", source="RTS"),
                 item("b", "2026-12-17", org="tl", places=["Lausanne"]),
                 item("b", "2026-12-18", org="tl", source="LFM"),
                 item("c", "2026-12-18", category="policy", org="BACS"),      # not an incident
                 item("d", "2026-12-18", org="Renfe", swiss=False),           # not Swiss
                 item("e", "2026-12-16", org="Axpo")]                         # nothing that day
        d = run(f"console.log(JSON.stringify(D.digestData({json.dumps(items)}, ['2026-12-18'])))")
        self.assertEqual([s["org"] for s in d["fresh"]], ["Galaxus"])
        self.assertEqual([s["org"] for s in d["developing"]], ["tl"])
        self.assertEqual(d["articles"], 4)

    def test_x_length(self):
        n = run('console.log(JSON.stringify([D.xLength("abc"), D.xLength("🇨🇭"), D.xLength("⚠️"), '
                'D.xLength("→ swisscyberwat.ch"), D.xLength("é")]))')
        self.assertEqual(n, [3, 2, 2, 26, 1])  # → counts 2, like every character outside the light ranges

    def test_always_fits(self):
        items = [item(f"s{k}", "2026-12-18", org=f"Very long organisation name number {k} AG",
                      source=f"Outlet {k % 5}", places=["Zurich"]) for k in range(40)]
        items += [item(f"o{k}", "2026-12-10", org=f"Older story {k}") for k in range(10)]
        items += [item(f"o{k}", "2026-12-18", org=f"Older story {k}", source="NZZ") for k in range(10)]
        res = run(f"const p = D.composePost(D.digestData({json.dumps(items)}, ['2026-12-18']));"
                  "console.log(JSON.stringify([p, D.xLength(p)]))")
        post, n = res
        self.assertLessEqual(n, 280, post)
        self.assertIn("more", post)
        self.assertIn("swisscyberwat.ch", post)

    def test_quiet_day(self):
        post = run("console.log(JSON.stringify(D.composePost(D.digestData([], ['2026-12-18']))))")
        self.assertIn("No new incident reported", post)


if __name__ == "__main__":
    unittest.main()
