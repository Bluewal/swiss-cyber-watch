"""Offline tests for the collector. Run with: python3 -m unittest discover -s tests"""
import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collector"))
import collect  # noqa: E402

NOW = dt.datetime(2026, 12, 14, 10, 0, tzinfo=dt.timezone.utc)
RULES = collect.Rules(json.loads((collect.COLLECTOR / "keywords.json").read_text(encoding="utf-8")))

RSS = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>Test</title>
<item><title>Cyberattaque contre une commune vaudoise</title><link>https://example.ch/a</link>
<pubDate>Sun, 13 Dec 2026 08:00:00 +0100</pubDate></item>
<item><title>La commune vaudoise victime d'une cyberattaque</title><link>https://example.ch/b</link>
<pubDate>Sun, 13 Dec 2026 12:00:00 +0100</pubDate></item>
<item><title>Nouveau record de fr&#233;quentation au march&#233; de No&#235;l</title><link>https://example.ch/c</link>
<pubDate>Sun, 13 Dec 2026 12:00:00 +0100</pubDate></item>
<item><title>Bad link &lt;b&gt;cyber&lt;/b&gt;</title><link>javascript:alert(1)</link></item>
</channel></rss>"""

ATOM = b"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"><title>T</title>
<entry><title>BACS warnt vor Phishing im Namen der Post</title>
<link rel="alternate" href="https://example.ch/atom1"/><updated>2026-12-12T09:00:00Z</updated></entry>
</feed>"""

EVIL = b"""<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol">]><rss><channel><item><title>&lol;</title></item></channel></rss>"""

RANSOM = [
    {"victim": "Secret Company AG", "group": "akira", "attackdate": "2026-12-01 10:00:00.000000", "activity": "Manufacturing", "country": "CH"},
    {"victim": "Another One SA", "group": "qilin", "discovered": "2026-11-28 10:00:00", "activity": "Healthcare", "country": "CH"},
    {"victim": "Old Case GmbH", "group": "akira", "attackdate": "2025-12-01 10:00:00", "country": "CH"},
    {"victim": "Future Bug", "group": "x", "attackdate": "2030-01-01", "country": "CH"},
]


class ParseTests(unittest.TestCase):
    def test_rss(self):
        entries = collect.parse_feed(RSS)
        self.assertEqual(len(entries), 4)
        self.assertEqual(entries[0]["link"], "https://example.ch/a")

    def test_atom(self):
        entries = collect.parse_feed(ATOM)
        self.assertEqual(entries[0]["link"], "https://example.ch/atom1")
        self.assertEqual(collect.parse_date(entries[0]["date"]).day, 12)

    def test_entities_refused(self):
        with self.assertRaises(collect.FeedError):
            collect.parse_feed(EVIL)

    def test_unsafe_link_dropped(self):
        self.assertIsNone(collect.safe_link("javascript:alert(1)"))
        self.assertEqual(collect.safe_link(" https://a.ch/x "), "https://a.ch/x")


class RuleTests(unittest.TestCase):
    def test_cyber_filter(self):
        self.assertTrue(RULES.is_cyber("Datenleck bei Zürcher Spital"))
        self.assertTrue(RULES.is_cyber("Faille critique dans Exchange"))
        self.assertFalse(RULES.is_cyber("Hackathon de l'EPFL ce week-end"))
        self.assertFalse(RULES.is_cyber("Le Conseil fédéral adopte le budget"))

    def test_categories(self):
        self.assertEqual(RULES.category("Cyberangriff auf Gemeinde im Aargau"), "incident")
        self.assertEqual(RULES.category("Hacker in Genf verhaftet"), "law")
        self.assertEqual(RULES.category("L'OFCS met en garde contre un phishing"), "advisory")
        self.assertEqual(RULES.category("Bundesrat verabschiedet Cybersicherheitsverordnung"), "policy")

    def test_swiss(self):
        self.assertTrue(RULES.is_swiss("Attaque contre une PME valaisanne à Sion"))
        self.assertTrue(RULES.is_swiss("Schweizer Firmen im Visier"))
        self.assertFalse(RULES.is_swiss("Microsoft patches Windows zero-day"))


class PipelineTests(unittest.TestCase):
    def test_feed_and_clusters(self):
        source = {"id": "t", "name": "Test", "kind": "press", "lang": "fr", "scope": "general", "urls": ["u"]}
        items, health = collect.collect_feed(source, RULES, NOW, fetcher=lambda url: RSS)
        self.assertTrue(health["ok"])
        self.assertEqual(len(items), 2)  # market story and javascript: link dropped
        merged = collect.merge([], items, NOW)
        self.assertEqual(len({i["cluster"] for i in merged}), 1, "two headlines on the same attack should cluster")
        self.assertTrue(all(i["swiss"] for i in merged))

    def test_fallback_url(self):
        source = {"id": "t", "name": "Test", "kind": "press", "lang": "de", "scope": "security", "urls": ["bad", "good"]}

        def fetcher(url):
            if url == "bad":
                raise collect.FeedError("HTTP 404")
            return ATOM
        items, health = collect.collect_feed(source, RULES, NOW, fetcher=fetcher)
        self.assertEqual(health["url"], "good")
        self.assertEqual(items[0]["category"], "advisory")

    def test_ransomware_has_no_names(self):
        agg = collect.ransomware_aggregates(RANSOM, NOW)
        dumped = json.dumps(agg)
        for record in RANSOM:
            self.assertNotIn(record["victim"], dumped)
        self.assertEqual(agg["last30"], 2)
        self.assertEqual(agg["ytd"], 2)
        self.assertEqual(agg["top_groups_90d"][0]["count"], 1)
        self.assertEqual(agg["last30_prev_year"], 1)

    def test_full_run(self):
        def fetcher(url):
            if "ransomware" in url:
                return json.dumps(RANSOM).encode()
            if "inside-it" in url:
                return RSS
            raise collect.FeedError("offline")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            self.assertEqual(collect.run(NOW, fetcher, out), 0)
            stats = json.loads((out / "stats.json").read_text())
            latest = json.loads((out / "latest.json").read_text())
            meta = json.loads((out / "meta.json").read_text())
            self.assertEqual(stats["windows"]["30"]["incident_stories"], 1)
            self.assertEqual(len(stats["daily"]), 90)
            self.assertEqual(len(latest["items"]), 1)
            self.assertNotIn("Secret Company", (out / "stats.json").read_text())
            self.assertTrue(any(s["ok"] for s in meta["sources"]))
            # A second identical run must not change anything but meta.json.
            before = {p.name: p.read_text() for p in out.iterdir() if p.name != "meta.json"}
            collect.run(NOW, fetcher, out)
            after = {p.name: p.read_text() for p in out.iterdir() if p.name != "meta.json"}
            self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
