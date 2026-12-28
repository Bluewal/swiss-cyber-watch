"""Do the figures and the lists of the page say the same thing, on the live data? Manual test (ai-eval.yml,
test "figures"). Reads the public data of swisscyberwat.ch and redoes, in Python, what the page (site/js/) does with it:
the incident log, the "Stories per day" chart, the incident tile and the map. Prints counts only, never a
title or an organisation: the run logs of the repository are public.
"""
import datetime as dt
import json
import os
import sys
import urllib.request
from collections import Counter
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collector"))
from outputs import lead_item  # noqa: E402

SITE = "https://swisscyberwat.ch/data/"
ZURICH = ZoneInfo("Europe/Zurich")


def get(name):
    req = urllib.request.Request(SITE + name, headers={"User-Agent": "swiss-cyber-watch-check/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def ts(iso):
    return dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))


def main():
    items, stats = get("items.json"), get("stats.json")
    periods = stats["periods"]
    now = ts(periods["generated"])
    lines, problems = [], 0

    def check(ok, text):
        nonlocal problems
        problems += not ok
        lines.append(f"- {'ok' if ok else '**PROBLEM**'}: {text}")

    # Story starts: the earliest Swiss-related article of each story, whatever the period (story_starts,
    # storyStarts in js/top.js).
    starts = {}
    for i in items:
        if i["swiss"] and (i["cluster"] not in starts or i["published"] < starts[i["cluster"]]):
            starts[i["cluster"]] = i["published"]

    for days in (7, 30, 90):
        F = periods[str(days)]
        since = now - dt.timedelta(days=days)
        period = [i for i in items if ts(i["published"]) >= since]  # inPeriod()
        swiss = {}
        for i in period:
            if i["swiss"]:
                swiss.setdefault(i["cluster"], []).append(i)
        lines.append(f"\n### {days} days\n")
        ids = F["incident_stories"]
        check(len(ids) == len(set(ids)), f"incident log: {len(ids)} lines, no story twice")
        # The page drops a listed story it cannot find among the period's Swiss stories (.filter(Boolean)).
        missing = [c for c in ids if c not in swiss]
        check(not missing, f"every line of the log found in the page's data ({len(missing)} missing)")
        new = [c for c in ids if ts(F["incident_started"][c]) >= since]
        check(len(new) == F["incidents"], f"incident tile {F['incidents']} = lines without \"since\" {len(new)}")
        # The "Stories per day" chart (renderDaily): stories begun in the period, incident by their lead.
        chart = Counter()
        for cid, group in swiss.items():
            if ts(starts[cid]) >= since:
                chart["incident" if lead_item(group)["category"] == "incident" else "other"] += 1
        check(chart["incident"] == F["incidents"], f"chart's incident bars {chart['incident']} = tile {F['incidents']}")
        check(chart["incident"] + chart["other"] <= F["stories"],
              f"chart's stories {chart['incident'] + chart['other']} (begun in the period) <= stories {F['stories']}")
        # Every story the log lists is an incident by the page's own rule too.
        not_inc = [c for c in ids if c in swiss and lead_item(swiss[c])["category"] != "incident"]
        check(not not_inc, f"every logged story is an incident on the page ({len(not_inc)} not)")
        # The map (incidentPlaces): incident stories by place, from all their articles in the period, Swiss
        # or not; the collector's places count Swiss articles only.
        inc = set(ids)
        page_map, swiss_map = Counter(), Counter()
        for cid in inc:
            for p in {p for i in period if i["cluster"] == cid for p in i.get("places") or []}:
                page_map[p] += 1
            for p in {p for i in swiss.get(cid, []) for p in i.get("places") or []}:
                swiss_map[p] += 1
        diff = sum(1 for p in set(page_map) | set(swiss_map) if page_map[p] != swiss_map[p])
        check(diff == 0, f"map: {sum(page_map.values())} incident marks; places that a non-Swiss article adds: {diff}")
        coll = {r["name"]: r["incidents"] for r in F["places"] if r["incidents"]}
        diff = sum(1 for p in set(coll) | set(swiss_map) if coll.get(p, 0) != swiss_map[p])
        check(diff == 0, f"map: places where the collector's count differs from the map's: {diff}")
        # Day of a story: the page counts by the reader's calendar day (localDay in js/core.js, since 19.12.2026),
        # like the log's day headings; before, the charts counted by UTC day and moved these to the day before.
        begun = [ts(starts[c]) for c in swiss if ts(starts[c]) >= since]
        shifted = sum(1 for t in begun if t.date() != t.astimezone(ZURICH).date())
        lines.append(f"- info: stories begun between midnight and 1 or 2 a.m. Swiss time: {shifted} of {len(begun)}")

    # Dates without a time (a feed giving a day only): they land at midnight, and a wrong time zone moves them.
    midnight = Counter()
    for i in items:
        t = ts(i["published"])
        if (t.hour, t.minute, t.second) == (0, 0, 0):
            midnight["00:00 UTC"] += 1
        if t.astimezone(ZURICH).time() == dt.time(0, 0):
            midnight["00:00 Swiss"] += 1
    lines.append(f"\n### Dates\n\n- {len(items)} articles; at exactly 00:00 UTC: {midnight['00:00 UTC']}; "
                 f"at exactly 00:00 Swiss time: {midnight['00:00 Swiss']}")
    late = sum(1 for i in items if i.get("first_seen") and ts(i["first_seen"]) - ts(i["published"]) > dt.timedelta(days=2))
    future = sum(1 for i in items if ts(i["published"]) > now + dt.timedelta(minutes=5))
    lines.append(f"- found more than 2 days after publication: {late}; dated in the future: {future}")

    report = f"# Figures and lists\n\nData of {periods['generated']}. Problems: {problems}.\n" + "\n".join(lines) + "\n"
    print(report)
    if os.environ.get("REPORT_MD"):
        Path(os.environ["REPORT_MD"]).write_text(report, encoding="utf-8")


if __name__ == "__main__":
    main()
