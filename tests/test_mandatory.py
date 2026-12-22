"""The mandatory reports to the OFCS (collector/mandatory.py): what is accepted from the AI model's reading of a chart."""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collector"))
import ai  # noqa: E402
import collect  # noqa: E402
import mandatory as m  # noqa: E402

NOW = dt.datetime(2027, 2, 3, 8, 0, tzinfo=dt.timezone.utc)
CDN = "https://prod-bacsch-hcms-sdweb.imgix.net/dam/en/sd-web/"
COUNT, KIND = CDN + "AAA/statistik-meldepflicht-anzahl-2027-01-en.png", CDN + "BBB/Statistik-Meldepflicht-Angriffstyp-2027-01-en.png"
PAGE = f'<img src="{COUNT}?w=1024&amp;auto=format"> "{KIND.replace("/", chr(92) + "u002F")}?w=1024"'.encode()
MONTHS = {"months": [{"month": 1, "value": 90}, {"month": 2, "value": None}], "total": 90}
TYPES = {"types": [{"type": "Other", "percent": 40}, {"type": "Hacking", "percent": 35}, {"type": "DDoS", "percent": 24}]}


def fetcher(url, *_):
    return PAGE if url == m.PAGE else b"png"


def reader(kind, _image):
    return MONTHS if kind == "anzahl" else TYPES


class MandatoryTests(unittest.TestCase):
    def test_a_new_year_is_read_one_chart_a_run_then_nothing(self):
        old = {"months": {"2026-12": 101}, "types": {"2026": []}, "images": {}}
        one, health = m.collect_mandatory(old, NOW, fetcher, reader)
        self.assertEqual((one["months"], health["ok"], health["entries"]), ({"2026-12": 101, "2027-01": 90}, True, 1))
        two, _ = m.collect_mandatory(one, NOW, fetcher, reader)
        self.assertEqual([t["name"] for t in two["types"]["2027"]], ["Hacking", "DDoS", "Other"], "other comes last")
        three, health = m.collect_mandatory(two, NOW, fetcher, lambda *_: self.fail("no image is read twice"))
        self.assertEqual((three, health["ok"], health["entries"]), (two, True, 0))

    def test_a_doubtful_reading_keeps_the_old_figures(self):
        old = {"months": {"2026-12": 101}, "types": {}, "images": {}}
        answers = iter([MONTHS, {"months": [{"month": 1, "value": 80}], "total": 80}])

        def broken(*_):
            raise ai.AIError("HTTP 429")
        for name, read in {
            "wrong total": lambda *_: {**MONTHS, "total": 91},
            "a month missing": lambda *_: {"months": [{"month": 1, "value": 3}, {"month": 3, "value": 4}], "total": 7},
            "not a number": lambda *_: {"months": [{"month": 1, "value": "90"}], "total": 90},
            "two readings differ": lambda *_: next(answers),
            "model down": broken, "no months": lambda *_: {},
        }.items():
            with self.subTest(name):
                data, health = m.collect_mandatory(old, NOW, fetcher, read)
                self.assertEqual((data["months"], data["images"], health["ok"]), ({"2026-12": 101}, {}, False))
                self.assertTrue(health["error"])

    def test_once_a_day_sooner_after_a_failure_or_a_chart(self):
        def due(hours, **status):
            checked = collect.iso(NOW - dt.timedelta(hours=hours))
            return collect.mandatory_due({"ok": True, "entries": 0, "checked": checked, **status}, NOW)
        self.assertEqual([due(23), due(24), due(1, ok=False), due(2, ok=False), due(0.5, entries=1)],
                         [False, True, False, True, True])
        self.assertTrue(collect.mandatory_due(None, NOW))

    def test_types_must_add_up(self):
        with self.assertRaises(ValueError):
            m.types_of({"types": TYPES["types"][:2] + [{"type": "DDoS", "percent": 10}]})

    def test_a_page_without_its_charts_is_a_failure(self):
        data, health = m.collect_mandatory(None, NOW, lambda *_: b"<html></html>", reader)
        self.assertIsNone(data)
        self.assertEqual(health["error"], "charts not found on the page")


if __name__ == "__main__":
    unittest.main()
