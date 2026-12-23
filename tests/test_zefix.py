"""The commercial register's check of a head office: strict on the name and on the municipality. No network."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collector"))
import zefix  # noqa: E402
from common import FeedError, as_read  # noqa: E402


def register(*companies):
    """A fake register: the companies (name, municipality), and the addresses asked."""
    def fetcher(url, headers=None):
        fetcher.asked.append(url)
        return json.dumps({"results": {"bindings": [{"name": {"value": n}, "town": {"value": t}} for n, t in companies]}}).encode()
    fetcher.asked = []
    return fetcher


def article(i, seat="Dietikon", org="Visilab", **more):
    return {"id": i, "swiss": True, "category": "incident", "ai_target": org, "ai_place": "", "ai_seat": seat, "places": [],
            "published": f"2026-12-23T0{i}:00:00Z", **more}


class Zefix(unittest.TestCase):
    def test_same_company(self):
        for organisation, company, same in (
                ("Visilab", "VisilabGroup SA", True), ("Visilab", "Visilab SA", True),
                ("Visilab", "Visilab Zürich AG", False), ("Visilab", "Visilab Sion SA", False),
                ("Visilab", "Optic 2000 SA", False), ("", "Visilab SA", False)):
            self.assertEqual(zefix.same_company(organisation, company), same, company)

    def test_town(self):
        self.assertEqual(zefix.town("Biel/Bienne"), zefix.town("Biel"))
        self.assertEqual(zefix.town("Renens (VD)"), "renens")

    def test_a_town_or_a_kind_alone_is_not_searched(self):
        self.assertEqual([zefix.search_word(n) for n in ("Ville de Lausanne", "Kanton Bern", "AG", "Groupe Mutuel")],
                         [None, None, None, "mutuel"])

    def test_one_municipality_is_the_head_office(self):
        """Visilab, 23.12.2026: the model gave Dietikon on some articles, Meyrin on others, nothing on the rest."""
        ask = register(("VisilabGroup SA", "Meyrin"), ("Visilab Zürich AG", "Zürich"))
        items = [article("1"), article("2", "Meyrin"), article("3", ""), article("4", ai_place="Sion")]
        self.assertEqual(zefix.check(items, set(), ask), {"asked": 1, "error": None})
        for _ in range(2):  # the next runs, and a rebuild, apply the answer kept without asking again
            self.assertEqual([i["ai_seat"] for i in items], ["Meyrin"] * 4)
            self.assertFalse(any(map(zefix.refused, items)))
            for i in items:
                as_read(i)
            self.assertEqual([i["ai_seat"] for i in items], ["Dietikon", "Meyrin", "", "Dietikon"])
            self.assertIsNone(zefix.check(items, set(), ask))
        self.assertEqual(len(ask.asked), 1)
        self.assertNotIn("%0A", ask.asked[0])  # HTTP 400

    def test_several_municipalities_only_check_the_model(self):
        ask = register(("TCS", "Vernier"), ("TCS SA", "Horgen"))
        items = [article("1", "Vernier", "TCS"), article("2", "Bern", "TCS"), article("3", "", "TCS")]
        zefix.check(items, set(), ask)
        self.assertEqual([i["ai_seat"] for i in items], ["Vernier", "", ""])
        self.assertEqual([zefix.refused(i) for i in items], [False, True, False])

    def test_the_register_tells_two_municipalities_of_one_name_apart(self):
        item = article("1", "Kilchberg", "Sanatorium Kilchberg AG", ai_place="Kilchberg")
        zefix.check([item], set(), register(("Sanatorium Kilchberg AG", "Kilchberg (ZH)")))
        self.assertEqual(item["ai_seat"], "Kilchberg (ZH)")

    def test_not_found_and_checked_by_hand(self):
        items = [article("1", org="Dolder Grand"), article("2")]
        ask = register(("Dolder Hotel Betriebs AG", "Zürich"))
        zefix.check(items, {"2"}, ask)
        self.assertEqual((items[0]["zefix"], items[0]["ai_seat"], "zefix" in items[1], len(ask.asked)), ([], "Dietikon", False, 1))

    def test_no_answer_keeps_the_seat_and_asks_again(self):
        def down(url, headers=None):
            raise FeedError("HTTP 503")
        items = [article("1"), article("2", org="Muster")]
        self.assertEqual(zefix.check(items, set(), down), {"asked": 1, "error": "HTTP 503"})
        self.assertEqual(items[0]["ai_seat"], "Dietikon")
        self.assertNotIn("zefix", items[0])
        self.assertEqual(zefix.check(items, set(), lambda url, headers=None: b"<html>")["error"], "unexpected answer (JSONDecodeError)")


if __name__ == "__main__":
    unittest.main()
