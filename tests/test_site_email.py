"""Cloudflare replaces an e-mail address in a page by "[email protected]" and a script that the site's
Content-Security-Policy blocks: the address was unreadable on the About page (found on 22.12.2026).
Cloudflare leaves alone what stands between its email_off comments."""
import re
import unittest
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent / "site"


class EmailTests(unittest.TestCase):
    def test_every_address_is_left_alone_by_cloudflare(self):
        for page in SITE.glob("*.html"):
            rest = re.sub(r"<!--email_off-->.*?<!--/email_off-->", "", page.read_text(encoding="utf-8"), flags=re.S)
            self.assertEqual(re.findall(r"[\w.-]+@[\w-]+\.\w+", rest), [], page.name)


if __name__ == "__main__":
    unittest.main()
