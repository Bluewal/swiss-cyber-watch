"""The head office looked up on Wikidata (collector/wikidata.py): strict, and never a wrong place."""
import json
import sys
import unittest
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "collector"))

import wikidata  # noqa: E402
from common import FeedError  # noqa: E402

COMMUNES = json.loads((ROOT / "collector" / "communes.json").read_text(encoding="utf-8"))


def value(v, **more):
    return {"rank": "normal", "mainsnak": {"datavalue": {"value": v}}, **more}


def entry(name, *offices, aliases=(), **claims):
    return {"labels": {"de": {"value": name}}, "aliases": {"de": [{"value": a} for a in aliases]},
            "claims": {"P159": [value({"id": o}) for o in offices], **claims}}


def town(name, lon, lat, country="Q39"):
    return {"labels": {"de": {"value": name}},
            "claims": {"P17": [value({"id": country})], "P625": [value({"longitude": lon, "latitude": lat})]}}


BASE = {
    "Q1": entry("Visilab", "T1"), "Q2": entry("Touring Club Schweiz", "T2", aliases=["TCS"]),
    "Q3": entry("Services Industriels de Genève", "T2", aliases=["SIG"]), "Q4": entry("SIG Group", "T3"),
    "Q5": entry("Feratel", "T4"), "Q6": entry("Interhome AG", "T5"), "Q7": entry("Visilab Montreux", "T3"),
    "Q8": entry("Alt AG", "T1", P576=[value({"time": "+2001"})]),
    "T1": town("Meyrin", 6.08, 46.23), "T2": town("Vernier", 6.085, 46.217), "T3": town("Neuhausen am Rheinfall", 8.616, 47.683),
    "T4": town("Innsbruck", 11.39, 47.27, "Q40"), "T5": town("Glattbrugg", 8.56, 47.43),
}


class Fake:
    def __init__(self, error=None):
        self.asked, self.error = [], error

    def __call__(self, url):
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).items()}
        if self.error:
            raise self.error
        if q["action"] == "wbsearchentities":
            self.asked.append(q["search"])
            return json.dumps({"search": [{"id": i} for i in BASE if i[0] == "Q"]}).encode()
        return json.dumps({"entities": {i: BASE[i] for i in q["ids"].split("|")}}).encode()


def item(**more):
    return {"category": "incident", "swiss": True, "published": "2026-12-23T12:00:00Z", "ai_target": "Visilab", "places": [],
            "ai_place": "", "ai_seat": "", "ai_seat_q": 1, **more}


class Seat(unittest.TestCase):
    def test_one_sure_answer_or_none(self):
        for name, town_ in (("Visilab", "Meyrin"), ("TCS", "Vernier"), ("VISILAB SA", "Meyrin"), ("Interhome", "Opfikon"),
                            ("SIG", ""), ("Feratel", ""), ("Alt", ""), ("Nobody", "")):
            self.assertEqual(wikidata.seat(name, COMMUNES, Fake()), town_, name)

    def test_asked_once_and_only_when_nothing_places_the_incident(self):
        missing, unknown = item(), item(ai_target="Nobody")
        others = [item(places=["Geneva"]), item(ai_place="Sion"), item(ai_seat="Bern"), item(swiss=False), item(category="law"),
                  item(ai_target="")]
        fake = Fake()
        for _ in range(2):
            wikidata.find_seats([missing, unknown, *others], COMMUNES, fake)
        self.assertEqual((missing["ai_seat"], unknown["ai_seat"]), ("Meyrin", ""))
        self.assertEqual(sorted(set(fake.asked)), ["Nobody", "Visilab"])
        self.assertEqual(len(fake.asked), 6, "three languages each, once")
        self.assertTrue(all(o["ai_seat_q"] == 1 for o in others))

    def test_a_failure_is_asked_again(self):
        one = item()
        wikidata.find_seats([one], COMMUNES, Fake(FeedError("HTTP 429")))
        self.assertEqual(one["ai_seat_q"], 1)
        wikidata.find_seats([one], COMMUNES, Fake())
        self.assertEqual(one["ai_seat"], "Meyrin")


if __name__ == "__main__":
    unittest.main()
