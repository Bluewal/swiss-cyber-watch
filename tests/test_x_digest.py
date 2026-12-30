"""The morning digest for X (tools/x_digest.py): incidents sorted into new and developing with the dashboard's
rules, a post with no link that always fits X's 280 characters, and a well-formed OAuth 1.0a header."""
import datetime as dt
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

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
        self.assertIn("Developing (new articles)\n· tl (Lausanne)\n", post)

    def test_back_in_the_news(self):
        """30.12.2026: Mobiliar, 700,000 customers, would have come under a green "No new incident reported"."""
        items = [item("m", "2026-12-11", org="Mobiliar", places=["Bern"]),
                 *(item("m", "2026-12-30", org="Mobiliar", source=s) for s in ("NZZ", "RTS", "LFM")),
                 item("i", "2026-12-22", org="Ikea"), item("i", "2026-12-30", org="Ikea", source="RTS")]
        post = X.compose(X.digest_data(items, [D(2026, 12, 30)]))
        self.assertIn("Back in the news\n· Mobiliar (Bern) · 3 outlets\n\nNo new incident\n", post)
        self.assertNotIn(X.CALM, post)
        self.assertNotIn("Ikea", post)
        # A new incident comes first; the day after the first report is not "back".
        post = X.compose(X.digest_data([*items, item("n", "2026-12-30", org="Landi")], [D(2026, 12, 30)]))
        self.assertLess(post.index("Landi"), post.index("Mobiliar"))
        items[0]["published"] = "2026-12-29T09:00:00Z"
        self.assertIn("Developing", X.compose(X.digest_data(items, [D(2026, 12, 30)])))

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

    ENV = {"X_CLIENT_ID": "c", "X_CLIENT_SECRET": "s", "CLOUDFLARE_API_TOKEN": "t", "CLOUDFLARE_ACCOUNT_ID": "a",
           "KV_NAMESPACE_ID": "public", "X_REFRESH_TOKEN": ""}

    def cloud(self, store, spaces, broken=False):
        """Workers KV and X, in memory: every call is noted."""
        calls = []

        def http(url, data=None, headers=None, method=None):
            method = method or ("POST" if data else "GET")
            path = url.split("/storage/kv/namespaces")[-1] if "/storage/kv/" in url else url
            calls.append(f"{method} {path}")
            if url == X.TOKEN_URL:
                self.assertIn("refresh_token=R1", data.decode())
                return b'{"access_token": "A", "refresh_token": "R2"}'
            if url == X.POST_URL:
                return b'{"data": {"id": "1"}}'
            if path.startswith("?"):
                return json.dumps({"result": [{"id": i, "title": t} for i, t in spaces.items()]}).encode()
            if path == "":
                spaces["new"] = json.loads(data)["title"]
                return b'{"result": {"id": "new"}}'
            space = path.split("/")[1]
            if method == "PUT":
                if broken:
                    raise X.urllib.error.HTTPError(url, 500, "", None, None)
                store[space] = data.decode()
            elif method == "DELETE":
                store.pop(space, None)
            elif space not in store:
                raise X.urllib.error.HTTPError(url, 404, "", None, None)
            return store.get(space, "").encode()
        return http, calls

    def test_refresh_token_is_moved_then_stored_before_posting(self):
        store, spaces = {"public": "R1"}, {"public": "swiss-cyber-watch-data"}
        http, calls = self.cloud(store, spaces)
        with mock.patch.dict(X.os.environ, self.ENV), mock.patch.object(X, "http", http):
            self.assertEqual(X.post("hello"), "1")
        self.assertEqual(store, {"new": "R2"}, "the public namespace no longer holds it")
        self.assertEqual(spaces["new"], X.PRIVATE)
        names = [c.split("?")[0] for c in calls]
        put = [n for n, c in enumerate(names) if c.startswith("PUT")]
        self.assertLess(put[0], names.index("DELETE /public/values/x%2Frefresh-token"), "copied before it is deleted")
        self.assertLess(put[1], names.index(f"POST {X.POST_URL}"), "the new token is stored before posting")
        self.assertGreater(put[1], names.index(f"POST {X.TOKEN_URL}"))

    def test_a_failed_move_uses_nothing(self):
        store = {"public": "R1"}
        http, calls = self.cloud(store, {"p": X.PRIVATE}, broken=True)
        with mock.patch.dict(X.os.environ, self.ENV), mock.patch.object(X, "http", http), self.assertRaises(SystemExit):
            X.post("hello")
        self.assertEqual(store, {"public": "R1"}, "the old copy stays, unused")
        self.assertFalse(any(X.TOKEN_URL in c or c.startswith("DELETE") for c in calls))

    def test_an_old_copy_never_replaces_the_current_one(self):
        store = {"public": "OLD", "p": "R1"}
        http, _ = self.cloud(store, {"p": X.PRIVATE})
        with mock.patch.dict(X.os.environ, self.ENV), mock.patch.object(X, "http", http):
            self.assertEqual(X.stored_refresh_token()[0], "R1")
        self.assertEqual(store, {"p": "R1"})

    def test_the_site_serves_its_data_only(self):
        fn = (Path(__file__).resolve().parent.parent / "functions" / "[[path]].js").read_text("utf-8")
        self.assertIn(r"/^(data\/[a-z0-9-]+\.json|feed\.xml|feed-incidents\.xml)$/", fn)


if __name__ == "__main__":
    unittest.main()
