"""Sources with no feed, read from their web page (sources.json "format").

"ofcs-cards": the current alerts of the OFCS (Federal Office for Cybersecurity, BACS / NCSC), which has no RSS
feed and agreed on 17.12.2026 that the site uses its content with the source "OFCS" and a direct link. Each
alert is a card: its date ("18 novembre 2026"), its title (h3), a teaser and a link to its own page. The page
keeps a dozen alerts, not in strict date order: the collector stores them as it reads them.

Standard library only. A page in which no alert is found raises FeedError: its layout changed, and the source
shows as failing (healthchecks.io after 48 h) instead of going quiet.
"""
from __future__ import annotations

import urllib.parse
import urllib.robotparser
from html.parser import HTMLParser

from common import FeedError, clean_text, fetch

MONTHS = {  # French, German, Italian, English: the four versions of the page
    "janvier": 1, "fevrier": 2, "février": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6, "juillet": 7, "aout": 8,
    "août": 8, "septembre": 9, "octobre": 10, "novembre": 11, "decembre": 12, "décembre": 12,
    "januar": 1, "februar": 2, "märz": 3, "maerz": 3, "april": 4, "juni": 6, "juli": 7, "august": 8,
    "oktober": 10, "dezember": 12,
    "gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5, "giugno": 6, "luglio": 7, "agosto": 8,
    "settembre": 9, "ottobre": 10, "dicembre": 12,
    "january": 1, "february": 2, "march": 3, "may": 5, "june": 6, "july": 7, "october": 10, "december": 12,
    "september": 9, "november": 11,
}


def card_date(text: str) -> str | None:
    """'18 novembre 2026' (or '1er avril 2026', '18. November 2026') -> '2026-11-18'; None if not a date."""
    parts = text.replace(".", " ").replace("1er", "1").split()
    if len(parts) != 3 or not parts[0].isdigit() or not parts[2].isdigit():
        return None
    month = MONTHS.get(parts[1].lower())
    day, year = int(parts[0]), int(parts[2])
    if not month or not 1 <= day <= 31 or not 2000 <= year <= 2100:
        return None
    return f"{year:04d}-{month:02d}-{day:02d}"


class _Cards(HTMLParser):
    """Collects {date, title, summary, link} from the cards: a card starts at an element whose class has
    'card__body'; its date is in 'meta-info__item', its title the h3 of 'card__title', its teaser the text of
    'card__description', its link the first href of 'card__footer'."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.cards: list[dict] = []
        self.card: dict | None = None
        self.field: str | None = None
        self.depth = 0  # elements open inside the field being read

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class") or ""
        if "card__body" in cls.split():
            self._close()
            self.card = {"date": "", "title": "", "summary": "", "link": None}
        if self.card is None:
            return
        if self.field:
            self.depth += 1
            return
        if "meta-info__item" in cls.split():
            self.field, self.depth = "date", 0
        elif tag == "h3" and not self.card["title"]:
            self.field, self.depth = "title", 0
        elif "card__description" in cls.split():
            self.field, self.depth = "summary", 0
        elif tag == "a" and a.get("href") and not self.card["link"]:
            self.card["link"] = a["href"]

    def handle_endtag(self, tag):
        if self.field:
            if self.depth == 0:
                self.field = None
            else:
                self.depth -= 1

    def handle_data(self, data):
        if self.card is not None and self.field:
            self.card[self.field] += data

    def _close(self):
        if self.card and self.card["title"].strip() and self.card["link"]:
            self.cards.append(self.card)
        self.card, self.field = None, None

    def close(self):
        super().close()
        self._close()


def parse_ofcs_cards(data: bytes, url: str) -> list[dict]:
    """Entries {title, link, date, summary} of the OFCS alerts page, as parse_feed gives them."""
    parser = _Cards()
    parser.feed(data.decode("utf-8", "replace"))
    parser.close()
    entries = []
    for card in parser.cards:
        date = card_date(" ".join(card["date"].split()))
        if not date:
            continue
        entries.append({"title": " ".join(card["title"].split()), "link": urllib.parse.urljoin(url, card["link"]),
                        "date": date, "summary": clean_text(card["summary"], 400)})
    if not entries:
        raise FeedError("no alert found in the page: its layout may have changed")
    return entries


PARSERS = {"ofcs-cards": parse_ofcs_cards}


# The start of an article, for the second AI question (ai.second), read only at the outlets marked "pages" in
# sources.json (robots.txt allows us, no TDM reservation, no noai, no AI crawler refused: tools/rights_probe.py),
# and only if robots.txt allows the article. Given to the model, never stored or shown.
class _Paragraphs(HTMLParser):
    """The text of the page's paragraphs (<p>), and its og:description."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.paras, self.cur, self.in_p, self.skip, self.desc = [], [], 0, 0, ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("script", "style", "nav", "footer", "header", "aside"):
            self.skip += 1
        if tag == "meta" and a.get("property") == "og:description":
            self.desc = a.get("content") or ""
        if tag == "p" and not self.skip:
            self.in_p += 1
            self.cur = []

    def handle_endtag(self, tag):
        if tag in ("script", "style", "nav", "footer", "header", "aside") and self.skip:
            self.skip -= 1
        if tag == "p" and self.in_p:
            self.in_p -= 1
            text = " ".join("".join(self.cur).split())
            if len(text) >= 60:
                self.paras.append(text)

    def handle_data(self, data):
        if self.in_p and not self.skip:
            self.cur.append(data)


_robots: dict[str, urllib.robotparser.RobotFileParser] = {}


def lead(link: str, fetcher=fetch) -> str:
    """The start of the article (about 900 characters), if robots.txt allows our User-Agent; "" otherwise."""
    p = urllib.parse.urlparse(link)
    root = f"{p.scheme}://{p.netloc}"
    if root not in _robots:
        rp = urllib.robotparser.RobotFileParser()
        try:
            rp.parse(fetcher(root + "/robots.txt").decode("utf-8", "replace").splitlines())
        except FeedError as exc:
            # No robots.txt (404, 410): nothing is refused. Any other failure: we do not know, so we do not read.
            rp.parse([] if str(exc) in ("HTTP 404", "HTTP 410") else ["User-agent: *", "Disallow: /"])
        _robots[root] = rp
    if not _robots[root].can_fetch("swiss-cyber-watch", link):
        return ""
    try:
        page = fetcher(link).decode("utf-8", "replace")
    except FeedError:
        return ""
    parser = _Paragraphs()
    parser.feed(page)
    text = " ".join([parser.desc] + parser.paras[:4]).strip()
    return text[:900]


