"""The event grouping (collector/events.py): python3 -m unittest tests.test_events"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collector"))
import events as ev  # noqa: E402


def item(i, title, when, source="x", swiss=True):
    return {"id": i, "title": title, "clean_title": ev.clean_title(title, source), "published": when, "swiss": swiss}


class Titles(unittest.TestCase):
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


class Grouping(unittest.TestCase):
    def run_events(self, items, answers, ambiguous=frozenset({"zurich"})):
        reg = ev.Registry(ambiguous=ambiguous)
        events = ev.build_events(items, answers, reg)
        return events, reg

    def test_names_in_any_order_one_incident(self):
        """'tl' read before the model ties it to 'Transports publics lausannois': still one incident."""
        items = [item("a", "Les transports publics lausannois victimes", "2026-12-16T08:00:00Z"),
                 item("b", "Une cyberattaque perturbe l'informatique des tl", "2026-12-16T09:00:00Z"),
                 item("c", "Cyberattaque au tl: des données volées", "2026-12-18T09:00:00Z")]
        answers = {"a": {"category": "incident", "victims": ["Les transports publics lausannois"]},
                   "b": {"category": "incident", "victims": ["tl"]},
                   "c": {"category": "incident", "victims": ["tl"], "same": "a"}}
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


if __name__ == "__main__":
    unittest.main()
