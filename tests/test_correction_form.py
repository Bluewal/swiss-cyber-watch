"""tools/apply_correction.py: the correction form turned into collector/corrections.json."""
import datetime as dt
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import apply_correction as ac  # noqa: E402

RECENT = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%SZ") # clock: relative
ITEMS = [
    {"id": "a", "link": "https://x.ch/aleno", "title": "Aleno gehackt", "published": RECENT, "category": "incident",
     "ai_target": "Aleno", "cluster": "a"},
    {"id": "b", "link": "https://x.ch/gastro?utm=1", "title": "presa di mira anche GastroSuisse", "published": RECENT,
     "category": "incident", "ai_target": "GastroSuisse", "cluster": "b"},
    {"id": "c", "link": "https://x.ch/zoo", "title": "Le Zoo de Zurich victime", "published": RECENT,
     "category": "incident", "ai_target": "Zoo de Zurich", "cluster": "c"},
    {"id": "d", "link": "https://x.ch/zoo2", "title": "Zoo Zürich gehackt", "published": RECENT,
     "category": "incident", "ai_target": "Zoo Zürich", "cluster": "d"},
    {"id": "e", "link": "https://x.ch/zoo2-update", "title": "Zoo Zürich: Daten gestohlen", "published": RECENT,
     "category": "incident", "ai_target": "Zoo Zürich", "cluster": "d"},
    {"id": "f", "link": "https://x.ch/zoo2-advice", "title": "So schützen Sie sich", "published": RECENT,
     "category": "advisory", "cluster": "d"},
]
DROPPED = [{"id": "w", "link": "https://x.ch/wawrinka", "title": "Stan Wawrinka", "source": "s", "published": RECENT}]
COMMUNES = {"communes": [["Zürich", "ZH", 8.54, 47.37], ["Biel/Bienne", "BE", 7.25, 47.14]]}


def body(link, what, value="", note="", now=False):
    return (f"### Article link\n\n{link}\n\n### What is wrong\n\n{what}\n\n### Value\n\n{value or '_No response_'}\n\n"
            f"### Why\n\n{note or '_No response_'}\n\n### When\n\n- [{'X' if now else ' '}] Apply now (…)\n")


class FormTests(unittest.TestCase):
    def build(self, *args, **kw):
        return ac.build(ac.parse_form(body(*args, **kw)), ITEMS, DROPPED, COMMUNES)

    def test_each_choice(self):
        self.assertEqual(self.build("https://x.ch/aleno", "Not an incident"), ("https://x.ch/aleno", {"category": "other"}))
        self.assertEqual(self.build("https://x.ch/aleno", "Not an incident", "advisory")[1], {"category": "advisory"})
        self.assertEqual(self.build("https://x.ch/aleno", "Off topic: hide it")[1], {"hide": True})
        self.assertEqual(self.build("https://x.ch/aleno", "Change the category", "Law")[1], {"category": "law"})
        self.assertEqual(self.build("https://x.ch/aleno", "Missed incident", "Aleno")[1],
                         {"category": "incident", "organisation": "Aleno"})
        self.assertEqual(self.build("https://x.ch/aleno", "Wrong organisation", "none")[1], {"organisation": ""})
        self.assertEqual(self.build("https://x.ch/aleno", "Wrong place: the organisation's head office", "zurich")[1],
                         {"seat": "Zürich", "place": None})  # a head office replaces a place by hand
        self.assertEqual(self.build("https://x.ch/aleno", "Swiss: no")[1], {"swiss": False})
        self.assertEqual(self.build("https://x.ch/aleno", "Separate: a story of its own")[1], {"separate": True})
        self.assertEqual(self.build("https://x.ch/wawrinka", "Put back an article dropped as off topic", "other")[1],
                         {"category": "other"})

    def test_link_without_its_query_is_found(self):
        self.assertEqual(self.build("https://x.ch/gastro", "Swiss: yes")[0], "https://x.ch/gastro?utm=1")

    def test_join_by_organisation(self):
        # GastroSuisse, 18.12.2026: joined to the Aleno incident by its name.
        self.assertEqual(self.build("https://x.ch/gastro", "Join an incident", "aleno")[1], {"same_as": "https://x.ch/aleno"})
        self.assertEqual(self.build("https://x.ch/gastro", "Join an incident", "https://x.ch/aleno")[1],
                         {"same_as": "https://x.ch/aleno"})

    def test_refused(self):
        cases = [("https://elsewhere.ch/a", "Swiss: yes", ""),           # not on the site
                 ("https://x.ch/aleno", "Change the category", "big"),   # not a category
                 ("https://x.ch/aleno", "Wrong place: the organisation's head office", "Atlantis"),
                 ("https://x.ch/gastro", "Join an incident", "Swica"),   # no such incident
                 ("https://x.ch/aleno", "Join an incident", "Zoo"),      # two incidents match: ambiguous
                 ("https://x.ch/aleno", "Join an incident", "https://x.ch/aleno"),  # itself
                 ("https://x.ch/wawrinka", "Swiss: yes", ""),            # dropped: put it back first
                 ("https://x.ch/aleno", "Something else", "")]
        for link, what, value in cases:
            with self.subTest(what=what, value=value), self.assertRaises(ac.Refused):
                self.build(link, what, value)


class RunTests(unittest.TestCase):
    def run_issue(self, tmp, text, number, event="opened"):
        result = Path(tmp) / "result.md"
        env = {"ISSUE_BODY": text, "ISSUE_NUMBER": str(number), "EVENT": event, "RESULT": str(result)}
        with mock.patch.dict(os.environ, env), mock.patch("builtins.print") as out:
            ac.main()
        return out.call_args[0][0], result.read_text()

    def test_applied_at_once_unless_asked_to_wait(self):
        for wait, expected in ((False, "changed now"), (True, "changed")):
            with tempfile.TemporaryDirectory() as tmp:
                data = Path(tmp) / "data"
                data.mkdir()
                (data / "items.json").write_text(json.dumps(ITEMS))
                (data / "offtopic.json").write_text(json.dumps(DROPPED))
                corr = Path(tmp) / "corrections.json"
                corr.write_text(json.dumps({"_comment": "c", "items": {}}))
                text = body("https://x.ch/gastro", "Join an incident", "Aleno").replace(
                    "- [ ] Apply now (…)", f"- [{'X' if wait else ' '}] Wait for the next collection run instead (within 30 minutes)")
                with mock.patch.object(ac, "CORRECTIONS", corr), mock.patch.object(ac, "DATA", data):
                    status, _ = self.run_issue(tmp, text, 9)
                self.assertEqual(status, expected)

    def test_write_then_undo_keeps_the_file_valid(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "data"
            data.mkdir()
            (data / "items.json").write_text(json.dumps(ITEMS))
            (data / "offtopic.json").write_text(json.dumps(DROPPED))
            corr = Path(tmp) / "corrections.json"
            start = {"_comment": "c", "items": {"https://x.ch/zoo": {"swiss": True, "note": "kept"}},
                     "added": {"https://x.ch/m": {"title": "T", "source": "s", "published": "2026-12-15T10:00:00Z"}}}
            corr.write_text(json.dumps(start))
            with mock.patch.object(ac, "CORRECTIONS", corr), mock.patch.object(ac, "DATA", data):
                status, msg = self.run_issue(tmp, body("https://x.ch/gastro", "Join an incident", "Aleno", "only warns", now=True), 7)
                self.assertEqual(status, "changed now")
                self.assertIn("Written", msg)
                written = json.loads(corr.read_text())
                self.assertEqual(written["items"]["https://x.ch/gastro?utm=1"],
                                 {"same_as": "https://x.ch/aleno", "note": "only warns (#7)"})
                self.assertEqual(written["items"]["https://x.ch/zoo"], {"swiss": True, "note": "kept"})
                # "Not an incident" from a notification: the whole story, its incident articles only.
                self.run_issue(tmp, body("https://x.ch/zoo2", "Not an incident", "", "an exercise"), 11)
                written = json.loads(corr.read_text())["items"]
                self.assertEqual(written["https://x.ch/zoo2-update"]["category"], "other")
                self.assertNotIn("https://x.ch/zoo2-advice", written)
                self.run_issue(tmp, body("https://x.ch/zoo2", "Not an incident"), 11, event="reopened")
                self.assertFalse({"https://x.ch/zoo2", "https://x.ch/zoo2-update"} & set(json.loads(corr.read_text())["items"]))
                status, msg = self.run_issue(tmp, body("https://x.ch/nowhere", "Swiss: yes"), 8)
                self.assertEqual(status, "unchanged")
                self.assertIn("Not written", msg)
                text7 = body("https://x.ch/gastro", "Join an incident", "Aleno", "only warns", now=True)
                status, _ = self.run_issue(tmp, text7, 7, event="reopened")
                self.assertEqual(status, "changed")
                self.assertEqual(json.loads(corr.read_text())["items"], start["items"])
                self.assertEqual(json.loads(corr.read_text())["added"], start["added"], "left as it was")
                # An issue never written (made before the workflow ran): reopening writes it.
                status, msg = self.run_issue(tmp, body("https://x.ch/aleno", "Swiss: yes"), 9, event="reopened")
                self.assertEqual(status, "changed")
                self.assertIn("Written", msg)
                # Undo takes out only what the issue wrote: another correction of the article stays.
                self.run_issue(tmp, body("https://x.ch/zoo", "Separate: a story of its own"), 10)
                self.assertTrue(json.loads(corr.read_text())["items"]["https://x.ch/zoo"]["separate"])
                self.run_issue(tmp, body("https://x.ch/zoo", "Separate: a story of its own"), 10, event="reopened")
                left = json.loads(corr.read_text())["items"]["https://x.ch/zoo"]
                self.assertEqual({k: v for k, v in left.items() if k != "note"}, {"swiss": True})


if __name__ == "__main__":
    unittest.main()
