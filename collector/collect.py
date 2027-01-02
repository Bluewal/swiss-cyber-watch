#!/usr/bin/env python3
"""Swiss Cyber Watch collector.

Fetches the feeds listed in sources.json, keeps cyber-related items,
classifies them, groups near-duplicate stories and writes the static
JSON files the dashboard reads (site/data/*.json).

Standard library only, on purpose: nothing to install, nothing to audit
beyond this folder. This file reads the feeds and runs everything in order (run); the rest is in
common.py (helpers), pages.py (sources with no feed), ai.py (the AI model), zefix.py (head offices), events.py
(incidents), stories.py (other stories), places.py, external.py (ransomware, Radar), mandatory.py (OFCS reports),
register.py (the register) and outputs.py (files the site reads).

Ransomware data is reduced to aggregate counts before anything is written.
No victim name ever reaches the output files or the repository.
"""
from __future__ import annotations

import argparse
import datetime as dt
import functools
import hashlib
import json
import os
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path

import ai
import attacks
import events
import pages
import zefix
from common import (  # noqa: F401  re-exported: collect.X keeps working for the tests and tools
    ROOT, COLLECTOR, DATA, KEEP_DAYS, UTC, fold,
    clean_text, safe_link, iso, parse_iso, parse_date, FeedError,
    fetch, write_json, load_json, as_read, by_hand,
)
from stories import (  # noqa: F401  re-exported: collect.X keeps working for the tests and tools
    ROUNDUP_RE, merge, assign_clusters, known_incidents, stories_by_cluster,
    apply_groups, FOLLOW_UP_DAYS, org_key, same_org, place_words,
    check_stories,
)
from places import (  # noqa: F401  re-exported: collect.X keeps working for the tests and tools
    place_patterns, places_in, commune_index, ai_places, in_title,
)
from external import (  # noqa: F401  re-exported: collect.X keeps working for the tests and tools
    ransomware_aggregates, collect_ransomware,
    RADAR_DAYS, RADAR_SETTLE_DAYS, radar_day, collect_radar,
    RANSOMWARE_FIELDS, assert_no_victim_names,
)
from outputs import (  # noqa: F401  re-exported: collect.X keeps working for the tests and tools
    build_stats, build_latest, build_history, period_figures, check_periods, check_week, build_periods, build_summary,
    SITE, lead_item, FEEDS, build_atom,
)

from mandatory import SOURCE_ID as MANDATORY_ID, collect_mandatory
from register import RegisterError, check_register, load_register, settle_stories, update_register, write_register

# Collection schedule: the clock (tools/cron-worker) starts a run every SLOT_MIN minutes. A source is read
# on every run unless sources.json gives it a longer "every" (a multiple of SLOT_MIN): outlets that refuse
# automated readers too often are asked less often. Ransomware.live and Cloudflare Radar change
# a few times a day at most: every SIDE_EVERY_MIN minutes.
SLOT_MIN = 30
SIDE_EVERY_MIN = 120



class Rules:
    def __init__(self, raw: dict):
        def compile_all(patterns):
            return [re.compile(p) for p in patterns]

        self.cyber = compile_all(raw["cyber"])
        exclude = raw.get("cyber_exclude", [])
        self.cyber_exclude = re.compile("|".join(f"(?:{p})" for p in exclude)) if exclude else None
        self.swiss = compile_all(raw["swiss"])
        self.foreign = compile_all(raw.get("foreign", []))
        self.not_incident = compile_all(raw.get("not_incident", []))
        # Order matters: the first category that matches wins.
        self.categories = [(name, compile_all(raw["categories"][name]))
                           for name in ("law", "incident", "advisory", "policy")]

    @staticmethod
    def _any(patterns, text: str) -> bool:
        return any(p.search(text) for p in patterns)

    def is_cyber(self, text: str) -> bool:
        folded = fold(text)
        if self.cyber_exclude:
            # 'Tesla Cybercab' is not cyber; 'Cyberangriff auf Tesla, Cybercab-Daten gestohlen' still is.
            folded = self.cyber_exclude.sub(" ", folded)
        return self._any(self.cyber, folded)

    def is_swiss(self, text: str) -> bool:
        return self._any(self.swiss, fold(text))

    def is_foreign(self, text: str) -> bool:
        return self._any(self.foreign, fold(text))

    def category(self, text: str) -> str:
        folded = fold(text)
        for name, patterns in self.categories:
            if self._any(patterns, folded):
                # Precision over recall: an explainer or a question is not a reported incident.
                if name == "incident" and self._any(self.not_incident, folded):
                    return "other"
                return name
        return "other"


def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def child_text(node: ET.Element, *names: str) -> str | None:
    for child in node:
        if local(child.tag) in names and (child.text or "").strip():
            return child.text
    return None


def atom_link(node: ET.Element) -> str | None:
    fallback = None
    for child in node:
        if local(child.tag) != "link":
            continue
        href = child.get("href")
        if href and child.get("rel", "alternate") == "alternate":
            return href
        fallback = fallback or href or (child.text or None)
    return fallback


def parse_feed(data: bytes) -> list[dict]:
    """Return raw entries {title, link, date, summary} from RSS 2.0, RSS 1.0 or Atom (summary: the
    outlet's teaser, read by the AI model only, never stored or shown; empty in news sitemaps)."""
    # A zero byte: UTF-16, where the entity check below would see nothing (no source uses it).
    if b"\x00" in data:
        raise FeedError("unexpected encoding")
    if b"<!ENTITY" in data.upper():
        raise FeedError("entity declarations refused")
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        raise FeedError("not valid XML") from None

    entries = []
    # Google News sitemaps (<urlset><url><loc/><news:news><news:title/><news:publication_date/>)
    # cover sites that offer no RSS feed.
    if local(root.tag) == "urlset":
        for url in root:
            if local(url.tag) != "url":
                continue
            loc = child_text(url, "loc")
            news = next((c for c in url if local(c.tag) == "news"), None)
            if news is None:
                continue
            entries.append({"title": child_text(news, "title"), "link": loc,
                            "date": child_text(news, "publication_date"), "summary": ""})
        return entries
    for node in root.iter():
        name = local(node.tag)
        if name not in ("item", "entry"):
            continue
        title = child_text(node, "title")
        link = child_text(node, "link") if name == "item" else atom_link(node)
        if name == "item" and not link:
            link = atom_link(node) or child_text(node, "guid")
        date = child_text(node, "pubdate", "date", "published", "updated", "issued")
        summary = clean_text(child_text(node, "description", "summary") or child_text(node, "encoded"), 400)
        entries.append({"title": title, "link": link, "date": date, "summary": summary})
    if not entries and local(root.tag) not in ("rss", "feed", "rdf", "urlset"):
        raise FeedError("not a feed")
    return entries



def due(every_min, now: dt.datetime) -> bool:
    """Whether a source read every `every_min` minutes is due in the run of `now`. Stateless: runs are
    numbered by SLOT_MIN-minute slots since the epoch, and a source is read in every nth slot (n =
    every_min / SLOT_MIN). A run that starts a few minutes late stays in its slot; a missed run only
    delays the source to its next slot."""
    step = max(1, round((every_min or SLOT_MIN) / SLOT_MIN))
    slot = int(now.timestamp() // 60) // SLOT_MIN
    return slot % step == 0


def mandatory_due(status: dict | None, now: dt.datetime) -> bool:
    """The OFCS charts change once a month: looked at once a day. After a failure, two hours later; after a chart was
    read, at the next run, as another may be waiting (one is read per run)."""
    if not status or not status.get("checked") or status.get("entries"):
        return True
    return now - parse_iso(status["checked"]) >= dt.timedelta(hours=24 if status.get("ok") else 2)


def item_id(link: str) -> str:
    return hashlib.sha1(link.encode("utf-8")).hexdigest()[:16]


def domain(url: str) -> str:
    """'https://partner-feeds.20min.ch/rss' -> '20min.ch'."""
    return ".".join((urllib.parse.urlsplit(url).hostname or "").lower().rstrip(".").split(".")[-2:])


def collect_feed(source: dict, rules: Rules, now: dt.datetime, fetcher=fetch, refused: list | None = None) -> tuple[list[dict], dict]:
    """The source's articles about cyber, and its status. refused: receives the articles whose headline has no cyber
    word, for the triage by the AI model (triage_refused)."""
    health = {"id": source["id"], "name": source["name"], "kind": source["kind"],
              "lang": source.get("lang"), "verified": source.get("verified", False), "ok": False, "url": None,
              "entries": 0, "kept": 0, "error": None}
    errors = []
    entries = None
    # A source with no feed is read from its web page (sources.json "format", collector/pages.py).
    parse = (lambda data, url: pages.PARSERS[source["format"]](data, url)) if source.get("format") \
        else (lambda data, url: parse_feed(data))
    for url in source["urls"]:
        try:
            entries = parse(fetcher(url), url)
            health["url"] = url
            break
        except FeedError as exc:
            errors.append(f"{url}: {exc}")
    if entries is None:
        health["error"] = "; ".join(errors)[:500]
        return [], health
    # 'also': more sections of the same outlet, each read every time (their stories are missing
    # from the main feed). Duplicates across sections merge by link; a section that fails only
    # means fewer items, noted in the error field while the source stays up.
    seen = {entry["link"] for entry in entries}
    missed = []
    for url in source.get("also", []):
        try:
            extra = parse(fetcher(url), url)
        except FeedError as exc:
            missed.append(f"{url}: {exc}")
            continue
        entries += [entry for entry in extra if entry["link"] not in seen]
        seen.update(entry["link"] for entry in extra)
    if missed:
        health["error"] = "; ".join(missed)[:500]

    health["ok"] = True
    health["entries"] = len(entries)
    if source.get("daily"):  # an outlet that publishes every day: how fresh is its feed? (health_problems)
        dates = [d for d in (parse_date(entry["date"]) for entry in entries) if d and d <= now + dt.timedelta(days=1)]
        health["newest"] = iso(max(dates)) if dates else None
    # An article is on its outlet's own site: the domain of its feed, or those of sources.json ("domains"). A feed that
    # was tampered with cannot place another address under the outlet's name.
    own = {domain(url) for url in source["urls"] + source.get("also", [])} | set(source.get("domains", []))
    links = [link for link in (safe_link(entry["link"]) for entry in entries) if link]
    if links and not any(domain(link) in own for link in links):  # moved to a new domain: said, not silent
        health.update(ok=False, error=f"every link is on another site ({domain(links[0])}): sources.json, \"domains\"")
    oldest = now - dt.timedelta(days=KEEP_DAYS)
    items = []
    for entry in entries:
        title = clean_text(entry["title"])
        link = safe_link(entry["link"])
        if not title or not link or domain(link) not in own:
            continue
        cyber = source["scope"] == "security" or rules.is_cyber(title)
        if not cyber and refused is None:
            continue
        published = parse_date(entry["date"]) or now
        if published > now + dt.timedelta(days=1):
            published = now
        if published < oldest:
            continue
        category = rules.category(title)
        # Swiss outlets report foreign incidents too, but rarely: their incident and law-enforcement
        # stories count as Swiss-related even when the title names only the company.
        swiss = (source["kind"] == "official" or rules.is_swiss(title)
                 or (source.get("local", False) and category in ("incident", "law") and not rules.is_foreign(title)))
        (items if cyber else refused).append({
            "id": item_id(link),
            "title": title,
            "link": link,
            "source": source["id"],
            "source_name": source["name"],
            "kind": source["kind"],
            "lang": source["lang"],
            "published": iso(published),
            "category": category,
            "swiss": swiss,
        })
        if entry.get("summary"):  # the outlet's teaser: read by the AI model in this run, never stored
            (items if cyber else refused)[-1]["teaser"] = entry["summary"]
    health["kept"] = len(items)
    return items, health


TRIAGE_WINDOW = dt.timedelta(days=3)  # older articles still listed by a feed are not read


def triage_refused(refused: list[dict], known_ids: set, now: dt.datetime, name_in, known, path: str | None,
                   poster=None) -> tuple[list[dict], dict | None]:
    """The articles whose headline has no cyber word, read once each by the AI model (ai.triage); those about cyber get
    the usual question, and only a Swiss incident comes in, marked "via": "ai" (the word filter is not applied to it
    again). path (TRIAGE_STATE): the memory between two runs, the ids read and the articles let in, kept outside the
    repository (it changes at every run); let in again if a run was lost before its commit. No path: no triage."""
    if not path:
        return [], None
    state = load_json(Path(path), {})
    state = state if isinstance(state, dict) else {}
    seen = {k: v for k, v in (state.get("seen") or {}).items() if parse_iso(v) >= now - 2 * TRIAGE_WINDOW}
    kept = [i for i in state.get("kept") or [] if parse_iso(i["published"]) >= now - 2 * TRIAGE_WINDOW]
    todo = {i["id"]: i for i in refused if i["id"] not in seen and i["id"] not in known_ids
            and parse_iso(i["published"]) >= now - TRIAGE_WINDOW}
    batch = sorted(todo.values(), key=lambda i: i["published"], reverse=True)[:ai.TRIAGE_MAX]
    read, picked, error = ai.triage(batch, poster)
    status = {"waiting": len(todo) - len(read), "read": len(read), "picked": len(picked), "kept": 0, "error": error}
    if picked:
        answered = ai.unified(picked, name_in, poster, known=known)
        status["error"] = error = error or answered["error"]
    for item in read:
        if item in picked and not item.get("ai_category"):
            continue  # no answer: read again at the next run
        seen[item["id"]] = iso(now)
    for item in picked:
        item.pop("teaser", None)  # never stored
        if item.get("ai_category") == "incident" and item.get("ai_swiss") == "yes":
            kept.append({**item, "via": "ai"})
            status["kept"] += 1
        elif item.get("ai_category"):
            print(f"[info] triage, not published ({item['ai_category']}, Swiss: {item.get('ai_swiss')}): {item['title']}", file=sys.stderr)
    write_json(Path(path), {"seen": seen, "kept": kept})
    return [dict(i) for i in kept if i["id"] not in known_ids], status


def set_labels(item: dict, source: dict, rules: "Rules") -> None:
    """Category (the AI model's when it gave one, else the keyword rules) and Swiss flag.
    Swiss outlets report foreign incidents too, but rarely: their incident and law-enforcement
    stories count as Swiss-related even when the title names only the company."""
    title = item["title"]
    item["category"] = item.get("ai_category") or rules.category(title)
    # The AI model's yes or no decides; the words only when it gave none ("unsure", or not asked). Of the 190 articles
    # it had answered on 22.12.2026, the words disagreed on one, and were wrong ("la poste", the Belgian one).
    words = (rules.is_swiss(title) or (source.get("local", False) and item["category"] in ("incident", "law")
                                       and not rules.is_foreign(title)))
    item["swiss"] = source["kind"] == "official" or {"yes": True, "no": False}.get(item.get("ai_swiss"), words)


CATEGORY_VALUES = {"incident", "law", "advisory", "policy", "other"}


def apply_corrections(items: list[dict], corrections: dict) -> list[dict]:
    """Manual corrections win over the automatic rules. Keyed by the article URL."""
    fixes = corrections.get("items", {}) if isinstance(corrections, dict) else {}
    out = []
    for item in items:
        fix = fixes.get(item["link"])
        if not isinstance(fix, dict):
            out.append(item)
            continue
        if fix.get("hide"):
            continue
        if fix.get("category") in CATEGORY_VALUES:
            item["category"] = fix["category"]
        if isinstance(fix.get("swiss"), bool):
            item["swiss"] = fix["swiss"]
        # Grouping by hand: "separate" makes the article a story of its own (no grouping by headline, name,
        # organisation or the AI model: stories.apart); "same_as" (another article's URL) merges the two
        # stories, a separate article too.
        # The organisation shown in bold in the incident log ("" shows none).
        if isinstance(fix.get("organisation"), str):
            by_hand(item, "ai_target", fix["organisation"].strip())
        # Where the organisation is based, by hand, when the AI model was not sure: placed as a head office, even when it
        # had read a place in the article.
        if isinstance(fix.get("seat"), str):
            by_hand(item, "ai_seat", fix["seat"].strip())
            by_hand(item, "ai_place", "")
        # Where the incident hit, by hand (a Swiss resort hit through a foreign supplier): placed as reported,
        # never as a head office.
        if isinstance(fix.get("place"), str):
            by_hand(item, "ai_place", fix["place"].strip())
            by_hand(item, "ai_seat", "")
        # The type of the attack and the way in (collector/attacks.py), by hand.
        if fix.get("type") in attacks.TYPES:
            by_hand(item, "ai_type", fix["type"])
        if fix.get("route") in attacks.ROUTES:
            by_hand(item, "ai_route", fix["route"])
        if fix.get("separate") is True:
            item["separate"] = True
        if isinstance(fix.get("same_as"), str) and fix["same_as"] != item["link"]:
            item["same_as"] = fix["same_as"]
        item["corrected"] = True
        out.append(item)
    return out


def follow_category(items: list[dict], corrections: dict) -> None:
    """"Not an incident" said once holds for the next outlets telling the same news (28.12.2026: Swisscom facing many
    attacks, corrected three times as each outlet's article came in). An article the AI model took for an incident of the
    same organisation, read within SAME_NEWS of the corrected one, takes its category. Never when an incident of that
    organisation was there before: the correction was then about one article, not about the news. A correction of the
    article itself wins."""
    fixes = corrections.get("items", {}) if isinstance(corrections, dict) else {}
    by_hand_too = {link for link, fix in fixes.items() if isinstance(fix, dict) and fix.get("category") in CATEGORY_VALUES}
    seen = lambda i: parse_iso(i["first_seen"])
    waiting = [i for i in items if i["category"] == "incident" and i["swiss"] and i.get("ai_target")
               and i["link"] not in by_hand_too]
    for first in sorted((i for i in items if i["link"] in by_hand_too and i["category"] != "incident"
                         and i.get("ai_category") == "incident" and i.get("ai_target")), key=seen):
        same = [i for i in waiting if same_org(org_key(first["ai_target"]), org_key(i["ai_target"]))]
        if any(seen(i) < seen(first) for i in same):
            continue
        for item in same:
            if seen(item) - seen(first) <= SAME_NEWS:
                item["category"] = first["category"]


def added_by_hand(corrections: dict, existing: list[dict], known: dict, now: dt.datetime) -> list[dict]:
    """Articles the collection missed (corrections.json, "added": address, title, source, published), as if their feed
    had given them; what they say (category, organisation, seat) is in "items", like any correction."""
    added = corrections.get("added", {}) if isinstance(corrections, dict) else {}
    stored = {i["id"] for i in existing}
    out = []
    for link, given in added.items():
        source = known.get(given.get("source"))
        if (not source or item_id(link) in stored
                or parse_iso(given["published"]) < now - dt.timedelta(days=KEEP_DAYS)):
            continue
        out.append({"id": item_id(link), "title": given["title"], "link": link, "source": source["id"],
                    "source_name": source["name"], "kind": source["kind"], "lang": source["lang"],
                    "published": given["published"], "category": "incident", "swiss": True, "via": "hand"})
    return out


def headline_places(title: str, patterns) -> list[str]:
    """The places a headline names. A roundup ("En bref: Omega, Axpo, Swica…") names several events: its
    places are theirs, not its own (17.12.2026: Omega shown at Baden and Winterthur, Axpo's and Swica's
    head offices); it is placed like a headline naming none (place read by the AI model, head office)."""
    # A live ticker ("Uni Basel +++ Galaxus", SRF 19.12.2026) too: Galaxus was shown at Basel.
    return [] if ROUNDUP_RE.search(title) or "+++" in title else places_in(title, patterns)


DUPLICATE_WINDOW = dt.timedelta(hours=48)
SAME_NEWS = dt.timedelta(hours=48)  # follow_category
FAILING_ALERT = dt.timedelta(hours=48)
STALE_FEED = dt.timedelta(days=3)  # sources.json "daily": an outlet publishing every day with no article for so long
GATEWAY_CHECK = dt.timedelta(hours=24)  # a run that called no model checks the AI gateway at most this often


def gateway_health(status: dict, previous: dict | None, now: dt.datetime, probe=None) -> dict:
    """{"ok", "error", "checked"} for the AI gateway. A run that called the model tells it (an HTTP error of
    either question means blocked); a run that called nothing keeps the previous check, renewed by one
    tiny call (ai.probe) when it is older than GATEWAY_CHECK or was not ok."""
    if status.get("error") == "not configured":
        return {"ok": None, "error": "not configured", "checked": iso(now)}
    errors = [e for e in (status.get("error"), *((status.get(k) or {}).get("error") for k in ("confirm", "second", "triage")))
              if e and e != "not configured" and str(e).startswith("HTTP")]
    if errors:
        return {"ok": False, "error": errors[0], "checked": iso(now)}
    if ai.calls or status.get("labelled") or (status.get("second") or {}).get("asked"):
        return {"ok": True, "error": None, "checked": iso(now)}
    previous = previous if isinstance(previous, dict) else {}
    checked = previous.get("checked")
    if previous.get("ok") and checked and now - parse_iso(checked) < GATEWAY_CHECK:
        return previous
    return {**(probe or ai.probe)(), "checked": iso(now)}


def title_key(title: str) -> str:
    return re.sub(r"\W+", " ", title.lower()).strip()


def drop_duplicates(items: list[dict]) -> list[dict]:
    """One article per source and headline: the same article listed by its source under several
    addresses (seen 12.2026: Blick under /schweiz/, /wirtschaft/ and /digital/, LFM under two sections)
    counted two or three times. The first in the given order is kept; a later one with the same source
    and the same headline (case and punctuation aside) published within DUPLICATE_WINDOW is dropped."""
    seen: dict[tuple, list[dt.datetime]] = {}
    kept = []
    for item in items:
        key = (item["source"], title_key(item["title"]))
        when = parse_iso(item["published"])
        if any(abs(when - t) <= DUPLICATE_WINDOW for t in seen.get(key, [])):
            continue
        seen.setdefault(key, []).append(when)
        kept.append(item)
    return kept


def mark_failing(health: list[dict], last: dict, now: dt.datetime) -> None:
    """failing_since: when a source's current run of failures began, kept from run to run and cleared on
    the first good read, so that a source down for days is told apart from one that fails now and then."""
    for status in health:
        if status.get("ok") is False:
            prev = last.get(status.get("id")) or {}
            status["failing_since"] = (prev.get("failing_since") or prev.get("checked") or iso(now)) \
                if prev.get("ok") is False else iso(now)
        else:
            status.pop("failing_since", None)


def log_status(ok, text: str, error: str | None = None) -> None:
    print(f"[{'ok ' if ok else 'ERR'}] {text}" + (f" - {error}" if error else ""), file=sys.stderr)


def read_sources(sources: dict, rules: Rules, last: dict, now: dt.datetime, fetcher, data_dir: Path,
                 offline: bool) -> tuple[list[dict], list[dict], list[dict], dict | None, dict | None]:
    """Step 1. Reads what is due: (articles, headlines with no cyber word, source statuses, ransomware, Radar)."""
    # SIDE_NOW (a manual run, collect.yml): the ransomware and Radar data are read now. The news feeds
    # keep their rhythm, as some outlets limit automated readers.
    side_now = os.environ.get("SIDE_NOW") == "1"

    # A source that is not due in this run (see due()) keeps the status of its last reading; one that
    # has none yet, or whose last reading failed, is read at once: a passing failure (a blocked runner)
    # then clears in one run instead of keeping the badge "degraded" until the source's next slot.
    def skip(source_id: str, every, side: bool = False) -> dict | None:
        if offline or source_id not in last or not last[source_id].get("ok") or due(every, now) or (side and side_now):
            return None
        print(f"[ -- ] {source_id}: not due (every {every} min), last status kept", file=sys.stderr)
        return last[source_id]

    new_items, refused, health = [], [], []
    for source in ([] if offline else sources["feeds"]):
        status = skip(source["id"], source.get("every", SLOT_MIN))
        if not status:
            items, status = collect_feed(source, rules, now, fetcher, refused)
            new_items.extend(items)
            status["checked"] = iso(now)
            log_status(status["ok"], f"{source['id']}: {status['kept']}/{status['entries']} kept", status["error"])
        health.append(status)

    ransomware, status = None, skip(sources["ransomware"]["id"], SIDE_EVERY_MIN, side=True)
    if not status:
        ransomware, status = collect_ransomware(sources["ransomware"], now, fetcher)
        status["checked"] = iso(now)
        log_status(status["ok"], "ransomware: " + (status["error"] or "aggregates only"))
    health.append(status)
    if ransomware is None:  # keep the last good aggregates rather than showing nothing
        previous = load_json(data_dir / "stats.json", {}).get("ransomware") or {}
        ransomware = {k: v for k, v in previous.items() if k in RANSOMWARE_FIELDS} or None
    assert_no_victim_names(ransomware)

    radar_path = data_dir / "radar.json"
    status = skip("cloudflare-radar", SIDE_EVERY_MIN, side=True)
    if status:
        radar = load_json(radar_path, None)
    else:
        radar, status = collect_radar(load_json(radar_path, {}), now, None if offline else os.environ.get("RADAR_API_TOKEN"))
        status["checked"] = iso(now)
        log_status(status["ok"], "radar: " + (status["error"] or f"{status['entries']} days fetched"))
    health.append(status)

    # The mandatory reports to the OFCS (monthly, read in its charts).
    if not offline:
        status = last.get(MANDATORY_ID)
        if side_now or mandatory_due(status, now):
            path = data_dir / "ofcs-reports.json"
            stored = load_json(path, None)
            reports, status = collect_mandatory(stored, now, fetcher)
            if reports and reports != stored:
                write_json(path, reports)
            status["checked"] = iso(now)
            log_status(status["ok"], "mandatory reports: " + (status["error"] or f"{status['entries']} chart read"))
        health.append(status)
    return new_items, refused, health, ransomware, radar


def stored_items(data_dir: Path, known: dict, rules: Rules) -> list[dict]:
    """Step 2. The articles already stored, without those of sources removed from sources.json, and re-checked against
    the current rules, so the counts always reflect the current configuration."""
    existing = []
    for item in load_json(data_dir / "items.json", []):
        source = known.get(item.get("source"))
        if not source:
            continue
        if source["scope"] != "security" and not item.get("via") and not rules.is_cyber(item["title"]):
            continue
        existing.append(item)
    return drop_duplicates(sorted(existing, key=lambda i: (i.get("first_seen") or i["published"], i["id"])))


def match_stored(new_items: list[dict], existing: list[dict]) -> tuple[list[dict], list[dict]]:
    """Step 2. (articles read, those of them never seen): one already stored keeps the model's answers."""
    stored = {i["id"]: i for i in existing}
    # A new address of an article already stored (or listed twice in this run) is never asked or kept.
    unseen = {i["id"] for i in drop_duplicates(existing + [i for i in new_items if i["id"] not in stored])}
    new_items = [i for i in new_items if i["id"] in stored or i["id"] in unseen]
    fresh = []
    for item in new_items:
        if item["id"] in stored:
            for key in ("ai_category", "ai_swiss"):  # all that set_labels reads
                if key in stored[item["id"]]:
                    item[key] = stored[item["id"]][key]
        else:
            fresh.append(item)
    return new_items, fresh


def ask_model(new_items: list[dict], fresh: list[dict], existing: list[dict], refused: list[dict], offtopic: dict,
              known: dict, now: dt.datetime) -> tuple[list[dict], dict]:
    """Step 3. One AI question per article (collector/ai.py), asked once: category, Swiss and, for incidents, the
    organisation hit. The keyword rules for everything it has not answered. (articles, with those the triage lets in;
    the model's status)."""
    status = ai.unified(fresh + existing, in_title, known=known_incidents(existing, now))
    log_status(status["ok"] is not False, f"ai {status['model']}: {status['labelled']} labelled"
               + (f" - {status['error']}" if status["error"] else "")
               + (f" (handover: {status['handover']})" if status.get("handover") else ""))
    # Then the headlines with no cyber word (triage_refused): last, so that they never use up the calls of the others.
    known_ids = {i["id"] for i in existing + new_items} | set(offtopic)
    found, triaged = triage_refused(refused, known_ids, now, in_title, known_incidents(existing, now),
                                    os.environ.get("TRIAGE_STATE"))
    if triaged:
        status["triage"] = triaged
        log_status(not triaged["error"], f"ai triage: {triaged['read']} read, {triaged['picked']} about cyber, "
                   f"{triaged['kept']} let in, {triaged['waiting']} waiting", triaged["error"])
        pool = {i["id"] for i in drop_duplicates(existing + new_items + found)}
        new_items = new_items + [i for i in found if i["id"] in pool and i["source"] in known]
    return new_items, status


def ask_again(items: list[dict], teasers: dict, known: dict, rules: Rules, now: dt.datetime, fetcher,
              ai_status: dict, last_gateway: dict | None) -> None:
    """Step 5. First the start of the articles that announce a new Swiss incident, where the outlet allows it: one that says
    that no attack happened is not an incident (ai.confirm). Then the second question, for the Swiss incidents left with
    no organisation or no place: more context (the start of the article too), once each."""
    read = functools.lru_cache(maxsize=None)(lambda link: pages.lead(link, fetcher))  # an article asked twice is read once
    confirm = ai.confirm(items, known, iso(now - dt.timedelta(hours=ai.CONFIRM_HOURS)), read)
    log_status(not confirm["error"] or confirm["error"] == "not configured",
               f"ai new incidents: {confirm['asked']} articles read, {confirm['refused']} with no attack", confirm["error"])
    types = ai.attack_types(items, known, iso(now - dt.timedelta(hours=ai.TYPE_HOURS)), read)
    log_status(not types["error"] or types["error"] == "not configured",
               f"ai attack types: {types['asked']} articles read, {types['said']} say it", types["error"])
    second = ai.second(items, teasers, known, known_incidents(items, now), in_title, lead=read,
                       headlines={i["id"]: i["title"] for i in items},
                       swiss_url=lambda link: rules.is_swiss(ai.url_words(link)))
    log_status(not second["error"] or second["error"] == "not configured",
               f"ai second question: {second['asked']} asked, {second['org']} organisations, {second['place']} places, "
               f"{second['same']} joined", second["error"])
    if ai_status:
        ai_status["confirm"], ai_status["types"], ai_status["second"] = confirm, types, second
        # The gateway's health: from this run's calls, or, when the run asked nothing, from one tiny call
        # once a day (GATEWAY_CHECK), so that a blocked gateway is reported even on a day without news.
        ai_status["gateway"] = gateway_health(ai_status, last_gateway, now)


def unplaced_incidents(items: list[dict], stories: list[str]) -> list[dict]:
    """Incidents that no place name or head office matched: candidates for places.json. In the run log and as GitHub
    issues (tools/unplaced_issues.py) only; the dashboard simply leaves them off the map."""
    by_cluster: dict[str, list[dict]] = {}
    for item in items:
        if item["swiss"]:
            by_cluster.setdefault(item["cluster"], []).append(item)
    unplaced = []
    for cid in stories:
        group = by_cluster.get(cid, [])
        if group and not any(i["places"] for i in group):
            lead = lead_item(group)
            print(f"[info] incident with no place: {lead['title']}", file=sys.stderr)
            unplaced.append({"ids": sorted(i["id"] for i in group), "title": lead["title"],
                             "link": lead["link"], "source": lead["source_name"],
                             # The commercial register contradicts the AI model: both answers, for the issue.
                             **({"seat": bad["read"]["ai_seat"], "register": bad["zefix"], "org": bad["ai_target"]} if (bad := next(
                                 (i for i in group if zefix.refused(i) and i.get("read", {}).get("ai_seat")), None)) else {})})
    return unplaced


def full_stats(items: list[dict], ransomware: dict | None, places_cfg: dict, extra_places: list[dict], data_dir: Path,
               now: dt.datetime) -> dict:
    """Step 7. Every figure of the page, counted here once; the page and the homepage section only display them."""
    stats = build_stats(items, now)
    stats["ransomware"] = ransomware
    # Feeds only list their latest items, so days before the first run are incomplete.
    previous_start = load_json(data_dir / "stats.json", {}).get("collection_start")
    first_seen = min((i["first_seen"] for i in items if i.get("first_seen")), default=iso(now))
    stats["collection_start"] = min(filter(None, [previous_start, first_seen]))
    stats["periods"] = build_periods(items, places_cfg, now)
    # Map places that only the AI model's answers name (the page adds them to those of places.json).
    stats["extra_places"] = [{k: p[k] for k in ("name", "lon", "lat")} for p in extra_places]
    return stats


def keep_register(data_dir: Path, items: list[dict], registry, places_cfg: dict, communes: dict, corrections: dict,
                  offtopic: dict) -> list[str]:
    """Step 7. The register keeps every incident for good (collector/register.py). A problem there never stops the
    collection: its files stay as they were and healthchecks.io says why."""
    try:
        stored = load_register(data_dir)
        register = update_register(stored, items, registry, places_cfg, communes, corrections, offtopic)
        write_register(data_dir, register)
        return check_register(register, items, stored)
    except RegisterError as e:
        return [f"register: {e}"]


def run(now: dt.datetime | None = None, fetcher=fetch, data_dir: Path = DATA, offline: bool = False) -> int:
    """Collect, then rebuild every data file. offline=True (after a code change) rebuilds them from
    the stored data with the current code, without a single request: as if the last collection had
    run with this code, at the same time and with the same source statuses."""
    previous_meta = load_json(data_dir / "meta.json", {})
    if offline:
        now = parse_iso(previous_meta.get("generated") or iso(now or dt.datetime.now(UTC)))
        def fetcher(url, **_):  # never called for feeds; anything else keeps its last data
            raise FeedError("offline rebuild")
    # Whole seconds, as every time written (iso()): the figures and their check (check_periods, which reads
    # the written time) must cut the period at the same instant. On 18.12.2026 an incident begun exactly
    # 7 days before the run, to the second, was counted by one and not the other (a false DOWN).
    now = (now or dt.datetime.now(UTC)).replace(microsecond=0)
    # The committed meta.json is only as recent as the last data change; the live one (KV) has the
    # source statuses of the last run.
    try:
        live = json.loads(fetcher(f"{SITE}/data/meta.json"))
        if isinstance(live, dict) and str(live.get("generated", "")) > str(previous_meta.get("generated", "")):
            previous_meta = live
    except Exception:  # noqa: BLE001 - offline, first run, anything: the committed one will do
        pass
    sources = load_json(COLLECTOR / "sources.json", None)
    rules = Rules(load_json(COLLECTOR / "keywords.json", None))
    corrections = load_json(COLLECTOR / "corrections.json", {})
    communes = load_json(COLLECTOR / "communes.json", {})
    names = load_json(COLLECTOR / "entities.json", {})
    entities, seats = names.get("entities"), names.get("seats")
    known = {s["id"]: s for s in sources["feeds"]}

    # 1. Read the sources.
    last = {s.get("id"): s for s in previous_meta.get("sources") or [] if isinstance(s, dict)}
    new_items, refused, health, ransomware, radar = read_sources(sources, rules, last, now, fetcher, data_dir, offline)

    # 2. The articles already stored, and which of those just read are new.
    existing = stored_items(data_dir, known, rules)
    # Articles the model found off topic (not about cyber at all): dropped, and remembered here so that
    # they are never asked again while their feed still lists them. A correction by hand that gives the
    # article a category keeps it. Public, so that a wrong drop can be seen (weekly check).
    restored = {link for link, fix in (corrections.get("items") or {}).items()
                if isinstance(fix, dict) and fix.get("category") in CATEGORY_VALUES}
    offtopic_path = data_dir / "offtopic.json"
    offtopic = {o["id"]: o for o in load_json(offtopic_path, [])
                if parse_iso(o["published"]) >= now - dt.timedelta(days=KEEP_DAYS)}

    def on_topic(items: list[dict]) -> list[dict]:
        return [i for i in items if i["id"] not in offtopic or i["link"] in restored]

    new_items, fresh = match_stored(on_topic(new_items + added_by_hand(corrections, existing, known, now)), existing)

    # 3. Ask the AI model about the new ones. A rebuild never calls it.
    ai_status = previous_meta.get("ai")
    if not offline:
        new_items, ai_status = ask_model(new_items, fresh, existing, refused, offtopic, known, now)
    # The teasers of this run, kept for the second question (step 5), never stored.
    teasers = {item["id"]: item["teaser"] for item in new_items if item.get("teaser")}
    for item in new_items:
        item.pop("teaser", None)
    for item in existing + new_items:
        if item.get("ai_category") == "offtopic" and item["link"] not in restored:
            offtopic[item["id"]] = {k: item[k] for k in ("id", "title", "link", "source", "published")}
    if offtopic_path.exists() or offtopic:
        write_json(offtopic_path, sorted(offtopic.values(), key=lambda o: o["published"], reverse=True))
    existing, new_items = on_topic(existing), on_topic(new_items)

    # 4. Labels, then the corrections by hand, which always win.
    for item in existing + new_items:
        as_read(item)
        set_labels(item, known[item["source"]], rules)
        item["source_name"] = known[item["source"]]["name"]  # a renamed source renames its old items
    places_cfg = load_json(data_dir / "places.json", {})
    items = merge(apply_corrections(existing, corrections), apply_corrections(new_items, corrections), now)
    follow_category(items, corrections)

    # 5. Places: the headline's own, then those the AI model read, new ones being added to the map.
    patterns = place_patterns(places_cfg)
    for item in items:  # recomputed on every run, so a change to places.json applies to stored items too
        item["places"] = headline_places(item["title"], patterns)
        item.pop("place_seat", None)  # set again below if still placed by the head office
        # A name that is no specific organisation, stored before it was refused (ai.generic_org): no organisation.
        if ai.generic_org(item.get("ai_target")) and not item.get("corrected"):
            item["ai_target"] = ""
    if not offline:
        ask_again(items, teasers, known, rules, now, fetcher, ai_status, (previous_meta.get("ai") or {}).get("gateway"))
    checked = events.known_seats(items, seats, entities)
    register_check = zefix.check(items, checked, None if offline else fetcher)
    if register_check:
        log_status(not register_check["error"], f"commercial register: {register_check['asked']} head offices asked",
                   register_check["error"])
    extra_places = ai_places(items, places_cfg, patterns, communes)

    # 6. Stories: a Swiss incident is one organisation attacked, within FOLLOW_UP_DAYS (collector/events.py, the
    # registry of organisations and the aliases confirmed by hand in entities.json); other articles by their headlines.
    registry = events.group(items, place_words({"places": places_cfg.get("places", []) + extra_places}), entities)
    for link in registry.pending:
        print(f"[info] same organisation? {link['name']!r} / {link['same_as']!r} (AI answer not applied: "
              "confirm in collector/entities.json)", file=sys.stderr)

    # One organisation and one place per incident, the same on the map, in the list and in the register.
    extra_places += [p for p in settle_stories(items, registry, places_cfg, communes)
                     if p["name"] not in {e["name"] for e in extra_places}]
    used = {n for i in items for n in i["places"]}
    extra_places = sorted((p for p in extra_places if p["name"] in used), key=lambda p: p["name"])
    places_cfg = {**places_cfg, "places": places_cfg.get("places", []) + extra_places}

    # 7. Figures, files and checks.
    stats = full_stats(items, ransomware, places_cfg, extra_places, data_dir, now)
    unplaced = unplaced_incidents(items, stats["periods"]["30"]["incident_stories"])
    if os.environ.get("UNPLACED_OUT"):
        Path(os.environ["UNPLACED_OUT"]).write_text(json.dumps(unplaced, ensure_ascii=False), encoding="utf-8")
    write_json(data_dir / "items.json", items)
    write_json(data_dir / "stats.json", stats)
    history_path, radar_path = data_dir / "history.json", data_dir / "radar.json"
    write_json(history_path, build_history(load_json(history_path, {}), items, stats,
                                           radar or load_json(radar_path, None), now))
    if radar:
        write_json(radar_path, radar)
    # No timestamp here on purpose: an unchanged file means no commit and no Pages build.
    summary = build_summary(items, stats, places_cfg, now)
    write_json(data_dir / "latest.json", {"items": build_latest(items), "summary": summary,
                                          "dashboard": SITE}, compact=True)
    if offline:  # the source statuses are those of the last real collection
        health = previous_meta.get("sources") or health
    else:
        mark_failing(health, last, now)
    meta = {"generated": iso(now), "sources": health}
    if ai_status:
        meta["ai"] = ai_status
    down = previous_meta.get("zefix") if register_check is None else (  # since when the commercial register fails
        {"error": register_check["error"], "since": (previous_meta.get("zefix") or {}).get("since") or iso(now)}
        if register_check["error"] else None)
    if down:
        meta["zefix"] = down
    consistency = (check_periods(stats["periods"]) + check_stories(items, place_words(places_cfg), registry)
                   + check_week(summary.get("week"))
                   + keep_register(data_dir, items, registry, places_cfg, communes, corrections, offtopic))
    if consistency:
        meta["consistency"] = consistency
        print("[ERR] figures: " + "; ".join(consistency), file=sys.stderr)
    write_json(data_dir / "meta.json", meta)
    for name in FEEDS:
        (data_dir.parent / name).write_text(build_atom(items, name), encoding="utf-8")

    working = sum(1 for h in health if h["ok"])
    print(f"{len(items)} items stored, {working}/{len(health)} sources working", file=sys.stderr)
    return 0 if working else 1


def health_problems(meta: dict, radar: dict | None, now: dt.datetime) -> list[str]:
    """Partial failures that a successful run hides, for the healthchecks.io ping:
    fewer than half of the news sources working, a source down without a break for 48 h, the AI labels
    failing (keywords used instead), or Cloudflare Radar data older than 3 days
    (about a day of failures, since the last 2 days are fetched again on every run)."""
    problems = []
    feeds = [s for s in meta.get("sources", []) if s.get("kind") in ("press", "official")]
    working = sum(1 for s in feeds if s.get("ok"))
    if feeds and working * 2 < len(feeds):
        problems.append(f"only {working}/{len(feeds)} news sources working")
    model = meta.get("ai") or {}
    gateway = model.get("gateway") or {}
    if gateway.get("ok") is False:
        hint = ("the spend limit is reached: check AI Gateway -> default -> Policies"
                if "spending limit" in str(gateway.get("error")).lower() else "check the AI Gateway (credits, token, model)")
        problems.append(f"AI gateway blocked ({gateway.get('error')}): {hint}; articles fall back to keyword rules")
    if model.get("ok") is False:
        problems.append(f"AI labels failed ({model.get('error')}): keyword rules used instead")
    if model.get("fallback"):
        problems.append(f"AI main model failed ({model.get('handover')}), fallback {model.get('model')} used: "
                        "check the AI Gateway credits, or choose a new main model with the AI shadow test")
    register = meta.get("zefix") or {}
    if register.get("since") and now - parse_iso(register["since"]) >= FAILING_ALERT:
        problems.append(f"commercial register failing since {register['since'][:10]} ({register.get('error')}): "
                        "the AI model's head offices are shown unchecked")
    # A source down without a break for FAILING_ALERT (ransomware.live and Radar included); one that
    # fails now and then, or is simply quiet, is not an alarm.
    for src in meta.get("sources", []):
        since = src.get("ok") is False and src.get("failing_since")
        if since and now - parse_iso(since) >= FAILING_ALERT:
            hours = int((now - parse_iso(since)).total_seconds() // 3600)
            problems.append(f"{src.get('name') or src.get('id')} failing for {hours} h ({src.get('error') or 'no detail'})")
    # A feed that answers but no longer moves (watson in French, found on 22.12.2026: a week without an article, and
    # counted as working).
    for src in meta.get("sources", []):
        if src.get("ok") and src.get("newest") and now - parse_iso(src["newest"]) >= STALE_FEED:
            problems.append(f"{src.get('name') or src.get('id')}: feed frozen, newest article of {src['newest'][:10]}")
    for problem in meta.get("consistency") or []:
        problems.append(f"Figures inconsistent: {problem}")
    days = sorted((radar or {}).get("daily") or {})
    if days:
        age = (now.date() - dt.date.fromisoformat(days[-1])).days
        if age > 3:
            problems.append(f"Cloudflare Radar data is {age} days old")
    return problems


def security_txt_problems(text: str, now: dt.datetime) -> list[str]:
    """RFC 9116: a security.txt must not be used after its Expires date. Reported to healthchecks.io a month
    ahead (an e-mail), never by a failing test: the tests run before each collection, and a date in a test
    would stop the collection on the day it passes (21.12.2026)."""
    found = re.search(r"^Expires: (\S+)$", text, re.M)
    if not found:
        return ["site/.well-known/security.txt has no Expires line"]
    left = parse_iso(found.group(1)) - now
    if left < dt.timedelta(days=30):
        return [f"site/.well-known/security.txt expires in {max(left.days, 0)} days: renew its Expires date"]
    return []


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rebuild", action="store_true",
                        help="rebuild the data files from the stored data with the current code, without any request")
    parser.add_argument("--check", action="store_true",
                        help="report partial failures of the last run (exit 1 if any), without collecting")
    args = parser.parse_args()
    if args.check:
        now = dt.datetime.now(UTC)
        problems = health_problems(load_json(DATA / "meta.json", {}), load_json(DATA / "radar.json", None), now)
        problems += security_txt_problems((ROOT / "site" / ".well-known" / "security.txt").read_text("utf-8"), now)
        print("; ".join(problems) or "all good")
        return 1 if problems else 0
    return run(offline=args.rebuild)


if __name__ == "__main__":
    sys.exit(main())
