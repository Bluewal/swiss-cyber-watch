"""Probe: what else the ransomware.live claims could say about Switzerland, as counts only.

The run log of this public repository is public: names are used in memory to compare records and are
never printed. The report holds counts, percentages, days and group names.

1. Posts vs distinct organisations: the same organisation posted twice (by two groups, or reposted).
2. Old attacks: posts whose claimed attack date is long before the post (recycled leaks).
3. Press: claims that ransomware.live links to an article, and claims matching an incident of ours.
4. Delay between the claimed attack date and the post.
5. Neighbours: posts per million inhabitants over 365 days, same source, same rules.

Changes nothing. Run by .github/workflows/ai-eval.yml with test=ransomware-ideas (manual only).
Env: RANSOMWARE_LIVE_TOKEN, REPORT_MD.
"""
import datetime as dt
import json
import os
import re
import statistics
import sys
import unicodedata
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

BASE = "https://api-pro.ransomware.live"
UTC = dt.timezone.utc
# Resident population, millions, rounded (national statistics offices, 2025): context, not precision.
POPULATION = {"CH": 9.1, "AT": 9.2, "DE": 83.6, "FR": 68.6, "IT": 58.9}
SUFFIXES = {"ag", "sa", "gmbh", "sarl", "sàrl", "ltd", "inc", "srl", "spa", "kg", "co", "the", "group",
            "holding", "holdings", "ch", "com", "www", "de", "fr", "it", "at"}


def get(path: str, token: str):
    request = urllib.request.Request(BASE + path, headers={
        "X-API-KEY": token, "Accept": "application/json",
        "User-Agent": "swiss-cyber-watch/1.0 (+https://swisscyberwat.ch)"})
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            return response.status, json.loads(response.read(40_000_000) or b"null")
    except urllib.error.HTTPError as exc:
        return exc.code, None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        return type(exc).__name__, None


def rows(data):
    if isinstance(data, list):
        return [r for r in data if isinstance(r, dict)]
    if isinstance(data, dict):
        for key in ("victims", "data", "results", "items"):
            if isinstance(data.get(key), list):
                return [r for r in data[key] if isinstance(r, dict)]
    return []


def when(value):
    text = str(value or "").strip()
    for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(text[:26].replace("Z", ""), fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    try:
        return dt.datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(UTC)
    except ValueError:
        return None


def key(name) -> str:
    """Normalised organisation name: lower case, no accents, no domain or legal suffix."""
    text = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode().lower()
    text = re.sub(r"https?://|www\.", "", text)
    words = [w for w in re.split(r"[^a-z0-9]+", text) if w and w not in SUFFIXES]
    return " ".join(words)


def name_of(r) -> str:
    return r.get("victim") or r.get("post_title") or r.get("name") or r.get("domain") or ""


def posted(r):
    for field in ("discovered", "published", "date"):
        d = when(r.get(field))
        if d:
            return d
    return None


def main() -> int:
    token = os.environ.get("RANSOMWARE_LIVE_TOKEN", "").strip()
    md = ["# ransomware.live: other views of Switzerland (counts only, no victim names)\n"]
    if not token:
        md.append("RANSOMWARE_LIVE_TOKEN missing.")
        Path(os.environ["REPORT_MD"]).write_text("\n".join(md), encoding="utf-8")
        return 0
    now = dt.datetime.now(UTC)
    status, data = get("/victims/?country=CH", token)
    ch = rows(data)
    md.append(f"CH: HTTP {status}, {len(ch)} records. Fields filled: "
              + ", ".join(f"{f} {n}" for f, n in Counter(k for r in ch for k, v in r.items() if v).most_common(25)) + "\n")

    for days in (30, 90, 365):
        recent = [r for r in ch if (p := posted(r)) and now - p <= dt.timedelta(days=days)]
        names = Counter(key(name_of(r)) for r in recent if key(name_of(r)))
        groups_per = defaultdict(set)
        for r in recent:
            groups_per[key(name_of(r))].add(str(r.get("group") or r.get("group_name") or "?"))
        md.append(f"\n## Last {days} days\n- posts: {len(recent)}\n- distinct organisations: {len(names)}"
                  f"\n- organisations posted more than once: {sum(1 for n in names.values() if n > 1)}"
                  f" (by two groups or more: {sum(1 for g in groups_per.values() if len(g) > 1)})")
        gaps, old = [], Counter()
        for r in recent:
            attack, post = when(r.get("attackdate")), posted(r)
            if attack and post and attack <= post:
                gap = (post - attack).days
                gaps.append(gap)
                if gap > 180:
                    old[str(r.get("group") or "?")[:40]] += 1
        if gaps:
            md.append(f"- claimed attack date given: {len(gaps)}/{len(recent)}; days from attack to post: "
                      f"median {statistics.median(gaps):.0f}, over 30 days {sum(g > 30 for g in gaps)}, "
                      f"over 180 days {sum(g > 180 for g in gaps)} (groups: {dict(old.most_common(5))})")
        press = sum(1 for r in recent if r.get("press"))
        md.append(f"- claims ransomware.live links to a press article: {press}")
        md.append("- groups: " + ", ".join(f"{g} {n}" for g, n in Counter(
            str(r.get("group") or "?")[:40] for r in recent).most_common(8)))

    # Claims of the last 90 days that match one of our incidents, by organisation name (in memory).
    items = json.loads((Path(__file__).resolve().parent.parent / "site" / "data" / "items.json").read_text("utf-8"))
    ours = {key(i.get("ai_target")) for i in items if i.get("ai_target") and i.get("category") == "incident"}
    ours.discard("")
    recent = [r for r in ch if (p := posted(r)) and now - p <= dt.timedelta(days=90)]
    claims = {key(name_of(r)) for r in recent} - {""}

    def matches(a: str, b: str) -> bool:
        wa, wb = set(a.split()), set(b.split())
        return bool(wa and wb) and (wa <= wb or wb <= wa)

    hit = sum(1 for c in claims if any(matches(c, o) for o in ours))
    md.append(f"\n## Press coverage, 90 days\n- distinct claimed organisations: {len(claims)}\n"
              f"- matching an organisation in our incidents (name, in memory): {hit}\n"
              f"- our incidents with an organisation (all kept articles): {len(ours)}")

    md.append("\n## Neighbours, posts in the last 365 days per million inhabitants")
    for code, pop in POPULATION.items():
        status, data = get(f"/victims/?country={code}", token) if code != "CH" else (200, ch)
        recent = [r for r in rows(data) if (p := posted(r)) and now - p <= dt.timedelta(days=365)]
        first = min((posted(r) for r in rows(data) if posted(r)), default=None)
        md.append(f"- {code}: HTTP {status}, {len(recent)} posts, {len(recent) / pop:.1f} per million"
                  f" (records go back to {first.date() if first else '?'})")

    report = "\n".join(md) + "\n"
    print(report)
    Path(os.environ["REPORT_MD"]).write_text(report, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
