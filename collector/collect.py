#!/usr/bin/env python3
"""Swiss Cyber Watch collector.

Fetches the feeds listed in sources.json, keeps cyber-related items,
classifies them, groups near-duplicate stories and writes the static
JSON files the dashboard reads (site/data/*.json).

Standard library only, on purpose: nothing to install, nothing to audit
beyond this file.

Ransomware data is reduced to aggregate counts before anything is written.
No victim name ever reaches the output files or the repository.
"""
from __future__ import annotations

import argparse
import datetime as dt
import email.utils
import hashlib
import html
import json
import math
import re
import sys
import unicodedata
import os
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

import ai

ROOT = Path(__file__).resolve().parent.parent
COLLECTOR = ROOT / "collector"
DATA = ROOT / "site" / "data"

USER_AGENT = "swiss-cyber-watch/1.0 (+https://swisscyberwat.ch; RSS reader)"
TIMEOUT = 20
MAX_BYTES = 5 * 1024 * 1024
KEEP_DAYS = 120
# Collection schedule: the clock (tools/cron-worker) starts a run every SLOT_MIN minutes. A source is read
# on every run unless sources.json gives it a longer "every" (a multiple of SLOT_MIN): outlets that refuse
# automated readers too often are asked less often. Ransomware.live, CISA KEV and Cloudflare Radar change
# a few times a day at most: every SIDE_EVERY_MIN minutes.
SLOT_MIN = 30
SIDE_EVERY_MIN = 120
MAX_ITEMS = 3000
LATEST_COUNT = 5
CLUSTER_WINDOW_DAYS = 4
CLUSTER_THRESHOLD = 0.5
# Same organisation, different language: names are mapped to one form before grouping.
NAME_ALIASES = {"mobiliere": "mobiliar", "cff": "sbb", "ffs": "sbb", "rhetiques": "rhatischen", "rhatische": "rhatischen",
                "poste": "post", "nestle": "nestle", "confederation": "bund"}
ROUNDUP_RE = re.compile(r"(?:\b[A-ZÄÖÜÉ][\w-]+\s*,\s*){2,}|^(?:en bref|in kürze|kurz gemeldet|news)\b", re.I)
RARE_WORD_MAX = 8  # a word in at most this many stored titles is treated as a name
GENERIC_WORDS = set("""
cyberangriff cyberangriffe cyberattaque cyberattaques hackerangriff ransomware angriff attaque update suisse schweiz schweizer
daten donnees datenabfluss datenleck kundendaten cyberkriminelle hacker betroffen folgen dienste services systeme
interview phishing malware schwachstelle schwachstellen faille sicherheitslucke cybersecurite cybersicherheit
cybervorfall cybervorfalle cyberincident cyberincidents sicherheitsvorfall vorfall incident incidents
swiss cyber security cyber-attack cyberattack
microsoft google apple windows linux android chatgpt bundesrat conseil federal federale confederation
""".split())

UTC = dt.timezone.utc

STOPWORDS = set("""
le la les un une des de du d l et ou en au aux a pour par sur dans avec sans est sont ete qui que quoi
der die das ein eine einer eines und oder im in am an auf fur mit von zu zum zur ist sind wird werden bei nach
the a an of to in on for and or is are was be by with from at as its it this that
""".split())


# ---------------------------------------------------------------------------
# Text helpers
# ---------------------------------------------------------------------------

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


# ---------------------------------------------------------------------------
# Rules
# ---------------------------------------------------------------------------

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


# ---------------------------------------------------------------------------
# Fetching and parsing
# ---------------------------------------------------------------------------

class FeedError(Exception):
    pass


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
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise FeedError(type(exc).__name__) from None
    if len(data) > MAX_BYTES:
        raise FeedError("response too large")
    return data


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
    if b"<!ENTITY" in data[:4096].upper() or b"<!ENTITY" in data.upper():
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


# ---------------------------------------------------------------------------
# Collection
# ---------------------------------------------------------------------------

def due(every_min, now: dt.datetime) -> bool:
    """Whether a source read every `every_min` minutes is due in the run of `now`. Stateless: runs are
    numbered by SLOT_MIN-minute slots since the epoch, and a source is read in every nth slot (n =
    every_min / SLOT_MIN). A run that starts a few minutes late stays in its slot; a missed run only
    delays the source to its next slot."""
    step = max(1, round((every_min or SLOT_MIN) / SLOT_MIN))
    slot = int(now.timestamp() // 60) // SLOT_MIN
    return slot % step == 0


def item_id(link: str) -> str:
    return hashlib.sha1(link.encode("utf-8")).hexdigest()[:16]


def collect_feed(source: dict, rules: Rules, now: dt.datetime, fetcher=fetch) -> tuple[list[dict], dict]:
    health = {"id": source["id"], "name": source["name"], "kind": source["kind"],
              "verified": source.get("verified", False), "ok": False, "url": None,
              "entries": 0, "kept": 0, "error": None}
    errors = []
    entries = None
    for url in source["urls"]:
        try:
            entries = parse_feed(fetcher(url))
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
            extra = parse_feed(fetcher(url))
        except FeedError as exc:
            missed.append(f"{url}: {exc}")
            continue
        entries += [entry for entry in extra if entry["link"] not in seen]
        seen.update(entry["link"] for entry in extra)
    if missed:
        health["error"] = "; ".join(missed)[:500]

    health["ok"] = True
    health["entries"] = len(entries)
    oldest = now - dt.timedelta(days=KEEP_DAYS)
    items = []
    for entry in entries:
        title = clean_text(entry["title"])
        link = safe_link(entry["link"])
        if not title or not link:
            continue
        if source["scope"] != "security" and not rules.is_cyber(title):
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
        items.append({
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
            items[-1]["teaser"] = entry["summary"]
    health["kept"] = len(items)
    return items, health


def set_labels(item: dict, source: dict, rules: "Rules") -> None:
    """Category (the AI model's when it gave one, else the keyword rules) and Swiss flag.
    Swiss outlets report foreign incidents too, but rarely: their incident and law-enforcement
    stories count as Swiss-related even when the title names only the company."""
    title = item["title"]
    item["category"] = item.get("ai_category") or rules.category(title)
    item["swiss"] = (source["kind"] == "official" or rules.is_swiss(title)
                     or (source.get("local", False) and item["category"] in ("incident", "law")
                         and not rules.is_foreign(title))
                     # The AI model can only add an article to the Swiss-related ones (collector/ai.py).
                     or item.get("ai_swiss") == "yes")


def merge(existing: list[dict], new: list[dict], now: dt.datetime, ambiguous: frozenset = frozenset()) -> list[dict]:
    """Add new items, keep first_seen, drop expired ones, assign story clusters."""
    by_id = {item["id"]: item for item in existing}
    for item in new:
        if item["id"] in by_id:
            old = by_id[item["id"]]
            # Keep history fields; refresh what the feed may have corrected.
            old.update({k: item[k] for k in ("title", "category", "swiss")})
            continue
        item["first_seen"] = iso(now)
        by_id[item["id"]] = item

    oldest = now - dt.timedelta(days=KEEP_DAYS)
    items = [i for i in by_id.values() if parse_iso(i["published"]) >= oldest]
    items.sort(key=lambda i: (i["published"], i["id"]))
    assign_clusters(items, ambiguous)
    items.sort(key=lambda i: (i["published"], i["id"]), reverse=True)
    return items[:MAX_ITEMS]


def apart(a: dict, b: dict) -> bool:
    """Two incidents on different organisations (ai_target) are never one story, however alike their
    headlines: "Swica à son tour victime d'une cyberattaque" and "Le Zoo de Zurich victime à son tour…".
    The AI model's "same" still joins them later when they are one organisation written differently
    (apply_follow_ups)."""
    ka, kb = org_key(a.get("ai_target") or ""), org_key(b.get("ai_target") or "")
    return bool(ka and kb) and not same_org(ka, kb)


def assign_clusters(items: list[dict], ambiguous: frozenset = frozenset()) -> None:
    """Group stories about the same event (items sorted oldest first).

    1. Near-identical headlines published within a few days share a cluster.
    2. Headlines that share a rare capitalised word (usually a name: 'Bedag', 'Abacus', 'Publica')
       within the same window are merged too, for articles without an organisation from the AI model:
       an incident it named is grouped by that organisation (apply_follow_ups), not by a capitalised
       word ('Server' tied an Abacus article to a Microsoft advisory). Outlets word the same event differently, and in
       French and German, but they keep the name. A place name ("Zurich": the city, the insurer, the
       zoo) is not a name here (ambiguous: the names of places.json, not the other words listed there).
    Two incidents on different organisations are never joined (apart()).
    """
    window = dt.timedelta(days=CLUSTER_WINDOW_DAYS)
    heads: list[tuple[dt.datetime, set[str], str, dict]] = []
    for item in items:
        when = parse_iso(item["published"])
        words = tokens(item["title"])
        best, best_score = None, 0.0
        for head_when, head_words, cluster, head in heads:
            if abs(when - head_when) > window or apart(item, head):
                continue
            score = jaccard(words, head_words)
            if score > best_score:
                best, best_score = cluster, score
        if best and best_score >= CLUSTER_THRESHOLD:
            item["cluster"] = best
        else:
            item["cluster"] = item["id"]
            heads.append((when, words, item["id"], item))

    # Pass 2: rare shared names, any category, any language.
    df = Counter(w for item in items for w in tokens(item["title"]))
    parent: dict[str, str] = {}

    def find(x):
        while parent.get(x, x) != x:
            x = parent[x]
        return x

    def names(title: str) -> set[str]:
        # Capitalised words only: names are, verbs ('greifen') are not. German nouns are capitalised
        # too, but two different incidents rarely share a rare noun within a few days.
        found = {fold(w) for w in re.findall(r"\b[A-ZÄÖÜÉÈ][\wÀ-ÿ-]{3,}", title)}
        # 'Abacus-Systeme' names Abacus too: the part before a hyphen counts as a name of its own.
        found |= {w.split("-")[0] for w in found if "-" in w and len(w.split("-")[0]) >= 4}
        rare = {w for w in found if df[w] <= RARE_WORD_MAX and w not in GENERIC_WORDS and w not in ambiguous}
        return {NAME_ALIASES.get(w, w) for w in rare}

    incidents = items  # all categories; the list is sorted oldest first
    for a_idx, a in enumerate(incidents):
        a_words = names(a["title"])
        # A roundup ("En bref: Nestlé, Bedag, Helsana…") names several events: it must not bridge them.
        if not a_words or ROUNDUP_RE.search(a["title"]) or a.get("ai_target"):
            continue
        a_when = parse_iso(a["published"])
        for b in incidents[a_idx + 1:]:
            if parse_iso(b["published"]) - a_when > window:
                break
            if not ROUNDUP_RE.search(b["title"]) and not b.get("ai_target") and a_words & names(b["title"]):
                ra, rb = find(a["cluster"]), find(b["cluster"])
                if ra != rb:
                    parent[rb] = ra
    for item in items:
        item["cluster"] = find(item["cluster"])


# ---------------------------------------------------------------------------
# Ransomware aggregates (no names, ever)
# ---------------------------------------------------------------------------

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


# ---------------------------------------------------------------------------
# CISA Known Exploited Vulnerabilities (KEV): vulnerabilities confirmed as exploited, worldwide
# ---------------------------------------------------------------------------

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


# ---------------------------------------------------------------------------
# Cloudflare Radar: Switzerland's share of mitigated web attacks, by target (aggregates only)
# ---------------------------------------------------------------------------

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


# ---------------------------------------------------------------------------
# Outputs
# ---------------------------------------------------------------------------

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


def place_patterns(places_cfg: dict) -> list[tuple[dict, re.Pattern]]:
    """One pattern per place, matched on whole words of the folded title. A word is matched exactly,
    except where places.json ends it with "*", which allows any letters after it: "rhatisch* bahn"
    matches "Rhätische Bahn" and "Rhätischen Bahn". Opt-in, word by word, because a general rule
    would be wrong: "zug" must not match "im Zuge"."""
    patterns = []
    for place in places_cfg.get("places", []):
        words = "|".join(re.escape(fold(w)).replace(r"\*", "[a-z]*") for w in place["words"])
        # A place added from the AI answer has no words: its pattern never matches a title.
        patterns.append((place, re.compile(f"(^|[^a-z])({words})([^a-z]|$)" if words else "(?!)")))
    return patterns


def places_in(title: str, patterns) -> list[str]:
    """The places a title names, in places.json order. The only place matcher: the collector stores
    the result on each item, and the page only reads it."""
    text = fold(title)
    return [place["name"] for place, rx in patterns if rx.search(text)]


COMMUNE_KM = 15  # a municipality this close to a map place counts at that place (as head offices do)


def commune_index(communes: dict) -> dict[str, tuple[str, float, float]]:
    """Folded name -> (name, lon, lat) of the municipalities whose name is unique ("Buchs" is not);
    "Chapelle (Glâne)" is also found as "Chapelle" when that is unique. Cantons are found at their capital."""
    rows = communes.get("communes", []) if isinstance(communes, dict) else []
    seen: dict[str, list] = {}
    for name, _canton, lon, lat in rows:
        keys = {fold(name)}
        if "(" in name:
            keys.add(fold(name.split("(")[0]).strip())
        for key in keys:
            seen.setdefault(key, []).append((name.split(" (")[0], lon, lat))
    index = {k: v[0] for k, v in seen.items() if len(v) == 1}
    # A canton counts at its capital ("Nidwalden" -> Stans), by any of its names.
    for _code, capital, lon, lat, names in communes.get("cantons", []) if isinstance(communes, dict) else []:
        for name in names:
            index[fold(name)] = (capital, lon, lat)
    return index


CANTON_PREFIX = re.compile(r"^(le |la |im |in |dans le |au )?(kanton|canton|cantone)( de| du| d'| of| di| del)? ?")


def km(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    dx = (lon2 - lon1) * math.cos(math.radians((lat1 + lat2) / 2)) * 111.32
    return math.hypot(dx, (lat2 - lat1) * 110.57)


def ai_places(items: list[dict], places_cfg: dict, patterns, communes: dict) -> list[dict]:
    """For the articles whose headline names no map place, the place the AI model read in the headline or
    teaser (ai_place): a map place it names (city, canton, head office: places.json), else a Swiss
    municipality (communes.json), counted at the map place within COMMUNE_KM, or as a place of its own.
    Returns those places of their own, to add to the map."""
    index = commune_index(communes)
    base = places_cfg.get("places", [])
    extra: dict[str, dict] = {}
    for item in items:
        # The place written in the headline or teaser, else where the organisation hit is based (ai_seat).
        where = item.get("ai_place") or item.get("ai_seat")
        if item["places"] or not where:
            continue
        named = places_in(where, patterns)
        if not named:
            key = SPACE_RE.sub(" ", fold(where)).strip()
            commune = index.get(key) or index.get(CANTON_PREFIX.sub("", key))
            if commune:
                name, lon, lat = commune
                near = min(base, key=lambda p: km(lon, lat, p["lon"], p["lat"]), default=None)
                if near and km(lon, lat, near["lon"], near["lat"]) <= COMMUNE_KM:
                    named = [near["name"]]
                else:
                    extra.setdefault(name, {"name": name, "lon": lon, "lat": lat, "words": [], "ai": True})
                    named = [name]
        item["places"] = named
        if named and not item.get("ai_place"):
            item["place_seat"] = True  # placed at the organisation's head office: said on the page
    return sorted(extra.values(), key=lambda p: p["name"])


def story_starts(items: list[dict]) -> dict[str, str]:
    """When each story was first reported: its earliest Swiss-related article, whatever the period."""
    starts: dict[str, str] = {}
    for item in items:
        if item["swiss"] and (item["cluster"] not in starts or item["published"] < starts[item["cluster"]]):
            starts[item["cluster"]] = item["published"]
    return starts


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
                                        -len({i["source_name"] for i in groups[cid]})))
    places = {}
    for cid, group in groups.items():
        # A story is in every place one of its articles names.
        named = {p for i in group for p in (i["places"] if "places" in i else places_in(i["title"], patterns))}
        for place, _ in patterns:
            if place["name"] not in named:
                continue
            row = places.setdefault(place["name"], {"name": place["name"], "stories": 0, "incidents": 0,
                                                    "last": cid, "newest": newest(group)})
            row["stories"] += 1
            if lead_item(group)["category"] == "incident":
                row["incidents"] += 1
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


def build_periods(items: list[dict], places_cfg: dict, now: dt.datetime, kev: dict | None = None) -> dict:
    patterns = place_patterns(places_cfg)
    periods = {"generated": iso(now)}
    for d in PERIODS:
        figures = period_figures(items, patterns, now, d)
        if kev:
            since = (now - dt.timedelta(days=d)).date().isoformat()
            added = [k for k in kev.get("items", []) if k["added"] > since]
            figures["kev"] = {"added": len(added), "ransomware": sum(1 for k in added if k["ransomware"])}
        periods[str(d)] = figures
    return periods


def build_summary(items: list[dict], stats: dict, places_cfg: dict, now: dt.datetime) -> dict:
    """Compact, factual summary for the section on lucienpannatier.ch: the dashboard's 30-day figures
    (counted once, in period_figures) and a dot-matrix map."""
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

    where = {p["name"]: p for p in places_cfg.get("places", [])}
    marks = {r["name"]: {"name": r["name"], "x": sx(where[r["name"]]["lon"] * k), "y": sy(where[r["name"]]["lat"]),
                         "stories": r["stories"], "incidents": r["incidents"]}
             for r in figures["places"] if r["name"] in where}

    rw = stats.get("ransomware") or {}
    return {
        "window_days": 30,
        "collection_start": stats.get("collection_start"),
        "counts": counts,
        "ransomware_30d": rw.get("last30"),
        "ransomware_top_group_30d": rw.get("top_group_30d"),
        "map": {"w": MAP_W, "h": MAP_H, "dots": dots,
                "places": sorted(marks.values(), key=lambda r: (-r["stories"], r["name"]))},
    }


FEED_COUNT = 50
SITE = "https://swisscyberwat.ch"
FEED_ID_BASE = "https://watch.lucienpannatier.ch"  # never change: identifies the feeds to readers
LANG_RANK = {"fr": 0, "en": 1, "de": 2, "it": 3}  # headline shown for a story: French, then English, then German, then Italian


def lead_item(group: list[dict]) -> dict:
    """The item whose title represents a story, and whose category is the story's: an incident report
    first (a story with one is an incident, whatever the comments or explainers around it), then the
    preferred language, then the newest. Same rule as clusters() in site/app.js."""
    return min(group, key=lambda i: (i["category"] != "incident", LANG_RANK.get(i["lang"], 3),
                                     -parse_iso(i["published"]).timestamp()))


CATEGORY_LABEL = {"incident": "Incident", "law": "Law enforcement", "advisory": "Advisory",
                  "policy": "Policy", "other": "Other"}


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
        sources = list(dict.fromkeys(i["source_name"] for i in group))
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


RANSOMWARE_FIELDS = {"last30", "ytd", "year", "top_group_30d", "weekly", "daily90",
                     "top_groups_90d", "top_sectors_90d", "attribution"}


def assert_no_victim_names(ransomware: dict | None) -> None:
    """Belt and braces: the ransomware block may only hold counts and group/sector labels."""
    if not ransomware:
        return
    extra = set(ransomware) - RANSOMWARE_FIELDS
    if extra:
        raise SystemExit(f"refusing to write unexpected ransomware fields: {sorted(extra)}")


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
        # Incident grouping by hand: "separate" undoes (and prevents) the AI model's merge of this
        # article's story; "same_as" (another article's URL) merges the two stories.
        # The organisation shown in bold in the incident log ("" shows none).
        if isinstance(fix.get("organisation"), str):
            item["ai_target"] = fix["organisation"].strip()
        if fix.get("separate") is True:
            item["ai_group"] = ""
            item["separate"] = True
        if isinstance(fix.get("same_as"), str) and fix["same_as"] != item["link"]:
            item["same_as"] = fix["same_as"]
        item["corrected"] = True
        out.append(item)
    return out


# ---------------------------------------------------------------------------
# AI answers: organisation names, places (collector/ai.py)
# ---------------------------------------------------------------------------

def in_title(name: str, title: str) -> bool:
    """The name appears in the headline as written (accents and case aside), e.g. "Feldschlösschen" in
    "Feldschlösschen-Geschäftskunden": the model may pick a name, never invent or translate one."""
    name = SPACE_RE.sub(" ", fold(name)).strip()
    return len(name) >= 2 and name in SPACE_RE.sub(" ", fold(title))


KNOWN_MAX = 30  # earlier incidents listed in the AI question, newest first


def known_incidents(items: list[dict], now: dt.datetime) -> list[tuple[str, str]]:
    """(organisation, id of its first article) of the Swiss incident stories of the last FOLLOW_UP_DAYS
    that name one, newest first: the model is asked whether a new incident hits one of them."""
    out, seen = [], set()
    stories = sorted(stories_by_cluster([i for i in items if "cluster" in i]).values(),
                     key=lambda s: max(i["published"] for i in s), reverse=True)
    for story in stories:
        named = sorted((i for i in story if i["swiss"] and i["category"] == "incident" and i.get("ai_target")),
                       key=lambda i: i["published"])
        if not named or now - parse_iso(named[-1]["published"]) > dt.timedelta(days=FOLLOW_UP_DAYS):
            continue
        key = org_key(named[0]["ai_target"])
        if key and key not in seen:
            seen.add(key)
            out.append((named[0]["ai_target"], named[0]["id"]))
        if len(out) >= KNOWN_MAX:
            break
    return out


def stories_by_cluster(items: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for item in items:
        out.setdefault(item["cluster"], []).append(item)
    return out


def story_places(story: list[dict]) -> set[str]:
    return {p for i in story for p in i.get("places") or []}


def places_differ(a: list[dict], b: list[dict]) -> bool:
    """Both stories name places and none in common: never the same incident."""
    pa, pb = story_places(a), story_places(b)
    return bool(pa and pb and not pa & pb)


def apply_groups(items: list[dict]) -> None:
    """Merge the stories a correction (same_as) or the former same-incident question (ai_group, asked until
    2026-12-16; kept until those articles expire) found to be the same incident. A merge by the model of
    stories that name different places is refused."""
    by_id = {i["id"]: i for i in items}
    by_link = {i["link"]: i for i in items}
    parent: dict[str, str] = {}

    def find(x):
        while parent.get(x, x) != x:
            x = parent[x]
        return x

    stories = stories_by_cluster(items)
    for item in items:
        other = by_link.get(item.get("same_as")) if item.get("same_as") else None
        by_hand = other is not None
        if not other and item.get("ai_group"):
            other = by_id.get(item["ai_group"])
        if not other:
            continue
        a, b = find(item["cluster"]), find(other["cluster"])
        if a == b or (not by_hand and places_differ(stories[item["cluster"]], stories[other["cluster"]])):
            continue
        # The older story keeps its id: feed entries and links to it stay valid.
        older, newer = sorted((a, b), key=lambda c: min(i["published"] for i in stories[c]))
        parent[newer] = older
    for item in items:
        item["cluster"] = find(item["cluster"])


# ---------------------------------------------------------------------------
# One incident = one organisation hit
# ---------------------------------------------------------------------------

FOLLOW_UP_DAYS = 90  # a later incident article on the same organisation is a follow-up of the incident
ORG_STOP = {"ag", "sa", "gmbh", "sarl", "ltd", "the", "la", "le", "les", "l", "der", "die", "das", "de", "du", "des",
            # generic words: "Stadt Zürich" is the city, not the insurer "Zurich"
            "swiss", "schweiz", "suisse", "schweizer", "kanton", "canton", "stadt", "ville", "gemeinde", "commune",
            "city", "town", "spital", "hopital", "schule", "ecole", "primarschule"}


def org_key(name: str) -> frozenset:
    """The words of an organisation's name, accents and case aside, without legal forms and articles:
    "Abacus Research AG" -> {abacus, research}, the same in French and German (NAME_ALIASES)."""
    words = (w for w in re.split(r"[^a-z0-9+]+", fold(name)) if len(w) >= 2 and w not in ORG_STOP)
    return frozenset(NAME_ALIASES.get(w, w) for w in words)  # "La Mobilière" -> {mobiliar}


def same_org(a: frozenset, b: frozenset) -> bool:
    """One name is the other, or contained in it: "Abacus" and "Abacus Research", "Abacus-Systeme"."""
    return bool(a and b) and (a <= b or b <= a)


def place_words(places_cfg: dict) -> frozenset:
    """The names of the places of places.json ("Zurich", "Bern"): an organisation named by them alone
    ("Zurich", "Stadt Bern") is too ambiguous to tie two incidents together. Only the names: the other
    words listed for a place are mostly companies with their head office there (Abacus, Swica)."""
    return frozenset(fold(p["name"]) for p in places_cfg.get("places", []))


def apply_follow_ups(items: list[dict], ambiguous: frozenset = frozenset()) -> None:
    """Join each Swiss incident story to an earlier one about the same organisation, when it started within
    FOLLOW_UP_DAYS of it: "Abacus closes its investigation" weeks after the attack is a follow-up of the
    Abacus incident, not a new incident. Same organisation: the names (ai_target) match, or the AI model
    said so however they are written (ai_same: "les tl" / "Transports publics lausannois"). The keyword
    grouping only joins articles 4 days apart. A story with a correction "separate" keeps apart."""
    stories = stories_by_cluster(items)
    cluster_of = {i["id"]: i["cluster"] for i in items}
    said = {cid: {cluster_of[i["ai_same"]] for i in story if i.get("ai_same") in cluster_of}
            for cid, story in stories.items()}
    incidents = []
    for cid, story in stories.items():
        if not any(i["swiss"] and i["category"] == "incident" for i in story) or any(i.get("separate") for i in story):
            continue
        keys = {k for k in (org_key(i["ai_target"]) for i in story if i.get("ai_target")) if k and not k <= ambiguous}
        if keys or said[cid]:
            incidents.append((min(i["published"] for i in story), cid, keys))
    incidents.sort()
    root: dict[str, str] = {}
    window = dt.timedelta(days=FOLLOW_UP_DAYS)
    for n, (start, cid, keys) in enumerate(incidents):
        for earlier_start, earlier, earlier_keys in reversed(incidents[:n]):
            if parse_iso(start) - parse_iso(earlier_start) > window:
                break
            if earlier in said[cid] or any(same_org(a, b) for a in keys for b in earlier_keys):
                root[cid] = root.get(earlier, earlier)
                break
    for item in items:
        item["cluster"] = root.get(item["cluster"], item["cluster"])


def run(now: dt.datetime | None = None, fetcher=fetch, data_dir: Path = DATA, offline: bool = False) -> int:
    """Collect, then rebuild every data file. offline=True (after a code change) rebuilds them from
    the stored data with the current code, without a single request: as if the last collection had
    run with this code, at the same time and with the same source statuses."""
    previous_meta = load_json(data_dir / "meta.json", {})
    if offline:
        now = parse_iso(previous_meta.get("generated") or iso(now or dt.datetime.now(UTC)))
        def fetcher(url):  # never called for feeds; anything else keeps its last data
            raise FeedError("offline rebuild")
    now = now or dt.datetime.now(UTC)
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

    # A source that is not due in this run (see due()) keeps the status of its last reading; one that
    # has none yet, or whose last reading failed, is read at once: a passing failure (a blocked runner)
    # then clears in one run instead of keeping the badge "degraded" until the source's next slot.
    last = {s.get("id"): s for s in previous_meta.get("sources") or [] if isinstance(s, dict)}

    def skip(source_id: str, every) -> dict | None:
        if offline or source_id not in last or not last[source_id].get("ok") or due(every, now):
            return None
        print(f"[ -- ] {source_id}: not due (every {every} min), last status kept", file=sys.stderr)
        return last[source_id]

    def read(status: dict) -> dict:
        status["checked"] = iso(now)
        return status

    new_items, health = [], []
    for source in ([] if offline else sources["feeds"]):
        kept = skip(source["id"], source.get("every", SLOT_MIN))
        if kept:
            health.append(kept)
            continue
        items, status = collect_feed(source, rules, now, fetcher)
        new_items.extend(items)
        health.append(read(status))
        print(f"[{'ok ' if status['ok'] else 'ERR'}] {source['id']}: {status['kept']}/{status['entries']} kept"
              + (f" - {status['error']}" if status["error"] else ""), file=sys.stderr)

    kept = skip(sources["ransomware"]["id"], SIDE_EVERY_MIN)
    if kept:
        ransomware, status = None, kept
    else:
        ransomware, status = collect_ransomware(sources["ransomware"], now, fetcher)
        read(status)
        print(f"[{'ok ' if status['ok'] else 'ERR'}] ransomware: " + (status["error"] or "aggregates only"), file=sys.stderr)
    health.append(status)
    if ransomware is None:  # keep the last good aggregates rather than showing nothing
        previous = load_json(data_dir / "stats.json", {}).get("ransomware") or {}
        ransomware = {k: v for k, v in previous.items() if k in RANSOMWARE_FIELDS} or None
    assert_no_victim_names(ransomware)

    kev_path = data_dir / "kev.json"
    kept = skip("cisa-kev", SIDE_EVERY_MIN)
    if kept:
        kev, status = load_json(kev_path, None), kept
    else:
        kev, status = collect_kev(load_json(kev_path, None), now, fetcher)
        read(status)
        print(f"[{'ok ' if status['ok'] else 'ERR'}] cisa-kev: " + (status["error"] or f"{status['kept']} entries in {KEV_DAYS} days"), file=sys.stderr)
    health.append(status)

    radar_path = data_dir / "radar.json"
    kept = skip("cloudflare-radar", SIDE_EVERY_MIN)
    if kept:
        radar, status = load_json(radar_path, None), kept
    else:
        radar, status = collect_radar(load_json(radar_path, {}), now, None if offline else os.environ.get("RADAR_API_TOKEN"))
        read(status)
        print(f"[{'ok ' if status['ok'] else 'ERR'}] radar: " + (status["error"] or f"{status['entries']} days fetched"), file=sys.stderr)
    health.append(status)

    # Drop stored items from sources that were removed from sources.json (and re-check old ones
    # against the current rules), so the counts always reflect the current configuration.
    known = {s["id"]: s for s in sources["feeds"]}
    existing = []
    for item in load_json(data_dir / "items.json", []):
        source = known.get(item.get("source"))
        if not source:
            continue
        if source["scope"] != "security" and not rules.is_cyber(item["title"]):
            continue
        existing.append(item)
    # One AI question per article (collector/ai.py), asked once, timed runs only: category, Swiss (add
    # only) and, for incidents, the organisation hit. The keyword rules for everything it has not answered.
    # A rebuild never calls the model.
    stored = {i["id"]: i for i in existing}
    fresh = []
    for item in new_items:
        if item["id"] in stored:
            for key in ("ai_category", "ai_swiss"):
                if key in stored[item["id"]]:
                    item[key] = stored[item["id"]][key]
        else:
            fresh.append(item)
    if offline:
        ai_status = previous_meta.get("ai")
    else:
        ai_status = ai.unified(fresh + existing, in_title, known=known_incidents(existing, now))
        print(f"[{'ok ' if ai_status['ok'] is not False else 'ERR'}] ai {ai_status['model']}: "
              f"{ai_status['labelled']} labelled" + (f" - {ai_status['error']}" if ai_status["error"] else "")
              + (f" (handover: {ai_status['handover']})" if ai_status.get("handover") else ""), file=sys.stderr)
    for item in new_items:
        item.pop("teaser", None)  # never stored
    for item in existing + new_items:
        set_labels(item, known[item["source"]], rules)
        item["source_name"] = known[item["source"]]["name"]  # a renamed source renames its old items
    corrections = load_json(COLLECTOR / "corrections.json", {})
    places_cfg = load_json(data_dir / "places.json", {})
    items = merge(apply_corrections(existing, corrections), apply_corrections(new_items, corrections), now,
                  place_words(places_cfg))
    patterns = place_patterns(places_cfg)
    for item in items:  # recomputed on every run, so a change to places.json applies to stored items too
        item["places"] = places_in(item["title"], patterns)
        item.pop("place_seat", None)  # set again below if still placed by the head office
    # Then the place the AI model read, for the headlines that name none; new ones are added to the map.
    extra_places = ai_places(items, places_cfg, patterns, load_json(COLLECTOR / "communes.json", {}))
    places_cfg = {**places_cfg, "places": places_cfg.get("places", []) + extra_places}
    patterns = place_patterns(places_cfg)
    apply_groups(items)
    apply_follow_ups(items, place_words(places_cfg))
    stats = build_stats(items, now)
    stats["ransomware"] = ransomware
    # Feeds only list their latest items, so days before the first run are incomplete.
    previous_start = load_json(data_dir / "stats.json", {}).get("collection_start")
    first_seen = min((i["first_seen"] for i in items if i.get("first_seen")), default=iso(now))
    stats["collection_start"] = min(filter(None, [previous_start, first_seen]))
    # Every period figure is counted here once; the page and the homepage section only display them.
    stats["periods"] = build_periods(items, places_cfg, now, kev)
    # Map places that only the AI model's answers name (the page adds them to those of places.json).
    stats["extra_places"] = [{k: p[k] for k in ("name", "lon", "lat")} for p in extra_places]
    # Incidents of the last 30 days that no place name or head office matched: candidates for
    # places.json. In the run log only; the dashboard simply leaves them off the map.
    by_cluster: dict[str, list[dict]] = {}
    for item in items:
        if item["swiss"]:
            by_cluster.setdefault(item["cluster"], []).append(item)
    unplaced = []
    for cid in stats["periods"]["30"]["incident_stories"]:
        group = by_cluster.get(cid, [])
        if group and not any(i["places"] for i in group):
            lead = lead_item(group)
            print(f"[info] incident with no place: {lead['title']}", file=sys.stderr)
            unplaced.append({"ids": sorted(i["id"] for i in group), "title": lead["title"],
                             "link": lead["link"], "source": lead["source_name"]})
    # The workflow turns them into GitHub issues (tools/unplaced_issues.py); not a site file.
    if os.environ.get("UNPLACED_OUT"):
        Path(os.environ["UNPLACED_OUT"]).write_text(json.dumps(unplaced, ensure_ascii=False), encoding="utf-8")

    write_json(data_dir / "items.json", items)
    write_json(data_dir / "stats.json", stats)
    if kev:
        write_json(kev_path, kev)
    history_path = data_dir / "history.json"
    write_json(history_path, build_history(load_json(history_path, {}), items, stats,
                                           radar or load_json(radar_path, None), now))
    if radar:
        write_json(radar_path, radar)
    # No timestamp here on purpose: an unchanged file means no commit and no Pages build.
    write_json(data_dir / "latest.json", {"items": build_latest(items),
                                          "summary": build_summary(items, stats, places_cfg, now),
                                          "dashboard": SITE}, compact=True)
    if offline:  # the source statuses are those of the last real collection
        health = previous_meta.get("sources") or health
    meta = {"generated": iso(now), "sources": health}
    if ai_status:
        meta["ai"] = ai_status
    consistency = check_periods(stats["periods"])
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
    fewer than half of the news sources working, the AI labels failing (keywords used instead),
    or Cloudflare Radar data older than 3 days
    (about a day of failures, since the last 2 days are fetched again on every run)."""
    problems = []
    feeds = [s for s in meta.get("sources", []) if s.get("kind") in ("press", "official")]
    working = sum(1 for s in feeds if s.get("ok"))
    if feeds and working * 2 < len(feeds):
        problems.append(f"only {working}/{len(feeds)} news sources working")
    model = meta.get("ai") or {}
    if model.get("ok") is False:
        problems.append(f"AI labels failed ({model.get('error')}): keyword rules used instead")
    if model.get("fallback"):
        problems.append(f"AI main model failed ({model.get('handover')}), fallback {model.get('model')} used: "
                        "check the AI Gateway credits, or choose a new main model with the AI shadow test")
    for problem in meta.get("consistency") or []:
        problems.append(f"Figures inconsistent: {problem}")
    days = sorted((radar or {}).get("daily") or {})
    if days:
        age = (now.date() - dt.date.fromisoformat(days[-1])).days
        if age > 3:
            problems.append(f"Cloudflare Radar data is {age} days old")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rebuild", action="store_true",
                        help="rebuild the data files from the stored data with the current code, without any request")
    parser.add_argument("--check", action="store_true",
                        help="report partial failures of the last run (exit 1 if any), without collecting")
    args = parser.parse_args()
    if args.check:
        problems = health_problems(load_json(DATA / "meta.json", {}), load_json(DATA / "radar.json", None),
                                   dt.datetime.now(UTC))
        print("; ".join(problems) or "all good")
        return 1 if problems else 0
    return run(offline=args.rebuild)


if __name__ == "__main__":
    sys.exit(main())
