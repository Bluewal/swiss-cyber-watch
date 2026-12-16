"""Offline tests for the collector. Run with: python3 -m unittest discover -s tests"""
import datetime as dt
import json
import os
import re
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collector"))
import collect  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import kv_sync  # noqa: E402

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

    def test_news_sitemap(self):
        data = b"""<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">
        <url><loc>https://e.ch/s1</loc><news:news><news:publication><news:name>X</news:name></news:publication>
        <news:publication_date>2026-12-13T08:00:00+01:00</news:publication_date><news:title>Cyberattaque contre une PME</news:title></news:news></url>
        <url><loc>https://e.ch/plain</loc></url></urlset>"""
        entries = collect.parse_feed(data)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["link"], "https://e.ch/s1")
        self.assertEqual(collect.parse_date(entries[0]["date"]).day, 13)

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
        self.assertFalse(RULES.is_cyber("Schweizer Ärztin warnt vor Hype um koreanische Beautyprodukte"))
        self.assertEqual(RULES.category("Swiss Foreign Minister Cassis among alleged cyber-attack victims"), "incident")

    def test_categories(self):
        self.assertEqual(RULES.category("Cyberangriff auf Gemeinde im Aargau"), "incident")
        self.assertEqual(RULES.category("Hacker in Genf verhaftet"), "law")
        self.assertEqual(RULES.category("L'OFCS met en garde contre un phishing"), "advisory")
        self.assertEqual(RULES.category("Bundesrat verabschiedet Cybersicherheitsverordnung"), "policy")
        # Cases seen in real data
        self.assertEqual(RULES.category("Cyberkriminelle greifen IT-Infrastruktur der Bedag an"), "incident")
        self.assertEqual(RULES.category("Chocolatier Läderach meldet Abfluss von Kundendaten"), "incident")
        self.assertEqual(RULES.category("Le Conseil fédéral va signer la Convention de l’ONU contre la cybercriminalité (update)"), "policy")
        self.assertEqual(RULES.category("Gefälschte Amavita-E-Mails locken mit Rabatt"), "advisory")
        self.assertNotEqual(RULES.category("La police enquête sur un nouveau processus"), "law")
        self.assertEqual(RULES.category("Nestle confirms cyberattack after hackers demand $80 million"), "incident")
        self.assertEqual(RULES.category("Swiss police arrested two suspects"), "law")
        # Precision over recall: explainers and questions are not incidents
        self.assertEqual(RULES.category("Hiver, cyberattaques, guerre: êtes-vous prêt en cas de crise?"), "other")
        self.assertEqual(RULES.category("Post, Schoggi oder Tiefkühler: So greifen uns Hacker an"), "other")
        self.assertEqual(RULES.category("Die Welle der automatischen Cyberangriffe mit KI ist am Anrollen"), "other")
        self.assertEqual(RULES.category("Cyberangriff auf Bedag (Update)"), "incident")
        self.assertEqual(RULES.category("Les cyberattaques recourant à l'IA se multiplient en Suisse, 12 cas signalés"), "other")

    def test_swiss(self):
        self.assertTrue(RULES.is_swiss("Attaque contre une PME valaisanne à Sion"))
        self.assertTrue(RULES.is_swiss("Schweizer Firmen im Visier"))
        self.assertFalse(RULES.is_swiss("Microsoft patches Windows zero-day"))
        self.assertFalse(RULES.is_swiss("Nouvelle version du logiciel, décision globale"))  # 'sion', 'bale' inside words
        self.assertTrue(RULES.is_foreign("Londres accuse Moscou d'une cyberattaque"))
        self.assertTrue(RULES.is_foreign("Piratages en série à Bercy"))
        self.assertTrue(RULES.is_swiss("Mobiliar sperrt Kundenportal und App nach Cyberangriff"))


class ClusterTests(unittest.TestCase):
    def test_generic_noun_does_not_merge_two_events(self):
        # Seen 14.12.2026: 'Cybervorfall' linked Swica and Abacus into one story.
        def it(i, title, hour):
            return {"id": f"g{i}", "title": title, "published": f"2026-12-14T{hour:02d}:00:00Z"}
        items = [it(1, "Abacus-Systeme nach Cybervorfall stabilisiert", 12), it(2, "Swica meldet Cybervorfall", 14),
                 it(3, "Swica à son tour victime d'une cyberattaque", 15)]
        collect.assign_clusters(items)
        self.assertNotEqual(items[0]["cluster"], items[1]["cluster"])
        self.assertEqual(items[1]["cluster"], items[2]["cluster"], "same name, same event")

    def test_swiss_is_not_a_name(self):
        # Seen 15.12.2026: two unrelated English headlines starting with 'Swiss' became one story.
        items = [{"id": "s1", "title": "Swiss energy firms join forces to tackle cyber threats", "published": "2026-12-12T10:00:00Z"},
                 {"id": "s2", "title": "Swiss Foreign Minister Cassis among alleged cyber-attack victims", "published": "2026-12-13T10:00:00Z"}]
        collect.assign_clusters(items)
        self.assertNotEqual(items[0]["cluster"], items[1]["cluster"])

    def test_hyphenated_name_joins_its_story(self):
        items = [{"id": "a1", "title": "Cyberangriff trifft Abacus (Update)", "published": "2026-12-10T10:00:00Z"},
                 {"id": "a2", "title": "Abacus-Systeme nach Cybervorfall stabilisiert", "published": "2026-12-12T12:00:00Z"}]
        collect.assign_clusters(items)
        self.assertEqual(items[0]["cluster"], items[1]["cluster"])


class TitleCorpusTests(unittest.TestCase):
    """tests/titles.json: real titles and the decision expected from the rules. A rule change that
    brings back a known mistake fails here, with every wrong title listed."""

    def test_titles(self):
        corpus = json.loads((Path(__file__).parent / "titles.json").read_text(encoding="utf-8"))["titles"]
        checks = {"cyber": RULES.is_cyber, "swiss": RULES.is_swiss, "foreign": RULES.is_foreign, "category": RULES.category}
        wrong = []
        for case in corpus:
            for field, rule in checks.items():
                if field in case and rule(case["title"]) != case[field]:
                    wrong.append(f"{field}: expected {case[field]!r}, got {rule(case['title'])!r} for {case['title']!r}")
        self.assertEqual(wrong, [], "\n" + "\n".join(wrong))


class PipelineTests(unittest.TestCase):
    def test_feed_and_clusters(self):
        source = {"id": "t", "name": "Test", "kind": "press", "lang": "fr", "scope": "general", "urls": ["u"]}
        items, health = collect.collect_feed(source, RULES, NOW, fetcher=lambda url: RSS)
        self.assertTrue(health["ok"])
        self.assertEqual(len(items), 2)  # market story and javascript: link dropped
        merged = collect.merge([], items, NOW)
        self.assertEqual(len({i["cluster"] for i in merged}), 1, "two headlines on the same attack should cluster")
        self.assertTrue(all(i["swiss"] for i in merged))

    def test_local_incident_is_swiss(self):
        feed = b"""<rss><channel><item><title>Cyberangriff legt Musterfirma lahm</title><link>https://e.ch/x</link></item>
        <item><title>Microsoft warnt vor Zero-Day-L\xc3\xbccke</title><link>https://e.ch/y</link></item></channel></rss>"""
        source = {"id": "t", "name": "T", "kind": "press", "lang": "de", "scope": "general", "local": True, "urls": ["u"]}
        items, _ = collect.collect_feed(source, RULES, NOW, fetcher=lambda url: feed)
        flags = {i["title"][:12]: i["swiss"] for i in items}
        self.assertTrue(flags["Cyberangriff"])
        self.assertFalse(flags["Microsoft wa"])

    def test_foreign_incident_not_swiss(self):
        feed = b"""<rss><channel><item><title>Russische Gruppen bekennen sich zum Cyberangriff auf Firmen in Europa</title><link>https://e.ch/z</link></item></channel></rss>"""
        source = {"id": "t", "name": "T", "kind": "press", "lang": "de", "scope": "general", "local": True, "urls": ["u"]}
        items, _ = collect.collect_feed(source, RULES, NOW, fetcher=lambda url: feed)
        self.assertFalse(items[0]["swiss"])

    def test_removed_source_is_purged(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            stale = [{"id": "old1", "title": "Cyberangriff auf X", "link": "https://e.ch/o", "source": "gone", "source_name": "Gone",
                      "kind": "press", "lang": "de", "published": collect.iso(NOW), "category": "incident", "swiss": True,
                      "first_seen": collect.iso(NOW), "cluster": "old1"}]
            (out / "items.json").write_text(json.dumps(stale))
            collect.run(NOW, lambda url: (_ for _ in ()).throw(collect.FeedError("offline")), out)
            self.assertEqual(json.loads((out / "items.json").read_text()), [])

    def test_incidents_cluster_on_shared_name(self):
        def it(i, title, hours):
            return {"id": f"i{i}", "title": title, "link": f"https://e.ch/{i}", "source": "t", "source_name": f"S{i}",
                    "kind": "press", "lang": "de", "published": collect.iso(NOW - dt.timedelta(hours=hours)),
                    "category": "incident", "swiss": True}
        items = [it(1, "Cyberkriminelle greifen IT-Infrastruktur der Bedag an", 30),
                 it(2, "Cyberangriff auf Bedag (Update)", 20),
                 it(3, "Auch Bedag Informatik von Cyberangriff betroffen", 10),
                 it(4, "Cyberangriff auf Abacus: Dienste bleiben offline", 5)]
        merged = collect.merge([], items, NOW)
        by_id = {i["id"]: i["cluster"] for i in merged}
        self.assertEqual(by_id["i1"], by_id["i2"])
        self.assertEqual(by_id["i1"], by_id["i3"])
        self.assertNotEqual(by_id["i1"], by_id["i4"])

    def test_same_story_in_two_languages(self):
        def it(i, title, hours, cat, lang):
            return {"id": f"x{i}", "title": title, "link": f"https://e.ch/x{i}", "source": "t", "source_name": f"S{i}",
                    "kind": "press", "lang": lang, "published": collect.iso(NOW - dt.timedelta(hours=hours)),
                    "category": cat, "swiss": True}
        items = [it(1, "Abacus Research fait face à une cyberattaque assistée par l'IA", 20, "incident", "fr"),
                 it(2, "Cyberangriff trifft Abacus (Update)", 15, "incident", "de"),
                 it(3, "Microsoft warnt vor Zero-Day-Lücke in Exchange", 10, "advisory", "de"),
                 it(4, "Microsoft corrige une faille dans Teams", 5, "advisory", "fr")]
        by_id = {i["id"]: i["cluster"] for i in collect.merge([], items, NOW)}
        self.assertEqual(by_id["x1"], by_id["x2"])
        self.assertNotEqual(by_id["x3"], by_id["x4"], "a common vendor name must not merge different stories")

    def test_french_and_german_name_of_same_company(self):
        def it(i, title, hours, lang):
            return {"id": f"m{i}", "title": title, "link": f"https://e.ch/m{i}", "source": "t", "source_name": f"S{i}",
                    "kind": "press", "lang": lang, "published": collect.iso(NOW - dt.timedelta(hours=hours)),
                    "category": "incident", "swiss": True}
        items = [it(1, "Mobiliar sperrt Kundenportal und App nach Cyberangriff", 20, "de"),
                 it(2, "La Mobilière limite ses services après une cyberattaque", 10, "fr")]
        by_id = {i["id"]: i["cluster"] for i in collect.merge([], items, NOW)}
        self.assertEqual(by_id["m1"], by_id["m2"])
        self.assertTrue(RULES.is_swiss("La Mobilière limite ses services après une cyberattaque"))

    def test_roundup_does_not_bridge(self):
        def it(i, title, hours):
            return {"id": f"r{i}", "title": title, "link": f"https://e.ch/r{i}", "source": "t", "source_name": "S",
                    "kind": "press", "lang": "de", "published": collect.iso(NOW - dt.timedelta(hours=hours)),
                    "category": "incident", "swiss": True}
        items = [it(1, "Cyberangriff auf Bedag", 30), it(2, "En bref: Nestlé, Bedag, Helsana, Manor", 20), it(3, "Nestlé bestätigt Datenabfluss", 10)]
        by_id = {i["id"]: i["cluster"] for i in collect.merge([], items, NOW)}
        self.assertNotEqual(by_id["r1"], by_id["r3"])

    def test_lead_prefers_french_then_english(self):
        def it(lang, hours):
            return {"title": lang, "lang": lang, "published": collect.iso(NOW - dt.timedelta(hours=hours))}
        self.assertEqual(collect.lead_item([it("de", 1), it("fr", 5)])["lang"], "fr")
        self.assertEqual(collect.lead_item([it("de", 1), it("en", 5)])["lang"], "en")
        self.assertEqual(collect.lead_item([it("de", 1), it("de", 5)])["title"], "de")

    def test_summary_places_and_map(self):
        cfg = json.loads((collect.ROOT / "site" / "data" / "places.json").read_text(encoding="utf-8"))
        def it(i, title, cat):
            return {"id": f"s{i}", "title": title, "link": f"https://e.ch/s{i}", "source": "t", "source_name": "S", "kind": "press",
                    "lang": "de", "published": collect.iso(NOW - dt.timedelta(days=1)), "category": cat, "swiss": True, "cluster": f"s{i}"}
        items = [it(1, "Cyberangriff auf Bedag", "incident"), it(2, "Neue Version von Software XY", "other")]
        s = collect.build_summary(items, {"ransomware": {"last30": 7}}, cfg, NOW)
        names = {p["name"]: p for p in s["map"]["places"]}
        self.assertEqual(names["Bern"]["incidents"], 1)
        self.assertNotIn("Sion", names, "'version' must not match Sion")
        self.assertGreater(len(s["map"]["dots"]), 300)
        self.assertEqual(s["ransomware_30d"], 7)

    def test_summary_counts_like_the_dashboard(self):
        # A story's category comes from its Swiss-related articles only, as on the dashboard.
        cfg = json.loads((collect.ROOT / "site" / "data" / "places.json").read_text(encoding="utf-8"))
        def it(i, lang, cat, swiss):
            return {"id": f"c{i}", "title": f"t{i}", "link": f"https://e.ch/c{i}", "source": "t", "source_name": "S", "kind": "press",
                    "lang": lang, "published": collect.iso(NOW - dt.timedelta(days=1)), "category": cat, "swiss": swiss, "cluster": "c"}
        items = [it(1, "fr", "incident", False), it(2, "de", "other", True)]
        s = collect.build_summary(items, {}, cfg, NOW)
        self.assertEqual((s["counts"]["stories"], s["counts"]["incidents"]), (1, 0))

    def test_radar_day(self):
        top = {"success": True, "result": {"top_0": [
            {"targetCountryAlpha2": "US", "value": "56.5", "rank": 1},
            {"targetCountryAlpha2": "CH", "targetCountryName": "Switzerland", "value": "0.522948", "rank": 17}]}}
        self.assertEqual(collect.radar_day(top), {"share": 0.5229, "rank": 17})
        self.assertEqual(collect.radar_day({"success": True, "result": {"top_0": []}}), {"share": 0.0, "rank": None})
        with self.assertRaises(collect.FeedError):
            collect.radar_day({"success": False, "errors": [{"message": "auth"}]})

    def test_radar_backfill_then_refresh(self):
        calls = []
        def fetcher(url, token):
            calls.append(url)
            return json.dumps({"success": True, "result": {"top_0": [
                {"targetCountryAlpha2": "CH", "value": "0.6", "rank": 16}]}}).encode()
        radar, health = collect.collect_radar({}, NOW, "t", fetcher)
        self.assertTrue(health["ok"])
        self.assertEqual(len(calls), collect.RADAR_DAYS)
        self.assertEqual(len(radar["daily"]), collect.RADAR_DAYS)
        self.assertNotIn(NOW.date().isoformat(), radar["daily"], "today is not complete yet")
        self.assertIn("dateStart=", calls[0])
        calls.clear()
        radar2, _ = collect.collect_radar(radar, NOW, "t", fetcher)
        self.assertEqual(len(calls), collect.RADAR_SETTLE_DAYS, "only the last days are fetched again")
        self.assertEqual(set(radar2), {"daily", "attribution"}, "aggregates only")

    def test_radar_without_token_or_on_error_keeps_history(self):
        day = (NOW.date() - dt.timedelta(days=5)).isoformat()
        previous = {"daily": {day: {"share": 0.4, "rank": 20}, "2020-01-01": {"share": 1, "rank": 1}}}
        radar, health = collect.collect_radar(previous, NOW, None)
        self.assertEqual(health["error"], "no token")
        self.assertEqual(list(radar["daily"]), [day], "older than 90 days is dropped")
        def broken(url, token):
            raise collect.FeedError("HTTP 403")
        radar, health = collect.collect_radar(previous, NOW, "t", broken)
        self.assertFalse(health["ok"])
        self.assertEqual(radar["daily"][day]["share"], 0.4)

    def test_health_problems(self):
        def src(kind, ok):
            return {"kind": kind, "ok": ok}
        fresh = {"daily": {(NOW.date() - dt.timedelta(days=1)).isoformat(): {"share": 0.5, "rank": 18}}}
        good = {"sources": [src("press", True), src("press", True), src("official", False), src("ransomware", False)]}
        self.assertEqual(collect.health_problems(good, fresh, NOW), [])
        bad = {"sources": [src("press", True), src("press", False), src("press", False), src("official", True)]}
        self.assertEqual(collect.health_problems(bad, fresh, NOW), [], "half working is still fine")
        bad["sources"].append(src("press", False))
        self.assertIn("2/5 news sources", collect.health_problems(bad, fresh, NOW)[0])
        old = {"daily": {(NOW.date() - dt.timedelta(days=4)).isoformat(): {"share": 0.5, "rank": 18}}}
        self.assertIn("4 days old", collect.health_problems(good, old, NOW)[0])
        self.assertEqual(collect.health_problems(good, None, NOW), [], "no Radar data yet is not an alarm")

    def test_history_months(self):
        now = dt.datetime(2026, 12, 15, 8, tzinfo=dt.timezone.utc)
        def it(i, day, cat, swiss=True):
            return {"id": f"h{i}", "title": f"Titel {i}", "link": f"https://e.ch/{i}", "source": "t", "source_name": "S",
                    "kind": "press", "lang": "de", "published": f"{day}T10:00:00Z", "category": cat, "swiss": swiss,
                    "cluster": f"c{i}"}
        items = [it(1, "2026-12-14", "incident"), it(2, "2026-12-15", "policy"), it(3, "2026-12-15", "incident", False)]
        stats = {"collection_start": "2026-12-14T11:00:00Z",
                 "ransomware": {"daily90": {"2026-10-03": 2, "2026-11-20": 5, "2026-12-02": 4, "2026-09-25": 9}}}
        radar = {"daily": {"2026-11-01": {"share": 0.5, "rank": 18}, "2026-11-02": {"share": 0.7, "rank": 16}}}
        h = collect.build_history({}, items, stats, radar, now)["months"]
        self.assertEqual(set(h), {"2026-10", "2026-11", "2026-12"}, "September is only partly in the 90-day series")
        self.assertEqual(h["2026-12"]["press"]["stories"], 2)
        self.assertEqual(h["2026-12"]["press"]["by_category"]["incident"], 1, "non-Swiss stories are not counted")
        self.assertTrue(h["2026-12"]["press"]["partial"])
        self.assertNotIn("press", h["2026-11"], "no press counts before the first collection")
        self.assertEqual((h["2026-10"]["ransomware_claims"], h["2026-11"]["ransomware_claims"]), (2, 5))
        self.assertEqual(h["2026-11"]["radar"], {"share_avg": 0.6, "rank_median": 18, "days": 2})
        self.assertTrue(h["2026-11"]["complete"])
        self.assertFalse(h["2026-12"]["complete"])
        self.assertNotIn("Titel", json.dumps(h), "counts only, never titles")
        # Months the series no longer cover keep their stored values.
        later = dt.datetime(2027, 6, 1, tzinfo=dt.timezone.utc)
        kept = collect.build_history({"months": h}, [], {"collection_start": "2026-12-14T11:00:00Z", "ransomware": {"daily90": {}}},
                                     {"daily": {}}, later)["months"]
        self.assertEqual(kept["2026-11"], h["2026-11"])
        self.assertEqual(kept["2026-12"]["press"]["stories"], 2)

    def test_period_figures_single_count(self):
        now = dt.datetime(2026, 12, 15, 8, tzinfo=dt.timezone.utc)
        def it(i, cluster, title, cat, swiss=True, kind="press", lang="de", src="S", hours=1):
            return {"id": f"p{i}", "title": title, "link": f"https://e.ch/{i}", "source": src, "source_name": src,
                    "kind": kind, "lang": lang, "published": collect.iso(now - dt.timedelta(hours=hours)),
                    "category": cat, "swiss": swiss, "cluster": cluster}
        items = [it(1, "a", "Cyberangriff auf Bedag", "incident", src="A"),
                 it(2, "a", "Cyberattaque contre Bedag à Berne", "incident", lang="fr", src="B"),
                 it(3, "b", "Datenleck in Genf", "incident", hours=30),
                 it(4, "c", "Hackers hit firm abroad", "incident", swiss=False),
                 it(5, "d", "Le Conseil fédéral adopte une ordonnance", "policy", kind="official"),
                 it(6, "e", "Alte Geschichte in Bern", "incident", hours=24 * 20)]
        places = {"places": [{"name": "Bern", "lon": 7.4, "lat": 46.9, "words": ["bern", "berne"]},
                             {"name": "Geneva", "lon": 6.1, "lat": 46.2, "words": ["genf", "geneve"]}]}
        p = collect.build_periods(items, places, now)
        self.assertEqual((p["7"]["stories"], p["7"]["incidents"], p["7"]["official"]), (3, 2, 1))
        self.assertEqual(p["7"]["incident_stories"], ["a", "b"], "most outlets first")
        self.assertEqual(p["30"]["incidents"], 3)
        self.assertEqual(len(p["30"]["incident_stories"]), p["30"]["incidents"], "list and figure agree")
        bern = next(r for r in p["30"]["places"] if r["name"] == "Bern")
        self.assertEqual((bern["stories"], bern["incidents"], bern["last"]), (2, 2, "a"))
        # The homepage section shows the same 30-day figures.
        summary = collect.build_summary(items, {"periods": p}, places, now)
        self.assertEqual(summary["counts"], {"stories": p["30"]["stories"], "incidents": p["30"]["incidents"]})
        self.assertEqual({m["name"]: m["stories"] for m in summary["map"]["places"]}, {"Bern": 2, "Geneva": 1})

    def test_kev(self):
        now = dt.datetime(2026, 12, 15, 8, tzinfo=dt.timezone.utc)
        def row(cve, added, ransomware="Unknown", vendor="Fortinet"):
            return {"cveID": cve, "vendorProject": vendor, "product": "FortiOS", "vulnerabilityName": "Fortinet FortiOS Heap Overflow",
                    "dateAdded": added, "knownRansomwareCampaignUse": ransomware, "notes": "long text not kept"}
        payload = {"catalogVersion": "2026.12.14", "vulnerabilities": [
            row("CVE-2026-1111", "2026-12-14", "Known"), row("CVE-2026-2222", "2026-12-01"),
            row("CVE-2020-0001", "2026-08-01"), row("not-a-cve", "2026-12-10"), row("CVE-2026-3333", "2026-12-20")]}
        calls = []
        def fetcher(url):
            calls.append(url)
            if "cisa.gov" in url:
                raise collect.FeedError("HTTP 403")
            return json.dumps(payload).encode()
        kev, health = collect.collect_kev(None, now, fetcher)
        self.assertTrue(health["ok"])
        self.assertEqual(len(calls), 2, "falls back to the GitHub mirror")
        self.assertEqual([k["cve"] for k in kev["items"]], ["CVE-2026-1111", "CVE-2026-2222"],
                         "last 90 days only, newest first; no future date, no malformed id")
        self.assertTrue(kev["items"][0]["ransomware"])
        same_day = collect.kev_entries({"vulnerabilities": [row("CVE-2026-9999", "2026-12-14"),
                                                            row("CVE-2026-1000", "2026-12-14", "Known")]}, now)
        self.assertEqual([k["cve"] for k in same_day], ["CVE-2026-1000", "CVE-2026-9999"], "ransomware first on the same day")
        self.assertNotIn("notes", kev["items"][0])
        p = collect.build_periods([], {}, now, kev)
        self.assertEqual(p["7"]["kev"], {"added": 1, "ransomware": 1})
        self.assertEqual(p["30"]["kev"], {"added": 2, "ransomware": 1})
        def down(url):
            raise collect.FeedError("offline")
        kept, health = collect.collect_kev(kev, now, down)
        self.assertFalse(health["ok"])
        self.assertEqual(kept, kev, "the last data is kept when the source is down")

    def test_unplaced_issues_open_once(self):
        import importlib.util, os
        spec = importlib.util.spec_from_file_location("unplaced", collect.ROOT / "tools" / "unplaced_issues.py")
        mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
        created, existing = [], [{"body": "old\n<!-- ids: a1 b2 -->\n"}]
        def fake_gh(*args):
            if args[:2] == ("issue", "list"):
                return json.dumps(existing)
            if args[:2] == ("issue", "create"):
                created.append(args)
            return "ok"
        mod.gh = fake_gh
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "u.json"
            path.write_text(json.dumps([
                {"ids": ["b2", "c3"], "title": "Already reported", "link": "https://x/1", "source": "S"},
                {"ids": ["d4"], "title": "New one", "link": "https://x/2", "source": "S"},
                {"ids": ["d4"], "title": "New one again", "link": "https://x/2", "source": "S"},
            ]), encoding="utf-8")
            os.environ["UNPLACED_OUT"] = str(path)
            try:
                mod.main()
            finally:
                del os.environ["UNPLACED_OUT"]
        self.assertEqual(len(created), 1)
        self.assertIn("<!-- ids: d4 -->", created[0][created[0].index("--body") + 1])

    def test_security_txt_not_expiring(self):
        # RFC 9116: a security.txt must not be used after its Expires date. This test fails a month
        # before it, so the CI turns red in time to renew the date in site/.well-known/security.txt.
        text = (collect.ROOT / "site" / ".well-known" / "security.txt").read_text(encoding="utf-8")
        expires = re.search(r"^Expires: (\S+)$", text, re.M).group(1)
        left = collect.parse_iso(expires) - dt.datetime.now(dt.timezone.utc)
        self.assertGreater(left, dt.timedelta(days=30), "renew Expires in site/.well-known/security.txt")
        self.assertLess(left, dt.timedelta(days=366), "RFC 9116: Expires at most a year ahead")
        self.assertIn("Contact: mailto:", text)

    def test_place_matching(self):
        cfg = json.loads((collect.ROOT / "site" / "data" / "places.json").read_text(encoding="utf-8"))
        patterns = collect.place_patterns(cfg)
        cases = {
            "Cyberkriminelle dringen in die Buchungsplattform der Rhätischen Bahn ein": ["Chur"],
            "Die Rhätische Bahn meldet einen Cyberangriff": ["Chur"],
            "Swica à son tour victime d'une cyberattaque": ["Winterthur"],
            "Berner Gemeinde von Hackern angegriffen": ["Bern"],
            "Im Zuge der Ermittlungen wurden Server beschlagnahmt": [],  # not Zug
            "Bernese Oberland: phishing wave": [],  # exact words unless a * says otherwise
        }
        for title, expected in cases.items():
            self.assertEqual(collect.places_in(title, patterns), expected, title)
        star = collect.place_patterns({"places": [{"name": "X", "words": ["rhatisch* bahn"]}]})
        self.assertEqual(collect.places_in("Rhätischer Bahnhof", star), [])  # the * covers one word only

    def test_incidents_feed_keeps_incident_stories_only(self):
        import xml.etree.ElementTree as ET
        base = {"source": "s", "source_name": "S", "kind": "press", "lang": "fr", "swiss": True, "first_seen": "2026-12-15T08:00:00Z"}
        items = [
            dict(base, id="1", title="Cyberangriff auf Gemeinde", link="https://a/1", published="2026-12-15T09:00:00Z", category="incident", cluster="c1"),
            dict(base, id="2", title="Neue Cyberstrategie", link="https://a/2", published="2026-12-15T08:00:00Z", category="policy", cluster="c2"),
            dict(base, id="3", title="Cyberattaque hors Suisse", link="https://a/3", published="2026-12-15T07:00:00Z", category="incident", cluster="c3", swiss=False),
        ]
        ns = {"a": "http://www.w3.org/2005/Atom"}
        main = ET.fromstring(collect.build_atom(items, "feed.xml"))
        inc = ET.fromstring(collect.build_atom(items, "feed-incidents.xml"))
        self.assertEqual(len(main.findall("a:entry", ns)), 2)
        titles = [e.find("a:title", ns).text for e in inc.findall("a:entry", ns)]
        self.assertEqual(titles, ["Cyberangriff auf Gemeinde"])
        self.assertTrue(inc.find("a:link[@rel='self']", ns).get("href").endswith("/feed-incidents.xml"))

    def test_offline_rebuild_makes_no_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            meta = {"generated": "2026-12-15T08:00:00Z", "sources": [{"id": "x", "kind": "press", "ok": True}]}
            (out / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
            def forbidden(url):
                raise AssertionError(f"request during a rebuild: {url}")
            collect.run(fetcher=forbidden, data_dir=out, offline=True)
            rebuilt = json.loads((out / "meta.json").read_text(encoding="utf-8"))
            self.assertEqual(rebuilt, meta, "same time and same source statuses as the last collection")

    def test_corrections(self):
        items = [{"link": "https://e.ch/1", "category": "incident", "swiss": True},
                 {"link": "https://e.ch/2", "category": "incident", "swiss": True},
                 {"link": "https://e.ch/3", "category": "other", "swiss": False}]
        fixes = {"items": {"https://e.ch/1": {"category": "other", "note": "opinion"},
                           "https://e.ch/2": {"hide": True},
                           "https://e.ch/3": {"swiss": True, "category": "nonsense"}}}
        out = collect.apply_corrections(items, fixes)
        self.assertEqual([i["link"] for i in out], ["https://e.ch/1", "https://e.ch/3"])
        self.assertEqual(out[0]["category"], "other")
        self.assertTrue(out[1]["swiss"])
        self.assertEqual(out[1]["category"], "other", "unknown categories are ignored")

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
        self.assertEqual(agg["last30"], 2)  # discovered date wins over attackdate
        self.assertEqual(agg["ytd"], 2)
        self.assertEqual(agg["top_groups_90d"][0]["count"], 1)
        self.assertNotIn("last30_prev_year", agg)
        self.assertEqual(agg["top_group_30d"]["count"], 1)

    def test_due_by_slot(self):
        at = lambda h, m: dt.datetime(2026, 12, 14, h, m, tzinfo=dt.timezone.utc)
        # Runs start at minute 17 and 47; a few minutes late stays in the same slot.
        self.assertTrue(all(collect.due(30, at(h, m)) for h in range(24) for m in (17, 29, 47, 59)))
        two_hourly = [(h, m) for h in range(24) for m in (17, 47) if collect.due(120, at(h, m))]
        self.assertEqual(two_hourly, [(h, 17) for h in range(0, 24, 2)], "same times as the old schedule")
        self.assertTrue(collect.due(120, at(10, 25)), "a late run stays in its slot")
        self.assertTrue(collect.due(None, at(9, 47)))

    def test_source_not_due_keeps_last_status(self):
        calls = []
        def fetcher(url):
            calls.append(url)
            if "ransomware" in url:
                return json.dumps(RANSOM).encode()
            if "inside-it" in url:
                return RSS
            raise collect.FeedError("offline")
        odd = dt.datetime(2026, 12, 14, 11, 17, tzinfo=dt.timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            # No earlier status: every source is read, whatever its rhythm.
            collect.run(odd, fetcher, out)
            self.assertTrue(any("ictjournal" in u for u in calls))
            first = {s["id"]: s for s in json.loads((out / "meta.json").read_text())["sources"]}
            self.assertEqual(first["ictjournal"]["checked"], collect.iso(odd))
            # Next run, half an hour later: the two-hourly sources keep their status and are not asked.
            calls.clear()
            later = odd + dt.timedelta(minutes=30)
            collect.run(later, fetcher, out)
            self.assertFalse(any("ictjournal" in u or "ransomware" in u or "known_exploited" in u for u in calls))
            self.assertTrue(any("inside-it" in u for u in calls), "the others are read on every run")
            meta = {s["id"]: s for s in json.loads((out / "meta.json").read_text())["sources"]}
            self.assertEqual(meta["ictjournal"], first["ictjournal"])
            self.assertEqual(meta["inside-it"]["checked"], collect.iso(later))
            self.assertEqual(meta["ransomware-live"], first["ransomware-live"])
            stats = json.loads((out / "stats.json").read_text())
            self.assertIsNotNone(stats["ransomware"], "the last ransomware counts are kept")
            self.assertEqual(len(meta), len(first), "every source still listed once")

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
            self.assertEqual(stats["collection_start"], collect.iso(NOW))
            self.assertEqual(len(latest["items"]), 1)
            self.assertIn("summary", latest)
            self.assertEqual(latest["summary"]["counts"]["incidents"], 1)
            self.assertNotIn("Secret Company", (out / "stats.json").read_text())
            self.assertTrue(any(s["ok"] for s in meta["sources"]))
            feed = out.parent / "feed.xml"
            root = collect.ET.fromstring(feed.read_bytes())
            entries = [e for e in root if collect.local(e.tag) == "entry"]
            self.assertEqual(len(entries), 1, "the two headlines on the same attack are one story")
            self.assertNotIn("Secret Company", feed.read_text())
            # A second identical run must not change anything but meta.json.
            before = {p.name: p.read_text() for p in out.iterdir() if p.name != "meta.json"}
            collect.run(NOW, fetcher, out)
            after = {p.name: p.read_text() for p in out.iterdir() if p.name != "meta.json"}
            self.assertEqual(before, after)


def fake_model(category="other", fail_from=None, swiss="no"):
    """A stand-in for Workers AI: labels every headline with `category`; fails from call number fail_from."""
    calls = []
    def poster(url, token, payload):
        calls.append(payload)
        if fail_from is not None and len(calls) >= fail_from:
            raise collect.ai.AIError("HTTP 429")
        count = len(payload["messages"][1]["content"].splitlines())
        if payload["messages"][0]["content"] == collect.ai.SWISS_PROMPT:
            answer = {"answers": [{"i": n, "swiss": swiss} for n in range(count)]}
        else:
            answer = {"labels": [{"i": n, "category": category} for n in range(count)]}
        return {"choices": [{"message": {"content": "```json\n" + json.dumps(answer) + "\n```"}}]}
    poster.calls = calls
    return poster


class AITests(unittest.TestCase):
    ENV = {"CLOUDFLARE_ACCOUNT_ID": "acc", "CF_AI_TOKEN": "tok"}

    def test_parse_keeps_only_valid_entries(self):
        text = 'sure: {"labels": [{"i": 0, "category": "incident"}, {"i": 1, "category": "hacked"}, ' \
               '{"i": 9, "category": "law"}, {"i": true, "category": "law"}, {"i": 2, "category": "law"}]}'
        self.assertEqual(collect.ai.parse(text, 3), {0: "incident", 2: "law"})
        self.assertEqual(collect.ai.parse("no json here", 3), {})

    def test_not_configured_makes_no_call(self):
        poster = fake_model()
        with mock.patch.dict(os.environ, {}, clear=True):
            status = collect.ai.label([{"title": "x", "published": "2026-12-15T00:00:00Z"}], poster)
        self.assertIsNone(status["ok"])
        self.assertEqual(poster.calls, [])

    def test_failure_keeps_answered_batches(self):
        items = [{"title": f"t{n}", "published": f"2026-12-{10 + n % 5:02d}T00:00:00Z"} for n in range(25)]
        with mock.patch.dict(os.environ, self.ENV):
            status = collect.ai.label(items, fake_model("law", fail_from=2))
        self.assertFalse(status["ok"])
        self.assertEqual(status["labelled"], 20)
        self.assertEqual(sum(1 for i in items if i.get("ai_category") == "law"), 20)

    def test_retired_model_hands_over_to_fallback(self):
        seen = []
        labels = fake_model("law")
        def poster(url, token, payload):
            seen.append(payload["model"])
            if payload["model"] == collect.ai.MODELS[0]:
                raise collect.ai.ModelGone("HTTP 410")
            return labels(url, token, payload)
        items = [{"title": f"t{n}", "published": "2026-12-16T00:00:00Z"} for n in range(25)]
        with mock.patch.dict(os.environ, self.ENV):
            status = collect.ai.label(items, poster)
            swiss = collect.ai.swiss([{"title": "x", "published": "2026-12-16T00:00:00Z", "kind": "press"}], poster)
        self.assertEqual((status["ok"], status["labelled"], status["fallback"]), (True, 25, True))
        self.assertEqual(status["model"], collect.ai.MODELS[1])
        self.assertTrue(all(i["ai_category"] == "law" for i in items))
        self.assertFalse(swiss["ok"], "the Swiss question never uses the fallback")
        self.assertIn("fallback", " ".join(collect.health_problems({"ai": status}, None, NOW)))

    def test_swiss_can_only_add(self):
        rules = RULES
        press = {"kind": "press", "local": False}
        foreign = {"title": "Hacker greifen Kinderhilfswerk Beispiel an", "published": "2026-12-16T05:00:00Z",
                   "kind": "press", "swiss": False}
        named = {"title": "Cyberangriff auf die Stadt Bern", "published": "2026-12-16T04:00:00Z",
                 "kind": "press", "swiss": True}
        official = {"title": "Communiqué", "published": "2026-12-16T03:00:00Z", "kind": "official", "swiss": False}
        model = fake_model(swiss="yes")
        with mock.patch.dict(os.environ, self.ENV):
            status = collect.ai.swiss([foreign, named, official], model)
        self.assertEqual((status["asked"], status["swiss"]), (1, 1), "only press articles the rules left out")
        self.assertNotIn("ai_swiss", named)
        collect.set_labels(foreign, press, rules)
        self.assertTrue(foreign["swiss"])
        named["ai_swiss"] = "no"       # never asked in practice, and a "no" must not remove anything
        collect.set_labels(named, press, rules)
        self.assertTrue(named["swiss"])

    def test_run_labels_once_and_falls_back(self):
        def fetcher(url):
            if "inside-it" in url:
                return RSS
            raise collect.FeedError("offline")
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, self.ENV):
            out = Path(tmp)
            model = fake_model("other")
            with mock.patch.object(collect.ai, "post", model):
                collect.run(NOW, fetcher, out)
            items = json.loads((out / "items.json").read_text())
            self.assertTrue(items and all(i["ai_category"] == "other" and i["category"] == "other" for i in items),
                            "the model's label wins over the keyword rules")
            self.assertEqual(json.loads((out / "meta.json").read_text())["ai"]["ok"], True)
            calls = len(model.calls)
            def forbidden(url, token, payload):
                raise AssertionError("an article was labelled twice")
            with mock.patch.object(collect.ai, "post", forbidden):
                collect.run(NOW, fetcher, out)                  # same articles: no call
                collect.run(fetcher=fetcher, data_dir=out, offline=True)  # rebuild: no call
            self.assertGreater(calls, 0)
            self.assertEqual(json.loads((out / "items.json").read_text()), items)
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, self.ENV):
            out = Path(tmp)
            with mock.patch.object(collect.ai, "post", fake_model(fail_from=1)):
                collect.run(NOW, fetcher, out)
            items = json.loads((out / "items.json").read_text())
            self.assertTrue(all("ai_category" not in i for i in items))
            self.assertIn("incident", {i["category"] for i in items}, "keyword rules when the model fails")
            meta = json.loads((out / "meta.json").read_text())
            self.assertIn("AI labels failed", " ".join(collect.health_problems(meta, None, NOW)))


if __name__ == "__main__":
    unittest.main()


class GroupTests(unittest.TestCase):
    NOW = dt.datetime(2026, 12, 16, 12, 0, tzinfo=dt.timezone.utc)

    def item(self, id_, title, hours_ago, places=(), category="incident"):
        when = collect.iso(self.NOW - dt.timedelta(hours=hours_ago))
        return {"id": id_, "title": title, "link": f"https://e.ch/{id_}", "published": when, "cluster": id_,
                "category": category, "swiss": True, "places": list(places), "source_name": "S"}

    def model(self, same):
        calls = []
        def poster(url, token, payload):
            calls.append(payload["messages"][1]["content"])
            return {"choices": [{"message": {"content": json.dumps({"same": same})}}]}
        poster.calls = calls
        return poster

    def run_group(self, items, poster):
        with mock.patch.dict(os.environ, {"CLOUDFLARE_ACCOUNT_ID": "a", "CF_AI_TOKEN": "t"}):
            status = collect.ai_group(items, self.NOW, poster)
        collect.apply_groups(items)
        return status

    def test_same_incident_is_merged_once(self):
        old = self.item("a", "Lausanne: une cyberattaque perturbe l'informatique des tl", 3, ["Lausanne"])
        new = self.item("b", "Les transports publics lausannois victimes d'une cyberattaque", 2, ["Lausanne"])
        poster = self.model(0)
        status = self.run_group([new, old], poster)
        self.assertEqual((status["asked"], status["merged"]), (1, 1))
        self.assertEqual(new["cluster"], "a", "the older story keeps its id")
        self.assertEqual(new["ai_group"], "a")
        # Next run: nothing asked again, the merge still applies (also in a rebuild).
        new["cluster"], old["cluster"] = "b", "a"
        self.assertEqual(self.run_group([new, old], poster)["asked"], 0)
        self.assertEqual(new["cluster"], "a")
        self.assertEqual(len(poster.calls), 1)

    def test_different_places_never_asked_nor_merged(self):
        a = self.item("a", "Cyberangriff auf Gemeinde Thun", 5, ["Thun"])
        b = self.item("b", "Cyberangriff auf Gemeinde Chur", 1, ["Chur"])
        poster = self.model(0)
        self.run_group([b, a], poster)
        self.assertEqual(poster.calls, [], "no candidate: nothing to ask")
        self.assertNotEqual(a["cluster"], b["cluster"])

    def test_only_incidents_and_null_keeps_apart(self):
        a = self.item("a", "Phishing: BACS warnt", 5, category="advisory")
        b = self.item("b", "Galliker gehackt", 2)
        c = self.item("c", "Titlisbahnen melden Cyberangriff", 1)
        poster = self.model(None)
        status = self.run_group([c, b, a], poster)
        self.assertEqual(status["asked"], 1, "c asked about b only; a is not an incident; b has nothing before it")
        self.assertNotIn("Phishing", poster.calls[0], "an advisory is never a candidate")
        self.assertEqual(len({a["cluster"], b["cluster"], c["cluster"]}), 3)
        self.assertEqual(c["ai_group"], "")

    def test_corrections_separate_and_same_as(self):
        a = self.item("a", "Galliker gehackt", 3)
        b = self.item("b", "Logistiker aus Altishofen angegriffen", 2)
        b["ai_group"] = "a"
        fixes = {"items": {"https://e.ch/b": {"separate": True}}}
        items = collect.apply_corrections([b, a], fixes)
        collect.apply_groups(items)
        self.assertNotEqual(a["cluster"], b["cluster"])
        c = self.item("c", "Thun: Datenleck", 1, ["Thun"])
        a["places"] = ["Altishofen"]
        items = collect.apply_corrections([c, a], {"items": {"https://e.ch/c": {"same_as": "https://e.ch/a"}}})
        collect.apply_groups(items)
        self.assertEqual(c["cluster"], "a", "a merge by hand wins over the place rule")

    def test_model_error_is_reported_and_nothing_stored(self):
        a = self.item("a", "Galliker gehackt", 3)
        b = self.item("b", "Logistiker angegriffen", 2)
        def poster(url, token, payload):
            raise collect.ai.AIError("HTTP 429")
        status = self.run_group([b, a], poster)
        self.assertFalse(status["ok"])
        self.assertNotIn("ai_group", b, "asked again next run")


class TargetTests(unittest.TestCase):
    def item(self, id_, title, category="incident", swiss=True):
        return {"id": id_, "title": title, "link": f"https://e.ch/{id_}", "published": "2026-12-16T10:00:00Z",
                "category": category, "swiss": swiss}

    def test_name_kept_only_if_in_the_headline(self):
        items = [self.item("a", "Hacker erbeuten Daten von 4850 Feldschlösschen-Geschäftskunden"),
                 self.item("b", "Lausanne: une cyberattaque perturbe l'informatique des tl"),
                 self.item("c", "Kantone nehmen Fischerei- und Jagdverwaltung vom Netz"),
                 self.item("d", "BACS warnt vor Phishing", category="advisory")]
        sent = []
        def poster(url, token, payload):
            lines = payload["messages"][1]["content"].splitlines()
            sent.extend(lines)
            answers = {"Feldschl": "Feldschlösschen", "tl": "Transports publics lausannois", "Kantone": None}
            out = [{"i": n, "org": next((v for k, v in answers.items() if k in line), None)} for n, line in enumerate(lines)]
            return {"choices": [{"message": {"content": json.dumps({"targets": out})}}]}
        with mock.patch.dict(os.environ, {"CLOUDFLARE_ACCOUNT_ID": "a", "CF_AI_TOKEN": "t"}):
            status = collect.ai_targets(items, poster)
        self.assertEqual(items[0]["ai_target"], "Feldschlösschen")
        self.assertEqual(items[1]["ai_target"], "", "a name not written in the headline is dropped")
        self.assertEqual(items[2]["ai_target"], "")
        self.assertNotIn("ai_target", items[3], "incidents only")
        self.assertEqual((status["asked"], status["named"]), (3, 1))
        self.assertEqual(len(sent), 3)
        with mock.patch.dict(os.environ, {"CLOUDFLARE_ACCOUNT_ID": "a", "CF_AI_TOKEN": "t"}):
            self.assertEqual(collect.ai_targets(items, poster)["asked"], 0, "asked once")

    def test_failure_asks_again_and_correction_wins(self):
        item = self.item("a", "Cyberangriff trifft Galliker")
        def poster(url, token, payload):
            raise collect.ai.AIError("HTTP 429")
        with mock.patch.dict(os.environ, {"CLOUDFLARE_ACCOUNT_ID": "a", "CF_AI_TOKEN": "t"}):
            self.assertFalse(collect.ai_targets([item], poster)["ok"])
        self.assertNotIn("ai_target", item)
        fixed = collect.apply_corrections([item], {"items": {"https://e.ch/a": {"organisation": "Galliker Transport"}}})
        self.assertEqual(fixed[0]["ai_target"], "Galliker Transport")

    def test_in_title(self):
        self.assertTrue(collect.in_title("feldschlösschen", "Daten von Feldschlösschen-Kunden"))
        self.assertTrue(collect.in_title("Terre des hommes", "Hilfswerk Terre des  hommes erleidet Datenabfluss"))
        self.assertFalse(collect.in_title("Swisscom", "Cyberangriff trifft Galliker"))


class FollowUpTests(unittest.TestCase):
    def item(self, id_, title, published, org, category="incident"):
        return {"id": id_, "title": title, "link": f"https://e.ch/{id_}", "published": published, "cluster": id_,
                "category": category, "swiss": True, "places": [], "ai_target": org, "source_name": "S",
                "kind": "press", "lang": "de", "first_seen": published}

    def test_follow_up_joins_the_incident_and_is_not_a_new_one(self):
        attack = self.item("a", "Cyberangriff trifft Abacus", "2026-12-10T08:00:00Z", "Abacus")
        later = self.item("b", "Abacus schliesst Untersuchung zum Cyberangriff", "2027-01-05T08:00:00Z", "Abacus Research")
        other = self.item("c", "Cyberangriff trifft Galliker", "2027-01-05T09:00:00Z", "Galliker")
        items = [later, other, attack]
        collect.apply_follow_ups(items)
        self.assertEqual(later["cluster"], "a", "same organisation, 26 days later: a follow-up")
        self.assertEqual(other["cluster"], "c")
        now = dt.datetime(2027, 1, 6, tzinfo=dt.timezone.utc)
        fig = collect.period_figures(items, [], now, 7)
        self.assertEqual(fig["incidents"], 1, "only Galliker is new in these 7 days")
        self.assertEqual(sorted(fig["incident_stories"]), ["a", "c"], "Abacus still listed, as an update")
        self.assertEqual(fig["incident_started"]["a"], "2026-12-10T08:00:00Z")

    def test_no_join_after_90_days_or_when_separated(self):
        old = self.item("a", "Cyberangriff trifft Abacus", "2026-09-01T08:00:00Z", "Abacus")
        new = self.item("b", "Erneut Cyberangriff auf Abacus", "2026-12-10T08:00:00Z", "Abacus")
        collect.apply_follow_ups([new, old])
        self.assertEqual(new["cluster"], "b", "100 days apart: another incident")
        a = self.item("c", "Cyberangriff trifft Galliker", "2026-12-01T08:00:00Z", "Galliker")
        b = self.item("d", "Galliker erneut angegriffen", "2026-12-20T08:00:00Z", "Galliker")
        fixed = collect.apply_corrections([b, a], {"items": {"https://e.ch/d": {"separate": True}}})
        collect.apply_follow_ups(fixed)
        self.assertEqual(b["cluster"], "d", "a correction keeps it apart")

    def test_org_names(self):
        self.assertTrue(collect.same_org(collect.org_key("Abacus"), collect.org_key("Abacus-Systeme")))
        self.assertTrue(collect.same_org(collect.org_key("Swica"), collect.org_key("SWICA AG")))
        self.assertFalse(collect.same_org(collect.org_key("Swiss Re"), collect.org_key("Swiss Life")))
        self.assertFalse(collect.same_org(collect.org_key(""), collect.org_key("Abacus")))
        self.assertEqual(collect.org_key("Stadt Zürich"), frozenset({"zurich"}))

    def test_place_names_alone_never_join(self):
        a = self.item("a", "Cyberangriff auf die Stadt Zürich", "2026-12-01T08:00:00Z", "Stadt Zürich")
        b = self.item("b", "Zurich Versicherung meldet Datenleck", "2026-12-20T08:00:00Z", "Zurich")
        collect.apply_follow_ups([b, a], collect.place_words({"places": [{"name": "Zurich", "words": ["zurich", "zuercher"]}]}))
        self.assertEqual(b["cluster"], "b")


class KVSyncTests(unittest.TestCase):
    def fake(self, stored=None):
        store = dict(stored or {})
        log = []
        def send(method, url, token, body=None):
            log.append((method, url.rsplit("/", 1)[-1]))
            if method == "GET":
                value = store.get("manifest")
                return value.encode() if value else None
            for pair in json.loads(body):
                store[pair["key"]] = pair["value"]
            return b'{"success": true}'
        return send, store, log

    def test_writes_only_changed_files_with_their_manifest(self):
        files = {"data/meta.json": b'{"generated": "a"}', "data/items.json": b"[]"}
        send, store, log = self.fake()
        self.assertEqual(sorted(kv_sync.sync(files, "t", "acc", "ns", send=send)), ["data/items.json", "data/meta.json"])
        # Same content: nothing written, one read.
        log.clear()
        self.assertEqual(kv_sync.sync(files, "t", "acc", "ns", send=send), [])
        self.assertEqual(log, [("GET", "manifest")])
        files["data/meta.json"] = b'{"generated": "b"}'
        self.assertEqual(kv_sync.sync(files, "t", "acc", "ns", send=send), ["data/meta.json"])
        self.assertEqual(store["data/meta.json"], '{"generated": "b"}')
        self.assertEqual(json.loads(store["manifest"])["data/meta.json"], kv_sync.digest(files["data/meta.json"]))
        self.assertEqual(len(kv_sync.sync(files, "t", "acc", "ns", everything=True, send=send)), 2)

    def test_skipped_key_keeps_its_stored_version(self):
        files = {"data/meta.json": b'{"generated": "new"}', "data/items.json": b"[]"}
        send, store, log = self.fake()
        kv_sync.sync(files, "t", "acc", "ns", send=send)
        older = {"data/meta.json": b'{"generated": "old"}', "data/items.json": b"[1]"}
        self.assertEqual(kv_sync.sync(older, "t", "acc", "ns", everything=True, send=send, skip=("data/meta.json",)),
                         ["data/items.json"])
        self.assertEqual(store["data/meta.json"], '{"generated": "new"}')
        self.assertEqual(json.loads(store["manifest"])["data/meta.json"], kv_sync.digest(files["data/meta.json"]))

    def test_refused_write_is_an_error(self):
        def send(method, url, token, body=None):
            return None if method == "GET" else b'{"success": false}'
        with self.assertRaises(kv_sync.SyncError):
            kv_sync.sync({"feed.xml": b"<feed/>"}, "t", "a", "n", send=send)

    def test_served_files_match_the_function_routes(self):
        files = kv_sync.served_files()
        self.assertIn("data/items.json", files)
        self.assertIn("feed.xml", files)
        routes = json.loads((kv_sync.SITE / "_routes.json").read_text())["include"]
        function = (kv_sync.SITE.parent / "functions" / "[[path]].js").read_text()
        pattern = re.search(r"const KEY = /(.+)/;", function).group(1).replace("\\/", "/")
        for key in files:
            self.assertTrue(re.fullmatch(pattern, key), f"{key} is not served by the Function")
            self.assertTrue(any(key == r[1:] or (r.endswith("/*") and key.startswith(r[1:-1])) for r in routes),
                            f"{key} is not routed to the Function")
