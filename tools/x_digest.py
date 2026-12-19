"""Morning digest for X (@SwissCyberWatch): the previous day's Swiss incident stories as one post.

Run by .github/workflows/digest.yml on weekday mornings (the clock is tools/cron-worker). On Monday the post
covers Friday to Sunday. The stories are sorted with the dashboard's rules: a story is an incident when its
lead article is one (lead_item() in collector/outputs.py), it is new when its first article falls in the
period, developing when it began before and has new articles in it.

The post has no link: X charges a post with a URL about 13 times more than one without (pay-per-use, 2026),
so it points to the link in the profile. It always fits in 280 characters as X counts them: whole lines are
left out, from the least important, never cut in the middle.

  python3 tools/x_digest.py            # prints the post (dry run)
  python3 tools/x_digest.py --post     # posts it (needs X_API_KEY, X_API_SECRET, X_ACCESS_TOKEN, X_ACCESS_SECRET)
  python3 tools/x_digest.py --day 2026-12-18 [--to 2026-12-20]

Standard library only. Posting uses the X API v2 (POST /2/tweets), signed with OAuth 1.0a (user context).
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
LOCAL_DATA = ROOT / "site" / "data" / "items.json"
LIVE_DATA = "https://swisscyberwat.ch/data/items.json"  # the latest run (KV), fresher than the repository copy
ZURICH = ZoneInfo("Europe/Zurich")
LIMIT = 280
LANG_RANK = {"fr": 0, "en": 1, "de": 2, "it": 3}
POST_URL = "https://api.x.com/2/tweets"
USER_AGENT = "swiss-cyber-watch/1.0 (+https://swisscyberwat.ch; daily digest)"

# The post's own emoji, each counted 2 by X (an emoji counts 2 with its modifiers).
FLAG, NEW, DEV, CALM, PAPER = "🇨🇭", "🔴", "🔄", "🟢", "📰"
EMOJI = (FLAG, NEW, DEV, CALM, PAPER)
TAIL = "Sources: link in bio"


def day_of(iso: str) -> dt.date:
    return dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(ZURICH).date()


def default_days(today: dt.date) -> list[dt.date]:
    """The day before; on Monday, Friday to Sunday."""
    back = 3 if today.weekday() == 0 else 1
    return [today - dt.timedelta(days=n) for n in range(back, 0, -1)]


def period_label(days: list[dt.date]) -> str:
    """'Fri 18 Dec', or 'Fri 18 – Sun 20 Dec' (the month written once when it does not change)."""
    def one(d: dt.date, month: bool) -> str:
        return f"{d:%a} {d.day}" + (f" {d:%b}" if month else "")
    if len(days) == 1:
        return one(days[0], True)
    a, b = days[0], days[-1]
    return f"{one(a, a.month != b.month)} – {one(b, True)}"


def lead_item(group: list[dict]) -> dict:
    """Same rule as lead_item() in collector/outputs.py and clusters() in site/app.js."""
    return min(group, key=lambda i: (i["category"] != "incident", LANG_RANK.get(i["lang"], 3),
                                     -dt.datetime.fromisoformat(i["published"].replace("Z", "+00:00")).timestamp()))


def digest_data(items: list[dict], days: list[dt.date]) -> dict:
    period = set(days)
    stories: dict[str, list[dict]] = {}
    for i in items:
        if i.get("swiss"):
            stories.setdefault(i["cluster"], []).append(i)
    recent_all = [i for i in items if i.get("swiss") and day_of(i["published"]) in period]
    fresh, developing = [], []
    for group in stories.values():
        lead = lead_item(group)
        if lead["category"] != "incident":
            continue
        recent = [i for i in group if day_of(i["published"]) in period]
        if not recent:
            continue
        start = min(i["published"] for i in group)
        org = next((i.get("ai_target") for i in [lead, *group] if i.get("ai_target")), "")
        place = next((p for i in group for p in (i.get("places") or [])), "")
        story = {"org": org, "place": place, "title": lead["title"], "link": lead["link"], "total": len(group),
                 "added": len(recent), "sources": list(dict.fromkeys(i["source_name"] for i in group)), "start": start}
        (fresh if day_of(start) in period else developing).append(story)
    # Most covered first: the number of outlets says how big a story is.
    fresh.sort(key=lambda s: (-len(s["sources"]), -s["total"], s["start"]))
    developing.sort(key=lambda s: (-s["added"], -len(s["sources"]), -s["total"]))
    return {"days": days, "fresh": fresh, "developing": developing, "articles": len(recent_all),
            "outlets": len({i["source_name"] for i in recent_all})}


def story_name(s: dict, limit: int = 34) -> str:
    name = s["org"] or s["title"]
    return name if len(name) <= limit else name[:limit - 1].rstrip() + "…"


def story_line(s: dict, kind: str) -> str:
    where = f" ({s['place']})" if s["place"] and s["place"].lower() not in s["org"].lower() else ""
    if kind == "new":
        return f"· {story_name(s)}{where}" + (f" · {len(s['sources'])} outlets" if len(s["sources"]) > 1 else "")
    return f"· {story_name(s)}{where} · +{s['added']}"


URL_RE = re.compile(r"(?:https?://)?(?:[a-z0-9-]+\.)+(?:ch|swiss|com|org|net|io|eu|info)\b(?:/\S*)?", re.I)


def x_length(text: str) -> int:
    """Length as X counts it (twitter-text v3): characters in the light ranges count 1 (Latin, Greek,
    Cyrillic...), others 2, an emoji 2, a link 23. Emoji in headlines are counted per code point, which can
    only count more than X does, never less."""
    n = 0
    for e in EMOJI:
        n += 2 * text.count(e)
        text = text.replace(e, "")
    n += 23 * len(URL_RE.findall(text))
    text = URL_RE.sub("", text)
    for ch in text:
        c = ord(ch)
        if c in (0xFE0F, 0x200D):
            continue
        n += 1 if c <= 4351 or 8192 <= c <= 8205 or 8208 <= c <= 8223 or 8242 <= c <= 8247 else 2
    return n


def compose(d: dict, limit: int = LIMIT) -> str:
    head = f"{FLAG} Swiss cyber · {period_label(d['days'])}"
    stats = (f"{PAPER} {d['articles']} article{'s' if d['articles'] > 1 else ''} from "
             f"{d['outlets']} outlet{'s' if d['outlets'] > 1 else ''}") if d["articles"] else ""
    fresh, dev = d["fresh"], d["developing"]

    def build(n_new: int, n_dev: int, with_stats: bool) -> str:
        parts = [head, ""]
        if fresh:
            parts.append(f"{NEW} New incident{'s' if len(fresh) > 1 else ''}")
            parts += [story_line(s, "new") for s in fresh[:n_new]]
            if len(fresh) > n_new:
                parts.append(f"· +{len(fresh) - n_new} more")
        else:
            parts.append(f"{CALM} No new incident reported")
        if dev and not n_dev:
            parts += ["", f"{DEV} +{len(dev)} developing stor{'ies' if len(dev) > 1 else 'y'}"]
        elif dev:
            parts += ["", f"{DEV} Developing (new articles)"]
            parts += [story_line(s, "dev") for s in dev[:n_dev]]
            if len(dev) > n_dev:
                parts.append(f"· +{len(dev) - n_dev} more")
        parts.append("")
        if with_stats and stats:
            parts.append(stats)
        parts.append(TAIL)
        return "\n".join(parts)

    n_new, n_dev, with_stats = len(fresh), len(dev), True
    text = build(n_new, n_dev, with_stats)
    # Least important first: the article count, then developing stories, then new incidents (never below one).
    while x_length(text) > limit:
        if with_stats and stats:
            with_stats = False
        elif n_dev:
            n_dev -= 1
        elif n_new > 1:
            n_new -= 1
        else:
            break
        text = build(n_new, n_dev, with_stats)
    return text


def load_items() -> list[dict]:
    """The live data (the run of the last 30 minutes); the repository copy if the site cannot answer."""
    try:
        req = urllib.request.Request(LIVE_DATA, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r)
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        print(f"::warning::live data not read ({e}), using the repository copy", file=sys.stderr)
        return json.loads(LOCAL_DATA.read_text("utf-8"))


def oauth_header(method: str, url: str, keys: dict[str, str]) -> str:
    """OAuth 1.0a (HMAC-SHA1). A JSON body is not part of the signature (RFC 5849, 3.4.1.3)."""
    q = lambda s: urllib.parse.quote(s, safe="~")  # noqa: E731
    params = {"oauth_consumer_key": keys["api_key"], "oauth_nonce": secrets.token_hex(16),
              "oauth_signature_method": "HMAC-SHA1", "oauth_timestamp": str(int(time.time())),
              "oauth_token": keys["access_token"], "oauth_version": "1.0"}
    base = "&".join([method, q(url), q("&".join(f"{q(k)}={q(v)}" for k, v in sorted(params.items())))])
    key = f"{q(keys['api_secret'])}&{q(keys['access_secret'])}"
    params["oauth_signature"] = base64.b64encode(hmac.new(key.encode(), base.encode(), hashlib.sha1).digest()).decode()
    return "OAuth " + ", ".join(f'{q(k)}="{q(v)}"' for k, v in sorted(params.items()))


def post(text: str) -> str:
    keys = {"api_key": os.environ.get("X_API_KEY", ""), "api_secret": os.environ.get("X_API_SECRET", ""),
            "access_token": os.environ.get("X_ACCESS_TOKEN", ""), "access_secret": os.environ.get("X_ACCESS_SECRET", "")}
    missing = [k for k, v in keys.items() if not v]
    if missing:
        raise SystemExit(f"missing secrets: {', '.join(missing)}")
    req = urllib.request.Request(POST_URL, data=json.dumps({"text": text}).encode(), method="POST",
                                 headers={"Authorization": oauth_header("POST", POST_URL, keys),
                                          "Content-Type": "application/json", "User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)["data"]["id"]
    except urllib.error.HTTPError as e:
        # X refuses a post identical to a recent one (403, duplicate content): a run started twice posts once.
        raise SystemExit(f"X refused the post: HTTP {e.code} {e.read()[:300].decode(errors='replace')}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--post", action="store_true", help="post it on X (default: print only)")
    ap.add_argument("--day", help="first day, YYYY-MM-DD (default: yesterday; Friday to Sunday on Monday)")
    ap.add_argument("--to", help="last day, YYYY-MM-DD (default: --day)")
    args = ap.parse_args()
    today = dt.datetime.now(ZURICH).date()
    if args.day:
        first = dt.date.fromisoformat(args.day)
        last = dt.date.fromisoformat(args.to) if args.to else first
        days = [first + dt.timedelta(days=n) for n in range((last - first).days + 1)]
    else:
        days = default_days(today)
    text = compose(digest_data(load_items(), days))
    print(text)
    print(f"\n[{x_length(text)}/{LIMIT}]")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(f"### Digest {'posted' if args.post else '(dry run, not posted)'}\n\n```\n{text}\n```\n\n{x_length(text)}/{LIMIT} characters\n")
    if args.post:
        pid = post(text)
        print(f"posted: https://x.com/SwissCyberWatch/status/{pid}")
        if summary:
            with open(summary, "a", encoding="utf-8") as f:
                f.write(f"\nhttps://x.com/SwissCyberWatch/status/{pid}\n")


if __name__ == "__main__":
    main()
