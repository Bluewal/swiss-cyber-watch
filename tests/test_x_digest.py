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
        self.assertEqual(X.default_days(D(2026, 12, 21)), [D(2026, 12, 20)])  # Monday: Sunday, every day is posted
        self.assertEqual(X.default_days(D(2026, 12, 20)), [D(2026, 12, 19)])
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

    def test_refresh_token_is_stored_before_posting(self):
        calls = []
        def fake_http(url, data=None, headers=None, method=None):
            calls.append(url if method != "PUT" else f"PUT {url} {data.decode()}")
            if url == X.TOKEN_URL:
                return b'{"access_token": "A", "refresh_token": "R2"}'
            if url == X.POST_URL:
                self.assertEqual(headers["Authorization"], "Bearer A")
                return b'{"data": {"id": "1"}}'
            if method == "PUT":
                return b"{}"
            return b"R1"  # KV read
        env = {"X_CLIENT_ID": "c", "X_CLIENT_SECRET": "s", "CLOUDFLARE_API_TOKEN": "t",
               "CLOUDFLARE_ACCOUNT_ID": "a", "KV_NAMESPACE_ID": "n"}
        old_http, old_env = X.http, dict(X.os.environ)
        try:
            X.http = fake_http
            X.os.environ.update(env)
            self.assertEqual(X.post("hello"), "1")
        finally:
            X.http = old_http
            X.os.environ.clear()
            X.os.environ.update(old_env)
        self.assertEqual(calls[1], X.TOKEN_URL)
        self.assertTrue(calls[2].startswith("PUT ") and calls[2].endswith(" R2"), calls)
        self.assertEqual(calls[3], X.POST_URL)
        self.assertIn("x%2Frefresh-token", calls[0])

    def test_key_never_served(self):
        # The Pages Function serves only data/*.json and the two feeds.
        fn = (Path(__file__).resolve().parent.parent / "functions" / "[[path]].js").read_text("utf-8")
        self.assertIn(r"/^(data\/[a-z0-9-]+\.json|feed\.xml|feed-incidents\.xml|feed-claims\.xml)$/", fn)
        self.assertFalse(X.KV_KEY.startswith("data/") or X.KV_KEY.endswith(".xml"))

if __name__ == "__main__":
    unittest.main()
