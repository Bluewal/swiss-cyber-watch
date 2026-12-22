"""Security review of 22.12.2026: what a feed, a redirect or an unreachable robots.txt may not do."""
import datetime as dt
import sys
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "collector"))
import collect  # noqa: E402
import common  # noqa: E402
import pages  # noqa: E402

NOW = dt.datetime(2026, 12, 22, 12, 0, tzinfo=dt.timezone.utc)


def feed(*links):
    items = "".join(f"<item><title>Cyberattaque {n}</title><link>{link}</link></item>" for n, link in enumerate(links))
    return f"<rss><channel>{items}</channel></rss>".encode()


class HardeningTests(unittest.TestCase):
    def collect(self, *links, **more):
        source = {"id": "x", "name": "X", "kind": "press", "lang": "fr", "scope": "security", "urls": ["https://feeds.outlet.ch/rss"], **more}
        rules = collect.Rules(collect.load_json(ROOT / "collector" / "keywords.json", {}))
        items, health = collect.collect_feed(source, rules, NOW, lambda url, **_: feed(*links))
        return [i["link"] for i in items], health

    def test_a_link_to_another_site_is_left_out(self):
        good = "https://www.outlet.ch/a"
        links, health = self.collect(good, "https://outlet.ch.evil.com/a", "https://evil.com/outlet.ch", "https://outlet.ch@evil.com/")
        self.assertEqual((links, health["ok"]), ([good], True))
        self.assertEqual(self.collect("https://outlet.com/a", domains=["outlet.com"])[0], ["https://outlet.com/a"])

    def test_an_outlet_that_moved_is_reported(self):
        links, health = self.collect("https://new-name.ch/a")
        self.assertEqual((links, health["ok"]), ([], False))
        self.assertIn("new-name.ch", health["error"])

    def test_entities_are_refused_in_any_encoding(self):
        text = '<?xml version="1.0" encoding="{}"?><!DOCTYPE r [<!ENTITY a "x">]><rss><channel/></rss>'
        for enc in ("utf-8", "utf-16", "utf-16-le"):
            with self.subTest(enc), self.assertRaises(collect.FeedError):
                collect.parse_feed(text.format(enc).encode(enc))

    def test_robots_unreachable_means_no(self):
        page = b"<p>" + b"word " * 40 + b"</p>"
        for error, read in (("HTTP 404", True), ("HTTP 503", False), ("HTTP 403", False), ("TimeoutError", False)):
            def fetcher(url):
                if url.endswith("robots.txt"):
                    raise collect.FeedError(error)
                return page
            pages._robots.clear()
            with self.subTest(error):
                self.assertEqual(bool(pages.lead("https://outlet.ch/a", fetcher)), read)
        pages._robots.clear()

    def test_a_key_stays_on_its_host(self):
        def after(target):
            req = urllib.request.Request("https://api.a.ch/x", headers={"X-API-KEY": "k", "Authorization": "Bearer k", "User-Agent": "u"})
            new = common.SafeRedirects().redirect_request(req, None, 302, "Found", {}, target)
            return new and sorted(new.headers)
        self.assertEqual(after("https://api.a.ch/y"), ["Authorization", "User-agent", "X-api-key"])
        self.assertEqual(after("https://b.ch/y"), ["User-agent"])
        self.assertEqual(after("http://api.a.ch/y"), ["User-agent"])
        self.assertIsNone(after("ftp://b.ch/y"))


if __name__ == "__main__":
    unittest.main()
