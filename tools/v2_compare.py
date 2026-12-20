"""Compare the former grouping (v1: stories.py, until 20.12.2026) with the event grouping (v2:
collector/events.py, live since 20.12.2026) on the expected answers of tests/gold.json. Offline, changes
nothing. A test of the grouping on real data: python3 tools/v2_compare.py.

Both get the same AI answers (those stored with each article) and the same Swiss flags and categories, so
the difference is the grouping alone. Each is run with the corrections by hand (as on the site) and
without the grouping ones (same_as, separate): how many merges by hand each still needs.

Score on pairs of articles: two articles are "together" when they are about one same Swiss incident
(gold: they share an event). Wrong merges and missed ones are listed.
"""
from __future__ import annotations

import copy
import itertools
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "collector"))
import events as ev  # noqa: E402
import stories  # noqa: E402
from common import load_json  # noqa: E402

DATA = ROOT / "site" / "data"


def load():
    items = load_json(DATA / "items.json", [])
    gold = load_json(ROOT / "tests" / "gold.json", {})["items"]
    ambiguous = stories.place_words(load_json(DATA / "places.json", {}))
    return items, gold, ambiguous


def strip_grouping(items):
    for i in items:
        for k in ("same_as", "separate"):
            i.pop(k, None)


def run_v1(items, ambiguous, hand=True):
    items = copy.deepcopy(items)
    if not hand:
        strip_grouping(items)
    items.sort(key=lambda i: (i["published"], i["id"]))
    for i in items:
        i.pop("cluster", None)
    stories.assign_clusters(items, ambiguous)
    stories.apply_groups(items)
    stories.apply_follow_ups(items, ambiguous)
    return {i["id"]: {i["cluster"]} for i in items}


def answers_from_v1(items, hand=True):
    """The AI answers stored with each article, in the form the v2 question gives them."""
    by_link = {i["link"]: i["id"] for i in items}
    out = {}
    for i in items:
        i["clean_title"] = ev.clean_title(i["title"], i["source"])
        fmt = ev.title_format(i["clean_title"])
        same = i.get("ai_same") or None
        if hand and i.get("same_as") in by_link:
            same = by_link[i["same_as"]]
        victims = [i["ai_target"]] if i.get("ai_target") and (i["category"] == "incident" or fmt != "article") else []
        out[i["id"]] = {"category": i["category"], "format": fmt, "victims": victims, "same": same}
    return out


def run_v2(items, ambiguous, hand=True):
    items = copy.deepcopy(items)
    if not hand:
        strip_grouping(items)
    answers = answers_from_v1(items, hand)
    # The aliases confirmed by hand, as the collector reads them.
    reg = ev.Registry(load_json(ROOT / "collector" / "entities.json", {}).get("entities"), ambiguous)
    events = ev.build_events(items, answers, reg)
    return {i["id"]: set(i["events"]) or {i["cluster"]} for i in items}, events, reg


def score(groups, gold, items):
    """groups: id -> set of group ids (an article in a roundup belongs to several)."""
    ids = [i["id"] for i in items if not gold[i["id"]].get("soft")]
    title = {i["id"]: i["title"] for i in items}
    tp = fp = fn = 0
    wrong, missed = [], []
    for a, b in itertools.combinations(ids, 2):
        g = bool(set(gold[a]["events"]) & set(gold[b]["events"]))
        p = bool(groups[a] & groups[b])
        if not (g or p) or not (gold[a]["events"] or gold[b]["events"]):
            continue  # pairs that touch no Swiss incident: the grouping of other stories, not scored here
        if g and p:
            tp += 1
        elif p:
            fp += 1
            wrong.append((title[a], title[b]))
        else:
            fn += 1
            missed.append((title[a], title[b], sorted(set(gold[a]["events"]) & set(gold[b]["events"]))))
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn) if tp + fn else 1.0
    # Swiss incidents counted: groups holding at least one article of a gold event, or an incident.
    incident_groups = {g for i in items if gold[i["id"]]["events"] for g in groups[i["id"]]}
    split = {e: len({g for i in items if e in gold[i["id"]]["events"] for g in groups[i["id"]]})
             for e in {e for x in gold.values() for e in x["events"]}}
    return {"precision": precision, "recall": recall, "pairs_wrong": fp, "pairs_missed": fn,
            "incidents": len(incident_groups), "split": {e: n for e, n in split.items() if n > 1},
            "wrong": wrong, "missed": missed}


def gold_incident_count(gold):
    return len({e for x in gold.values() for e in x["events"]})


def main() -> int:
    items, gold, ambiguous = load()
    site = {i["id"]: {i["cluster"]} for i in items}
    results = {
        "site (as published)": score(site, gold, items),
        "v1 rerun, with corrections": score(run_v1(items, ambiguous, True), gold, items),
        "v1 rerun, without grouping corrections": score(run_v1(items, ambiguous, False), gold, items),
        "v2, with corrections": score(run_v2(items, ambiguous, True)[0], gold, items),
        "v2, without grouping corrections": score(run_v2(items, ambiguous, False)[0], gold, items),
    }
    print(f"expected: {gold_incident_count(gold)} Swiss incidents\n")
    for name, r in results.items():
        print(f"{name:42} precision {r['precision']:.3f}  recall {r['recall']:.3f}  "
              f"wrong pairs {r['pairs_wrong']:3}  missed pairs {r['pairs_missed']:3}  incident groups {r['incidents']}")
    for name, r in results.items():
        print(f"\n== {name}")
        for a, b in r["wrong"][:40]:
            print(f"  WRONG  {a[:70]}  <->  {b[:70]}")
        seen = set()
        for a, b, e in r["missed"]:
            if tuple(e) in seen:
                continue
            seen.add(tuple(e))
            print(f"  SPLIT  {e}: e.g. {a[:60]}  /  {b[:60]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
