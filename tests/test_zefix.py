"""The commercial register's check of a head office: strict on the name and on the municipality. No network."""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collector"))
import zefix  # noqa: E402


class Zefix(unittest.TestCase):
    def test_same_company(self):
        for organisation, company, same in (
                ("Visilab", "VisilabGroup SA", True), ("Visilab", "Visilab SA", True),
                ("Visilab", "Visilab Zürich AG", False), ("Visilab", "Visilab Sion SA", False),
                ("Visilab", "Optic 2000 SA", False), ("", "Visilab SA", False)):
            self.assertEqual(zefix.same_company(organisation, company), same, company)

    def test_seats_ignore_branches_with_a_town_in_their_name(self):
        found = [{"name": "Visilab SA", "legalSeat": "Meyrin"}, {"name": "Visilab Zürich AG", "legalSeat": "Zürich"},
                 {"name": "Visilab Holding SA"}]
        self.assertEqual(zefix.seats("Visilab", found), {"Meyrin": "Visilab SA"})

    def test_town(self):
        self.assertEqual(zefix.town("Biel/Bienne"), zefix.town("Biel"))
        self.assertEqual(zefix.town("Renens (VD)"), "renens")

    def test_no_account_without_both_secrets(self):
        with mock.patch.dict(os.environ, {"ZEFIX_USER": "a@b.ch", "ZEFIX_PASSWORD": ""}):
            self.assertIsNone(zefix.account())


if __name__ == "__main__":
    unittest.main()
