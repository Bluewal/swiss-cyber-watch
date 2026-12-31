"""The event grouping (collector/events.py): python3 -m unittest tests.test_events"""
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "collector"))
import events as ev  # noqa: E402
from common import fold  # noqa: E402
import collect  # noqa: E402
from common import as_read  # noqa: E402
from places import ai_places, commune_index, place_patterns  # noqa: E402
from stories import check_stories  # noqa: E402


def item(i, title, when, source="x", swiss=True):
    return {"id": i, "title": title, "clean_title": ev.clean_title(title, source), "published": when, "swiss": swiss}


class Titles(unittest.TestCase):
    def test_a_list_of_victims_is_a_recap(self):
        registry = ev.Registry(None, frozenset())
        for title in ("La liste des entreprises piratées s'allonge", "Die Liste der gehackten Firmen wird länger"):
            self.assertTrue(ev.is_recap(title, registry), title)
        for title in ("Une liste de clients volée chez Ikea", "Hacker stehlen Liste der Kunden"):
            self.assertFalse(ev.is_recap(title, registry), title)

    def test_srf_kicker(self):
        self.assertEqual(ev.clean_title("Cyberangriffe und Datenlecks – Hacker erbeuten Daten von Walliser Staatsangestellten", "srf"),
                         "Hacker erbeuten Daten von Walliser Staatsangestellten")
        self.assertEqual(ev.clean_title("Massnahmen eingeleitet – Axpo von Cyberangriff betroffen – Stromversorgung läuft normal", "srf"),
                         "Axpo von Cyberangriff betroffen – Stromversorgung läuft normal")
        # Other outlets keep their dash: it is part of the headline.
        self.assertIn("–", ev.clean_title("Smart Glasses können heimlich filmen – Datenschützer warnen", "20min-de"))

    def test_nzz_kicker(self):
        self.assertEqual(ev.clean_title("INTERVIEW - PHP-Panne: «Manche werden…»", "nzz-tech"), "PHP-Panne: «Manche werden…»")

    def test_formats(self):
        self.assertEqual(ev.title_format("Datendiebstahl bei Uni Basel +++ Galaxus bestätigt Cyberangriff"), "ticker")
        self.assertEqual(ev.title_format("En bref: Omega, Axpo, Swica… nouvelle série noire"), "roundup")
        self.assertEqual(ev.title_format("Axpo victime d'une cyberattaque"), "article")


class AnotherAttack(unittest.TestCase):
    def test_announced(self):
        self.assertTrue(ev.announces_another("Schon wieder Datenklau bei TCS-Camping-Dienstleister"))
        self.assertTrue(ev.announces_another("Swica: nouvelle cyberattaque"))
        self.assertFalse(ev.announces_another("Galaxus: fuite de données moins importante qu'initialement estimée"))

    def test_separate_starts_a_new_incident(self):
        """Within 90 days: one incident, unless a correction says it is another attack; later articles follow it."""
        def grouped(separate):
            items = [item("a", "TCS Camping gehackt", "2026-10-26T08:00:00Z"),
                     item("b", "Schon wieder Datenklau bei TCS", "2026-12-21T15:00:00Z"),
                     item("c", "TCS informiert Kunden", "2026-12-22T08:00:00Z")]
            if separate:
                items[1]["separate"] = True
            answers = {i["id"]: {"category": "incident", "format": "article", "victims": ["TCS"]} for i in items}
            ev.build_events(items, answers, ev.Registry())
            return [i["cluster"] for i in items]
        self.assertEqual(grouped(False), ["a", "a", "a"])
        self.assertEqual(grouped(True), ["a", "b", "b"])


class HeadlineName(unittest.TestCase):
    """The organisation before the colon of a headline wins over a supplier read in the teaser."""
    def clusters(self, title):
        items = [item("a", "Hacker melden Mega-Angriff auf Galaxus", "2026-12-17T08:00:00Z"), item("b", title, "2026-12-21T14:00:00Z")]
        answers = {"a": {"category": "incident", "format": "article", "victims": ["Galaxus"]},
                   "b": {"category": "incident", "format": "article", "victims": ["Bolttech"]}}
        ev.build_events(items, answers, ev.Registry())
        return [i["cluster"] for i in items]

    def test_joined_only_when_it_leads(self):
        self.assertEqual(self.clusters("Galaxus: Hacker erbeuten weniger Kundendaten als angenommen"), ["a", "a"])
        for title in ("Nach Galaxus: Hacker greifen Versicherer an", "Bolttech: Angriff wie bei Galaxus",
                      "Weiterer Angriff nach dem Fall Galaxus", "Migros: Kunden gewarnt"):
            self.assertEqual(self.clusters(title), ["a", "b"], title)


class KnownSeats(unittest.TestCase):
    def test_seat_by_hand_fills_a_gap_only(self):
        entities = {"tcs": {"name": "TCS", "aliases": ["Touring Club Schweiz"]}, "tl": {"name": "tl"}}
        items = [{"category": "incident", "ai_target": "TCS"}, {"category": "incident", "ai_target": "Touring Club Schweiz"},
                 {"category": "incident", "ai_target": "TCS", "ai_place": "Solothurn"}, {"category": "incident", "ai_target": "tl"},
                 {"category": "advisory", "ai_target": "TCS"}]
        ev.known_seats(items, {"TCS": "Vernier"}, entities)
        self.assertEqual([i.get("ai_seat") for i in items], ["Vernier", "Vernier", "Vernier", None, None])

    def test_a_seat_checked_by_hand_wins_over_the_model(self):
        """Visilab, 23.12.2026: the model gave Dietikon on two of its five articles; it is based in Meyrin."""
        def item(**more):
            return {"category": "incident", "ai_target": "Visilab", "ai_place": "", "ai_seat": "Dietikon", **more}
        items = [item(), item(ai_seat=""), item(ai_place="Sion"), item(read={"ai_seat": ""}, ai_seat="Lugano"), item(ai_target="Rolex"),
                 item(ai_target="Migros Vaud", ai_seat="Ecublens (VD)"), item(ai_target="Migros Vaud", ai_seat=""),
                 item(ai_target="Migros Vaud", ai_seat="", ai_place="Yverdon")]
        ev.known_seats(items, {"Visilab": "Meyrin", "Migros": "Zürich"})
        self.assertEqual([i["ai_seat"] for i in items],
                         ["Meyrin", "Meyrin", "Meyrin", "Lugano", "Dietikon", "Ecublens (VD)", "Zürich", ""])

    def test_what_is_taken_out_leaves_nothing(self):
        """A correction or a seat removed from its list: the article is again as the model read it (23.12.2026: the value
        set by hand stayed for good, and a head office given by hand did nothing when the model had read a place)."""
        read = {"link": "https://e.ch/1", "category": "incident", "ai_target": "Muster", "ai_place": "Sion", "ai_seat": "Olten"}
        for fix in ({"organisation": "Andere"}, {"seat": "Bern"}, {"place": "Bern"}, {"separate": True}, {"same_as": "https://e.ch/2"}):
            item = dict(read)
            for _ in range(2):  # two runs with it, then one without
                as_read(item)
                collect.apply_corrections([item], {"items": {read["link"]: fix}})
                ev.known_seats([item], {"Muster": "Zug"})
            if "seat" in fix:
                self.assertEqual((item["ai_place"], item["ai_seat"]), ("", "Bern"))
            as_read(item)
            self.assertEqual(item, read, fix)

    def test_every_seat_is_a_known_municipality_and_no_place_word_is_an_organisation(self):
        """One list of head offices (entities.json); places.json holds places only. "Coop" in it had put Interdiscount in Basel."""
        load = lambda f: json.loads((ROOT / f).read_text(encoding="utf-8"))
        seats, index = load("collector/entities.json")["seats"], commune_index(load("collector/communes.json"))
        self.assertEqual([n for n, seat in seats.items() if fold(seat) not in index], [])
        words = {fold(w.rstrip("*")) for p in load("site/data/places.json")["places"] for w in p["words"]}
        self.assertEqual([n for n in seats if fold(n) in words], [])


class Municipalities(unittest.TestCase):
    def test_a_name_that_only_holds_a_word_of_the_map(self):
        load = lambda f: json.loads((ROOT / f).read_text(encoding="utf-8"))
        cfg, communes = load("site/data/places.json"), load("collector/communes.json")
        for name, never in (("Le Vaud", "Lausanne"), ("Port-Valais", "Sion"), ("Biel-Benken", "Biel"), ("Roche", "Basel")):
            item = {"title": "", "places": [], "ai_place": name}
            ai_places([item], cfg, place_patterns(cfg), communes)
            self.assertTrue(item["places"] and never not in item["places"], (name, item["places"]))
        # In its own canton, or next to the border; and each canton is found, by all its names (29.12.2026).
        for name, there in (("Obergerlafingen", "Solothurn"), ("Olten", "Olten"), ("Herisau", "Herisau"), ("Allschwil", "Basel"),
                            ("Jegenstorf", "Burgdorf"), ("Visp", "Brig"), *((n, None) for c in communes["cantons"] for n in c[4])):
            item = {"title": "", "places": [], "ai_place": name}
            ai_places([item], cfg, place_patterns(cfg), communes)
            self.assertTrue(item["places"] and there in (None, *item["places"]), (name, item["places"]))
        self.assertEqual([r[0] for r in communes["communes"] if r[0].startswith("Comunanza")], [])  # shared land: it hid Lugano


class Authorities(unittest.TestCase):
    def test_a_town_hit_is_one_incident(self):
        """Its name without "Ville de" was a place, too vague to tie two articles: one incident per outlet."""
        def stories(*names):
            items = [{"id": f"a{n}", "title": title, "link": f"https://e.ch/{n}", "source": f"s{n}", "kind": "press", "swiss": True,
                      "published": f"2026-12-20T0{n}:00:00Z", "category": "incident", "ai_target": name, "places": []}
                     for n, (name, title) in enumerate(names)]
            registry = ev.group(items, frozenset({"lausanne", "zurich", "bern"}))
            self.assertEqual(check_stories(items, frozenset({"lausanne", "zurich", "bern"}), registry), [])
            return len({i["cluster"] for i in items})
        self.assertEqual(stories(("Ville de Lausanne", "La Ville de Lausanne victime d'une cyberattaque"),
                                 ("Ville de Lausanne", "Des pirates paralysent les services communaux"),
                                 ("Stadt Lausanne", "Hackerangriff legt Stadtverwaltung lahm")), 1)
        # "Losanna" alone (tio.ch, 28.12.2026) is the town's name in Italian: joined by the model's answer, not a new organisation.
        items = [{"id": f"i{n}", "title": title, "link": f"https://e.ch/i{n}", "source": f"s{n}", "kind": "press", "swiss": True,
                  "published": f"2026-12-28T1{n}:00:00Z", "category": "incident", "ai_target": name, "ai_same": same, "places": []}
                 for n, (name, title, same) in enumerate((("Ville de Lausanne", "Des hackers piratent et menacent Lausanne", ""),
                                                          ("Losanna", "Gli hacker se la prendono anche con Losanna", "i0")))]
        ev.group(items, frozenset({"lausanne", "zurich", "bern"}))
        self.assertEqual(len({i["cluster"] for i in items}), 1)
        self.assertEqual(stories(("Kanton Bern", "Kanton Bern gehackt"), ("canton de Berne", "Vol de données à l'État")), 1)
        self.assertEqual(stories(("Zurich", "Zurich victime d'un vol de données"), ("Stadt Zürich", "Stadt Zürich gehackt"),
                                 ("Universität Zürich", "Datenleck an der Uni")), 3)

    def test_the_same_name_with_another_ending(self):
        """"Mobiliare" at tio.ch (30.12.2026): the model said "same" as Mobiliar, and it was refused for want of a word in common."""
        def stories(first, second, same):
            items = [{"id": f"i{n}", "title": f"{name}: 700'000", "link": f"https://e.ch/i{n}", "source": f"s{n}", "kind": "press", "swiss": True,
                      "published": f"2026-12-30T1{n}:00:00Z", "category": "incident", "ai_target": name, "ai_same": link, "places": []}
                     for n, (name, link) in enumerate(((first, ""), (second, same)))]
            ev.group(items)
            return len({i["cluster"] for i in items})
        self.assertEqual(stories("Mobiliar", "Mobiliare", "i0"), 1)
        self.assertEqual(stories("Mobiliar", "Mobiliare", ""), 2)  # the spelling alone joins nothing
        self.assertEqual(stories("Ikea Schweiz", "Vaudoise Assurances", "i0"), 2)
        self.assertEqual(stories("Interdiscount", "Interhome", "i0"), 2)

    def test_joined_by_hand_to_an_expired_article(self):
        items = [{"id": f"b{n}", "title": title, "link": f"https://e.ch/b{n}", "source": f"s{n}", "kind": "press", "swiss": True,
                  "published": f"2026-12-2{n}T00:00:00Z", "category": "incident", "ai_target": name, "places": [],
                  "same_as": "https://e.ch/gone"} for n, (name, title) in enumerate((("Alpha", "Alpha piratée"), ("Beta", "Beta gehackt")))]
        ev.group(items)
        self.assertEqual(len({i["cluster"] for i in items}), 1)


class Grouping(unittest.TestCase):
    def run_events(self, items, answers, ambiguous=frozenset({"zurich"})):
        reg = ev.Registry(ambiguous=ambiguous)
        events = ev.build_events(items, answers, reg)
        return events, reg

    def test_names_in_any_order_one_incident(self):
        """'tl' read before 'Transports publics lausannois': one incident once the alias is confirmed
        (entities.json); the model's "same" alone does not merge names with no word in common: listed instead."""
        def items_():
            return [item("a", "Les transports publics lausannois victimes", "2026-12-16T08:00:00Z"),
                    item("b", "Une cyberattaque perturbe l'informatique des tl", "2026-12-16T09:00:00Z"),
                    item("c", "Cyberattaque au tl: des données volées", "2026-12-18T09:00:00Z")]
        answers = {"a": {"category": "incident", "victims": ["Les transports publics lausannois"]},
                   "b": {"category": "incident", "victims": ["tl"]},
                   "c": {"category": "incident", "victims": ["tl"], "same": "a"}}
        reg = ev.Registry()
        events = ev.build_events(items_(), answers, reg)
        self.assertEqual(len(events), 2)
        self.assertEqual([(p["name"], p["same_as"]) for p in reg.pending], [("tl", "Les transports publics lausannois")])
        confirmed = ev.Registry({"tl": {"name": "Transports publics lausannois",
                                        "aliases": ["tl", "Les transports publics lausannois"]}})
        self.assertEqual(len(ev.build_events(items_(), answers, confirmed)), 1)

    def test_a_name_in_a_headline_is_written_as_a_name(self):
        """31.12.2026: "combien de temps" put an article on Assura under the incident of the newspaper Le Temps."""
        reg = ev.Registry({"le-temps": {"name": "Le Temps"}, "tl": {"name": "Transports publics lausannois", "aliases": ["les tl"]}})
        for title, named in (("Assura ne dit pas combien de temps cela va durer", set()),
                             ("Des pirates informatiques s’en prennent au Temps", {"le-temps"}), ("LE TEMPS PIRATÉ", {"le-temps"}),
                             ("Une cyberattaque perturbe l'informatique des tl", {"tl"})):
            self.assertEqual(reg.named_in(title), named, title)

    def test_wrong_same_never_merges_organisations(self):
        """20.12.2026 test: one wrong "same" put Feldschlösschen inside the tl."""
        items = [item("a", "Cyberangriff trifft Lausanner Verkehrsbetriebe", "2026-12-16T08:00:00Z"),
                 item("b", "Hacker erbeuten Daten von 4850 Feldschlösschen-Geschäftskunden", "2026-12-16T09:00:00Z"),
                 item("c", "Feldschlösschen: Daten abgeflossen", "2026-12-17T09:00:00Z")]
        answers = {"a": {"category": "incident", "victims": ["Lausanner Verkehrsbetriebe"]},
                   "b": {"category": "incident", "victims": ["Feldschlösschen"], "same": "a"},
                   "c": {"category": "incident", "victims": ["Feldschlösschen"]}}
        events, _ = self.run_events(items, answers)
        self.assertEqual(len(events), 2)
        self.assertEqual(items[1]["events"], items[2]["events"])

    def test_same_by_hand_merges(self):
        items = [item("a", "Cyberangriff auf Pensionskasse des Bundes", "2026-10-08T08:00:00Z"),
                 item("b", "Publica: externe Untersuchung", "2026-11-19T08:00:00Z")]
        answers = {"a": {"category": "incident", "victims": ["Pensionskasse des Bundes"]},
                   "b": {"category": "incident", "victims": ["Publica"], "same": "a", "hand": True}}
        events, _ = self.run_events(items, answers)
        self.assertEqual(len(events), 1)

    def test_different_organisations_never_one(self):
        items = [item("a", "Swica à son tour victime", "2026-12-14T08:00:00Z"),
                 item("b", "Le Zoo de Zurich victime à son tour", "2026-12-17T08:00:00Z"),
                 item("c", "Stadt Zürich: Cyberangriff", "2026-12-17T09:00:00Z")]
        answers = {"a": {"category": "incident", "victims": ["Swica"]},
                   "b": {"category": "incident", "victims": ["Zoo de Zurich"]},
                   "c": {"category": "incident", "victims": ["Stadt Zürich"]}}
        events, _ = self.run_events(items, answers)
        self.assertEqual(len({frozenset(i["events"]) for i in items}), 3)

    def test_roundup_joins_all_and_creates_unknown(self):
        """A roundup belongs to each incident it names, leads none, and names one known nowhere else (Omega)."""
        items = [item("a", "Axpo victime d'une cyberattaque", "2026-12-16T08:00:00Z"),
                 item("b", "Swica meldet Cybervorfall", "2026-12-14T08:00:00Z"),
                 item("r", "En bref: Omega, Axpo, Swica… nouvelle série noire", "2026-12-17T08:00:00Z")]
        answers = {"a": {"category": "incident", "victims": ["Axpo"]}, "b": {"category": "incident", "victims": ["Swica"]},
                   "r": {"category": "incident", "format": "roundup", "victims": ["Omega", "Axpo", "Swica"]}}
        events, reg = self.run_events(items, answers)
        r = next(i for i in items if i["id"] == "r")
        self.assertEqual(len(r["events"]), 3)
        self.assertEqual(r["cluster"], "r")  # leads none
        self.assertIn("omega", reg.entities)

    def test_follow_up_window(self):
        items = [item("a", "Abacus von Hackerangriff betroffen", "2026-01-01T08:00:00Z"),
                 item("b", "Abacus schliesst Untersuchung", "2026-03-01T08:00:00Z"),
                 item("c", "Erneut Cyberangriff auf Abacus", "2026-08-01T08:00:00Z")]
        answers = {k: {"category": "incident", "victims": ["Abacus"]} for k in "abc"}
        events, _ = self.run_events(items, answers)
        self.assertEqual(len(events), 2)

    def test_advisory_joins_the_incident_named_in_teaser(self):
        items = [item("a", "Cyberangriff auf Gastro-Reservationssystem Aleno", "2026-12-17T08:00:00Z"),
                 item("w", "GastroSuisse appelle les restaurants à la vigilance", "2026-12-18T08:00:00Z")]
        answers = {"a": {"category": "incident", "victims": ["Aleno"]},
                   "w": {"category": "advisory", "victims": ["Aleno"]}}
        self.run_events(items, answers)
        self.assertEqual(items[0]["events"], items[1]["events"])

    def test_not_swiss_makes_no_event(self):
        items = [item("a", "Ryanair hit by data leak", "2026-12-12T08:00:00Z", swiss=False)]
        events, _ = self.run_events(items, {"a": {"category": "incident", "victims": ["Ryanair"]}})
        self.assertEqual(events, {})


class Recaps(unittest.TestCase):
    def test_recaps_of_the_gold_set(self):
        """The 5 recaps of 7-20.12.2026 (roundups, overviews, a ticker) found by their headline; the only
        headlines taken for one wrongly are lists of words that are not Swiss ("Winter, Cyberangriffe, Krieg")."""
        import json
        root = Path(__file__).resolve().parent.parent
        gold = json.loads((root / "tests" / "gold.json").read_text(encoding="utf-8"))["items"]
        found = {k: ev.title_format(ev.clean_title(g["title"], "")) != "article" for k, g in gold.items()}
        expected = {k for k, g in gold.items() if g["format"] != "article"}
        self.assertEqual(len(expected), 5)
        self.assertTrue(expected <= {k for k, f in found.items() if f})
        wrong = {k for k, f in found.items() if f} - expected
        self.assertTrue(all(gold[k]["swiss"] != "yes" for k in wrong), [gold[k]["title"] for k in wrong])


class RecapLabel(unittest.TestCase):
    def test_label(self):
        reg = ev.Registry({"axpo": {"name": "Axpo"}, "swica": {"name": "Swica"}, "nestle": {"name": "Nestlé"},
                           "bedag": {"name": "Bedag"}})
        for title in ("En bref: Omega, Axpo, Swica… nouvelle série noire sur le front cyber suisse",
                      "Der Überblick: Diese Firmen wurden von Hackern angegriffen",
                      "Die grosse Hacker-Übersicht für die Schweiz",
                      "Datendiebstahl bei Uni Basel +++ Galaxus bestätigt Cyberangriff",
                      "Nestlé, Bedag, Helsana, Manor: la Suisse face à une déferlante"):
            self.assertTrue(ev.is_recap(title, reg), title)
        for title in ("Winter, Cyberangriffe, Krieg: Bist du für den Ernstfall gerüstet?",
                      "Hiver, cyberattaques, guerre: êtes-vous prêt en cas de crise?",
                      "Hacking-Welle trifft Tausende Hotels: Das musst du jetzt wissen",
                      "Rolex, dernière victime en date de la vague de cyberattaques"):
            self.assertFalse(ev.is_recap(title, reg), title)


class ArticleOnTwoIncidents(unittest.TestCase):
    """20 minutes, 22.12.2026: "Au tour d'Ikea et de Vaudoise Assurances d'être piratés" put Ikea in Lausanne."""

    def article(self, i, title, org, when, places, lang="fr"):
        return {"id": i, "link": f"https://e.ch/{i}", "title": title, "source": "t", "lang": lang, "kind": "press", "swiss": True,
                "category": "incident", "ai_target": org, "published": f"2026-12-{when}:00:00Z", "places": places}

    def both(self, when, org="Ikea"):
        return self.article("c", "Au tour d'Ikea et de Vaudoise Assurances d'être piratés", org, when, ["Lausanne"])

    def group(self, *more):
        items = [self.article("a", "Massive Cyberattacke trifft Ikea", "Ikea", "22T14", ["Baden"], "de"),
                 self.article("b", "La Vaudoise Assurances piratée", "Vaudoise Assurances", "22T15", ["Lausanne"]), *more]
        ev.group(items)
        return {i["id"]: i for i in items}

    def test_it_gives_no_place_and_no_headline(self):
        from outputs import lead_item
        for org, cluster in (("Ikea", "a"), ("Vaudoise Assurances", "b")):
            with self.subTest(org):
                items = self.group(self.both("22T17", org))
                self.assertTrue(items["c"]["recap"])
                self.assertEqual((items["c"]["cluster"], items["c"]["places"]), (cluster, []))
                self.assertEqual({i["cluster"] for i in items.values()}, {"a", "b"})
                story = [i for i in items.values() if i["cluster"] == cluster]
                self.assertEqual(lead_item(story)["id"], cluster)  # a German headline before a French recap

    def test_first_to_report_it_keeps_the_date(self):
        from stories import story_starts
        items = self.group(self.both("21T20"))
        self.assertEqual(story_starts(list(items.values()))[items["a"]["cluster"]], "2026-12-21T20:00:00Z")

    def test_alone_it_keeps_its_place(self):
        items = [self.both("22T17"), self.article("b", "La Vaudoise Assurances piratée", "Vaudoise Assurances", "22T15", ["Lausanne"])]
        items[0]["title"] = "Ikea +++ Vaudoise Assurances"
        items[0]["ai_target"] = "Ikea"
        ev.group(items[:1])
        self.assertEqual(items[0]["places"], ["Lausanne"])

    def test_one_incident_that_cites_another(self):
        for title in ("Après Rolex, Ikea victime d'une cyberattaque", "Nach Rolex und Vaudoise Assurances: auch Ikea gehackt",
                      "Ikea gehackt – Verbindung zu Rolex unklar"):
            with self.subTest(title):
                items = self.group(self.article("r", "Rolex piratée", "Rolex", "20T10", ["Geneva"]),
                                   self.article("c", title, "Ikea", "22T17", []))
                self.assertNotIn("recap", items["c"])
                self.assertEqual(items["c"]["cluster"], "a")

    def test_a_ticker_older_than_both_joins_neither_into_one(self):
        items = self.group(self.article("0", "Datenleck bei Ikea +++ Hackerangriff auf Vaudoise Assurances", "Ikea", "20T10", [], "de"))
        self.assertNotEqual(items["a"]["cluster"], items["b"]["cluster"])


class TickerPlaces(unittest.TestCase):
    def test_ticker_gives_no_place(self):
        import collect
        cfg = {"places": [{"name": "Basel", "lon": 7.6, "lat": 47.6, "words": ["basel"]},
                          {"name": "Zurich", "lon": 8.5, "lat": 47.4, "words": ["zurich", "galaxus"]}]}
        title = "Cyberangriffe und Datenlecks – Datendiebstahl bei Uni Basel +++ Galaxus bestätigt Cyberangriff"
        self.assertEqual(collect.headline_places(title, collect.place_patterns(cfg)), [])
        item = {"title": title, "places": [], "ai_place": "Basel"}
        collect.ai_places([item], cfg, collect.place_patterns(cfg), {})
        self.assertEqual(item["places"], [])


class Files(unittest.TestCase):
    def test_no_duplicate_keys(self):
        """A key twice in a JSON object: the second silently wins (20.12.2026: a correction lost its category)."""
        import json

        def refuse(pairs):
            keys = [k for k, _ in pairs]
            dup = {k for k in keys if keys.count(k) > 1}
            self.assertFalse(dup, f"duplicate keys: {dup}")
            return dict(pairs)
        root = Path(__file__).resolve().parent.parent / "collector"
        for name in ("corrections.json", "entities.json", "sources.json", "keywords.json"):
            json.loads((root / name).read_text(encoding="utf-8"), object_pairs_hook=refuse)


if __name__ == "__main__":
    unittest.main()


class OfcsPage(unittest.TestCase):
    """The OFCS alerts page (collector/pages.py), on a copy of its structure of 20.12.2026."""
    URL = "https://www.bacs.admin.ch/fr/incidents-actuels"

    def page(self):
        return (Path(__file__).resolve().parent / "fixtures" / "ofcs_alerts_fr.html").read_bytes()

    def test_cards(self):
        import pages
        entries = pages.parse_ofcs_cards(self.page(), self.URL)
        self.assertEqual(len(entries), 4)
        first = entries[0]
        self.assertTrue(first["title"].startswith("Java4Shell : faille critique dans Java"))
        self.assertEqual(first["link"], "https://www.bacs.admin.ch/fr/warnung-java-2-fr")
        self.assertEqual(first["date"], "2026-11-18")
        self.assertIn("d'exécuter du code & plus", first["summary"])
        self.assertEqual([e["date"] for e in entries], ["2026-11-18", "2026-11-17", "2026-04-06", "2026-08-01"])

    def test_layout_changed(self):
        import pages
        from common import FeedError
        with self.assertRaises(FeedError):
            pages.parse_ofcs_cards(b"<html><body><h1>Nouveau site</h1></body></html>", self.URL)

    def test_dates(self):
        import pages
        self.assertEqual(pages.card_date("18. November 2026"), "2026-11-18")
        self.assertEqual(pages.card_date("3 dicembre 2026"), "2026-12-03")
        self.assertIsNone(pages.card_date("Mehr erfahren"))

    def test_collected_as_a_source(self):
        """Read like a feed: official, Swiss, every alert kept (scope security), the teaser for the AI."""
        import datetime as dt
        import json
        import collect
        root = Path(__file__).resolve().parent.parent
        source = next(s for s in json.loads((root / "collector" / "sources.json").read_text("utf-8"))["feeds"]
                      if s["id"] == "ofcs")
        rules = collect.Rules(json.loads((root / "collector" / "keywords.json").read_text("utf-8")))
        now = dt.datetime(2026, 12, 20, 12, tzinfo=dt.timezone.utc)
        items, health = collect.collect_feed(source, rules, now, fetcher=lambda url: self.page())
        self.assertTrue(health["ok"])
        # 6 April and 1 August are older than the 120 days kept.
        self.assertEqual(len(items), 2)
        self.assertTrue(all(i["swiss"] and i["source_name"] == "OFCS" and i["kind"] == "official" for i in items))
        self.assertTrue(items[0]["teaser"])


class OfficialNotices(unittest.TestCase):
    def test_two_notices_of_one_official_source_stay_apart(self):
        import collect
        base = {"source": "ofcs", "kind": "official", "category": "advisory", "swiss": True}
        items = [{**base, "id": "a", "title": "Hameçonnage au nom de l’Administration fédérale des contributions (AFC)",
                  "published": "2026-11-09T00:00:00Z"},
                 {**base, "id": "b", "title": "Hameçonnage au nom du registre de commerce (OFRC)",
                  "published": "2026-11-09T01:00:00Z"},
                 {**base, "id": "c", "title": "Java4Shell : faille critique dans Java", "published": "2026-11-18T00:00:00Z"},
                 {**base, "id": "d", "title": "Mises à jour de sécurité pour Java annoncées", "published": "2026-11-17T00:00:00Z"}]
        items.sort(key=lambda i: i["published"])
        collect.assign_clusters(items)
        self.assertEqual(len({i["cluster"] for i in items}), 4)


class SecondQuestion(unittest.TestCase):
    def test_fills_only_empty_fields_and_written_names(self):
        import json
        import os
        import ai
        import collect
        from unittest import mock
        env = mock.patch.dict(os.environ, {"CLOUDFLARE_ACCOUNT_ID": "x", "CF_AIG_TOKEN": "y"})
        env.start()
        self.addCleanup(env.stop)
        items = [
            {"id": "a", "title": "Cyberattackers steal data of Swiss canton civil servants", "category": "incident",
             "swiss": True, "places": [], "published": "2026-12-20T10:00:00Z", "source": "swissinfo",
             "link": "https://www.swissinfo.ch/eng/various/cyberattack-data-on-valais-civil-servants-stolen/1"},
            {"id": "b", "title": "Sonne, Schnee und Cybercrime", "category": "incident", "swiss": True, "places": [],
             "published": "2026-12-19T10:00:00Z", "source": "blick-de", "link": "https://www.blick.ch/x/feratel-1"},
            {"id": "c", "title": "Axpo victime d'une cyberattaque", "category": "incident", "swiss": True,
             "places": ["Baden"], "ai_target": "Axpo", "published": "2026-12-16T10:00:00Z", "source": "lfm",
             "link": "https://www.lfm.ch/axpo"},
        ]

        def poster(url, token, payload):
            answers = [{"i": 0, "org": "Canton of Geneva", "place": "Valais", "swiss": "yes", "same": "K0"},
                       {"i": 1, "org": "Feratel", "place": None, "swiss": "no", "same": None}]
            return {"choices": [{"message": {"content": json.dumps({"items": answers})}}]}
        status = ai.second(items, {"b": "Die Buchungsplattform von Feratel wurde gehackt."},
                           {"blick-de": {"pages": True}}, [("FMEP", "lfm1")], collect.in_title,
                           lead=lambda link: "", poster=poster)
        a, b, c = items
        self.assertEqual(a.get("ai_target"), None)  # "Canton of Geneva" is written nowhere: dropped
        self.assertEqual(a["ai_place"], "Valais")  # written in the address
        self.assertEqual(a["ai_same"], "lfm1")
        self.assertEqual(b["ai_target"], "Feratel")  # written in the teaser
        self.assertNotIn("ai2", c)  # named and placed: not asked
        self.assertEqual(status["asked"], 2)
        # Asked once: never again.
        self.assertEqual(ai.second(items, {}, {}, [], collect.in_title, poster=poster)["asked"], 0)


class GenericNames(unittest.TestCase):
    def test_generic(self):
        import ai
        for n in ("l'État", "l’État", "der Staat", "le canton", "the state", "Kanton", "Polizei"):
            self.assertTrue(ai.generic_org(n), n)
        for n in ("État du Valais", "Kanton Bern", "FMEP", "Stadt Biel", "Kantonspolizei Zürich"):
            self.assertFalse(ai.generic_org(n), n)


class SecondQuestionUnsure(unittest.TestCase):
    def test_unsure_incident_tied_to_a_swiss_one_becomes_swiss(self):
        import json
        import os
        from unittest import mock
        import ai
        import collect
        env = mock.patch.dict(os.environ, {"CLOUDFLARE_ACCOUNT_ID": "x", "CF_AIG_TOKEN": "y"})
        env.start()
        self.addCleanup(env.stop)
        items = [{"id": "d", "title": "Hacker stehlen tausende Daten von Polizisten und Richtern", "category": "incident",
                  "swiss": False, "ai_swiss": "unsure", "places": [], "published": "2026-12-20T14:00:00Z",
                  "source": "20min-de", "link": "https://www.20min.ch/story/cyberangriff-im-wallis-1"},
                 {"id": "e", "title": "Ryanair hit by data leak", "category": "incident", "swiss": False,
                  "ai_swiss": "no", "places": [], "published": "2026-12-20T14:00:00Z", "source": "thelocal",
                  "link": "https://x/ryanair"}]

        def poster(url, token, payload):
            return {"choices": [{"message": {"content": json.dumps(
                {"items": [{"i": 0, "org": None, "place": "Wallis", "swiss": "yes", "same": "K0"}]})}}]}
        status = ai.second(items, {}, {}, [("FMEP", "lfm1")], collect.in_title, poster=poster)
        self.assertEqual(status["asked"], 1)  # the foreign one ("no") is not asked
        self.assertTrue(items[0]["swiss"])
        self.assertEqual(items[0]["ai_same"], "lfm1")
        self.assertNotIn("ai2", items[1])


class SecondQuestionSwissAddress(unittest.TestCase):
    def test_foreign_answer_with_a_swiss_address_is_asked(self):
        import json
        import os
        from unittest import mock
        import ai
        import collect
        env = mock.patch.dict(os.environ, {"CLOUDFLARE_ACCOUNT_ID": "x", "CF_AIG_TOKEN": "y"})
        env.start()
        self.addCleanup(env.stop)
        items = [{"id": "d", "title": "Hacker stehlen tausende Daten von Polizisten und Richtern", "category": "incident",
                  "swiss": False, "ai_swiss": "no", "places": [], "published": "2026-12-20T14:00:00Z",
                  "source": "20min-de", "link": "https://www.20min.ch/story/cyberangriff-im-wallis-hacker-1"},
                 {"id": "e", "title": "Ryanair hit by data leak", "category": "incident", "swiss": False,
                  "ai_swiss": "no", "places": [], "published": "2026-12-20T14:00:00Z", "source": "thelocal",
                  "link": "https://x/ryanair-data-leak"}]
        swiss_url = lambda link: "wallis" in ai.url_words(link)

        def poster(url, token, payload):
            return {"choices": [{"message": {"content": json.dumps(
                {"items": [{"i": 0, "org": None, "place": "Wallis", "swiss": "yes", "same": "K0"}]})}}]}
        status = ai.second(items, {}, {}, [("FMEP", "lfm1")], collect.in_title, poster=poster, swiss_url=swiss_url)
        self.assertEqual(status["asked"], 1)
        self.assertTrue(items[0]["swiss"])
        self.assertEqual(items[0]["ai_same"], "lfm1")
        self.assertNotIn("ai2", items[1])

    def test_foreign_answer_not_tied_stays_foreign(self):
        import json
        import os
        from unittest import mock
        import ai
        import collect
        env = mock.patch.dict(os.environ, {"CLOUDFLARE_ACCOUNT_ID": "x", "CF_AIG_TOKEN": "y"})
        env.start()
        self.addCleanup(env.stop)
        items = [{"id": "d", "title": "Hacker greifen Spital an", "category": "incident", "swiss": False,
                  "ai_swiss": "no", "places": [], "published": "2026-12-20T14:00:00Z", "source": "20min-de",
                  "link": "https://www.20min.ch/story/schweiz-spital-1"}]

        def poster(url, token, payload):
            return {"choices": [{"message": {"content": json.dumps(
                {"items": [{"i": 0, "org": None, "place": None, "swiss": "yes", "same": None}]})}}]}
        ai.second(items, {}, {}, [("FMEP", "lfm1")], collect.in_title, poster=poster, swiss_url=lambda l: True)
        self.assertFalse(items[0]["swiss"])  # its own "yes" is not used


class GatewayHealth(unittest.TestCase):
    def setUp(self):
        import ai
        self.ai = ai
        self.calls = ai.calls
        self.addCleanup(setattr, ai, "calls", self.calls)

    def test_article_read_before_a_new_incident_is_shown(self):
        """30.12.2026: Viseca switched a web service off as a precaution, listed as an attack."""
        import ai
        os.environ.update(CLOUDFLARE_ACCOUNT_ID="a", CF_AIG_TOKEN="t")
        self.addCleanup(lambda: [os.environ.pop(k, None) for k in ("CLOUDFLARE_ACCOUNT_ID", "CF_AIG_TOKEN")])

        def article(n, **more):
            return {"id": n, "title": f"Headline {n}", "link": f"https://e.ch/{n}", "source": "w", "category": "incident",
                    "ai_category": "incident", "swiss": True, "published": f"2026-12-30T1{n}:00:00Z", "first_seen": "2026-12-30T16:00:00Z", **more}
        items = [article("0"), article("1"), article("2"), article("3", ai_same="x"), article("4", corrected=True),
                 article("5", source="srf"), article("6", first_seen="2026-12-28T10:00:00Z"), article("7"),
                 {**article("8"), "title": "Swica meldet Cybervorfall 8"}]
        texts = {"0": "Es liegt kein konkreter Sicherheitsvorfall vor, die Massnahme ist präventiv.", "1": "Unbekannte haben Daten gestohlen.",
                 "2": "Der Dienst ist nicht erreichbar.", "7": "", "8": "Der Dienst ist nicht erreichbar."}
        asked = []

        def poster(url, token, payload):
            lines = [json.loads(line.split(". ", 1)[1]) for line in payload["messages"][1]["content"].splitlines()]
            asked.extend(x["headline"][-1] for x in lines)
            say = {"0": ("no", "kein konkreter Sicherheitsvorfall vor"), "1": ("yes", None),
                   "2": ("no", "Es gab keinen Angriff auf uns"), "8": ("unsure", None)}  # words the article does not have: only a doubt
            return {"choices": [{"message": {"content": json.dumps({"items": [
                {"i": n, "attack": say[x["headline"][-1]][0], "words": say[x["headline"][-1]][1]} for n, x in enumerate(lines)]})}}]}
        ask = lambda: ai.confirm(items, {"w": {"pages": True}, "srf": {}}, "2026-12-29T16:00:00Z", lambda link: texts[link[-1]],
                                 lambda title: "Cybervorfall" in title, poster)
        self.assertEqual(ask(), {"asked": 4, "refused": 2, "error": None})
        self.assertEqual(sorted(asked), ["0", "1", "2", "8"])
        self.assertEqual([i["category"] for i in items], ["other", "incident", "other"] + ["incident"] * 6)  # "2" names no attack, nor does its article
        self.assertEqual([i.get("ai_attack") for i in items], ["no", "yes", "unsure", None, None, None, None, "", "unsure"])
        self.assertEqual(ask()["asked"], 0)  # once each

    def test_headline_that_names_an_attack(self):
        """31.12.2026, asked of the model on 84 articles: the first four were real and "unsure" at least once."""
        rules = collect.Rules(json.loads((Path(__file__).resolve().parent.parent / "collector" / "keywords.json").read_text("utf-8")))
        for title, named in (("Swica meldet Cybervorfall", True), ("Hacker stehlen über eine Million Daten bei Datasport", True),
                             ("Cyberangriff auf Visilab: Möglicherweise Gesundheitsdaten gestohlen", True),
                             ("Unbefugte Zugriffe bei Immobilienportal Properstar – Namen und Passwörter betroffen", True),
                             ("Assura invoque la cybersécurité, mais ne dit pas combien de temps cela va durer", False)):
            self.assertEqual(rules.names_attack(title), named, title)

    def test_second_question_429_is_blocked_and_reported(self):
        import datetime as dt
        import collect
        now = dt.datetime(2026, 12, 20, 18, 0, tzinfo=dt.timezone.utc)
        status = {"ok": True, "error": None, "second": {"error": "HTTP 429 Spending limit exceeded"}}
        g = collect.gateway_health(status, None, now, probe=lambda: self.fail("no probe needed"))
        self.assertIs(g["ok"], False)
        problems = collect.health_problems({"ai": {**status, "gateway": g}}, None, now)
        self.assertTrue(any("spend limit" in p for p in problems), problems)

    def test_quiet_run_probes_once_a_day(self):
        import datetime as dt
        import collect
        self.ai.calls = 0
        now = dt.datetime(2026, 12, 20, 18, 0, tzinfo=dt.timezone.utc)
        status = {"ok": True, "error": None, "second": {"error": None}}
        recent = {"ok": True, "error": None, "checked": "2026-12-20T08:00:00Z"}
        self.assertEqual(collect.gateway_health(status, recent, now, probe=lambda: self.fail("checked today")), recent)
        old = {"ok": True, "error": None, "checked": "2026-12-19T12:00:00Z"}
        g = collect.gateway_health(status, old, now, probe=lambda: {"ok": False, "error": "HTTP 429 Spending limit exceeded"})
        self.assertIs(g["ok"], False)
        blocked = {"ok": False, "error": "HTTP 429", "checked": "2026-12-20T17:30:00Z"}
        g = collect.gateway_health(status, blocked, now, probe=lambda: {"ok": True, "error": None})
        self.assertIs(g["ok"], True)  # a blocked gateway is checked again on the next run

    def test_run_that_called_the_model_needs_no_probe(self):
        import datetime as dt
        import collect
        self.ai.calls = 3
        now = dt.datetime(2026, 12, 20, 18, 0, tzinfo=dt.timezone.utc)
        g = collect.gateway_health({"ok": True, "error": None, "second": {"error": None}}, None, now,
                                   probe=lambda: self.fail("calls were made"))
        self.assertIs(g["ok"], True)


class WeekSummary(unittest.TestCase):
    """On a frozen copy of the items (tests/fixtures) at fixed times, never on the published data or the clock:
    the tests run before each collection, so a check on published data that went wrong would block the run
    that fixes it (21.12.2026: the bars missed the first, partial day after midnight and the site stayed
    stale for 4 hours). The same check runs on the real data after each collection (check_week), reported
    to healthchecks.io without stopping anything."""

    def test_bars_add_up_to_the_headline_at_any_hour(self):
        import datetime as dt
        import json
        import pathlib
        import outputs
        root = pathlib.Path(__file__).resolve().parent / "fixtures"
        items = json.loads((root / "week_items.json").read_text(encoding="utf-8"))
        places = json.loads((root / "week_places.json").read_text(encoding="utf-8"))
        newest = max(outputs.parse_iso(i["published"]) for i in items)
        midnight = newest.replace(hour=0, minute=0, second=0, microsecond=0)
        for hours in (0, 0.5, 6, 13, 23.99):
            with self.subTest(hours=hours):
                now = midnight + dt.timedelta(hours=hours)
                fig = outputs.period_figures(items, outputs.place_patterns(places), now, 7)
                week = outputs.week_summary(items, {"periods": {"7": fig}},
                                            places, now, lambda x: x, lambda y: y, 1)
                self.assertEqual(outputs.check_week(week), [])
                self.assertEqual(week["daily"][-1]["day"], now.date().isoformat())
                self.assertLessEqual(len(week["incidents"]), 4)

    def test_places_carry_the_start_of_their_latest_incident(self):
        # 21.12.2026: a late repeat (LFM on Rolex, two days on) made Geneva ping as new on the map.
        import json
        import pathlib
        import outputs
        root = pathlib.Path(__file__).resolve().parent / "fixtures"
        items = json.loads((root / "week_items.json").read_text(encoding="utf-8"))
        places = json.loads((root / "week_places.json").read_text(encoding="utf-8"))
        newest = max(outputs.parse_iso(i["published"]) for i in items)
        fig = outputs.period_figures(items, outputs.place_patterns(places), newest, 7)
        rows = [r for r in fig["places"] if r["incidents"]]
        self.assertTrue(rows)
        for r in rows:
            self.assertTrue(r["started"])
            self.assertLessEqual(r["started"], r["newest"])
        week = outputs.week_summary(items, {"periods": {"7": fig}}, places, newest, lambda x: x, lambda y: y, 1)
        self.assertTrue(all(p["started"] for p in week["places"]))

    def test_check_week_reports_bars_that_do_not_add_up(self):
        import outputs
        week = {"counts": {"incidents": 20}, "daily": [{"day": "2026-12-21", "incidents": 18}]}
        self.assertEqual(len(outputs.check_week(week)), 1)
        self.assertEqual(outputs.check_week(None), [])



class PlaceByHand(unittest.TestCase):
    def test_where_it_hit_is_a_place_not_a_head_office(self):
        import collect
        item = {"id": "f", "title": "Sonne, Schnee und Cybercrime", "link": "https://e.ch/f", "category": "incident",
                "swiss": True, "places": [], "ai_seat": "Innsbruck", "published": "2026-12-19T15:00:00Z"}
        fixed = collect.apply_corrections([item], {"items": {"https://e.ch/f": {"place": "Saanen"}}})[0]
        self.assertEqual(fixed["ai_place"], "Saanen")
        self.assertEqual(fixed["ai_seat"], "")
        communes = collect.load_json(collect.COLLECTOR / "communes.json", {})
        collect.ai_places([fixed], {"places": []}, [], communes)
        self.assertEqual(fixed["places"], ["Saanen"])
        self.assertNotIn("place_seat", fixed)  # shown as the place reported, not "(head office)"

    def test_form_choice_writes_place_and_clears_seat(self):
        import sys
        import pathlib
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))
        import apply_correction
        import collect
        items = [{"link": "https://e.ch/f", "title": "x", "cluster": "c1", "swiss": True}]
        communes = collect.load_json(collect.COLLECTOR / "communes.json", {})
        form = {"link": "https://e.ch/f", "what": "Wrong place: where the incident hit", "value": "Saanen", "note": "", "now": ""}
        link, fix = apply_correction.build(form, items, [], communes)
        self.assertEqual(fix, {"place": "Saanen", "seat": None})
        form["value"] = "Innsbruck"
        with self.assertRaises(apply_correction.Refused):
            apply_correction.build(form, items, [], communes)
