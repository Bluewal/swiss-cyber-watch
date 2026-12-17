"""Figures from other services: ransomware.live (aggregates only, never a victim name), CISA KEV
and Cloudflare Radar.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import urllib.error
import urllib.request
from collections import Counter

from common import FeedError, MAX_BYTES, SPACE_RE, TIMEOUT, USER_AGENT, UTC, fetch, iso, parse_date


def ransomware_aggregates(payload, now: dt.datetime) -> dict:
    """Reduce a ransomware.live response to counts. Victim names are discarded."""
    records = payload
    if isinstance(payload, dict):
        records = payload.get("victims") or payload.get("data") or payload.get("results") or payload.get("items") or []
    if not isinstance(records, list):
        raise FeedError("unexpected ransomware payload")

    dates, groups, sectors, groups30 = [], Counter(), Counter(), Counter()
    for record in records:
        if not isinstance(record, dict):
            continue
        when = None
        # When the claim was posted, not the attack date the group claims: the page counts posts.
        for key in ("discovered", "published", "date", "attackdate"):
            when = parse_date(str(record.get(key) or ""))
            if when:
                break
        if not when or when > now + dt.timedelta(days=1):
            continue
        dates.append(when)
        group_name = str(record.get("group") or record.get("group_name") or "unknown").strip()[:40] or "unknown"
        if now - when <= dt.timedelta(days=30):
            groups30[group_name] += 1
        if now - when <= dt.timedelta(days=90):
            group = str(record.get("group") or record.get("group_name") or "unknown").strip()[:40]
            sector = str(record.get("activity") or record.get("sector") or "").strip()[:40]
            groups[group or "unknown"] += 1
            if sector and sector.lower() not in ("not found", "unknown", "n/a"):
                sectors[sector] += 1

    def between(start, end):
        return sum(1 for d in dates if start <= d < end)

    last30 = between(now - dt.timedelta(days=30), now + dt.timedelta(days=1))
    jan1 = dt.datetime(now.year, 1, 1, tzinfo=UTC)
    ytd = between(jan1, now + dt.timedelta(days=1))
    # No year-over-year figures: the completeness of past years in the source cannot be verified.
    top30 = groups30.most_common(1)
    top_group_30d = {"name": top30[0][0], "count": top30[0][1]} if top30 else None

    daily = Counter(d.date().isoformat() for d in dates if now - d <= dt.timedelta(days=90))
    weeks = []
    for w in range(12, -1, -1):
        start = (now - dt.timedelta(days=now.weekday(), weeks=w)).replace(hour=0, minute=0, second=0, microsecond=0)
        weeks.append({"week": start.date().isoformat(), "count": between(start, start + dt.timedelta(days=7))})

    return {
        "last30": last30,
        "ytd": ytd,
        "year": now.year,
        "top_group_30d": top_group_30d,
        "weekly": weeks,
        "daily90": dict(sorted(daily.items())),
        "top_groups_90d": [{"name": g, "count": c} for g, c in groups.most_common(8)],
        "top_sectors_90d": [{"name": s, "count": c} for s, c in sectors.most_common(6)],
    }


def collect_ransomware(config: dict, now: dt.datetime, fetcher=fetch) -> tuple[dict | None, dict]:
    health = {"id": config["id"], "name": config["name"], "kind": "ransomware",
              "verified": True, "ok": False, "url": config["url"], "entries": 0, "kept": 0, "error": None}
    if not config.get("enabled"):
        health["error"] = "disabled"
        return None, health
    # The PRO API (free, a personal token, no delay on new claims) when the token is set; the legacy
    # public API otherwise, or when the PRO one fails (noted in the error field, the source stays up).
    token = os.environ.get("RANSOMWARE_LIVE_TOKEN", "").strip()
    attempts = ([(config["url_pro"], {"X-API-KEY": token})] if token and config.get("url_pro") else []) + [(config["url"], None)]
    errors, aggregates = [], None
    for url, headers in attempts:
        try:
            raw = fetcher(url, headers=headers) if headers else fetcher(url)
            aggregates = ransomware_aggregates(json.loads(raw.decode("utf-8")), now)
            health["url"] = url
            break
        except (FeedError, ValueError, UnicodeDecodeError, TypeError) as exc:
            errors.append(f"{'PRO API' if headers else 'legacy API'}: {str(exc)[:200] or type(exc).__name__}")
    if aggregates is None:
        health["error"] = "; ".join(errors)[:300]
        return None, health
    health["ok"] = True
    health["error"] = "; ".join(errors)[:300] or None
    health["entries"] = aggregates["ytd"]
    aggregates["attribution"] = config["attribution"]
    return aggregates, health



KEV_URLS = ("https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json",
            # Official mirror, used when cisa.gov refuses or does not answer.
            "https://raw.githubusercontent.com/cisagov/kev-data/main/known_exploited_vulnerabilities.json")
KEV_DAYS = 90
CVE_RE = re.compile(r"^CVE-\d{4}-\d{4,7}$")


def kev_entries(payload, now: dt.datetime) -> list[dict]:
    """Entries added to the catalogue in the last KEV_DAYS days, with the displayed fields only."""
    rows = payload.get("vulnerabilities") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        raise FeedError("unexpected KEV payload")
    since = (now - dt.timedelta(days=KEV_DAYS)).date()
    kept = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        cve, added = str(row.get("cveID", "")).strip(), str(row.get("dateAdded", ""))[:10]
        try:
            day = dt.date.fromisoformat(added)
        except ValueError:
            continue
        if not CVE_RE.match(cve) or day < since or day > now.date():
            continue
        clip = lambda v: SPACE_RE.sub(" ", str(v or "")).strip()[:160]
        kept.append({"cve": cve, "added": added, "vendor": clip(row.get("vendorProject")),
                     "product": clip(row.get("product")), "name": clip(row.get("vulnerabilityName")),
                     "ransomware": str(row.get("knownRansomwareCampaignUse", "")).strip().lower() == "known"})
    # Newest first; on the same day, the ones CISA links to ransomware campaigns first.
    kept.sort(key=lambda r: (r["added"], r["ransomware"], r["cve"]), reverse=True)
    return kept


def collect_kev(previous: dict | None, now: dt.datetime, fetcher=fetch) -> tuple[dict | None, dict]:
    health = {"id": "cisa-kev", "name": "CISA KEV catalog", "kind": "kev", "verified": True, "ok": False,
              "url": "https://www.cisa.gov/known-exploited-vulnerabilities-catalog", "entries": 0, "kept": 0, "error": None}
    errors = []
    for url in KEV_URLS:
        try:
            payload = json.loads(fetcher(url).decode("utf-8"))
            entries = kev_entries(payload, now)
        except (FeedError, ValueError, UnicodeDecodeError) as exc:
            errors.append(f"{url}: {str(exc)[:120] or type(exc).__name__}")
            continue
        health.update(ok=True, entries=len(payload["vulnerabilities"]), kept=len(entries))
        return {"items": entries, "catalog_version": str(payload.get("catalogVersion", ""))[:20],
                "attribution": "https://www.cisa.gov/known-exploited-vulnerabilities-catalog"}, health
    health["error"] = "; ".join(errors)[:300]
    return previous or None, health



RADAR_URL = ("https://api.cloudflare.com/client/v4/radar/attacks/layer7/top/locations/target"
             "?dateStart={start}&dateEnd={end}&limit=100&format=json")
RADAR_DAYS = 90        # history kept and back-filled
RADAR_SETTLE_DAYS = 2  # the last days are fetched again: Radar may still revise them
RADAR_MAX_CALLS = 100  # per run, so a first run back-fills 90 days and later runs make 2 or 3 calls


def radar_fetch(url: str, token: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json",
                                                   "Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            data = response.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as exc:
        raise FeedError(f"HTTP {exc.code}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise FeedError(type(exc).__name__) from None
    if len(data) > MAX_BYTES:
        raise FeedError("response too large")
    return data


def radar_day(payload) -> dict:
    """Switzerland's row in one day's ranking of target countries: share in % and rank.
    The location filter of Radar's time series applies to the attack's origin, not its target, so
    the target view is built from the daily target ranking. Not in the top 100: share 0, no rank."""
    if not isinstance(payload, dict) or not payload.get("success"):
        raise FeedError("unexpected Radar payload")
    rows = (payload.get("result") or {}).get("top_0")
    if not isinstance(rows, list):
        raise FeedError("unexpected Radar payload")
    for row in rows:
        if isinstance(row, dict) and row.get("targetCountryAlpha2") == "CH":
            return {"share": round(float(row["value"]), 4), "rank": int(row["rank"])}
    return {"share": 0.0, "rank": None}


def collect_radar(previous: dict | None, now: dt.datetime, token: str | None,
                  fetcher=radar_fetch) -> tuple[dict | None, dict]:
    health = {"id": "cloudflare-radar", "name": "Cloudflare Radar", "kind": "radar", "verified": True,
              "ok": False, "url": "https://radar.cloudflare.com/security/ch", "entries": 0, "kept": 0, "error": None}
    daily = {}
    for day, row in ((previous or {}).get("daily") or {}).items():
        if isinstance(row, dict) and isinstance(row.get("share"), (int, float)):
            daily[day] = {"share": float(row["share"]),
                          "rank": row["rank"] if isinstance(row.get("rank"), int) else None}
    today = now.date()
    days = [today - dt.timedelta(days=n) for n in range(RADAR_DAYS, 0, -1)]
    keep = {d.isoformat() for d in days}
    daily = {d: v for d, v in daily.items() if d in keep}
    if not token:
        health["error"] = "no token"
        return ({"daily": dict(sorted(daily.items())), "attribution": "https://radar.cloudflare.com/security/ch"}
                if daily else None), health
    todo = [d for d in days if d.isoformat() not in daily or (today - d).days <= RADAR_SETTLE_DAYS]
    calls = 0
    try:
        for d in todo[-RADAR_MAX_CALLS:]:
            start = dt.datetime.combine(d, dt.time(), tzinfo=UTC)
            url = RADAR_URL.format(start=iso(start), end=iso(start + dt.timedelta(days=1)))
            daily[d.isoformat()] = radar_day(json.loads(fetcher(url, token).decode("utf-8")))
            calls += 1
    except (FeedError, ValueError, KeyError, TypeError, UnicodeDecodeError) as exc:
        health["error"] = str(exc)[:300] or type(exc).__name__
    health["ok"] = health["error"] is None
    health["entries"] = calls
    if not daily:
        return None, health
    return {"daily": dict(sorted(daily.items())),
            "attribution": "https://radar.cloudflare.com/security/ch"}, health


RANSOMWARE_FIELDS = {"last30", "ytd", "year", "top_group_30d", "weekly", "daily90",
                     "top_groups_90d", "top_sectors_90d", "attribution"}


def assert_no_victim_names(ransomware: dict | None) -> None:
    """Belt and braces: the ransomware block may only hold counts and group/sector labels."""
    if not ransomware:
        return
    extra = set(ransomware) - RANSOMWARE_FIELDS
    if extra:
        raise SystemExit(f"refusing to write unexpected ransomware fields: {sorted(extra)}")
