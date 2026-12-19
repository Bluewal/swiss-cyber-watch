"""The morning digest for X (tools/x_digest.py): incidents sorted into new and developing with the dashboard's
rules, a post with no link that always fits X's 280 characters, and a well-formed OAuth 1.0a header."""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import x_digest as X  # noqa: E402

D = dt.date


def item(cluster, day, category="incident", org="", source="Blick", swiss=True, places=()):
    return {"id": f"{cluster}-{day}-{source}", "cluster": cluster, "published": f"{day}T09:00:00Z", "category": category,
            "ai_target": org, "source_name": source, "lang": "fr", "swiss": swiss, "places": list(places),
            "title": f"Cyberattaque contre {org or cluster}", "link": f"https://example.ch/{cluster}/{source}"}


class Digest(unittest.TestCase):
    def test_days(self):
        self.assertEqual(X.default_days(D(2026, 12, 21)), [D(2026, 12, 18), D(2026, 12, 19), D(2026, 12, 20)])  # Monday
        self.assertEqual(X.default_days(D(2026, 12, 22)), [D(2026, 12, 21)])
        self.assertEqual(X.period_label([D(2026, 11, 29), D(2026, 11, 30), D(2026, 12, 1)]), "Sun 29 Nov – Tue 1 Dec")

    def test_zurich_day(self):
        # 23:30 UTC on 17 Dec is already 18 Dec in Zurich.
        self.assertEqual(X.day_of("2026-12-17T23:30:00Z"), D(2026, 12, 18))

    def test_new_and_developing(self):
        items = [item("a", "2026-12-18", org="Galaxus", places=["Zurich"]),
                 item("a", "2026-12-18", org="Galaxus", source="RTS"),
                 item("b", "2026-12-17", org="tl", places=["Lausanne"]),
                 item("b", "2026-12-18", org="tl", source="LFM"),
                 item("c", "2026-12-18", category="policy", org="BACS"),      # not an incident
                 item("d", "2026-12-18", org="Renfe", swiss=False),           # not Swiss
                 item("e", "2026-12-16", org="Axpo")]                         # nothing that day
        d = X.digest_data(items, [D(2026, 12, 18)])
        self.assertEqual([s["org"] for s in d["fresh"]], ["Galaxus"])
        self.assertEqual([s["org"] for s in d["developing"]], ["tl"])
        self.assertEqual(d["articles"], 4)
        post = X.compose(d)
        self.assertIn("· Galaxus (Zurich) · 2 outlets", post)
        self.assertIn("· tl (Lausanne) · +1", post)

    def test_x_length(self):
        self.assertEqual(X.x_length("abc"), 3)
        self.assertEqual(X.x_length("🇨🇭 🔴"), 5)
        self.assertEqual(X.x_length("→ swisscyberwat.ch"), 26)  # → counts 2, a link 23
        self.assertEqual(X.x_length("Université"), 10)

    def test_always_fits_and_no_link(self):
        items = [item(f"s{k}", "2026-12-18", org=f"Very long organisation name number {k} AG",
                      source=f"Outlet {k % 5}", places=["Zurich"]) for k in range(40)]
        items += [item(f"o{k}", "2026-12-10", org=f"Older story {k}") for k in range(10)]
        items += [item(f"o{k}", "2026-12-18", org=f"Older story {k}", source="NZZ") for k in range(10)]
        post = X.compose(X.digest_data(items, [D(2026, 12, 18)]))
        self.assertLessEqual(X.x_length(post), 280, post)
        self.assertIn("more", post)
        self.assertIsNone(X.URL_RE.search(post), "a link makes the post about 13 times dearer")

    def test_quiet_day(self):
        self.assertIn("No new incident reported", X.compose(X.digest_data([], [D(2026, 12, 18)])))

    def test_oauth_header(self):
        h = X.oauth_header("POST", X.POST_URL, {"api_key": "k", "api_secret": "s", "access_token": "t", "access_secret": "a"})
        self.assertTrue(h.startswith("OAuth "))
        for field in ("oauth_consumer_key=\"k\"", "oauth_token=\"t\"", "oauth_signature_method=\"HMAC-SHA1\"", "oauth_signature="):
            self.assertIn(field, h)
        self.assertNotIn("\"s\"", h)  # the secrets sign, they are never sent


if __name__ == "__main__":
    unittest.main()
