"""Weekly check: everything worth looking at, in one read-only report (docs/CHECKS.md says how to use it).

Changes nothing. Reads the repository only: the data files and the history of site/data/meta.json in git
(one version per collection that changed something). Prints a Markdown report: one section per check, each
with OK or LOOK, then the list of what to look at. The checks that need the network (the site itself,
GitHub Actions runs, the reference test) are done by hand from docs/CHECKS.md.

Usage: python3 tools/weekly_check.py [--days 7]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "collector"))
import collect  # noqa: E402

DATA = ROOT / "site" / "data"
BIG_STORY = 8          # a story of more articles than this, not an incident: probably unrelated articles chained
SOURCE_FAIL_SHARE = 0.25  # a source failing in more than this share of the runs is worth a look


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout


def meta_history(since: dt.datetime) -> list[dict]:
    """Every committed meta.json of the period, oldest first."""
    out = []
    for line in git("log", f"--since={since.isoformat()}", "--format=%H", "--reverse", "--", "site/data/meta.json").split():
        try:
            out.append(json.loads(git("show", f"{line}:site/data/meta.json")))
        except (json.JSONDecodeError, subprocess.CalledProcessError):
            pass
    return out


class Report:
    def __init__(self):
        self.lines: list[str] = []
        self.look: list[str] = []

    def section(self, title: str, problems: list[str], details: list[str]) -> None:
        self.lines.append(f"\n## {'LOOK' if problems else 'OK'} · {title}\n")
        self.lines += [f"- **{p}**" for p in problems]
        self.lines += details
        self.look += [f"{title}: {p}" for p in problems]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=7)
    args = parser.parse_args()
    now = dt.datetime.now(dt.timezone.utc)
    since = now - dt.timedelta(days=args.days)
    items = collect.load_json(DATA / "items.json", [])
    meta = collect.load_json(DATA / "meta.json", {})
    stats = collect.load_json(DATA / "stats.json", {})
    places_cfg = collect.load_json(DATA / "places.json", {})
    rules = collect.Rules(collect.load_json(collect.COLLECTOR / "keywords.json", {}))
    history = meta_history(since)
    recent = [i for i in items if collect.parse_iso(i["published"]) >= since]
    stories = collect.stories_by_cluster(items)
    r = Report()

    # 1. Collection: runs that wrote data, freshness, AI status, consistency problems.
    problems, details = [], []
    age = (now - collect.parse_iso(meta["generated"])).total_seconds() / 3600 if meta.get("generated") else None
    if age is None or age > 2:
        problems.append(f"last collection {age:.1f} h ago" if age is not None else "no collection time")
    expected = args.days * 48
    details.append(f"- Collections that changed data: {len(history)} in {args.days} days (at most {expected}; "
                   "a run with nothing new writes nothing)")
    fallback = sum(1 for m in history if (m.get("ai") or {}).get("fallback"))
    ai_failed = Counter((m.get("ai") or {}).get("error") for m in history if (m.get("ai") or {}).get("ok") is False)
    consistency = Counter(p for m in history for p in m.get("consistency") or [])
    if fallback:
        problems.append(f"AI fallback model used in {fallback} runs")
    if ai_failed:
        problems.append("AI failed: " + "; ".join(f"{e} ({n}x)" for e, n in ai_failed.most_common(3)))
    if consistency:
        problems += [f"consistency check: {p} ({n} runs)" for p, n in consistency.most_common(5)]
    unlabelled = [i for i in recent if not i.get("ai_category")]
    if unlabelled:
        problems.append(f"{len(unlabelled)} articles of the period without an AI answer (keyword rules used)")
    details.append(f"- AI: model {(meta.get('ai') or {}).get('model')}, fallback in {fallback} runs, "
                   f"{len(recent) - len(unlabelled)}/{len(recent)} articles of the period answered")
    r.section("Collection and AI", problems, details)

    # 2. Sources: failures over the period, and what each brings.
    problems, details = [], []
    runs, fails, errors = Counter(), Counter(), defaultdict(Counter)
    for m in history:
        for s in m.get("sources", []):
            if s.get("checked") and collect.parse_iso(s["checked"]) >= since:
                runs[s["id"]] += 1
                if not s.get("ok"):
                    fails[s["id"]] += 1
                    errors[s["id"]][(s.get("error") or "")[:80]] += 1
    names = {s["id"]: s.get("name", s["id"]) for s in meta.get("sources", [])}
    kinds = {s["id"]: s.get("kind") for s in meta.get("sources", [])}
    articles, unique, unique_inc, first_inc = Counter(), Counter(), Counter(), Counter()
    for story in stories.values():
        if not any(collect.parse_iso(i["published"]) >= since for i in story):
            continue
        srcs = {i["source"] for i in story}
        incident = any(i["swiss"] and i["category"] == "incident" for i in story)
        for i in story:
            articles[i["source"]] += 1
        if len(srcs) == 1:
            unique[next(iter(srcs))] += 1
            if incident:
                unique_inc[next(iter(srcs))] += 1
        if incident:
            first_inc[min(story, key=lambda i: i["published"])["source"]] += 1
    details.append("\n| Source | Failed runs | Articles | Stories only it has | Swiss incidents only it has | First on an incident |")
    details.append("|---|---|---|---|---|---|")
    for sid, name in names.items():
        if kinds.get(sid) not in ("press", "official"):
            continue
        share = fails[sid] / runs[sid] if runs[sid] else 0
        if share > SOURCE_FAIL_SHARE:
            top = errors[sid].most_common(1)[0][0] if errors[sid] else ""
            problems.append(f"{name} failed in {fails[sid]}/{runs[sid]} runs ({top})")
        details.append(f"| {name} | {fails[sid]}/{runs[sid]} | {articles[sid]} | {unique[sid]} | {unique_inc[sid]} | {first_inc[sid]} |")
    silent = [names[s] for s in names if not articles[s] and kinds.get(s) in ("press", "official")]
    if silent:
        details.append(f"\nNo article kept in the period: {', '.join(silent)} (fine for a quiet source; a look if it lasts)")
    r.section("Sources", problems, details)

    # 3. Incidents of the period: the list to read once by eye.
    problems, details = [], []
    check = collect.check_stories(items, collect.place_words(places_cfg))
    problems += [f"story check: {p}" for p in check]
    inc_stories = []
    for cid, story in stories.items():
        named = [i for i in story if i["swiss"] and i["category"] == "incident"]
        if not named:
            continue
        start = min(i["published"] for i in story)
        if collect.parse_iso(start) < since:
            continue
        orgs = sorted({i.get("ai_target") for i in named if i.get("ai_target")})
        places = sorted({p for i in story for p in i.get("places") or []})
        first = min(story, key=lambda i: i["published"])
        inc_stories.append((start, orgs, places, len(story), first))
    details.append(f"\n{len(inc_stories)} Swiss incident stories started in the period (30-day figure on the site: "
                   f"{(stats.get('periods') or {}).get('30', {}).get('incidents')}). Read once: one organisation each, none twice, each a real attack.\n")
    details.append("| Started | Organisation | Place | Articles | First headline |")
    details.append("|---|---|---|---|---|")
    for start, orgs, places, count, first in sorted(inc_stories):
        details.append(f"| {start[:10]} | {', '.join(orgs) or '—'} | {', '.join(places) or '—'} | {count} | [{first['title']}]({first['link']}) |")
    # Possible duplicates the check cannot see: two stories whose organisations share a word.
    ambiguous = collect.place_words(places_cfg)
    words = defaultdict(set)
    for start, orgs, _, _, first in inc_stories:
        for org in orgs:
            for w in collect.org_key(org) - ambiguous:  # not a kind ("university") nor a place: two of a town are no clue
                if len(w) >= 4 and not w.startswith("="):
                    words[w].add(first["cluster"])
    shared = {w: c for w, c in words.items() if len(c) > 1}
    problems += [f"two incident stories share the word '{w}' in their organisation: same organisation?"
                 for w in sorted(shared)]
    no_org = [s for s in inc_stories if not s[1]]
    if no_org:
        details.append("\nWith no organisation (fine for a wave or a person; a look otherwise): "
                       + "; ".join(s[4]["title"] for s in no_org))
    r.section("Incidents", problems, details)

    # 4. Possibly missed or wrong: where the AI and the keyword rules disagree on an incident.
    problems, details = [], []
    # Only articles whose story is not already a Swiss incident (another article may carry it), and only the
    # confusion seen in practice: an attack the AI took for a warning (17.12.2026: the restaurants' system).
    counted = {cid for cid, story in stories.items() if any(i["swiss"] and i["category"] == "incident" for i in story)}
    missed = [i for i in recent if i["category"] == "advisory" and rules.category(i["title"]) == "incident"
              and i["swiss"] and not i.get("corrected") and i["cluster"] not in counted]
    not_swiss = [i for i in recent if i["category"] == "incident" and not i["swiss"] and not i.get("corrected")
                 and (rules.is_swiss(i["title"]) or i.get("ai_swiss") == "unsure") and i["cluster"] not in counted]
    # The model named an attacked organisation (from the teaser) but kept the category from a vague headline
    # (19.12.2026: Blick "Sonne, Schnee und Cybercrime", the Feratel hack).
    named = [i for i in recent if i.get("ai_target") and i.get("ai_category") not in (None, "incident")
             and not i.get("corrected") and i["cluster"] not in counted]
    details.append(f"\nAn organisation named as attacked by the AI, but no incident ({len(named)}): a vague headline "
                   "over a real attack?")
    details += [f"- {i['category']}: [{i['title']}]({i['link']}) ({i.get('source_name')}, organisation: {i['ai_target']})"
                for i in named] or ["- none"]
    details.append(f"\nSwiss, an advisory for the AI, an incident for the keyword rules ({len(missed)}): an attack "
                   "taken for a warning, or a rightful warning (by an authority, a scam)?")
    details += [f"- {i['category']}: [{i['title']}]({i['link']}) ({i.get('source_name')})" for i in missed] or ["- none"]
    details.append(f"\nAn incident marked not Swiss although the rules or the AI see a doubt ({len(not_swiss)}): "
                   "a missed Swiss incident?")
    details += [f"- [{i['title']}]({i['link']}) ({i.get('source_name')}, AI swiss: {i.get('ai_swiss')})" for i in not_swiss] or ["- none"]
    if missed or not_swiss or named:
        problems.append(f"{len(missed) + len(not_swiss) + len(named)} articles to judge (a correction line each if wrong)")
    r.section("Possibly missed incidents", problems, details)

    # 4b. Same organisation? The AI model said two names with no word in common are one organisation: not
    #     applied by the collector (collector/events.py), listed here. Yes: add the alias to collector/entities.json.
    import copy
    import events
    registry = events.group(copy.deepcopy(items), collect.place_words(places_cfg),
                            collect.load_json(collect.COLLECTOR / "entities.json", {}).get("entities"))
    pending = [f"{p['name']!r} = {p['same_as']!r}?" for p in registry.pending]
    r.section("Same organisation? (to confirm)", [f"{len(pending)} name pairs to confirm"] if pending else [],
              [f"- {p}" for p in pending] + ["- Yes: add the name to the entity in collector/entities.json (once, for all"
                                             " articles). No: nothing to do, the two stay apart."])

    # 4c. Another attack on an organisation already hit? Within 90 days it joins the first incident.
    again = [i for i in recent if i["swiss"] and i["category"] == "incident" and not i.get("corrected")
             and i["cluster"] != i["id"] and events.announces_another(i["title"])]
    r.section("A new attack on the same organisation?", [f"{len(again)} articles to judge"] if again else [],
              [f"- [{i['title']}]({i['link']}) ({i.get('source_name')}, organisation: {i.get('ai_target') or '?'})" for i in again]
              + ['- Another attack: "separate": true in corrections.json on its first article. A follow-up: nothing to do.'])

    # 5. Stories: big non-incident stories (unrelated articles chained by a shared word).
    problems, details = [], []
    for story in stories.values():
        if len(story) > BIG_STORY and not any(i["category"] == "incident" for i in story) \
                and any(collect.parse_iso(i["published"]) >= since for i in story):
            heads = sorted({i["title"][:60] for i in story})
            problems.append(f"story of {len(story)} articles, not an incident: {' / '.join(heads[:4])}…")
    details.append("- Known weakness (non-incident grouping by shared words): it changes no incident figure.")
    r.section("Large non-incident stories", problems, details)

    # 6. Other data: ransomware.live, Cloudflare Radar (read every 2 hours): last successful read.
    problems, details = [], []
    last_ok = {}
    for m in history + [meta]:
        for src in m.get("sources", []):
            if src.get("ok") and src.get("checked"):
                last_ok[src["id"]] = max(last_ok.get(src["id"], ""), src["checked"])
    for sid, limit in (("ransomware-live", 30), ("cloudflare-radar", 30), ("ofcs-reports", 50)):
        when = last_ok.get(sid)
        hours = (now - collect.parse_iso(when)).total_seconds() / 3600 if when else None
        details.append(f"- {names.get(sid, sid)}: last good read " + (f"{hours:.0f} h ago" if hours is not None else "none in the period"))
        if hours is None or hours > limit:
            problems.append(f"{names.get(sid, sid)}: no good read for " + (f"{hours:.0f} h" if hours is not None else "the whole period"))
    days = sorted((collect.load_json(DATA / "radar.json", {}).get("daily") or {}))
    if days:
        details.append(f"- Radar: latest day {days[-1]}")
    collect.assert_no_victim_names(stats.get("ransomware") or {})
    details.append("- No ransomware victim name in stats.json: checked")
    r.section("Ransomware and Radar", problems, details)

    # 7. Articles the AI model dropped as off topic (data/offtopic.json): read every title once. A real
    # cyber article dropped is a LOOK, put back by a correction that gives its category.
    dropped = [o for o in collect.load_json(DATA / "offtopic.json", []) if collect.parse_iso(o["published"]) >= since]
    r.section("Dropped as off topic", [f"{len(dropped)} articles dropped as off topic: read each title"] if dropped else [],
              [f"- {o['published'][:10]} {o['title']} ({o['link']})" for o in dropped] or ["- none"])

    # 8. Corrections made by hand in the period.
    log = git("log", f"--since={since.isoformat()}", "--format=- %ad %s", "--date=short", "--", "collector/corrections.json").strip()
    r.section("Corrections by hand", [], [log or "- none"])

    head = [f"# Swiss Cyber Watch: weekly check, {now:%Y-%m-%d %H:%M} UTC, last {args.days} days\n",
            f"{len(recent)} articles in the period, {len(history)} collections that changed data.\n",
            "## To look at\n"]
    head += [f"- {x}" for x in r.look] or ["- nothing: every check is OK"]
    print("\n".join(head + r.lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
