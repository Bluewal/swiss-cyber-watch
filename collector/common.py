"""Shared helpers of the collector: paths, text, dates, HTTP fetching and JSON files.
"""
from __future__ import annotations

import datetime as dt
import email.utils
import functools
import html
import http.client
import json
import re
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

ZURICH = ZoneInfo("Europe/Zurich")
ROOT = Path(__file__).resolve().parent.parent
COLLECTOR = ROOT / "collector"
DATA = ROOT / "site" / "data"

USER_AGENT = "swiss-cyber-watch/1.0 (+https://swisscyberwat.ch; RSS reader)"
TIMEOUT = 20
MAX_BYTES = 5 * 1024 * 1024
KEEP_DAYS = 120
MAX_ITEMS = 3000

UTC = dt.timezone.utc

STOPWORDS = set("""
le la les un une des de du d l et ou en au aux a pour par sur dans avec sans est sont ete qui que quoi
der die das ein eine einer eines und oder im in am an auf fur mit von zu zum zur ist sind wird werden bei nach
the a an of to in on for and or is are was be by with from at as its it this that
""".split())



# The same names and headlines are compared thousands of times in a run: each is worked out once.
@functools.lru_cache(maxsize=50_000)
def fold(text: str) -> str:
    """Lower-case and strip accents, so 'Sécurité' and 'securite' match."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return text.lower()


TAG_RE = re.compile(r"<[^>]+>")
SPACE_RE = re.compile(r"\s+")


def clean_text(text: str | None, limit: int = 300) -> str:
    if not text:
        return ""
    text = html.unescape(TAG_RE.sub(" ", text))
    text = SPACE_RE.sub(" ", text).strip()
    return text[:limit]


def safe_link(link: str | None) -> str | None:
    if not link:
        return None
    link = link.strip()
    if not re.match(r"^https?://[^\s<>\"']+$", link, re.I):
        return None
    return link


def tokens(title: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", fold(title))
    return {w for w in words if len(w) > 2 and w not in STOPWORDS}


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def iso(ts: dt.datetime) -> str:
    return ts.astimezone(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def period_start(now: dt.datetime, days: int) -> dt.datetime:
    """The start of a period of whole days in Switzerland, today included: 7 days are today and the six before. It was
    7 x 24 hours until 31.12.2026: eight dates, the first one in part, and eight bars under "7 days"."""
    first = now.astimezone(ZURICH).date() - dt.timedelta(days=days - 1)
    return dt.datetime.combine(first, dt.time(), ZURICH).astimezone(dt.timezone.utc)


def swiss_day(when: dt.datetime) -> str:
    return when.astimezone(ZURICH).date().isoformat()


def parse_iso(value: str) -> dt.datetime:
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))


def parse_date(value: str | None) -> dt.datetime | None:
    if not value:
        return None
    value = value.strip()
    try:
        parsed = email.utils.parsedate_to_datetime(value)
        if parsed is not None:
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    except (TypeError, ValueError, IndexError):
        pass
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(value, fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    return None



class FeedError(Exception):
    pass


class SafeRedirects(urllib.request.HTTPRedirectHandler):
    """A redirect to another host does not take our keys with it (urllib repeats every header, an Authorization or
    X-API-KEY included), and never leaves http(s)."""
    PLAIN = {"user-agent", "accept"}

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.lower().startswith(("https://", "http://")):
            return None
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and (new.host != req.host or new.type != req.type):
            for name in [n for n in new.headers if n.lower() not in self.PLAIN]:
                new.remove_header(name)
        return new


urllib.request.install_opener(urllib.request.build_opener(SafeRedirects))  # for every urlopen of the collector


def fetch(url: str, headers: dict | None = None) -> bytes:
    request = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, application/json;q=0.9, */*;q=0.5",
        **(headers or {}),
    })
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            data = response.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as exc:
        raise FeedError(f"HTTP {exc.code}") from None
    except (OSError, http.client.HTTPException) as exc:  # no answer, or one cut in the middle (IncompleteRead)
        raise FeedError(type(exc).__name__) from None
    if len(data) > MAX_BYTES:
        raise FeedError("response too large")
    return data


def by_hand(item: dict, field: str, value) -> None:
    """A value set by hand over what was read (by the AI model): the answer read is kept aside, in "read"."""
    item.setdefault("read", {}).setdefault(field, item.get(field))
    item[field] = value


def as_read(item: dict) -> None:
    """The article without anything set by hand. Every run starts from here, then applies today's corrections and lists:
    one that was taken out leaves nothing behind (until 23.12.2026 its value stayed)."""
    for field, value in item.pop("read", {}).items():
        if value is None:
            item.pop(field, None)
        else:
            item[field] = value
    for field in ("separate", "same_as", "corrected"):
        item.pop(field, None)


def write_json(path: Path, data, compact: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if compact:
        text = json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n"
    else:
        text = json.dumps(data, ensure_ascii=False, indent=1, sort_keys=False) + "\n"
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return default
