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
def grouped(items: list[dict], ambiguous: frozenset = frozenset()):
    """The stories of a run, as collect.run makes them (events.group)."""
    for n, i in enumerate(items):
        for key, value in (("source", "t"), ("kind", "press"), ("lang", "de"), ("link", f"https://e.ch/{i['id']}")):
            i.setdefault(key, value)
    collect.events.group(items, ambiguous)


def by_headline(items: list[dict]) -> list[dict]:
    """The stories by headline alone (stories.assign_clusters), as for articles that are not Swiss incidents."""
    items = sorted(items, key=lambda i: (i["published"], i["id"]))
    collect.assign_clusters(items)
    return items


# The feeds below have made-up addresses: the rule "an article is on its outlet's own site" is off here, and tested in
# test_hardening.py.
SAME_SITE = mock.patch.object(collect, "domain", lambda url: "same")
ADDED_BY_HAND = collect.added_by_hand
NOTHING_ADDED = mock.patch.object(collect, "added_by_hand", lambda *_: [])  # today's corrections.json stays out of the runs


def setUpModule():
    SAME_SITE.start()
    NOTHING_ADDED.start()


def tearDownModule():
    NOTHING_ADDED.stop()
    SAME_SITE.stop()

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


class TickerTests(unittest.TestCase):
    def test_a_ticker_reopened_is_dated_from_its_headline(self):
        """watson, 22.12.2026: a ticker opened on the 20th, a new address and headline for each attack."""
        def article(n, title, day):
            return {"id": str(n), "title": title, "link": f"https://e.ch/{n}", "source": "t", "source_name": "T", "kind": "press",
                    "lang": "de", "published": day, "category": "incident", "swiss": True}
        now = dt.datetime(2026, 12, 22, 15, 0, tzinfo=dt.timezone.utc)
        old = "2026-12-20T10:27:46Z"
        items = {i["id"]: i for i in collect.merge([], [
            article(1, "Datendiebstahl bei Vaudoise +++ Rolex", old), article(2, "Datendiebstahl bei Vaudoise", old),
            article(3, "Uni Basel +++ Galaxus", "2026-12-22T14:40:00Z")], now)}
        self.assertEqual([items[k]["published"] for k in "123"], [collect.iso(now), old, "2026-12-22T14:40:00Z"])
        later = collect.merge(list(items.values()), [], now + dt.timedelta(days=1))
        self.assertEqual({i["id"]: i["published"] for i in later}["1"], collect.iso(now), "once, not at every run")

    def test_never_published_after_it_was_read(self):
        """tio.ch, 28.12.2026: the hour of Switzerland given as UTC."""
        item = {"id": "a", "title": "Gli hacker a Losanna", "link": "https://e.ch/a", "source": "tio-ticino", "category": "incident",
                "swiss": True, "published": collect.iso(NOW + dt.timedelta(minutes=56))}
        self.assertEqual(collect.merge([], [item], NOW)[0]["published"], collect.iso(NOW))

    def test_an_article_rewritten_for_another_attack_is_dated_from_its_new_headline(self):
        """20 Minutes, 22 and 23.12.2026: one article, its headline and address changed from Ikea to Visilab."""
        def article(n, title, link, day, source="t"):
            return {"id": str(n), "title": title, "link": link, "source": source, "source_name": "T", "kind": "press",
                    "lang": "fr", "published": day, "category": "incident", "swiss": True}
        opened, first = "2026-12-22T17:21:49Z", dt.datetime(2026, 12, 22, 17, 47, tzinfo=dt.timezone.utc)
        now = first + dt.timedelta(hours=19)
        stored = collect.merge([], [article(1, "Au tour d'Ikea", "https://e.ch/story/au-tour-d-ikea-103690284", opened),
                                    article(2, "Läderach", "https://e.ch/laederach-20261222", opened)], first)
        items = {i["id"]: i for i in collect.merge(stored, [
            article(3, "Aussi chez Visilab", "https://e.ch/story/aussi-chez-visilab-103690284", opened),
            article(4, "Bedag", "https://e.ch/bedag-20261222", opened),
            article(5, "Swica", "https://f.ch/story/swica-103690284", opened, source="u"),
            article(6, "Rolex", "https://e.ch/story/rolex-103690300", opened)], now)}
        self.assertEqual(items["3"]["published"], collect.iso(now), "the same article, rewritten")
        self.assertEqual({items[k]["published"] for k in "12456"}, {opened}, "the first headline, a date, another outlet, another article")


class RuleTests(unittest.TestCase):
    def test_cyber_filter(self):
        self.assertTrue(RULES.is_cyber("Datenleck bei Zürcher Spital"))
        self.assertTrue(RULES.is_cyber("Faille critique dans Exchange"))
        # Refused until 21.12.2026, found by reading what the filter threw away.
        for title in ("Schon wieder Datenklau bei TCS-Camping-Dienstleister",
                      "Daten von Restaurantgästen erbeutet: Nun ist das Ausmass bekannt",
                      "Rolex, dernière victime d’une vague de vol de données sans précédent qui ravage la Suisse",
                      "Le bilan des attaques d'agents IA autonomes sur des systèmes suisses double en une semaine",
                      "La commune paralysée par une attaque informatique"):
            self.assertTrue(RULES.is_cyber(title), title)
        self.assertFalse(RULES.is_cyber("Neue Daten zur Inflation veröffentlicht"))
        self.assertFalse(RULES.is_cyber("IT-Panne sorgt für OP-Chaos am Unispital"))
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

    def test_two_organisations_are_two_stories(self):
        # Seen 17.12.2026: "Le Zoo de Zurich victime à son tour d'une cyberattaque" joined the Swica story
        # (alike headlines) and an article on the insurer Zurich (the name "Zurich").
        items = [{"id": "z1", "title": "Zurich-Chef wittert Wachstumspotenzial bei Cyberversicherungen",
                  "published": "2026-12-14T11:40:00Z"},
                 {"id": "z2", "title": "Swica à son tour victime d'une cyberattaque", "published": "2026-12-14T14:50:00Z",
                  "ai_target": "Swica"},
                 {"id": "z3", "title": "Swica meldet Cybervorfall", "published": "2026-12-14T14:57:00Z", "ai_target": "Swica"},
                 {"id": "z4", "title": "Le Zoo de Zurich victime à son tour d'une cyberattaque",
                  "published": "2026-12-17T18:49:00Z", "ai_target": "Zoo de Zurich"}]
        for i in items:
            i.update(category="other" if "ai_target" not in i else "incident", swiss=True)
        collect.assign_clusters(items, frozenset({"zurich"}))
        grouped(items, frozenset({"zurich"}))
        clusters = [i["cluster"] for i in items]
        self.assertEqual(clusters[1], clusters[2], "same organisation, same story")
        self.assertEqual(len({clusters[0], clusters[1], clusters[3]}), 3)

    def test_incident_without_organisation_joins_the_one_named_in_its_headline(self):
        # Seen 18.12.2026: "Erneuter Datendiebstahl bei Galaxus-Servicepartner" (victim not named: no
        # organisation) became a new incident beside the Galaxus one.
        items = [{"id": "g1", "title": "Hacker melden Mega-Angriff auf Galaxus", "published": "2026-12-17T18:59:00Z",
                  "category": "incident", "swiss": True, "ai_target": "Galaxus"},
                 {"id": "g2", "title": "Cyberangriffe und Datenlecks – Erneuter Datendiebstahl bei Galaxus-Servicepartner",
                  "published": "2026-12-18T08:31:00Z", "category": "incident", "swiss": True, "ai_target": ""},
                 {"id": "g3", "title": "Cyberangriff auf Server einer Gemeinde", "published": "2026-12-18T09:00:00Z",
                  "category": "incident", "swiss": True, "ai_target": ""}]
        collect.assign_clusters(items)
        grouped(items)
        self.assertEqual(items[0]["cluster"], items[1]["cluster"])
        self.assertNotEqual(items[0]["cluster"], items[2]["cluster"], "no name of an earlier organisation")

    def test_separate_keeps_an_article_out_of_every_grouping(self):
        # Seen 18.12.2026: the SRF kicker "Anstieg wegen KI-Agenten –" tied a Galaxus article to another story
        # by its headline; "separate" only undid the former AI grouping, not the headline one.
        items = [{"id": "s1", "title": "Anstieg wegen KI-Agenten – Cybervorfälle bei kritischer Infrastruktur auf Rekordhoch",
                  "published": "2026-12-16T08:00:00Z", "category": "other", "swiss": True},
                 {"id": "s2", "title": "Anstieg wegen KI-Agenten – Erneuter Datendiebstahl bei Galaxus-Servicepartner",
                  "published": "2026-12-18T08:31:00Z", "category": "incident", "swiss": True}]
        collect.assign_clusters(items)
        self.assertEqual(items[0]["cluster"], items[1]["cluster"], "alike headlines: one story without the correction")
        items[1]["separate"] = True
        collect.assign_clusters(items)
        self.assertNotEqual(items[0]["cluster"], items[1]["cluster"])

    def test_capitalised_word_does_not_tie_a_named_incident(self):
        # Seen 17.12.2026: 'Server' tied an Abacus article to two Microsoft advisories.
        items = [{"id": "v1", "title": "Microsoft warnt vor aktiv ausgenutzter Zero-Day-Lücke in Exchange Server",
                  "published": "2026-12-09T08:00:00Z", "category": "advisory", "swiss": False},
                 {"id": "v2", "title": "Server vom Netz: KI-Cyberattacke auf Schweizer Softwarefirma",
                  "published": "2026-12-09T10:00:00Z", "category": "incident", "swiss": True, "ai_target": "Abacus"},
                 {"id": "v3", "title": "Cyberangriff trifft Abacus (Update)", "published": "2026-12-10T10:00:00Z",
                  "category": "incident", "swiss": True, "ai_target": "Abacus"}]
        collect.assign_clusters(items)
        grouped(items)
        self.assertNotEqual(items[0]["cluster"], items[1]["cluster"])
        self.assertEqual(items[1]["cluster"], items[2]["cluster"], "same organisation")

    def test_company_listed_in_places_still_follows_up(self):
        # places.json lists Abacus under St. Gallen (its head office): only place names are ambiguous.
        cfg = {"places": [{"name": "St. Gallen", "words": ["st. gallen", "abacus"]}, {"name": "Zurich", "words": ["zurich"]}]}
        self.assertEqual(collect.place_words(cfg), frozenset({"st. gallen", "zurich"}))
        items = [{"id": "f1", "title": "Cyberangriff trifft Abacus", "published": "2026-12-10T10:00:00Z",
                  "category": "incident", "swiss": True, "ai_target": "Abacus", "cluster": "f1"},
                 {"id": "f2", "title": "Kein Lösegeld bezahlt: Abacus schliesst Untersuchung", "published": "2026-12-16T10:00:00Z",
                  "category": "incident", "swiss": True, "ai_target": "Abacus", "cluster": "f2"},
                 {"id": "f3", "title": "La Mobilière limite ses services", "published": "2026-12-11T10:00:00Z",
                  "category": "incident", "swiss": True, "ai_target": "La Mobilière", "cluster": "f3"},
                 {"id": "f4", "title": "Datenabfluss bei der Mobiliar", "published": "2026-12-12T10:00:00Z",
                  "category": "incident", "swiss": True, "ai_target": "Mobiliar", "cluster": "f4"}]
        grouped(items, collect.place_words(cfg))
        self.assertEqual(items[0]["cluster"], items[1]["cluster"])
        self.assertEqual(items[2]["cluster"], items[3]["cluster"], "French and German name")

    def test_story_check_finds_grouping_mistakes(self):
        def it(i, org, day, cluster, **extra):
            return {"id": f"k{i}", "title": f"Cyberangriff auf {org}", "published": f"2026-12-{day:02d}T10:00:00Z",
                    "category": "incident", "swiss": True, "ai_target": org, "cluster": cluster, **extra}
        self.assertEqual(collect.check_stories([it(1, "Abacus", 10, "a"), it(2, "Abacus Research", 11, "a"),
                                                it(3, "Abacus-Systeme", 12, "a"), it(4, "Swica", 14, "s")]), [])
        self.assertEqual(collect.check_stories([it(1, "Swica", 14, "s"), it(2, "Zoo de Zurich", 17, "s")]),
                         ["one story, several organisations: Swica, Zoo de Zurich"])
        self.assertEqual(collect.check_stories([it(1, "Axpo", 16, "a1"), it(2, "Axpo", 17, "a2"), it(3, "Axpo", 17, "a3")]),
                         ["one organisation, several stories: axpo"])
        self.assertEqual(collect.check_stories([it(1, "Swica", 14, "s"), it(2, "Krankenkasse Swica", 17, "s", ai_same="k1"),
                                                it(3, "Zurich", 15, "z1"), it(4, "Zurich", 16, "z2")], frozenset({"zurich"})), [],
                         "tied by the AI model; a place name alone is too ambiguous")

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


class ReferenceTests(unittest.TestCase):
    """tests/reference.json, the answers the AI test is scored against (tools/ai_reference_eval.py)."""

    def test_reference_is_well_formed(self):
        lines = json.loads((Path(__file__).parent / "reference.json").read_text(encoding="utf-8"))["titles"]
        self.assertEqual([line["n"] for line in lines], list(range(1, len(lines) + 1)))
        for line in lines:
            self.assertTrue(line["category"] and set(line["category"]) <= set(collect.ai.CATEGORIES), line)
            self.assertTrue(line["swiss"] and set(line["swiss"]) <= set(collect.ai.SWISS_ANSWERS), line)
            if "org" in line:  # judged on the headline alone: the name is in it
                self.assertIn("incident", line["category"])
                self.assertTrue(collect.in_title(line["org"], line["title"]), line)

    def test_a_rule_tried_goes_before_the_doubt_rule(self):
        sys.path.insert(0, str(collect.ROOT / "tools"))
        import ai_reference_eval as ref
        prompt = collect.ai.UNIFIED_PROMPT
        self.assertEqual(ref.with_rule(prompt, ""), prompt)
        self.assertIn("Tried.\nWhen unsure between", ref.with_rule(prompt, "Tried."))

    def test_reference_scoring(self):
        sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))
        import ai_reference_eval as ref
        line = {"category": ["incident"], "swiss": ["yes"], "org": "Abacus"}
        self.assertEqual(ref.score(line, {"category": "incident", "swiss": "yes", "org": "Abacus Research"}), [])
        self.assertEqual(len(ref.score(line, {"category": "other", "swiss": "unsure", "org": None})), 2)
        self.assertEqual(ref.score({"category": ["other"], "swiss": ["no", "unsure"]},
                                   {"category": "other", "swiss": "unsure", "org": None}), [])
        self.assertEqual(ref.score(line, None), ["no answer"])


class PipelineTests(unittest.TestCase):
    def test_feed_and_clusters(self):
        source = {"id": "t", "name": "Test", "kind": "press", "lang": "fr", "scope": "general", "urls": ["u"]}
        items, health = collect.collect_feed(source, RULES, NOW, fetcher=lambda url: RSS)
        self.assertTrue(health["ok"])
        self.assertEqual(len(items), 2)  # market story and javascript: link dropped
        merged = by_headline(items)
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
        merged = by_headline(items)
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
        by_id = {i["id"]: i["cluster"] for i in by_headline(items)}
        self.assertEqual(by_id["x1"], by_id["x2"])
        self.assertNotEqual(by_id["x3"], by_id["x4"], "a common vendor name must not merge different stories")

    def test_french_and_german_name_of_same_company(self):
        def it(i, title, hours, lang):
            return {"id": f"m{i}", "title": title, "link": f"https://e.ch/m{i}", "source": "t", "source_name": f"S{i}",
                    "kind": "press", "lang": lang, "published": collect.iso(NOW - dt.timedelta(hours=hours)),
                    "category": "incident", "swiss": True}
        items = [it(1, "Mobiliar sperrt Kundenportal und App nach Cyberangriff", 20, "de"),
                 it(2, "La Mobilière limite ses services après une cyberattaque", 10, "fr")]
        by_id = {i["id"]: i["cluster"] for i in by_headline(items)}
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
        def it(lang, hours, category="other"):
            return {"title": lang, "lang": lang, "category": category,
                    "published": collect.iso(NOW - dt.timedelta(hours=hours))}
        self.assertEqual(collect.lead_item([it("de", 1), it("fr", 5)])["lang"], "fr")
        self.assertEqual(collect.lead_item([it("de", 1), it("en", 5)])["lang"], "en")
        self.assertEqual(collect.lead_item([it("de", 1), it("de", 5)])["title"], "de")
        # A story with an incident report is an incident, even when a comment in French came later.
        lead = collect.lead_item([it("fr", 1, "other"), it("de", 5, "incident")])
        self.assertEqual((lead["lang"], lead["category"]), ("de", "incident"))

    def test_summary_places_and_map(self):
        cfg = json.loads((collect.ROOT / "site" / "data" / "places.json").read_text(encoding="utf-8"))
        def it(i, title, cat):
            return {"id": f"s{i}", "title": title, "link": f"https://e.ch/s{i}", "source": "t", "source_name": "S", "kind": "press",
                    "lang": "de", "published": collect.iso(NOW - dt.timedelta(days=1)), "category": cat, "swiss": True, "cluster": f"s{i}"}
        items = [it(1, "Berner Informatikfirma gehackt", "incident"), it(2, "Neue Version von Software XY", "other"),
                 it(3, "Zürcher Firmen investieren in Cybersicherheit", "other")]
        s = collect.build_summary(items, {"ransomware": {"last30": 7}}, cfg, NOW)
        names = {p["name"]: p for p in s["map"]["places"]}
        self.assertEqual(names["Bern"]["incidents"], 1)
        self.assertEqual(names["Bern"]["stories"], 1, "the point's size is its incidents")
        self.assertNotIn("Zurich", names, "incidents only, like the dashboard's map")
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

    def test_radar_token_goes_in_the_header(self):
        from unittest import mock
        import external
        with mock.patch("external.fetch", return_value=b"{}") as asked:
            external.radar_fetch("https://api.cloudflare.com/x", "t")
        asked.assert_called_once_with("https://api.cloudflare.com/x", headers={"Accept": "application/json", "Authorization": "Bearer t"})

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

    def test_source_down_for_48_hours(self):
        def src(since, ok=False):
            return {"id": "x", "name": "X", "kind": "press", "ok": ok, "error": "HTTP 403", "failing_since": since}
        others = [{"kind": "press", "ok": True}] * 3
        recent = {"sources": others + [src(collect.iso(NOW - dt.timedelta(hours=20)))]}
        self.assertEqual(collect.health_problems(recent, None, NOW), [], "down for less than 48 h")
        long = {"sources": others + [src(collect.iso(NOW - dt.timedelta(hours=50)))]}
        self.assertIn("X failing for 50 h", collect.health_problems(long, None, NOW)[0])

    def test_frozen_feed(self):
        """A feed that answers with old articles only is not a working source (watson in French, December 2026)."""
        def feed(days):
            day = (NOW - dt.timedelta(days=days)).strftime("%a, %d %b %Y %H:%M:%S +0000")
            return (f"<rss><channel><item><title>Wetter</title><link>https://x.ch/a</link><pubDate>{day}</pubDate></item></channel></rss>").encode()
        source = {"id": "x", "name": "X", "kind": "press", "lang": "de", "scope": "general", "urls": ["https://x.ch/rss"], "daily": True}
        for days, alarm in ((1, False), (7, True)):
            _, health = collect.collect_feed(source, RULES, NOW, lambda url: feed(days))
            found = " ".join(collect.health_problems({"sources": [health]}, None, NOW))
            self.assertEqual("X: feed frozen" in found, alarm, days)
        _, health = collect.collect_feed({**source, "daily": False}, RULES, NOW, lambda url: feed(7))
        self.assertEqual(collect.health_problems({"sources": [health]}, None, NOW), [], "a quiet outlet is no alarm")

    def test_failing_since_kept_until_a_good_read(self):
        before = collect.iso(NOW - dt.timedelta(hours=30))
        last = {"x": {"id": "x", "ok": False, "failing_since": before}}
        health = [{"id": "x", "ok": False}]
        collect.mark_failing(health, last, NOW)
        self.assertEqual(health[0]["failing_since"], before)
        health = [{"id": "x", "ok": False}]
        collect.mark_failing(health, {"x": {"id": "x", "ok": True}}, NOW)
        self.assertEqual(health[0]["failing_since"], collect.iso(NOW), "a new run of failures")
        health = [{"id": "x", "ok": True, "failing_since": before}]
        collect.mark_failing(health, last, NOW)
        self.assertNotIn("failing_since", health[0])

    def test_one_article_per_source_and_headline(self):
        def it(i, source, title, hours):
            return {"id": i, "source": source, "title": title, "published": collect.iso(NOW - dt.timedelta(hours=hours))}
        items = [it("a", "blick", "Sonne, Schnee und Cybercrime", 10), it("b", "blick", "Sonne, Schnee und Cybercrime!", 9),
                 it("c", "srf", "Sonne, Schnee und Cybercrime", 9), it("d", "blick", "Sonne, Schnee und Cybercrime", 100)]
        self.assertEqual([i["id"] for i in collect.drop_duplicates(items)], ["a", "c", "d"],
                         "same source and headline within 48 h: one; another source or days later: kept")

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

    def test_places_count_new_incidents_only(self):
        # 27.12.2026: the map showed 17 incidents beside a list that said 13 new; earlier ones still in the news counted.
        now = dt.datetime(2026, 12, 27, 12, tzinfo=dt.timezone.utc)
        def item(k, cluster, days):
            return {"id": k, "cluster": cluster, "title": k, "link": f"https://e.ch/{k}", "source": k, "source_name": k,
                    "published": (now - dt.timedelta(days=days)).isoformat(), "lang": "fr", "category": "incident",
                    "swiss": True, "kind": "press", "places": ["Bern"]}
        items = [item("old", "old", 12), item("late", "old", 1), item("new", "new", 2)]
        cfg = {"places": [{"name": "Bern", "lon": 7.4, "lat": 46.9, "words": ["bern"]}]}
        p = collect.build_periods(items, cfg, now)
        self.assertEqual(sorted(p["7"]["incident_stories"]), ["new", "old"])
        self.assertEqual((p["7"]["incidents"], p["7"]["places"][0]["incidents"]), (1, 1))
        self.assertEqual((p["30"]["incidents"], p["30"]["places"][0]["incidents"]), (2, 2))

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
                {"ids": ["d4"], "title": "New one", "link": "https://x/2", "source": "S", "org": "Muster", "seat": "Dietikon", "register": ["Meyrin"]},
                {"ids": ["d4"], "title": "New one again", "link": "https://x/2", "source": "S"},
            ]), encoding="utf-8")
            os.environ["UNPLACED_OUT"] = str(path)
            try:
                mod.main()
            finally:
                del os.environ["UNPLACED_OUT"]
        self.assertEqual(len(created), 1)
        body = created[0][created[0].index("--body") + 1]
        for text in ("<!-- ids: d4 -->", "« Dietikon »", "« Meyrin »", "template=correction.yml&link=https%3A%2F%2Fx%2F2"):
            self.assertIn(text, body)

    def test_security_txt_is_valid(self):
        # RFC 9116. Its Expires date is watched by collect.py --check (healthchecks.io, a month ahead), not
        # here: a date compared with the clock would stop the collection the day it passes.
        text = (collect.ROOT / "site" / ".well-known" / "security.txt").read_text(encoding="utf-8")
        self.assertIn("Contact: mailto:", text)
        self.assertRegex(text, r"(?m)^Expires: \S+$")

    def test_security_txt_expiry_is_reported_a_month_ahead(self):
        text = "Contact: mailto:a@b.ch\nExpires: 2027-12-01T00:00:00.000Z\n"
        at = lambda day: dt.datetime.fromisoformat(day).replace(tzinfo=dt.timezone.utc)
        self.assertEqual(collect.security_txt_problems(text, at("2027-10-01")), [])
        self.assertIn("expires in 14 days", collect.security_txt_problems(text, at("2027-11-17"))[0])
        self.assertIn("expires in 0 days", collect.security_txt_problems(text, at("2028-01-05"))[0])
        self.assertEqual(len(collect.security_txt_problems("Contact: mailto:a@b.ch", at("2027-10-01"))), 1)

    def test_roundup_takes_no_place_from_its_headline(self):
        patterns = collect.place_patterns({"places": [{"name": "Baden", "words": ["baden", "axpo"]},
                                                      {"name": "Winterthur", "words": ["winterthur", "swica"]}]})
        self.assertEqual(collect.headline_places("En bref: Omega, Axpo, Swica… nouvelle série noire", patterns), [])
        self.assertEqual(collect.headline_places("Axpo victime d'une cyberattaque", patterns), ["Baden"])

    def test_correction_seat_places_the_incident(self):
        item = {"id": "s1", "title": "Achtung, Betrugsfalle: Auch Kronenhalle warnt ihre Gäste", "link": "https://e.ch/s1",
                "category": "incident", "swiss": False, "ai_target": "Aleno", "ai_seat": "", "places": []}
        fixed = collect.apply_corrections([item], {"items": {"https://e.ch/s1": {"swiss": True, "seat": "Zürich"}}})[0]
        cfg = {"places": [{"name": "Zurich", "lon": 8.54, "lat": 47.37, "words": ["zurich"]}]}
        collect.ai_places([fixed], cfg, collect.place_patterns(cfg), {})
        self.assertEqual(fixed["places"], ["Zurich"])
        self.assertTrue(fixed["place_seat"], "shown as the head office")

    def test_place_matching(self):
        cfg = json.loads((collect.ROOT / "site" / "data" / "places.json").read_text(encoding="utf-8"))
        patterns = collect.place_patterns(cfg)
        cases = {
            "Une filiale de la Coop visée par une cyberattaque": [],  # places only: head offices are in entities.json
            "Cyberangriff in Winterthur": ["Winterthur"],
            "Berner Gemeinde von Hackern angegriffen": ["Bern"],
            "Im Zuge der Ermittlungen wurden Server beschlagnahmt": [],  # not Zug
            "Bernina Express: phishing wave": [],  # exact words unless a * says otherwise (not Bern)
            "Bernese Oberland: phishing wave": ["Bern"],
            "Données de fonctionnaires valaisans dérobées": ["Sion"],  # plural of valaisan*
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
        follow = dict(base, id="4", title="Gemeinde: Daten im Darknet", link="https://a/4",
                      published="2026-12-16T09:00:00Z", category="incident", cluster="c1")
        entry = ET.fromstring(collect.build_atom([follow] + items, "feed-incidents.xml")).find("a:entry", ns)
        self.assertEqual((entry.find("a:published", ns).text, entry.find("a:updated", ns).text),
                         ("2026-12-15T09:00:00Z", "2026-12-16T09:00:00Z"), "published: the story began; updated: its latest article")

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

    def test_corrected_category_holds_for_the_same_news(self):
        def article(n, org, seen, **more):
            return {"link": f"https://e.ch/{n}", "category": "incident", "ai_category": "incident", "swiss": True,
                    "ai_target": org, "first_seen": f"2026-12-{seen}:00:00Z", **more}
        fixes = {"items": {"https://e.ch/1": {"category": "other"}, "https://e.ch/8": {"category": "law"}}}
        items = [article(1, "Swisscom", "28T06", category="other"), article(2, "Swisscom", "28T07"),
                 article(3, "Visana", "28T07"), article(4, "Swisscom", "31T07"),
                 article(7, "Rolex", "20T06"), article(8, "Rolex", "21T06", category="law"), article(9, "Rolex", "21T07")]
        collect.follow_category(items, fixes)
        self.assertEqual({i["link"][-1]: i["category"] for i in items},
                         {"1": "other", "2": "other", "3": "incident", "4": "incident",  # later: maybe a real attack
                          "7": "incident", "8": "law", "9": "incident"})  # an incident was there before
        items[1]["category"] = "incident"  # corrected by hand itself
        collect.follow_category(items, {"items": {**fixes["items"], "https://e.ch/2": {"category": "incident"}}})
        self.assertEqual(items[1]["category"], "incident")

    def test_article_added_by_hand(self):
        now = dt.datetime(2026, 12, 28, tzinfo=dt.timezone.utc)
        known = {"s": {"id": "s", "name": "S", "kind": "press", "lang": "de"}}
        added = {"https://e.ch/a": {"title": "Vorfall", "source": "s", "published": "2026-12-15T10:00:00Z"},
                 "https://e.ch/old": {"title": "Alt", "source": "s", "published": "2026-01-15T10:00:00Z"},
                 "https://e.ch/x": {"title": "X", "source": "gone", "published": "2026-12-15T10:00:00Z"}}
        out = ADDED_BY_HAND({"added": added}, [], known, now)
        self.assertEqual([i["link"] for i in out], ["https://e.ch/a"])
        self.assertEqual(ADDED_BY_HAND({"added": added}, out, known, now), [], "once stored, not again")

    def test_added_articles_have_a_known_source(self):
        load = lambda name: json.loads((collect.COLLECTOR / name).read_text(encoding="utf-8"))
        fixes, ids = load("corrections.json"), {s["id"] for s in load("sources.json")["feeds"]}
        for link, given in fixes.get("added", {}).items():
            self.assertIn(given["source"], ids)
            self.assertIn(link, fixes["items"], "what it reports is said in items")

    def test_fallback_url(self):
        source = {"id": "t", "name": "Test", "kind": "press", "lang": "de", "scope": "security", "urls": ["bad", "good"]}

        def fetcher(url):
            if url == "bad":
                raise collect.FeedError("HTTP 404")
            return ATOM
        items, health = collect.collect_feed(source, RULES, NOW, fetcher=fetcher)
        self.assertEqual(health["url"], "good")
        self.assertEqual(items[0]["category"], "advisory")

    def test_also_feeds_are_all_read(self):
        """'also' sections are read every time, after the main feed, with duplicates merged by link."""
        source = {"id": "t", "name": "Test", "kind": "press", "lang": "de", "scope": "security",
                  "urls": ["main"], "also": ["second", "down"]}
        calls = []

        def fetcher(url):
            calls.append(url)
            if url == "down":
                raise collect.FeedError("HTTP 404")
            return ATOM
        items, health = collect.collect_feed(source, RULES, NOW, fetcher=fetcher)
        self.assertEqual(calls, ["main", "second", "down"])
        self.assertEqual(len(items), len({i["id"] for i in items}), "a story in two sections is kept once")
        self.assertTrue(health["ok"], "a failed extra section does not take the source down")
        self.assertIn("down", health["error"])

    def test_sources_json_also(self):
        feeds = json.loads((Path(__file__).resolve().parents[1] / "collector" / "sources.json").read_text(encoding="utf-8"))["feeds"]
        for source in feeds:
            also = source.get("also", [])
            self.assertTrue(all(u.startswith("https://") for u in also), source["id"])
            self.assertFalse(set(also) & set(source["urls"]), source["id"])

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

    def test_latest_claims_have_no_victim(self):
        agg = collect.ransomware_aggregates(RANSOM, NOW)
        claims = agg["latest_claims"]
        self.assertEqual(len(claims), agg["last30"])
        self.assertLessEqual(len(claims), 8)  # the latest few only: the source's terms forbid republishing its data
        self.assertTrue(all(set(c) == {"at", "group", "sector"} for c in claims))
        self.assertEqual(claims, sorted(claims, key=lambda c: c["at"], reverse=True))  # newest first
        dumped = json.dumps(agg)
        for record in RANSOM:
            self.assertNotIn(record["victim"], dumped)
        # The weeks name their groups as counts, for the page's alert.
        self.assertEqual(sum(sum(w.get("groups", {}).values()) for w in agg["weekly"]), agg["last30"])
        with self.assertRaises(SystemExit):  # a claim carrying anything else, a name for one, is refused
            collect.assert_no_victim_names({"latest_claims": [{"at": "x", "group": "g", "sector": "s", "victim": "v"}]})

    def test_ransomware_pro_api_then_legacy(self):
        config = {"id": "ransomware-live", "name": "ransomware.live", "enabled": True,
                  "url_pro": "https://pro/victims", "url": "https://legacy/CH", "attribution": "https://ransomware.live/"}
        calls = []
        def fetcher(url, headers=None):
            calls.append((url, headers))
            if url == "https://pro/victims" and os.environ.get("FAIL_PRO"):
                raise collect.FeedError("HTTP 401")
            return json.dumps({"victims": RANSOM} if url.startswith("https://pro") else RANSOM).encode()
        with mock.patch.dict(os.environ, {"RANSOMWARE_LIVE_TOKEN": "tok"}):
            agg, health = collect.collect_ransomware(config, NOW, fetcher)
        self.assertEqual(calls, [("https://pro/victims", {"X-API-KEY": "tok"})])
        self.assertEqual((health["ok"], health["url"], health["error"], agg["last30"]), (True, "https://pro/victims", None, 2))
        calls.clear()
        with mock.patch.dict(os.environ, {"RANSOMWARE_LIVE_TOKEN": "tok", "FAIL_PRO": "1"}):
            agg, health = collect.collect_ransomware(config, NOW, fetcher)
        self.assertEqual([u for u, _ in calls], ["https://pro/victims", "https://legacy/CH"])
        self.assertTrue(health["ok"])
        self.assertIn("PRO API: HTTP 401", health["error"])
        self.assertNotIn("tok", health["error"], "the token never reaches the status")
        calls.clear()
        with mock.patch.dict(os.environ, {}, clear=True):
            collect.collect_ransomware(config, NOW, fetcher)
        self.assertEqual(calls, [("https://legacy/CH", None)], "no token: the legacy API only")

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
            if "inside-it" in url or "ictjournal" in url:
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
            self.assertFalse(any("ictjournal" in u or "ransomware" in u for u in calls))
            self.assertTrue(any("inside-it" in u for u in calls), "the others are read on every run")
            self.assertTrue(any("netzwoche" in u for u in calls), "a two-hourly source that failed is retried at once")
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
            self.assertEqual(stats["periods"]["30"]["incidents"], 1)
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


def fake_model(category="other", fail_from=None, swiss="no", orgs=None):
    """A stand-in for the AI Gateway: answers the unified question with `category` and `swiss` for every
    entry (org from `orgs`, keyed by a word of the headline); fails from call number fail_from."""
    calls = []
    def poster(url, token, payload):
        calls.append(payload)
        if fail_from is not None and len(calls) >= fail_from:
            raise collect.ai.AIError("HTTP 429")
        lines = payload["messages"][1]["content"].splitlines()
        answer = {"items": [{"i": n, "category": category, "swiss": swiss, "place": None,
                             "org": next((v for k, v in (orgs or {}).items() if k in line), None)}
                            for n, line in enumerate(lines)]}
        return {"choices": [{"message": {"content": "```json\n" + json.dumps(answer) + "\n```"}}]}
    poster.calls = calls
    return poster


class TriageTests(unittest.TestCase):
    """The headlines with no cyber word, read by the AI model (collect.triage_refused)."""
    ENV = {"CLOUDFLARE_ACCOUNT_ID": "acc", "CF_AIG_TOKEN": "tok"}
    FEED = """<rss><channel>
      <item><title>Neuer Angriff trifft Musterfirma</title><link>https://www.inside-it.ch/a</link><pubDate>{d}</pubDate><description>Hacker, sagt die Musterfirma</description></item>
      <item><title>Angriff in Australien</title><link>https://www.inside-it.ch/b</link><pubDate>{d}</pubDate><description>Hacker</description></item>
      <item><title>Wetter bleibt schön</title><link>https://www.inside-it.ch/c</link><pubDate>{d}</pubDate></item>
      <item><title>Alter Angriff</title><link>https://www.inside-it.ch/d</link><pubDate>{old}</pubDate></item>
    </channel></rss>"""

    def fetcher(self, url):
        if "inside-it" in url:
            day = lambda n: (NOW - collect.dt.timedelta(days=n)).strftime("%a, %d %b %Y %H:%M:%S +0000")
            return self.FEED.format(d=day(1), old=day(5)).encode()
        raise collect.FeedError("offline")

    def model(self, broken=()):
        def poster(url, token, payload):
            system, user = payload["messages"][0]["content"], payload["messages"][1]["content"]
            kind = "triage" if system == collect.ai.TRIAGE_PROMPT else "question"
            poster.calls.append((kind, user))
            if kind in broken:
                raise collect.ai.AIError("HTTP 429")
            lines = [l for l in user.splitlines() if l[:1].isdigit()]
            if kind == "triage":
                items = [{"i": n} for n, l in enumerate(lines) if "Angriff" in l]
            else:
                items = [{"i": n, "category": "incident", "swiss": "no" if "Australien" in l else "yes", "place": None,
                          "org": "Musterfirma" if "Musterfirma" in l else None} for n, l in enumerate(lines)]
            return {"choices": [{"message": {"content": json.dumps({"items": items})}}]}
        poster.calls = []
        return poster

    def collect(self, out, model, state=True, data="data"):
        env = {**self.ENV, **({"TRIAGE_STATE": str(out / "mem" / "state.json")} if state else {})}
        with mock.patch.dict(os.environ, env), mock.patch.object(collect.ai, "post", model):
            self.assertEqual(collect.run(NOW, self.fetcher, out / data), 0)
        read = lambda name: json.loads((out / data / name).read_text())
        return [i["title"] for i in read("items.json")], read("meta.json")["ai"], read("items.json")

    def test_a_swiss_incident_comes_in_and_is_read_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            out, model = Path(tmp), self.model()
            titles, status, items = self.collect(out, model)
            self.assertEqual(titles, ["Neuer Angriff trifft Musterfirma"], "neither the foreign one nor the weather")
            self.assertEqual({k: status["triage"][k] for k in ("read", "picked", "kept", "waiting")},
                             {"read": 3, "picked": 2, "kept": 1, "waiting": 0}, "the article of 5 days ago is not read")
            self.assertNotIn("teaser", items[0])
            self.assertEqual((items[0]["via"], items[0]["swiss"], items[0]["category"]), ("ai", True, "incident"))
            self.assertNotIn("Hacker, sagt", (out / "mem" / "state.json").read_text(), "no teaser in the memory either")
            # The next run: still there although its headline has no cyber word, and nothing is read again.
            first = len([c for c in model.calls if c[0] == "triage"])
            titles, status, _ = self.collect(out, model)
            self.assertEqual((titles, status["triage"]["read"]), (["Neuer Angriff trifft Musterfirma"], 0))
            self.assertEqual(len([c for c in model.calls if c[0] == "triage"]), first)
            # A run lost before its commit (the data as they were): the article comes in again, not asked again.
            titles, _, _ = self.collect(out, model, data="lost")
            self.assertEqual(titles, ["Neuer Angriff trifft Musterfirma"])

    def test_model_down_nothing_lost(self):
        for broken in (("triage",), ("question",)):
            with self.subTest(broken=broken), tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp)
                titles, status, _ = self.collect(out, self.model(broken))
                self.assertEqual(titles, [])
                self.assertIn("HTTP 429", status["triage"]["error"])
                titles, _, _ = self.collect(out, self.model())
                self.assertEqual(titles, ["Neuer Angriff trifft Musterfirma"], "asked again once the model is back")

    def test_no_memory_no_triage(self):
        with tempfile.TemporaryDirectory() as tmp:
            model = self.model()
            titles, status, _ = self.collect(Path(tmp), model, state=False)
            self.assertEqual((titles, model.calls), ([], []))
            self.assertNotIn("triage", status)

    def test_odd_answer_is_an_error(self):
        with mock.patch.dict(os.environ, self.ENV):
            for text in ("sorry", '{"items": "x"}', "", "{broken}"):
                read, picked, error = collect.ai.triage([{"title": "t"}], lambda *a: {"choices": [{"message": {"content": text}}]})
                self.assertEqual((read, picked, error), ([], [], "unusable answer"), text)


class AITests(unittest.TestCase):
    ENV = {"CLOUDFLARE_ACCOUNT_ID": "acc", "CF_AIG_TOKEN": "tok"}

    @staticmethod
    def items(n, **extra):
        return [{"title": f"t{k}", "published": f"2026-12-{10 + k % 5:02d}T00:00:00Z", **extra} for k in range(n)]

    def test_entries_of_keeps_only_numbered_entries(self):
        text = 'sure: {"items": [{"i": 0, "category": "incident"}, {"i": 9}, {"i": true}, "x", {"i": 2}]}'
        self.assertEqual(sorted(collect.ai.entries_of(text, 3)), [0, 2])
        self.assertEqual(collect.ai.entries_of("no json here", 3), {})

    def test_not_configured_makes_no_call(self):
        poster = fake_model()
        with mock.patch.dict(os.environ, {}, clear=True):
            status = collect.ai.unified(self.items(1), collect.in_title, poster)
        self.assertIsNone(status["ok"])
        self.assertEqual(poster.calls, [])

    def test_one_question_gives_category_swiss_and_organisation(self):
        items = [{"title": "Cyberangriff auf Logistiker", "teaser": "Die Galliker Transport AG in Altishofen ...",
                  "published": "2026-12-16T05:00:00Z"},
                 {"title": "Lausanne: les tl touchés", "published": "2026-12-16T04:00:00Z"}]
        model = fake_model("incident", swiss="yes", orgs={"Logistiker": "Galliker", "tl": "Transports publics lausannois"})
        with mock.patch.dict(os.environ, self.ENV):
            status = collect.ai.unified(items, collect.in_title, model)
        self.assertEqual(len(model.calls), 1, "one call for both questions")
        self.assertIn("Galliker Transport AG", model.calls[0]["messages"][1]["content"], "the teaser is sent")
        self.assertEqual((status["ok"], status["labelled"], status["fallback"]), (True, 2, False))
        self.assertEqual(items[0]["ai_target"], "Galliker", "a name written in the teaser is kept")
        self.assertEqual(items[1]["ai_target"], "", "a name written nowhere is dropped")
        self.assertEqual(items[0]["ai_same"], "", "no earlier incident given")
        self.assertTrue(all(i["ai_category"] == "incident" and i["ai_swiss"] == "yes" for i in items))
        self.assertEqual({(i["ai_model"], i["ai_rev"]) for i in items},
                         {(collect.ai.UNIFIED_MODELS[0].rsplit("/", 1)[-1], collect.ai.QUESTION_REV)},
                         "each answer records the model and the question revision that gave it")
        with mock.patch.dict(os.environ, self.ENV):
            # The incident with an organisation and no place is asked again once, for its seat; then never.
            self.assertEqual(collect.ai.unified(items, collect.in_title, model)["labelled"], 1, "the seat, once more")
            self.assertEqual(collect.ai.unified(items, collect.in_title, model)["labelled"], 0, "asked once")

    def test_canton_given_as_organisation_is_dropped(self):
        items = [{"title": "Cyberattaque: données de fonctionnaires valaisans dérobées",
                  "teaser": "Des données du personnel du Valais ont été volées chez un prestataire.",
                  "published": "2026-12-20T08:00:00Z"}]
        model = fake_model("incident", swiss="yes", orgs={"fonctionnaires": "Valais"})
        with mock.patch.dict(os.environ, self.ENV):
            collect.ai.unified(items, collect.in_title, model)
        self.assertEqual(items[0]["ai_target"], "", "a canton's bare name is not an organisation")

    def test_place_and_same_organisation(self):
        item = {"title": "Les transports publics lausannois victimes", "teaser": "A Lausanne, le réseau ...",
                "published": "2026-12-16T05:00:00Z"}
        def poster(url, token, payload):
            self.assertIn('K0. "tl"', payload["messages"][1]["content"])
            answer = {"items": [{"i": 0, "category": "incident", "swiss": "yes", "org": "Transports publics lausannois",
                                 "place": "Lausanne", "same": "K0"}]}
            return {"choices": [{"message": {"content": json.dumps(answer)}}]}
        with mock.patch.dict(os.environ, self.ENV):
            collect.ai.unified([item], collect.in_title, poster, known=[("tl", "id-a")])
        self.assertEqual((item["ai_place"], item["ai_same"]), ("Lausanne", "id-a"))
        self.assertEqual(collect.ai.same_index("K7", 3), None)
        self.assertEqual(collect.ai.same_index(2, 3), 2)

    def test_answer_cut_in_the_middle_is_a_feed_error(self):
        """30.12.2026: a page cut in the middle raised IncompleteRead, which nothing caught."""
        import http.client
        import common
        answer = mock.MagicMock()
        answer.__enter__.return_value.read.side_effect = http.client.IncompleteRead(b"half")
        with mock.patch("urllib.request.urlopen", return_value=answer), self.assertRaises(common.FeedError):
            common.fetch("https://e.ch/")

    def test_second_question_gives_a_headline_of_each_incident(self):
        """"FMEP" alone does not say it is the Valais civil servants: the model could not tie the articles that say so."""
        item = {"id": "b", "title": "Tausende Daten von Walliser Kantonsangestellten gestohlen", "link": "https://x.ch/b", "source": "x",
                "published": "2026-12-21T12:00:00Z", "category": "incident", "swiss": True, "ai_target": ""}
        def poster(url, token, payload):
            self.assertIn('K0. {"organisation": "FMEP", "headline": "Données de fonctionnaires valaisans dérobées"}', payload["messages"][1]["content"])
            return {"choices": [{"message": {"content": '{"items": [{"i": 0, "org": null, "place": null, "swiss": "yes", "same": "K0"}]}'}}]}
        with mock.patch.dict(os.environ, self.ENV):
            collect.ai.second([item], {}, {"x": {}}, [("FMEP", "a")], collect.in_title, poster=poster,
                              headlines={"a": "Données de fonctionnaires valaisans dérobées"})
        self.assertEqual((item["ai_target"], item["ai_same"]), ("", "a"))

    def seat_model(self, seat="Zürich"):
        def poster(url, token, payload):
            n = len([l for l in payload["messages"][1]["content"].splitlines() if l[:1].isdigit()])
            answer = {"items": [{"i": k, "category": "incident", "swiss": "yes", "org": "Dolder Grand",
                                 "place": None, "seat": seat} for k in range(n)]}
            poster.calls.append(payload)
            return {"choices": [{"message": {"content": json.dumps(answer)}}]}
        poster.calls = []
        return poster

    def test_seat_from_the_main_model_only(self):
        item = {"title": "Hacking-Welle trifft das Dolder Grand", "published": "2026-12-16T05:00:00Z"}
        model = self.seat_model()
        with mock.patch.dict(os.environ, self.ENV):
            collect.ai.unified([item], collect.in_title, model)
        self.assertIn("seat", model.calls[0]["messages"][0]["content"])
        self.assertEqual(item["ai_seat"], "Zürich", "a seat need not be written in the text")
        main = self.seat_model()
        def poster(url, token, payload):
            if payload["model"] == collect.ai.UNIFIED_MODELS[0]:
                raise collect.ai.AIError("HTTP 429")
            return main(url, token, payload)
        other = {"title": "Hacking-Welle trifft das Dolder Grand", "published": "2026-12-16T05:00:00Z"}
        with mock.patch.dict(os.environ, self.ENV):
            collect.ai.unified([other], collect.in_title, poster)
        self.assertEqual(other["ai_seat"], "", "the fallback model places organisations wrong: its seat is dropped")

    def test_seat_asked_once_for_earlier_incidents(self):
        old = {"title": "Les tl victimes d'une cyberattaque", "published": "2026-12-10T05:00:00Z",
               "ai_category": "incident", "ai_swiss": "yes", "ai_target": "tl", "ai_place": "", "ai_same": ""}
        placed = {**old, "title": "Galliker in Altishofen", "ai_place": "Altishofen"}
        model = self.seat_model("Lausanne")
        with mock.patch.dict(os.environ, self.ENV):
            collect.ai.unified([old, placed], collect.in_title, model)
            self.assertEqual(old["ai_seat"], "Lausanne")
            self.assertNotIn("ai_seat", placed, "a place written in the text needs no seat")
            self.assertEqual(old["ai_target"], "tl", "the other answers stay")
            self.assertIn('"organisation": "tl"', model.calls[0]["messages"][1]["content"],
                          "the organisation found the first time is given (no teaser is stored)")
            collect.ai.unified([old, placed], collect.in_title, model)
        self.assertEqual(len(model.calls), 1, "asked once")
        early = {**{k: v for k, v in old.items() if k != "ai_seat_q"}, "ai_seat": ""}  # first backfill: headline only
        model = self.seat_model("Zürich")
        with mock.patch.dict(os.environ, self.ENV):
            collect.ai.unified([early], collect.in_title, model)
            collect.ai.unified([early], collect.in_title, model)
        self.assertEqual((early["ai_seat"], len(model.calls)), ("Zürich", 1), "asked once more, with the organisation")

    def test_seat_gets_one_second_chance(self):
        base = {"title": "Schon wieder Datenklau bei TCS", "published": "2026-12-21T16:00:00Z", "ai_category": "incident",
                "ai_target": "TCS", "ai_place": "", "ai_seat": "", "ai_seat_q": 1, "swiss": True}
        placed, foreign = {**base, "places": ["Geneva"]}, {**base, "swiss": False}
        model = self.seat_model(None)
        with mock.patch.dict(os.environ, self.ENV):
            for _ in range(3):
                collect.ai.unified([base, placed, foreign], collect.in_title, model)
        self.assertEqual((len(model.calls), base["ai_seat_q"], placed["ai_seat_q"], foreign["ai_seat_q"]), (1, 2, 1, 1))

    def test_failure_keeps_answered_batches(self):
        items = self.items(25)
        with mock.patch.dict(os.environ, self.ENV):
            status = collect.ai.unified(items, collect.in_title, fake_model("law", fail_from=2))
        self.assertFalse(status["ok"])
        self.assertEqual(status["labelled"], 20)
        self.assertEqual(sum(1 for i in items if i.get("ai_category") == "law"), 20)

    def test_any_failure_of_the_main_model_hands_over(self):
        seen = []
        labels = fake_model("law")
        def poster(url, token, payload):
            seen.append(payload["model"])
            if payload["model"] == collect.ai.UNIFIED_MODELS[0]:
                raise collect.ai.AIError("HTTP 429")  # e.g. gateway credits used up
            return labels(url, token, payload)
        items = self.items(25)
        with mock.patch.dict(os.environ, self.ENV):
            status = collect.ai.unified(items, collect.in_title, poster)
        self.assertEqual((status["ok"], status["labelled"], status["fallback"]), (True, 25, True))
        self.assertEqual(status["model"], collect.ai.UNIFIED_MODELS[1])
        self.assertEqual(seen.count(collect.ai.UNIFIED_MODELS[0]), 1, "not asked again in the same run")
        self.assertIn("fallback", " ".join(collect.health_problems({"ai": status}, None, NOW)))

    def test_calls_go_through_the_gateway_within_a_budget(self):
        sent = []
        class Answer:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return b"{}"
        def urlopen(request, timeout):
            sent.append(request.headers)
            return Answer()
        with mock.patch.object(collect.ai.urllib.request, "urlopen", urlopen), \
                mock.patch.object(collect.ai, "calls", 0), mock.patch.dict(os.environ, {}, clear=True):
            for _ in range(collect.ai.CALL_BUDGET):
                collect.ai.post("https://x", "tok", {})
            with self.assertRaises(collect.ai.AIError):
                collect.ai.post("https://x", "tok", {})
        self.assertEqual(len(sent), collect.ai.CALL_BUDGET)
        self.assertTrue(all(h.get("Cf-aig-authorization") == "Bearer tok" and "Authorization" not in h for h in sent),
                        "the gateway token, never a Cloudflare API token")

    def test_period_edge_to_the_second(self):
        def fetcher(url):
            if "inside-it" in url:
                return RSS
            raise collect.FeedError("offline")
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, self.ENV):
            out = Path(tmp)
            with mock.patch.object(collect.ai, "post", fake_model("incident", swiss="yes")):
                collect.run(NOW, fetcher, out)
            stats = json.loads((out / "stats.json").read_text())
            first = min(stats["periods"]["90"]["incident_started"].values())
            # A run exactly 7 days after an incident began, with a fraction of a second: the check must agree.
            later = collect.parse_iso(first) + collect.dt.timedelta(days=7, microseconds=400000)
            with mock.patch.object(collect.ai, "post", fake_model("incident", swiss="yes")):
                collect.run(later, fetcher, out)
            meta = json.loads((out / "meta.json").read_text())
            self.assertEqual(meta.get("consistency") or [], [])

    def test_a_canton_name_is_never_the_organisation(self):
        for name in ("Valais", "Genève", "Zürich", "Basel-Stadt"):
            self.assertIn(collect.ai.fold_name(name), collect.ai.CANTONS, name)
        for name in ("Kanton Bern", "État du Valais", "Stadt Biel", "Liddes", "FMEP", "Zurich Insurance"):
            self.assertNotIn(collect.ai.fold_name(name), collect.ai.CANTONS, name)

    def test_offtopic_articles_are_dropped_and_never_asked_again(self):
        def fetcher(url):
            if "inside-it" in url:
                return RSS
            raise collect.FeedError("offline")
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, self.ENV):
            out = Path(tmp)
            with mock.patch.object(collect.ai, "post", fake_model("offtopic")):
                collect.run(NOW, fetcher, out)
            self.assertEqual(json.loads((out / "items.json").read_text()), [], "off-topic articles are not shown")
            dropped = json.loads((out / "offtopic.json").read_text())
            self.assertTrue(dropped and all(set(o) == {"id", "title", "link", "source", "published"} for o in dropped))
            def forbidden(url, token, payload):
                raise AssertionError("an off-topic article was asked again")
            with mock.patch.object(collect.ai, "post", forbidden):
                collect.run(NOW, fetcher, out)
                collect.run(fetcher=fetcher, data_dir=out, offline=True)
            self.assertEqual(json.loads((out / "offtopic.json").read_text()), dropped)

    def test_swiss_words_and_model(self):
        press = {"kind": "press", "local": False}
        foreign = {"title": "Hacker greifen Kinderhilfswerk Beispiel an", "ai_swiss": "yes"}
        collect.set_labels(foreign, press, RULES)
        self.assertTrue(foreign["swiss"])
        # The words say Swiss ("la poste"): the model's no wins, its doubt or silence leaves it to the words.
        for answer, swiss in (("no", False), ("unsure", True), (None, True)):
            belgian = {"title": "Belgique: les services de la poste sont perturbés par une cyberattaque", "ai_swiss": answer}
            collect.set_labels(belgian, press, RULES)
            self.assertEqual((answer, belgian["swiss"]), (answer, swiss))

    def test_the_fallback_no_is_only_a_doubt(self):
        """It has refused headlines naming Switzerland: stored as "unsure", so the words decide."""
        first, answer = collect.ai.UNIFIED_MODELS[0], fake_model("incident", swiss="no")
        def poster(url, token, payload):
            if payload["model"] == first:
                raise collect.ai.AIError("HTTP 429")
            return answer(url, token, payload)
        for post, stored in ((answer, "no"), (poster, "unsure")):
            item = {"title": "Cyberangriff auf die Stadt Bern", "published": "2026-12-20T08:00:00Z"}
            with mock.patch.dict(os.environ, self.ENV):
                collect.ai.unified([item], collect.in_title, post)
            self.assertEqual(item["ai_swiss"], stored)

    def test_the_model_no_holds_when_the_feed_is_read_again(self):
        """The Belgian post was Swiss again at every run that read its feed (22.12.2026)."""
        link = "https://www.inside-it.ch/belgique-poste"
        feed = f"""<rss><channel><item><title>Belgique: les services de la poste sont perturbés par une cyberattaque</title>
        <link>{link}</link><pubDate>{NOW.strftime("%a, %d %b %Y %H:%M:%S +0000")}</pubDate></item></channel></rss>""".encode()
        def fetcher(url):
            if "inside-it" in url:
                return feed
            raise collect.FeedError("offline")
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, self.ENV), \
                mock.patch.object(collect.ai, "post", fake_model("incident", swiss="no", orgs={"poste": "Bpost"})):
            out = Path(tmp)
            for hours in (0, 1, 2):
                collect.run(NOW + dt.timedelta(hours=hours), fetcher, out)
                item = next(i for i in json.loads((out / "items.json").read_text()) if i["link"] == link)
                self.assertEqual((hours, item["ai_swiss"], item["swiss"]), (hours, "no", False))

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
            self.assertFalse(any("teaser" in i for i in items), "the teaser is never stored")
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

    def test_corrections_separate_and_same_as(self):
        a = self.item("a", "Galliker gehackt", 3)
        b = self.item("b", "Logistiker aus Altishofen angegriffen", 2)
        fixes = {"items": {"https://e.ch/b": {"separate": True}}}
        items = collect.apply_corrections([b, a], fixes)
        collect.apply_groups(items)
        self.assertNotEqual(a["cluster"], b["cluster"])
        c = self.item("c", "Thun: Datenleck", 1, ["Thun"])
        a["places"] = ["Altishofen"]
        items = collect.apply_corrections([c, a], {"items": {"https://e.ch/c": {"same_as": "https://e.ch/a"}}})
        collect.apply_groups(items)
        self.assertEqual(c["cluster"], "a", "a merge by hand wins over the place rule")

    def test_known_incidents_for_the_question(self):
        a = self.item("a", "Lausanne: cyberattaque contre les tl", 30)
        a["ai_target"] = "tl"
        a2 = self.item("a2", "Les tl toujours perturbés", 20)
        a2.update(cluster="a", ai_target="Les tl")
        b = self.item("b", "Phishing", 10, category="advisory")
        old = self.item("o", "Cyberangriff auf Abacus", 24 * 100)
        old["ai_target"] = "Abacus"
        known = collect.known_incidents([a, a2, b, old], self.NOW)
        self.assertEqual(known, [("tl", "a")], "one line per incident, its first name; none older than 90 days")


class TargetTests(unittest.TestCase):
    def test_correction_wins(self):
        item = {"id": "a", "title": "Cyberangriff trifft Galliker", "link": "https://e.ch/a", "ai_target": ""}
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
        grouped(items)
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
        grouped([new, old])
        self.assertEqual(new["cluster"], "b", "100 days apart: another incident")
        a = self.item("c", "Cyberangriff trifft Galliker", "2026-12-01T08:00:00Z", "Galliker")
        b = self.item("d", "Galliker erneut angegriffen", "2026-12-20T08:00:00Z", "Galliker")
        fixed = collect.apply_corrections([b, a], {"items": {"https://e.ch/d": {"separate": True}}})
        grouped(fixed)
        self.assertEqual(b["cluster"], "d", "a correction keeps it apart")

    def test_org_names(self):
        self.assertTrue(collect.same_org(collect.org_key("Abacus"), collect.org_key("Abacus-Systeme")))
        self.assertTrue(collect.same_org(collect.org_key("Swica"), collect.org_key("SWICA AG")))
        self.assertFalse(collect.same_org(collect.org_key("Swiss Re"), collect.org_key("Swiss Life")))
        for name in ("NonStop Gym", "Non Stop Gym SA", "Nonstop-Gym"):
            self.assertTrue(collect.same_org(collect.org_key("NonStopGym"), collect.org_key(name)), name)
        self.assertFalse(collect.same_org(collect.org_key("NonStopGym"), collect.org_key("Basefit Gym")))
        self.assertFalse(collect.same_org(collect.org_key(""), collect.org_key("Abacus")))
        self.assertEqual(collect.org_key("Stadt Zürich"), frozenset({"=town", "zurich"}))
        self.assertEqual(collect.org_key("Universität"), frozenset())
        for one, other, same in (("Ville de Lausanne", "Stadt Lausanne", True), ("Kanton Bern", "canton de Berne", True),
                                 ("Hôpital du Valais", "Spital Wallis", True), ("Université de Berne", "Universität Bern", True),
                                 ("Universität Zürich", "Universität Bern", False), ("Kanton Zürich", "Stadt Zürich", False),
                                 ("Universität Zürich", "Stadt Zürich", False)):
            self.assertEqual(collect.same_org(collect.org_key(one), collect.org_key(other)), same, (one, other))

    def test_place_names_alone_never_join(self):
        a = self.item("a", "Cyberangriff auf die Stadt Zürich", "2026-12-01T08:00:00Z", "Stadt Zürich")
        b = self.item("b", "Zurich Versicherung meldet Datenleck", "2026-12-20T08:00:00Z", "Zurich")
        grouped([b, a], collect.place_words({"places": [{"name": "Zurich", "words": ["zurich", "zuercher"]}]}))
        self.assertEqual(b["cluster"], "b")


class ConsistencyTests(unittest.TestCase):
    def test_periods_agree(self):
        def period(started, n):
            return {"incident_started": started, "incidents": n}
        gen = "2026-12-16T12:00:00Z"
        good = {"generated": gen, "7": period({"a": "2026-12-15T00:00:00Z"}, 1),
                "30": period({"a": "2026-12-15T00:00:00Z", "b": "2026-12-01T00:00:00Z"}, 2),
                "90": period({"a": "2026-12-15T00:00:00Z", "b": "2026-12-01T00:00:00Z"}, 2)}
        self.assertEqual(collect.check_periods(good), [])
        bad = {**good, "30": period({"b": "2026-12-01T00:00:00Z"}, 1)}
        self.assertTrue(any("7 days but not in 30" in p for p in collect.check_periods(bad)))
        self.assertIn("Figures inconsistent", " ".join(collect.health_problems({"consistency": ["x"]}, None, NOW)))


class AIPlaceTests(unittest.TestCase):
    CFG = {"places": [{"name": "Lucerne", "lon": 8.31, "lat": 47.05, "words": ["luzern", "lucerne"]},
                      {"name": "Lausanne", "lon": 6.63, "lat": 46.52, "words": ["lausanne", "vaud"]}]}
    COMMUNES = {"communes": [["Altishofen", "LU", 7.947, 47.189], ["Kriens", "LU", 8.27, 47.03],
                             ["Buchs", "AG", 8.08, 47.39], ["Buchs", "SG", 9.47, 47.17],
                             ["Chapelle (Glâne)", "FR", 6.838, 46.588]],
                 "cantons": [["NW", "Stans", 8.363, 46.959, ["Nidwalden", "Nidwald"]]]}

    def test_place_from_the_answer(self):
        items = [{"title": t, "places": [], "ai_place": p} for t, p in [
            ("Logistiker angegriffen", "Altishofen"),      # far from any map place: a place of its own
            ("Gemeinde gehackt", "Kriens"),                # 3 km from Lucerne: counted there
            ("Hôpital touché", "canton de Vaud"),          # a map place's word
            ("Firma gehackt", "Buchs"),                    # two municipalities: none
            ("Commune touchée", "Chapelle"),
            ("Cyberangriff in Luzern", "Altishofen"),      # the headline's own place wins
            ("Datenschutzgesetz revidiert", "Kanton Nidwalden")]]  # a canton: at its capital
        items[5]["places"] = ["Lucerne"]
        extra = collect.ai_places(items, self.CFG, collect.place_patterns(self.CFG), self.COMMUNES)
        self.assertEqual([i["places"] for i in items],
                         [["Altishofen"], ["Lucerne"], ["Lausanne"], [], ["Chapelle"], ["Lucerne"], ["Stans"]])
        self.assertEqual([p["name"] for p in extra], ["Altishofen", "Chapelle", "Stans"])
        patterns = collect.place_patterns({"places": self.CFG["places"] + extra})
        self.assertEqual(collect.places_in("Altishofen", patterns), [], "an added place never matches a title")

    def test_seat_when_the_text_names_no_place(self):
        items = [{"title": "Hotels gehackt", "places": [], "ai_place": "", "ai_seat": "Kriens"},
                 {"title": "Les tl touchés", "places": [], "ai_place": "Lausanne", "ai_seat": "Altishofen"},
                 {"title": "Firma gehackt", "places": [], "ai_seat": "Atlantis"}]
        collect.ai_places(items, self.CFG, collect.place_patterns(self.CFG), self.COMMUNES)
        self.assertEqual([i["places"] for i in items], [["Lucerne"], ["Lausanne"], []],
                         "the seat counts only when the text names no place, and only a known municipality")
        self.assertEqual([i.get("place_seat", False) for i in items], [True, False, False],
                         "a place from the seat is marked, to be said on the page")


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

    def test_removed_file_is_deleted_from_kv(self):
        store, calls = {}, []
        def send(method, url, token, body=None):
            calls.append((method, url.rsplit("/", 1)[-1]))
            if method == "GET":
                return store.get("manifest")
            if method == "PUT":
                for pair in json.loads(body):
                    store[pair["key"]] = pair["value"]
                return b'{"success": true}'
            return b'{"success": true}'
        kv_sync.sync({"data/kev.json": b"{}", "data/items.json": b"[]"}, "t", "a", "n", send=send)
        written = kv_sync.sync({"data/items.json": b"[]"}, "t", "a", "n", send=send)
        self.assertEqual(written, ["deleted data/kev.json"])
        self.assertIn(("DELETE", "data%2Fkev.json"), calls)
        self.assertNotIn("data/kev.json", json.loads(store["manifest"]))
        self.assertEqual(kv_sync.sync({"data/items.json": b"[]"}, "t", "a", "n", send=send), [], "nothing left to do")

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
