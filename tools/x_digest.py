"""Morning digest for X (@SwissCyberWatch): the previous day's Swiss incident stories as one post.

Run by .github/workflows/digest.yml every morning at 07:45 Zurich time (the clock is tools/cron-worker),
weekends included: each post covers the day before. The stories are sorted with the dashboard's rules: a story is an incident when its
lead article is one (lead_item() in collector/outputs.py), it is new when its first article falls in the
period, back in the news when three outlets or more return to it two days later or more (the page's rule: BACK_OUTLETS,
BACK_DAYS in site/js/incidents.js), else developing when it began before and has new articles in it.

The post has no link: X charges a post with a URL about 13 times more than one without (pay-per-use, 2026),
so it points to the link in the profile. It always fits in 280 characters as X counts them: whole lines are
left out, from the least important, never cut in the middle.

  python3 tools/x_digest.py            # prints the post (dry run)
  python3 tools/x_digest.py --post     # posts it (see "Posting" below)
  python3 tools/x_digest.py --day 2026-12-18 [--to 2026-12-20]
  python3 tools/x_digest.py --authorize  # once, on your own computer: gets the first refresh token

Posting: X API v2 (POST /2/tweets) with OAuth 2.0 user context (X retires OAuth 1.0a: apps created since
1 December 2026 have OAuth 2.0 only). An access token lasts two hours and each refresh gives a new refresh
token, so the current refresh token is kept in Workers KV, in a namespace of its own (PRIVATE) that the site has no
access to. The first one comes from --authorize and is given
once as the secret X_REFRESH_TOKEN; after the first run the KV copy is used.
Environment: X_CLIENT_ID, X_CLIENT_SECRET, X_REFRESH_TOKEN (first run), CLOUDFLARE_API_TOKEN (Workers KV
Storage > Edit), CLOUDFLARE_ACCOUNT_ID. Standard library only.
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import json
import os
import re
import secrets
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "collector"))
from outputs import lead_item, outlet  # noqa: E402

LOCAL_DATA = ROOT / "site" / "data" / "items.json"
LIVE_DATA = "https://swisscyberwat.ch/data/items.json"  # the latest run (KV), fresher than the repository copy
ZURICH = ZoneInfo("Europe/Zurich")
LIMIT = 280
BACK_OUTLETS, BACK_DAYS = 3, 2
POST_URL = "https://api.x.com/2/tweets"
TOKEN_URL = "https://api.x.com/2/oauth2/token"
AUTHORIZE_URL = "https://x.com/i/oauth2/authorize"
SCOPES = "tweet.read tweet.write users.read offline.access"  # tweet.write needs the two read scopes
REDIRECT_URI = "https://swisscyberwat.ch/"  # must be listed in the app's callback URLs
KV_KEY = "x/refresh-token"
KV_API = "https://api.cloudflare.com/client/v4/accounts/{account}/storage/kv/namespaces"
PRIVATE = "swiss-cyber-watch-private"  # the namespace of the refresh token
USER_AGENT = "swiss-cyber-watch/1.0 (+https://swisscyberwat.ch; daily digest)"

# The post's own emoji, each counted 2 by X (an emoji counts 2 with its modifiers).
FLAG, NEW, DEV, CALM, PAPER = "🇨🇭", "🔴", "🔄", "🟢", "📰"
EMOJI = (FLAG, NEW, DEV, CALM, PAPER)
TAIL = "Sources: link in bio"


def day_of(iso: str) -> dt.date:
    return dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(ZURICH).date()


def default_days(today: dt.date) -> list[dt.date]:
    """The day before, every day of the week."""
    return [today - dt.timedelta(days=1)]


def period_label(days: list[dt.date]) -> str:
    """'Fri 18 Dec', or 'Fri 18 – Sun 20 Dec' (the month written once when it does not change)."""
    def one(d: dt.date, month: bool) -> str:
        return f"{d:%a} {d.day}" + (f" {d:%b}" if month else "")
    if len(days) == 1:
        return one(days[0], True)
    a, b = days[0], days[-1]
    return f"{one(a, a.month != b.month)} – {one(b, True)}"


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
        org = next((i.get("org") or i.get("ai_target") for i in [lead, *group] if i.get("org") or i.get("ai_target")), "")
        place = next((i["town"] for i in group if i.get("town")), "") or next((p for i in group for p in (i.get("places") or [])), "")
        story = {"org": org, "place": place, "title": lead["title"], "link": lead["link"], "total": len(group),
                 "day_outlets": len({outlet(i) for i in recent if i["category"] == "incident"} or {outlet(i) for i in recent}),
                 "sources": list(dict.fromkeys(outlet(i) for i in group)), "start": start}
        story["back"] = story["day_outlets"] >= BACK_OUTLETS and (days[-1] - day_of(start)).days >= BACK_DAYS
        (fresh if day_of(start) in period else developing).append(story)
    # Most covered first: the number of outlets says how big a story is.
    fresh.sort(key=lambda s: (-len(s["sources"]), -s["total"], s["start"]))
    developing.sort(key=lambda s: (not s["back"], -s["day_outlets"], -len(s["sources"]), -s["total"]))
    return {"days": days, "fresh": fresh, "developing": developing, "articles": len(recent_all),
            "outlets": len({outlet(i) for i in recent_all})}


def story_name(s: dict, limit: int = 34) -> str:
    name = s["org"] or s["title"]
    return name if len(name) <= limit else name[:limit - 1].rstrip() + "…"


def story_line(s: dict, kind: str) -> str:
    where = f" ({s['place']})" if s["place"] and s["place"].lower() not in s["org"].lower() else ""
    n = len(s["sources"]) if kind == "new" else s["day_outlets"]
    return f"· {story_name(s)}{where}" + (f" · {n} outlets" if n > 1 else "")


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
    fresh = d["fresh"]
    # The stories back in the news alone when there are some; else those with a few new articles.
    back = [s for s in d["developing"] if s["back"]]
    dev, title = (back, "Back in the news") if back else (d["developing"], "Developing (new articles)")

    def build(n_new: int, n_dev: int, with_stats: bool) -> str:
        new, still = [f"{CALM} No new incident reported"], []
        if fresh:
            new = [f"{NEW} New incident{'s' if len(fresh) > 1 else ''}", *(story_line(s, "new") for s in fresh[:n_new])]
            if len(fresh) > n_new:
                new.append(f"· +{len(fresh) - n_new} more")
        if dev and not n_dev:
            still = [f"{DEV} +{len(dev)} back in the news" if back else f"{DEV} +{len(dev)} developing stor{'ies' if len(dev) > 1 else 'y'}"]
        elif dev:
            still = [f"{DEV} {title}", *(story_line(s, "dev") for s in dev[:n_dev])]
            if len(dev) > n_dev:
                still.append(f"· +{len(dev) - n_dev} more")
        # No new incident, but the press is back on earlier ones: these first, and no green light (30.12.2026: 700,000
        # customers of La Mobilière would have come under "No new incident").
        blocks = [still, ["No new incident"]] if back and not fresh else [new, still]
        end = [stats, TAIL] if with_stats and stats else [TAIL]
        return "\n\n".join("\n".join(b) for b in ([head], *blocks, end) if b)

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


def http(url: str, data: bytes | None = None, headers: dict | None = None, method: str | None = None) -> bytes:
    req = urllib.request.Request(url, data=data, method=method, headers={"User-Agent": USER_AGENT, **(headers or {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def basic_auth() -> str:
    cid, secret = os.environ.get("X_CLIENT_ID", ""), os.environ.get("X_CLIENT_SECRET", "")
    if not cid or not secret:
        raise SystemExit("missing X_CLIENT_ID or X_CLIENT_SECRET")
    return "Basic " + base64.b64encode(f"{cid}:{secret}".encode()).decode()


def token_request(fields: dict[str, str]) -> dict:
    """The token endpoint, as a confidential client (client id and secret in Basic auth)."""
    try:
        return json.loads(http(TOKEN_URL, urllib.parse.urlencode(fields).encode(),
                               {"Authorization": basic_auth(), "Content-Type": "application/x-www-form-urlencoded"}))
    except urllib.error.HTTPError as e:
        raise SystemExit(f"X token endpoint: HTTP {e.code} {e.read()[:300].decode(errors='replace')}"
                         " (refresh token used or revoked? run --authorize again)")


def kv_auth() -> dict:
    return {"Authorization": f"Bearer {os.environ['CLOUDFLARE_API_TOKEN'].strip()}"}


def kv(method: str, path: str, data: bytes | None = None, kind: str = "application/json") -> bytes | None:
    """One call to Workers KV (path: after .../namespaces). None when the key does not exist."""
    url = KV_API.format(account=os.environ["CLOUDFLARE_ACCOUNT_ID"].strip()) + path
    try:
        return http(url, data, {**kv_auth(), **({"Content-Type": kind} if data else {})}, method=method)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise SystemExit(f"KV {method} failed: HTTP {e.code}")


def key_path(namespace: str) -> str:
    return f"/{namespace}/values/{urllib.parse.quote(KV_KEY, safe='')}"


def private_namespace() -> str:
    """The id of the namespace that holds the refresh token and nothing else, made on the first run. The site has no
    binding to it: no mistake in the Pages Function can serve it (security review of 22.12.2026; the token was beside
    the public data until then)."""
    found = json.loads(kv("GET", "?per_page=100") or b"{}").get("result") or []
    for ns in found:
        if ns["title"] == PRIVATE:
            return ns["id"]
    return json.loads(kv("POST", "", json.dumps({"title": PRIVATE}).encode()) or b"{}")["result"]["id"]


def keep(path: str, value: str) -> None:
    """Writes the token and reads it back."""
    for attempt in range(3):
        try:
            kv("PUT", path, value.encode(), "text/plain")
            if (kv("GET", path) or b"").decode().strip() == value:
                return
            last = "read back differently"
        except (SystemExit, urllib.error.URLError) as e:
            last = e
    raise SystemExit(f"KV write failed ({last})")


def stored_refresh_token() -> tuple[str, str]:
    """(the refresh token, where it is kept). Moves it out of the public data's namespace if it is still there."""
    if not all(os.environ.get(k, "").strip() for k in ("CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID")):
        raise SystemExit("cannot keep the refresh token: CLOUDFLARE_API_TOKEN, CLOUDFLARE_ACCOUNT_ID needed")
    path = key_path(private_namespace())
    value = (kv("GET", path) or b"").decode().strip()
    public = os.environ.get("KV_NAMESPACE_ID", "").strip()
    old = (kv("GET", key_path(public)) or b"").decode().strip() if public else ""
    if old:
        if not value:
            keep(path, old)
            value = old
        kv("DELETE", key_path(public))
        print("refresh token: moved to its private namespace")
    value = value or os.environ.get("X_REFRESH_TOKEN", "").strip()
    if not value:
        raise SystemExit("no refresh token: run --authorize, then set the secret X_REFRESH_TOKEN")
    return value, path


def access_token() -> str:
    """A fresh access token. The refresh token is single-use: the new one is stored before anything else."""
    value, path = stored_refresh_token()
    tokens = token_request({"grant_type": "refresh_token", "refresh_token": value})
    if tokens.get("refresh_token"):
        keep(path, tokens["refresh_token"])
    return tokens["access_token"]


def post(text: str) -> str:
    token = access_token()
    try:
        out = http(POST_URL, json.dumps({"text": text}).encode(),
                   {"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        return json.loads(out)["data"]["id"]
    except urllib.error.HTTPError as e:
        # X refuses a post identical to a recent one (403, duplicate content): a run started twice posts once.
        raise SystemExit(f"X refused the post: HTTP {e.code} {e.read()[:300].decode(errors='replace')}")


def authorize() -> None:
    """Once, on your own computer, signed in to X as @SwissCyberWatch: prints the first refresh token."""
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(16)
    params = {"response_type": "code", "client_id": os.environ.get("X_CLIENT_ID", ""), "redirect_uri": REDIRECT_URI,
              "scope": SCOPES, "state": state, "code_challenge": challenge, "code_challenge_method": "S256"}
    if not params["client_id"]:
        raise SystemExit("set X_CLIENT_ID and X_CLIENT_SECRET first")
    print("1. Open this address in a browser signed in to X as @SwissCyberWatch, and authorize the app:\n")
    print(f"{AUTHORIZE_URL}?{urllib.parse.urlencode(params, quote_via=urllib.parse.quote)}\n")
    print(f"2. X then opens {REDIRECT_URI}?state=...&code=... : copy that whole address from the address bar.")
    back = urllib.parse.parse_qs(urllib.parse.urlparse(input("\nPaste it here: ").strip()).query)
    if back.get("state", [""])[0] != state:
        raise SystemExit("the state does not match: start again")
    tokens = token_request({"grant_type": "authorization_code", "code": back.get("code", [""])[0],
                            "redirect_uri": REDIRECT_URI, "code_verifier": verifier})
    print("\n3. Add this as the secret X_REFRESH_TOKEN (GitHub, environment cloudflare). It is used once:\n")
    print(tokens["refresh_token"])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--post", action="store_true", help="post it on X (default: print only)")
    ap.add_argument("--check-key", action="store_true", help="check that the refresh token is in its place, without using it")
    ap.add_argument("--day", help="first day, YYYY-MM-DD (default: yesterday)")
    ap.add_argument("--to", help="last day, YYYY-MM-DD (default: --day)")
    ap.add_argument("--authorize", action="store_true", help="get the first refresh token (once, interactive)")
    args = ap.parse_args()
    if args.authorize:
        authorize()
        return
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
    if args.check_key:  # no call to X: the token is not used
        stored_refresh_token()
        print("refresh token: found in its private namespace")
    if args.post:
        pid = post(text)
        print(f"posted: https://x.com/SwissCyberWatch/status/{pid}")
        if summary:
            with open(summary, "a", encoding="utf-8") as f:
                f.write(f"\nhttps://x.com/SwissCyberWatch/status/{pid}\n")


if __name__ == "__main__":
    main()
