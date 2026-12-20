"""Stories: articles about the same event grouped together.

Order of the steps (collect.run):
1. assign_clusters: near-identical headlines, and shared rare names for articles the AI model gave
   no organisation (merge, at every run).
2. apply_groups: corrections by hand (same_as) and the former same-incident answers (ai_group).
3. apply_follow_ups: one incident = one organisation hit; later articles on the same organisation
   within FOLLOW_UP_DAYS join it.
"""
from __future__ import annotations

import datetime as dt
import re
from collections import Counter

from common import KEEP_DAYS, MAX_ITEMS, fold, iso, jaccard, parse_iso, tokens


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


# A running kicker: the words before " – " that one source puts in front of several different headlines
# (SRF live tickers: "Cyberangriffe und Datenlecks – Hacker erbeuten Daten von Walliser Staatsangestellten",
# 20.12.2026, joined the Galaxus story through "Datenlecks"; "Anstieg wegen KI-Agenten – …" tied Galaxus to
# the BACS report on 18.12.2026). Found from the data, for any source: a prefix that the same source puts
# before at least two different headlines. For grouping only, the headline is read after it; the AI model
# still gets the whole headline.
KICKER_SEP = " – "


def split_kicker(title: str) -> tuple[str, str] | None:
    if KICKER_SEP not in title:
        return None
    head, rest = title.split(KICKER_SEP, 1)
    return (" ".join(head.lower().split()), rest) if head.strip() and rest.strip() else None


def find_kickers(items: list[dict]) -> frozenset:
    rests: dict[tuple, set] = {}
    for item in items:
        parts = split_kicker(item["title"])
        if parts:
            rests.setdefault((item.get("source"), parts[0]), set()).add(" ".join(parts[1].lower().split()))
    return frozenset(key for key, seen in rests.items() if len(seen) >= 2)


def grouping_title(item: dict, kickers: frozenset) -> str:
    parts = split_kicker(item["title"])
    if parts and (item.get("source"), parts[0]) in kickers:
        return parts[1]
    return item["title"]


def apart(a: dict, b: dict) -> bool:
    """Two incidents on different organisations (ai_target) are never one story, however alike their
    headlines: "Swica à son tour victime d'une cyberattaque" and "Le Zoo de Zurich victime à son tour…".
    The AI model's "same" still joins them later when they are one organisation written differently
    (apply_follow_ups)."""
    # A correction "separate": the article is a story of its own (only a "same_as" by hand joins it).
    if a.get("separate") or b.get("separate"):
        return True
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
    Two incidents on different organisations are never joined, nor an article corrected "separate" (apart()).
    """
    window = dt.timedelta(days=CLUSTER_WINDOW_DAYS)
    kickers = find_kickers(items)
    heads: list[tuple[dt.datetime, set[str], str, dict]] = []
    for item in items:
        when = parse_iso(item["published"])
        words = tokens(grouping_title(item, kickers))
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
    df = Counter(w for item in items for w in tokens(grouping_title(item, kickers)))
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
        a_words = names(grouping_title(a, kickers))
        # A roundup ("En bref: Nestlé, Bedag, Helsana…") names several events: it must not bridge them.
        if not a_words or ROUNDUP_RE.search(a["title"]) or a.get("ai_target") or a.get("separate"):
            continue
        a_when = parse_iso(a["published"])
        for b in incidents[a_idx + 1:]:
            if parse_iso(b["published"]) - a_when > window:
                break
            if (not ROUNDUP_RE.search(b["title"]) and not b.get("ai_target") and not b.get("separate")
                    and a_words & names(grouping_title(b, kickers))):
                ra, rb = find(a["cluster"]), find(b["cluster"])
                if ra != rb:
                    parent[rb] = ra
    for item in items:
        item["cluster"] = find(item["cluster"])


def story_starts(items: list[dict]) -> dict[str, str]:
    """When each story was first reported: its earliest Swiss-related article, whatever the period."""
    starts: dict[str, str] = {}
    for item in items:
        if item["swiss"] and (item["cluster"] not in starts or item["published"] < starts[item["cluster"]]):
            starts[item["cluster"]] = item["published"]
    return starts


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
    grouping only joins articles 4 days apart. An incident with no organisation joins an earlier one whose
    organisation's whole name is in its headline ("Datendiebstahl bei Galaxus-Servicepartner"). A story with
    a correction "separate" keeps apart."""
    stories = stories_by_cluster(items)
    cluster_of = {i["id"]: i["cluster"] for i in items}
    said = {cid: {cluster_of[i["ai_same"]] for i in story if i.get("ai_same") in cluster_of}
            for cid, story in stories.items()}
    # Both ways: an article found late can be older than the incident the model tied it to (seen
    # 18.12.2026: 20 Minuten of 8 October, read on 17 December, tied to Publica's release of 19 November).
    for cid, tied in list(said.items()):
        for other in tied:
            if other != cid:
                said.setdefault(other, set()).add(cid)
    incidents = []
    for cid, story in stories.items():
        if not any(i["swiss"] and i["category"] == "incident" for i in story) or any(i.get("separate") for i in story):
            continue
        keys = {k for k in (org_key(i["ai_target"]) for i in story if i.get("ai_target")) if k and not k <= ambiguous}
        # No organisation from the AI model (an attack on "a Galaxus service partner", whose victim is not
        # named): the words of its headlines, to find the name of an earlier incident's organisation in them.
        words = frozenset().union(*(org_key(i["title"]) for i in story)) if not keys else frozenset()
        if keys or said[cid] or words:
            incidents.append((min(i["published"] for i in story), cid, keys, words))
    incidents.sort()
    root: dict[str, str] = {}
    window = dt.timedelta(days=FOLLOW_UP_DAYS)
    for n, (start, cid, keys, words) in enumerate(incidents):
        for earlier_start, earlier, earlier_keys, _ in reversed(incidents[:n]):
            if parse_iso(start) - parse_iso(earlier_start) > window:
                break
            # The whole name of the earlier organisation in the headline (not a single rare word: "Server"
            # once tied unrelated stories), for an incident whose organisation was not named.
            named = bool(words) and any(k <= words for k in earlier_keys)
            if earlier in said[cid] or named or any(same_org(a, b) for a in keys for b in earlier_keys):
                root[cid] = root.get(earlier, earlier)
                break
    # An article of another category whose headline names the whole organisation of one incident that started
    # within CLUSTER_WINDOW_DAYS joins it (seen 19.12.2026: a company warning its clients of phishing after
    # its attack, an advisory beside the incident). Only the AI model names organisations, for incidents only,
    # and a named incident is not grouped by a single rare word: neither rule joined them. One incident only,
    # never a roundup or a story corrected "separate".
    near = dt.timedelta(days=CLUSTER_WINDOW_DAYS)
    for cid, story in stories.items():
        if (cid in root or any(i["category"] == "incident" or i.get("separate") for i in story)
                or any(ROUNDUP_RE.search(i["title"]) for i in story)):
            continue
        words = frozenset().union(*(org_key(i["title"]) for i in story))
        start = min(parse_iso(i["published"]) for i in story)
        hits = {root.get(icid, icid) for istart, icid, keys, _ in incidents
                if keys and abs(start - parse_iso(istart)) <= near and any(k <= words for k in keys)}
        if len(hits) == 1:
            root[cid] = hits.pop()
    for item in items:
        item["cluster"] = root.get(item["cluster"], item["cluster"])


def check_stories(items: list[dict], ambiguous: frozenset = frozenset()) -> list[str]:
    """What the grouping must never produce, checked on the real data after every run (meta.json
    "consistency", which pings healthchecks.io /fail with the reason):
    - one Swiss incident story holding incidents on different organisations (seen 17.12.2026: the Zoo
      de Zurich inside the Swica story), unless the AI model or a correction tied them;
    - two Swiss incident stories on the same organisation that started within FOLLOW_UP_DAYS of each
      other (seen 17.12.2026: Axpo counted as five incidents).
    A test checks chosen cases; this checks every story, so a new kind of mistake shows the day it happens."""
    problems = []
    stories = stories_by_cluster(items)
    starts = []
    for cid, story in stories.items():
        named = [i for i in story if i["swiss"] and i["category"] == "incident" and i.get("ai_target")]
        if not named or any(i.get("separate") for i in story):
            continue
        tied = any(i.get("ai_same") or i.get("same_as") or i.get("ai_group") for i in story)
        keys = {org_key(i["ai_target"]) for i in named} - {frozenset()}
        # Names with no word in common: "Abacus Research" and "Abacus-Systeme" are one organisation.
        if not tied and any(not a & b for a in keys for b in keys):
            problems.append("one story, several organisations: "
                            + ", ".join(sorted({i["ai_target"] for i in named})))
        keys = {k for k in keys if not k <= ambiguous}
        if keys:
            starts.append((min(i["published"] for i in story), cid, keys, named[0]["ai_target"]))
    starts.sort()
    window = dt.timedelta(days=FOLLOW_UP_DAYS)
    split = set()
    for n, (start, cid, keys, name) in enumerate(starts):
        for earlier_start, _, earlier_keys, _ in starts[:n]:
            if parse_iso(start) - parse_iso(earlier_start) <= window and \
                    any(same_org(a, b) for a in keys for b in earlier_keys):
                split.add(fold(name))
                break
    problems += [f"one organisation, several stories: {name}" for name in sorted(split)]
    return problems
