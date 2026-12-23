"""The register of incidents (collector/register.py): python3 -m unittest tests.test_register"""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collector"))
import events  # noqa: E402
import register as rg  # noqa: E402

COMMUNES = {"communes": [["Zürich", "ZH", 8.54, 47.37], ["Vevey", "VD", 6.84, 46.46], ["Wilen (TG)", "TG", 9.03, 47.45],
                         ["Sion", "VS", 7.36, 46.23], ["Buchs (AG)", "AG", 8.07, 47.39], ["Buchs (ZH)", "ZH", 8.43, 47.46]],
            "cantons": [["VS", "Sion", 7.36, 46.23, ["Wallis", "Valais"]], ["ZH", "Zürich", 8.54, 47.37, ["Zürich", "Zurich"]]]}
PLACES = {"places": [{"name": "Zurich", "lon": 8.54, "lat": 47.37, "words": ["zurich", "wilen"]}]}


def item(i, org, when, cluster=None, **more):
    return {"id": i, "title": f"{org} hacked", "link": f"https://x.ch/{i}", "source": "x", "source_name": "X", "lang": "fr",
            "published": f"{when}T08:00:00Z", "category": "incident", "swiss": True, "ai_target": org, "places": [],
            "cluster": cluster or i, **more}


def run(entries, items, fixes=None, offtopic=()):
    return rg.update_register(copy.deepcopy(entries), copy.deepcopy(items), events.Registry(), PLACES, COMMUNES,
                              {"items": fixes or {}}, offtopic)


class Register(unittest.TestCase):
    def setUp(self):
        self.items = [item("a", "Publica", "2026-10-08", ai_place="Vevey"), item("b", "Publica", "2026-11-19", "a"),
                      item("c", "Helsana", "2026-12-07", ai_seat="Zürich")]
        self.reg = run([], self.items)

    def test_entries(self):
        self.assertEqual([(e["id"], e["org"], e["place"], e["canton"], e["head_office"]) for e in self.reg],
                         [("c", "Helsana", "Zurich", "ZH", True), ("a", "Publica", "Vevey", "VD", False)])
        self.assertEqual(run(self.reg, self.items), self.reg)  # nothing new: nothing changes, no commit

    def test_the_first_article_expires(self):
        """The story is then b's, starting on 19.11: still the incident of 8.10, once."""
        later = run(self.reg, [{**self.items[1], "cluster": "b"}, self.items[2]])
        self.assertEqual(later, self.reg)
        self.assertEqual(run(later, []), self.reg)  # and once every article has expired

    def test_ageing_never_joins_two_incidents(self):
        """21.12.2026 simulation: with its first article gone, what is left of Helsana joined Nestlé."""
        items = [item("a", "Helsana", "2026-12-07"), item("b", "Helsana", "2026-12-08", "a"), item("n", "Nestlé", "2026-12-08")]
        reg = run([], items)
        joined = [{**items[1], "cluster": "n"}, items[2]]
        self.assertEqual(run(reg, joined), reg)

    def test_later_article_joins_a_settled_incident(self):
        new = item("d", "Publica", "2027-01-30", "b")
        reg = run(self.reg, [{**self.items[1], "cluster": "b"}, self.items[2], new])
        publica = next(e for e in reg if e["id"] == "a")
        self.assertEqual([a["id"] for a in publica["articles"]], ["a", "b", "d"])
        self.assertEqual((len(reg), publica["start"][:10]), (2, "2026-10-08"))
        # Or by hand, when every article expired: same_as an archived article.
        reg = run(self.reg, [{**new, "cluster": "d", "same_as": "https://x.ch/a"}])
        self.assertEqual((len(reg), len(next(e for e in reg if e["id"] == "a")["articles"])), (2, 3))

    def test_a_new_attack_on_the_same_organisation_is_a_new_incident(self):
        self.assertEqual(len(run(self.reg, [item("z", "Publica", "2027-09-01")])), 3)

    def test_corrections_while_live(self):
        reg = run(self.reg, [*self.items[:2], {**self.items[2], "category": "other"}])
        self.assertEqual([e["id"] for e in reg], ["a"])
        reg = run(self.reg, [self.items[0], {**self.items[1], "cluster": "b"}, self.items[2]])  # split
        self.assertEqual(sorted(e["id"] for e in reg), ["a", "b", "c"])
        reg = run(reg, self.items)  # joined again: the older id
        self.assertEqual(sorted(e["id"] for e in reg), ["a", "c"])

    def test_corrections_once_archived(self):
        reg = run(self.reg, [], {"https://x.ch/c": {"organisation": "Helsana SA", "place": "Valais"}})
        helsana = next(e for e in reg if e["id"] == "c")
        self.assertEqual((helsana["org"], helsana["place"], helsana["canton"], helsana["head_office"]), ("Helsana SA", "", "VS", False))
        for fix in ({"hide": True}, {"swiss": False}, {"category": "other"}):
            self.assertEqual([e["id"] for e in run(self.reg, [], {"https://x.ch/c": fix})], ["a"], fix)

    def test_lost_data_never_empties_the_register(self):
        many = [item(str(n), f"Firma{n}x", "2026-12-07") for n in range(9)]
        reg = run([], many)
        self.assertEqual(run(reg, []), reg)  # items.json lost: nothing leaves
        with self.assertRaises(rg.RegisterError):  # a bug that reclassifies everything
            run(reg, [{**i, "category": "other"} for i in many])

    def test_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            entries = run(self.reg, [*self.items, item("y", "Firma Neu", "2027-01-02")])
            rg.write_register(folder, entries)
            self.assertEqual(sorted(p.name for p in folder.iterdir()), ["register-2026.json", "register-2027.json"])
            self.assertEqual(sorted(e["id"] for e in rg.load_register(folder)), sorted(e["id"] for e in entries))
            (folder / "register-2026.json").write_text('{"year": 2026, "inci', encoding="utf-8")
            with self.assertRaises(rg.RegisterError):  # never taken for an empty register
                rg.load_register(folder)

    def test_only_what_the_site_shows(self):
        text = json.dumps(run([], [{**self.items[0], "teaser": "secret", "ai_model": "m"}]))
        self.assertNotIn("secret", text)
        self.assertNotIn("ai_", text)

    def test_check(self):
        self.assertEqual(rg.check_register(self.reg, self.items, self.reg), [])
        self.assertEqual(len(rg.check_register(self.reg[1:], [self.items[0], self.items[1]], self.reg)), 1)
        self.assertEqual(len(rg.check_register(self.reg[:1], self.items, [])), 1)


class Places(unittest.TestCase):
    def test_find(self):
        g = rg.Gazetteer(COMMUNES, PLACES)
        self.assertEqual(g.find("Zürich"), ("Zurich", "ZH"))
        self.assertEqual(g.find("Wilen"), ("Wilen", "TG"))  # listed under Zurich on the test map, 37 km away
        self.assertEqual(g.find("Kanton Wallis"), ("", "VS"))  # a canton is not its capital
        self.assertIsNone(g.find("Buchs"))  # several
        self.assertIsNone(g.find("Paris"))


class OneAnswer(unittest.TestCase):
    def test_the_map_the_list_and_the_register_agree(self):
        """Interdiscount, 23.12.2026: "une filiale de la Coop" put it in Basel too. One incident, one name, one point."""
        communes = {"communes": [["Jegenstorf", "BE", 7.51, 47.05], ["Basel", "BS", 7.59, 47.56], ["Burgdorf", "BE", 7.62, 47.06]],
                    "cantons": []}
        places = {"places": [{"name": "Basel", "lon": 7.59, "lat": 47.56, "words": ["basel", "coop"]},
                             {"name": "Burgdorf", "lon": 7.62, "lat": 47.06, "words": ["burgdorf"]}]}
        items = [item("a", "Interdiscount", "2026-12-22", "a", ai_seat="Jegenstorf", places=["Basel"]),
                 item("b", "Interdiscount AG", "2026-12-23", "a", ai_seat="Jegenstorf", places=["Burgdorf"], place_seat=True)]
        registry = events.Registry()
        for _ in range(2):  # the same at every run
            self.assertEqual(rg.settle_stories(items, registry, places, communes), [])
            self.assertEqual([(i["org"], i["town"], i["places"], i["place_seat"]) for i in items],
                             [("Interdiscount", "Jegenstorf", ["Burgdorf"], True)] * 2)
        entry = rg.update_register([], items, registry, places, communes)[0]
        self.assertEqual((entry["org"], entry["place"], entry["head_office"]), ("Interdiscount", "Jegenstorf", True))

    def test_the_head_office_before_a_town_an_article_names(self):
        """NonStop Gym, 23.12.2026: "Lugano" was the dateline of the one article that named a town."""
        communes = {"communes": [["Lugano", "TI", 8.95, 46.0], ["Sion", "VS", 7.36, 46.23]], "cantons": [["VS", "Sion", 7.36, 46.23, ["Valais"]]]}
        for more, want in (({"ai_seat": "Sion"}, ("Sion", True)), ({}, ("Lugano", False)),
                           ({"ai_seat": "Lugano"}, ("Lugano", False)),  # an article names it: not only the head office
                           ({"ai_seat": "Valais"}, ("Lugano", False)),
                           ({"ai_seat": "Sion", "read": {"ai_place": ""}}, ("Lugano", False))):  # a place given by hand wins
            story = [item("a", "Muster", "2026-12-23", "a", ai_place="Lugano", **more)]
            found = rg.describe(story, rg.Gazetteer(communes, {}), events.Registry())
            self.assertEqual((found["place"], found["head_office"]), want, more)


if __name__ == "__main__":
    unittest.main()
