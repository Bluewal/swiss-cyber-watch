"""Output files the site reads: stats, latest, history, periods, summary and the Atom feeds.
"""
from __future__ import annotations

import datetime as dt
import math
import re
from collections import defaultdict

from common import KEEP_DAYS, iso, parse_iso
from stories import story_starts
from places import place_patterns, places_in


LATEST_COUNT = 5



CATEGORIES = ("incident", "law", "advisory", "policy", "other")


def build_stats(items: list[dict], now: dt.datetime) -> dict:
    def window(days):
        start = now - dt.timedelta(days=days)
        return [i for i in items if parse_iso(i["published"]) >= start]

    # Stories per day, counted like the dashboard's key figures: Swiss-related stories, grouped from
    # their Swiss-related articles, on the day of the first one, labelled by their headline.
    daily = defaultdict(lambda: {"incident": 0, "other": 0})
    groups: dict[str, list[dict]] = {}
    for item in window(90):
        if item["swiss"]:
            groups.setdefault(item["cluster"], []).append(item)
    starts = story_starts(items)  # a story that began before the 90 days is not counted again
    for cid, group in groups.items():
        day = starts[cid][:10]
        daily[day]["incident" if lead_item(group)["category"] == "incident" else "other"] += 1
    days = []
    for offset in range(89, -1, -1):
        day = (now - dt.timedelta(days=offset)).date().isoformat()
        days.append({"day": day, **daily.get(day, {"incident": 0, "other": 0})})

    return {"daily": days}


def build_latest(items: list[dict]) -> list[dict]:
    """A few recent, Swiss-related stories for the homepage widget. Never ransomware claims."""
    stories: dict[str, list[dict]] = {}
    for item in items:  # newest first
        if item["swiss"] and item["category"] != "other":
            stories.setdefault(item["cluster"], []).append(item)
    picked = []
    for group in list(stories.values())[:LATEST_COUNT]:
        lead = lead_item(group)
        picked.append({k: lead[k] for k in ("title", "link", "source_name", "lang", "category")}
                      | {"published": group[0]["published"]})
    return picked


MAP_W, MAP_H, MAP_STEP = 640, 400, 0.05


def _inside(x: float, y: float, poly: list) -> bool:
    hit = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            hit = not hit
        j = i
    return hit


def month_start(day: dt.date) -> dt.date:
    return day.replace(day=1)


def next_month(day: dt.date) -> dt.date:
    return (day.replace(day=28) + dt.timedelta(days=4)).replace(day=1)


def build_history(previous: dict | None, items: list[dict], stats: dict, radar: dict | None,
                  now: dt.datetime) -> dict:
    """Monthly totals kept for good: counts and averages only, never titles or names.

    Articles are deleted after KEEP_DAYS and the ransomware and Radar series cover 90 days, so a
    month is (re)computed from a series only while that series still covers the whole month; after
    that its stored value is kept as it is. Press counts are left out for months before the first
    collection (feeds only listed their latest items then) and flagged partial for the month of the
    first collection."""
    months = {m: dict(v) for m, v in ((previous or {}).get("months") or {}).items() if isinstance(v, dict)}
    today = now.date()
    start = parse_iso(stats.get("collection_start") or iso(now)).date()

    def covered(first: dt.date, days: int) -> bool:
        return first >= today - dt.timedelta(days=days)

    def touch(m: dt.date) -> dict:
        row = months.setdefault(m.strftime("%Y-%m"), {})
        row["complete"] = next_month(m) <= today
        return row

    # Press: Swiss stories, grouped from their Swiss-related articles only (as on the dashboard),
    # counted in the month of their first Swiss article.
    groups: dict[str, list[dict]] = {}
    for item in items:
        if item["swiss"]:
            groups.setdefault(item["cluster"], []).append(item)
    first_month: dict[str, list[list[dict]]] = {}
    for group in groups.values():
        first = min(parse_iso(i["published"]) for i in group).date()
        first_month.setdefault(month_start(first).isoformat(), []).append(group)
    m = month_start(start)
    while m <= today:
        if covered(m, KEEP_DAYS - 5):
            stories = first_month.get(m.isoformat(), [])
            row = touch(m)
            row["press"] = {
                "stories": len(stories),
                "by_category": {c: sum(1 for g in stories if lead_item(g)["category"] == c) for c in CATEGORIES},
                "official": sum(1 for g in stories if any(i["kind"] == "official" for i in g)),
                "partial": m < month_start(start) or (m == month_start(start) and start.day > 1),
            }
        m = next_month(m)

    def series_months(daily: dict, days: int):
        """Months fully covered by a daily series of `days` days, with that month's (day, value) pairs."""
        out = {}
        for key, value in daily.items():
            out.setdefault(month_start(dt.date.fromisoformat(key)), []).append((key, value))
        return {m: rows for m, rows in out.items() if covered(m, days - 2)}

    # Ransomware: claims per month, from the 90-day daily counts (days without claims are absent).
    rw_daily = ((stats.get("ransomware") or {}).get("daily90")) or {}
    oldest = today - dt.timedelta(days=88)
    m = month_start(oldest) if month_start(oldest) >= oldest else next_month(oldest)
    while m <= today:
        rows = [v for k, v in rw_daily.items() if month_start(dt.date.fromisoformat(k)) == m]
        if stats.get("ransomware"):
            touch(m)["ransomware_claims"] = sum(rows)
        m = next_month(m)

    # Cloudflare Radar: average share and median rank of the days stored for the month.
    for m, rows in series_months((radar or {}).get("daily") or {}, 90).items():
        shares = [v["share"] for _, v in rows]
        ranks = sorted(v["rank"] for _, v in rows if v.get("rank"))
        touch(m)["radar"] = {"share_avg": round(sum(shares) / len(shares), 4),
                             "rank_median": ranks[len(ranks) // 2] if ranks else None,
                             "days": len(rows)}

    return {"months": dict(sorted(months.items())),
            "note": "Monthly totals only. press: Swiss stories by first month (partial = collection started "
                    "during that month); ransomware_claims: Ransomware.live claims against Swiss "
                    "organisations; radar: Switzerland's share of web attacks mitigated by Cloudflare."}


PERIODS = (7, 30, 90)


def period_figures(items: list[dict], patterns, now: dt.datetime, days: int) -> dict:
    """Every figure the dashboard shows for a period, counted once, here.

    A story is grouped from its Swiss-related articles only, and labelled by their headline
    (lead_item). The page and the lucienpannatier.ch section only display these numbers."""
    since = now - dt.timedelta(days=days)
    recent = [i for i in items if parse_iso(i["published"]) >= since]
    starts = story_starts(items)
    groups: dict[str, list[dict]] = {}
    for item in recent:
        if item["swiss"]:
            groups.setdefault(item["cluster"], []).append(item)

    def newest(group):
        return max(i["published"] for i in group)

    # Incident stories, the most recently reported first (a new article puts a story back on top),
    # then the most covered: a watch is read for what is new; the card shows how many outlets.
    incidents = sorted((cid for cid, g in groups.items() if lead_item(g)["category"] == "incident"),
                       key=lambda cid: (-parse_iso(newest(groups[cid])).timestamp(),
                                        -len({outlet(i) for i in groups[cid]})))
    places = {}
    for cid, group in groups.items():
        # A story is in every place one of its articles names.
        named = {p for i in group for p in (i["places"] if "places" in i else places_in(i["title"], patterns))}
        for place, _ in patterns:
            if place["name"] not in named:
                continue
            row = places.setdefault(place["name"], {"name": place["name"], "stories": 0, "incidents": 0,
                                                    "last": cid, "newest": newest(group), "started": ""})
            row["stories"] += 1
            # New in the period, as the key figure: the map's points add up to it (27.12.2026; earlier incidents still in
            # the news used to count here and not there).
            if lead_item(group)["category"] == "incident" and parse_iso(starts[cid]) >= since:
                row["incidents"] += 1
                # When the latest incident there began (its first article), not when it was last covered:
                # a map says where and when it hit; a late repeat by another outlet is not a new attack.
                row["started"] = max(row["started"], starts.get(cid) or min(i["published"] for i in group))
            if newest(group) > row["newest"]:
                row["last"], row["newest"] = cid, newest(group)
    # The key figure counts incidents first reported in the period; the list also shows the follow-ups
    # of earlier incidents (started before the period, or on an earlier day), marked as updates.
    new_incidents = [cid for cid in incidents if parse_iso(starts[cid]) >= since]
    return {
        "stories": len(groups),
        "incidents": len(new_incidents),
        "incident_started": {cid: starts[cid] for cid in incidents},
        "official": len({i["cluster"] for i in recent if i["kind"] == "official"}),
        "incident_stories": incidents,
        "places": sorted(places.values(), key=lambda r: (-r["stories"], r["name"])),
    }


def check_periods(periods: dict) -> list[str]:
    """The figures must agree across periods: an incident first reported in the last 7 days is also one in
    30 and 90 days, and every listed incident story has an incident start. Anything else is a bug."""
    problems = []
    new = {d: {c for c, t in periods[str(d)]["incident_started"].items()
               if parse_iso(t) >= parse_iso(periods["generated"]) - dt.timedelta(days=d)} for d in PERIODS}
    for short, long in zip(PERIODS, PERIODS[1:]):
        if not new[short] <= new[long]:
            problems.append(f"{len(new[short] - new[long])} incident(s) counted in {short} days but not in {long}")
    for d in PERIODS:
        if len(new[d]) != periods[str(d)]["incidents"]:
            problems.append(f"{d}-day incidents figure does not match its list")
    return problems


def check_week(week: dict | None) -> list[str]:
    """The week block of latest.json (lucienpannatier.ch): its daily bars add up to its headline figure."""
    if not week:
        return []
    bars = sum(d["incidents"] for d in week.get("daily", []))
    if bars != week["counts"]["incidents"]:
        return [f"week block: daily bars add up to {bars} incidents, the headline says {week['counts']['incidents']}"]
    return []


def build_periods(items: list[dict], places_cfg: dict, now: dt.datetime) -> dict:
    patterns = place_patterns(places_cfg)
    periods = {"generated": iso(now)}
    for d in PERIODS:
        periods[str(d)] = period_figures(items, patterns, now, d)
    return periods


def build_summary(items: list[dict], stats: dict, places_cfg: dict, now: dt.datetime) -> dict:
    """Compact, factual summary for the section on lucienpannatier.ch: the dashboard's 30-day figures
    (counted once, in period_figures) and a dot-matrix map of the incidents."""
    figures = (stats.get("periods") or {}).get("30") or period_figures(items, place_patterns(places_cfg), now, 30)
    counts = {"stories": figures["stories"], "incidents": figures["incidents"]}

    k = math.cos(math.radians(46.8))
    x0, x1, y0, y1 = 5.9 * k, 10.55 * k, 47.86, 45.76
    sx = lambda x: round((x - x0) / (x1 - x0) * MAP_W)
    sy = lambda y: round((y0 - y) / (y0 - y1) * MAP_H)
    poly = [(lon * k, lat) for lon, lat in places_cfg.get("outline", [])]
    dots = []
    if poly:
        lat = 47.84
        while lat >= 45.78:
            x = 5.9 * k
            while x <= 10.55 * k:
                if _inside(x, lat, poly):
                    dots.append([sx(x), sy(lat)])
                x += MAP_STEP
            lat -= MAP_STEP

    # Incidents only, like the dashboard's map since 17.12.2026. "stories" (the point's size on the homepage)
    # is the number of incidents there, so both fields agree.
    where = {p["name"]: p for p in places_cfg.get("places", [])}
    marks = {r["name"]: {"name": r["name"], "x": sx(where[r["name"]]["lon"] * k), "y": sy(where[r["name"]]["lat"]),
                         "stories": r["incidents"], "incidents": r["incidents"]}
             for r in figures["places"] if r["name"] in where and r["incidents"]}

    rw = stats.get("ransomware") or {}
    return {
        "week": week_summary(items, stats, places_cfg, now, sx, sy, k),
        "window_days": 30,
        "collection_start": stats.get("collection_start"),
        "counts": counts,
        "ransomware_30d": rw.get("last30"),
        "ransomware_top_group_30d": rw.get("top_group_30d"),
        "map": {"w": MAP_W, "h": MAP_H, "dots": dots,
                "places": sorted(marks.values(), key=lambda r: (-r["stories"], r["name"]))},
    }


def week_summary(items: list[dict], stats: dict, places_cfg: dict, now: dt.datetime, sx, sy, k) -> dict:
    """The last 7 days for the lucienpannatier.ch section, as the dashboard shows them by default (20.12.2026):
    its figures, incidents and ransomware claims per day, the places hit (with the start of their latest
    incident, for the map's heat and its 24-hour pings, and their newest article) and the latest incident stories. Counted in period_figures, as the page."""
    fig = (stats.get("periods") or {}).get("7") or period_figures(items, place_patterns(places_cfg), now, 7)
    since = now - dt.timedelta(days=7)
    # Every calendar day the rolling 7 days touch (8 unless it is exactly midnight UTC), so that the bars
    # add up to the headline figure: an incident first reported 6 days and 20 hours ago still has its day.
    days = [(since.date() + dt.timedelta(days=n)).isoformat() for n in range((now.date() - since.date()).days + 1)]
    started = [s for s in (fig.get("incident_started") or {}).values() if parse_iso(s) >= since]
    daily90 = (stats.get("ransomware") or {}).get("daily90") or {}
    where = {p["name"]: p for p in places_cfg.get("places", [])}
    places = [{"name": r["name"], "x": sx(where[r["name"]]["lon"] * k), "y": sy(where[r["name"]]["lat"]),
               "incidents": r["incidents"], "newest": r["newest"], "started": r.get("started") or r["newest"]}
              for r in fig["places"] if r["name"] in where and r["incidents"]]
    groups: dict[str, list[dict]] = {}
    for item in items:
        if item["swiss"]:
            groups.setdefault(item["cluster"], []).append(item)
    latest = []
    for cid in (fig.get("incident_stories") or [])[:4]:
        group = [i for i in groups.get(cid, []) if parse_iso(i["published"]) >= since] or groups.get(cid, [])
        if not group:
            continue
        lead = lead_item(group)
        named = [p for i in group for p in i.get("places") or []]
        start = (fig.get("incident_started") or {}).get(cid)
        latest.append({"title": lead["title"], "link": lead["link"], "source_name": lead["source_name"],
                       "lang": lead["lang"], "org": next((i.get("org") or i["ai_target"] for i in [lead, *group] if i.get("org") or i.get("ai_target")), ""),
                       "place": lead.get("town") or (named[0] if named else ""), "sources": len({outlet(i) for i in group}),
                       "newest": max(i["published"] for i in group),
                       # First reported on an earlier day than its latest article: shown "since <day>", as on the page.
                       "since": start if start and start[:10] < max(i["published"] for i in group)[:10] else None})
    return {
        "days": 7,
        "counts": {"stories": fig["stories"], "incidents": fig["incidents"]},
        "daily": [{"day": d, "incidents": sum(1 for s in started if s[:10] == d), "ransomware": int(daily90.get(d, 0))}
                  for d in days],
        "ransomware": sum(int(daily90.get(d, 0)) for d in days),
        "places": sorted(places, key=lambda r: (-r["incidents"], r["name"])),
        "incidents": latest,
    }


FEED_COUNT = 50
SITE = "https://swisscyberwat.ch"
FEED_ID_BASE = "https://watch.lucienpannatier.ch"  # never change: identifies the feeds to readers
LANG_RANK = {"fr": 0, "en": 1, "de": 2, "it": 3}  # headline shown for a story: French, then English, then German, then Italian


def outlet(item: dict) -> str:
    """The outlet of an article, not the feed it was read in: "ICTjournal (news)" and "ICTjournal (articles)" are one.
    Same rule in site/js/core.js and functions/_lib/register.mjs (tests/test_one_rule.py)."""
    return re.sub(r"\s*\([^)]*\)$", "", item["source_name"])


def lead_item(group: list[dict]) -> dict:
    """The item whose title represents a story, and whose category is the story's: an incident report
    first (a story with one is an incident, whatever the comments or explainers around it), a recap of
    several incidents after the others, then the preferred language, then the newest. Same rule as clusters() in site/js/core.js."""
    return min(group, key=lambda i: (i["category"] != "incident", bool(i.get("recap")), LANG_RANK.get(i["lang"], 3),
                                     -parse_iso(i["published"]).timestamp()))


CATEGORY_LABEL = {"incident": "Incident", "law": "Law enforcement", "advisory": "Advisory",
                  "policy": "Policy", "other": "Context"}


FEEDS = {  # file -> (title, subtitle, keep only stories whose lead item is in this category)
    "feed.xml": ("Swiss Cyber Watch",
                 "Swiss cyber news, incidents and official publications. Original titles, links to the sources.", None),
    "feed-incidents.xml": ("Swiss Cyber Watch: incidents",
                           "Cyber incidents involving Switzerland, as reported by the press. Original titles, links to the sources.",
                           "incident"),
}


def build_atom(items: list[dict], name: str = "feed.xml") -> str:
    """Atom feed: one entry per story (Swiss-related), linking to the original article. The incidents feed
    keeps the stories counted as incidents on the dashboard (lead item in the incident category)."""
    from xml.sax.saxutils import escape, quoteattr
    title, subtitle, only = FEEDS[name]
    stories: dict[str, list[dict]] = {}
    for item in items:  # newest first
        if item["swiss"]:
            stories.setdefault(item["cluster"], []).append(item)
    if only:
        stories = {cid: g for cid, g in stories.items() if lead_item(g)["category"] == only}
    entries = []
    for cluster, group in list(stories.items())[:FEED_COUNT]:
        lead = lead_item(group)
        sources = list(dict.fromkeys(outlet(i) for i in group))
        summary = f"{CATEGORY_LABEL.get(lead['category'], lead['category'])} · {', '.join(sources)}"
        if len(group) > 1:
            summary += f" · {len(group)} articles"
        entries.append(
            "  <entry>\n"
            # Entry ids keep the first domain on purpose: a feed reader that saw an entry must
            # recognise it, so changing them would show every story again.
            f"    <id>tag:watch.lucienpannatier.ch,2026:{escape(cluster)}</id>\n"
            f"    <title>{escape(lead['title'])}</title>\n"
            f"    <link rel=\"alternate\" href={quoteattr(lead['link'])}/>\n"
            # published: when the story began (its first article); updated: its latest article. A reader
            # can tell a new story from news on an earlier one (RFC 4287).
            f"    <published>{min(i['published'] for i in group)}</published>\n"
            f"    <updated>{group[0]['published']}</updated>\n"
            f"    <category term={quoteattr(lead['category'])}/>\n"
            f"    <summary>{escape(summary)}</summary>\n"
            "  </entry>")
    # Feed date = newest story in it, not the run time, so an unchanged run leaves the file unchanged.
    newest = [g[0]["published"] for g in list(stories.values())[:FEED_COUNT]]
    updated = max(newest) if newest else "2026-12-14T00:00:00Z"
    # Feed ids keep the first domain, like the entry ids: feed readers must see the same feed.
    feed_id = f"{FEED_ID_BASE}/" if name == "feed.xml" else f"{FEED_ID_BASE}/{name}"
    return ("<?xml version=\"1.0\" encoding=\"utf-8\"?>\n"
            "<feed xmlns=\"http://www.w3.org/2005/Atom\" xml:lang=\"en\">\n"
            f"  <title>{escape(title)}</title>\n"
            f"  <subtitle>{escape(subtitle)}</subtitle>\n"
            f"  <id>{feed_id}</id>\n"
            f"  <link rel=\"alternate\" href=\"{SITE}/\"/>\n"
            f"  <link rel=\"self\" href=\"{SITE}/{name}\"/>\n"
            f"  <updated>{updated}</updated>\n"
            "  <author><name>Lucien Pannatier</name><uri>https://lucienpannatier.ch</uri></author>\n"
            + "\n".join(entries) + "\n</feed>\n")
