"""The type of an attack and the way in (collector/attacks.py, ai.attack_types)."""
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collector"))
import ai  # noqa: E402
import attacks  # noqa: E402
import collect  # noqa: E402
import events  # noqa: E402
import register  # noqa: E402


class Headlines(unittest.TestCase):
    def test_types(self):
        cases = {
            "Computerschule Bern erleidet Ransomware-Angriff": "ransomware",
            "DDoS-Angriff überlastet Netzwerk": "ddos",
            "Gegen 100 Helsana-Konten gehackt": "credentials",
            "Datenleck bei RailAway trifft rund 31'000 Kunden": "leak",
            "Hacker stiehlt Daten des Schweizer Basketballverbands": "leak",
            "Plus d'un million de données dérobées chez Datasport": "leak",
            "Attacco hacker, rubati i dati di 723'000 clienti svizzeri di Ikea": "leak",
            "Cyber attackers steal over one million profiles from Swiss sports platform": "leak",
            "Cyberkriminelle dringen in die Buchungsplattform der Rhätischen Bahn ein": "hacking",
            "Die Bergbahnen Zermatt sind gehackt worden": "hacking",
            "Au tour d'Ikea et de Vaudoise Assurances d'être piratés": "hacking",
            "Magic Pass gehackt – Kundendaten betroffen": "leak",  # says more
            # An attack, not which one.
            "Hackerangriff trifft grössten Stromversorger der Schweiz": "unknown",
            "Cyberangriff trifft Energiekonzern Axpo": "unknown",
            "Rolex victime d'une cyberattaque": "unknown",
            # The name of SRF's ticker says nothing of the incident.
            "Cyberangriffe und Datenlecks – Interdiscount ist Opfer einer Cyberattacke": "unknown",
            # The group's trade, and a ransom asked for stolen data: nothing says that systems were encrypted.
            "Ransomware-Bande bekennt sich zu Angriff auf Zürcher Privatbank": "unknown",
            "Update: Ransomware-Gruppe veröffentlicht mutmassliche Nestlé-Daten": "unknown",
            "Des pirates informatiques affirment avoir volé des données à Nestlé et réclament une rançon": "leak",
        }
        self.assertEqual({t: attacks.of_headline(t)["type"] for t in cases}, cases)

    def test_supplier(self):
        cases = {"Schon wieder Datenklau bei TCS-Camping-Dienstleister": "supplier",
                 "Galaxus meldet Cyberangriff auf Servicepartner": "supplier",
                 "FMEP, Liddes, festivals: une cyberattaque chez un prestataire valaisan expose les données": "supplier",
                 "Auch IT-Dienstleister Ti&m von Cyberangriff betroffen": "",  # hit itself
                 "Cyberangriff auf Dienstleister Muster AG": "",
                 "Cyberattaques: ce partenaire des CFF a été piraté à son tour": ""}
        self.assertEqual({t: attacks.of_headline(t)["route"] for t in cases}, cases)


def article(n, title="Cyberangriff auf Muster", **more):
    return {"id": str(n), "title": title, "link": f"https://e.ch/{n}", "source": "w", "category": "incident", "swiss": True,
            "published": f"2027-01-01T1{n}:00:00Z", "first_seen": "2027-01-01T16:00:00Z", **more}


class Stories(unittest.TestCase):
    def test_what_says_something_wins(self):
        self.assertEqual(attacks.of_story([article(0), article(1)]), {"attack": "unknown", "route": ""})
        self.assertEqual(attacks.of_story([article(0), article(1), article(2, "Datenleck bei Muster")])["attack"], "leak")
        # The model read the article: before the headlines; its "unknown" leaves them their say.
        self.assertEqual(attacks.of_story([article(0, "Datenleck bei Muster"), article(1, ai_type="ransomware", ai_route="direct")]),
                         {"attack": "ransomware", "route": "direct"})
        self.assertEqual(attacks.of_story([article(0, "Datenleck bei Muster", ai_type="unknown", ai_route="")])["attack"], "leak")
        # True of nearly every attack: only when no article says more.
        self.assertEqual(attacks.of_story([article(0, ai_type="hacking"), article(1, ai_type="hacking"), article(2, ai_type="leak")])["attack"], "leak")
        # A recap tells of other incidents too.
        self.assertEqual(attacks.of_story([article(0), article(1, "Datenleck bei Ikea, Angriff auf Muster", recap=True)])["attack"], "unknown")

    def test_by_hand_wins_and_leaves(self):
        item = article(0, ai_type="leak", ai_route="direct")
        fixes = {"items": {item["link"]: {"type": "ransomware", "route": "supplier"}}}
        collect.apply_corrections([item], fixes)
        self.assertEqual(attacks.of_story([item, article(1, ai_type="leak"), article(2, ai_type="leak")]), {"attack": "ransomware", "route": "supplier"})
        collect.as_read(item)
        self.assertEqual((item["ai_type"], item["ai_route"]), ("leak", "direct"))
        collect.apply_corrections([item], {"items": {item["link"]: {"type": "nonsense"}}})
        self.assertEqual(item["ai_type"], "leak")

    def test_the_register(self):
        places = {"places": []}
        update = lambda entries, items, fixes=None: register.update_register(entries, items, events.Registry({}), places, {}, {"items": fixes or {}})
        items = [{**article(n, t), "source_name": "W", "lang": "de", "cluster": "0", "ai_target": "Muster"}
                 for n, t in ((0, "Datenleck bei Muster"), (1, "Cyberangriff auf Muster"))]
        entry = update([], items)[0]
        self.assertEqual((entry["attack"], entry["route"]), ("leak", ""))
        # Its first article expired: what was read stays, and a correction still applies.
        self.assertEqual(update([entry], items[1:])[0]["attack"], "leak")
        fixed = update([entry], items[1:], {items[1]["link"]: {"type": "ransomware", "route": "supplier"}})[0]
        self.assertEqual((fixed["attack"], fixed["route"]), ("ransomware", "supplier"))
        # Settled before the types were read: from its headlines.
        old = {k: v for k, v in entry.items() if k not in ("attack", "route")}
        self.assertEqual(update([old], items[1:])[0]["attack"], "leak")


class Question(unittest.TestCase):
    def setUp(self):
        self.addCleanup(setattr, ai, "calls", ai.calls)
        env = mock.patch.dict(os.environ, {"CLOUDFLARE_ACCOUNT_ID": "a", "CF_AIG_TOKEN": "t"})
        env.start()
        self.addCleanup(env.stop)

    def test_only_what_the_article_says(self):
        items = [article(0), article(1), article(2), article(3, source="srf"), article(4, recap=True), article(5, ai_type="leak"),
                 article(6, first_seen="2026-12-20T10:00:00Z"), article(7), article(8, swiss=False)]
        texts = {"0": "Die Täter haben Systeme verschlüsselt. Sie kamen über den IT-Dienstleister.", "1": "Mehr ist nicht bekannt.",
                 "2": "Kundendaten wurden kopiert.", "7": ""}
        asked = []

        def poster(url, token, payload):
            rows = [json.loads(line.split(". ", 1)[1]) for line in payload["messages"][1]["content"].splitlines()]
            asked.extend(r["article"] for r in rows)
            say = {texts["0"]: {"type": "ransomware", "type_words": "Systeme verschlüsselt", "route": "supplier", "route_words": "über den IT-Dienstleister"},
                   # Words the article does not have: not an answer.
                   texts["1"]: {"type": "leak", "type_words": "Kundendaten gestohlen", "route": "direct", "route_words": None},
                   texts["2"]: {"type": "made up", "type_words": "Kundendaten wurden kopiert"}}
            return {"choices": [{"message": {"content": json.dumps({"items": [{"i": n, **say[r["article"]]} for n, r in enumerate(rows)]})}}]}
        ask = lambda: ai.attack_types(items, {"w": {"pages": True}, "srf": {}}, "2026-12-29T16:00:00Z", lambda link: texts[link[-1]], poster)
        self.assertEqual(ask(), {"asked": 2, "said": 1, "error": None})
        self.assertEqual(sorted(asked), sorted(texts[k] for k in "012"))
        self.assertEqual([(i.get("ai_type"), i.get("ai_route")) for i in items[:3]], [("ransomware", "supplier"), ("unknown", ""), (None, None)])
        self.assertEqual(items[7]["ai_type"], "")  # nothing to read: not asked again
        self.assertNotIn("verschlüsselt", json.dumps(items, ensure_ascii=False))  # no text of an article is kept
        asked.clear()
        ask()
        self.assertEqual(asked, [texts["2"]])  # the one not answered, alone

    def test_a_failure_changes_nothing(self):
        def poster(*_):
            raise ai.AIError("HTTP 500")
        items = [article(0)]
        self.assertEqual(ai.attack_types(items, {"w": {"pages": True}}, "2026-12-29T16:00:00Z", lambda _: "text", poster)["error"], "HTTP 500")
        self.assertNotIn("ai_type", items[0])


if __name__ == "__main__":
    unittest.main()
