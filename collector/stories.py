"""Stories: articles about the same event grouped together.

Since 20.12.2026, Swiss incidents are grouped as events, one organisation within FOLLOW_UP_DAYS
(collector/events.py); this file groups every other article (collect.run, through events.group):
1. assign_clusters: near-identical headlines, and shared rare names for articles the AI model gave
   no organisation.
2. apply_groups: corrections by hand (same_as).
It also holds what both use (org_key, same_org, the windows), the check of the stories after every run
(check_stories) and the list of recent incidents given to the AI model (known_incidents).
"""
from __future__ import annotations

import datetime as dt
import functools
import itertools
import re
from collections import Counter

from common import KEEP_DAYS, MAX_ITEMS, fold, iso, jaccard, parse_iso, tokens


CLUSTER_WINDOW_DAYS = 4
CLUSTER_THRESHOLD = 0.5
# Same organisation, different language: names are mapped to one form before grouping.
NAME_ALIASES = {"mobiliere": "mobiliar", "cff": "sbb", "ffs": "sbb", "rhetiques": "rhatischen", "rhatische": "rhatischen",
                "poste": "post", "confederation": "bund"}
LEAD_RE = re.compile(r"^(?:en bref|in kürze|kurz gemeldet|news)\b", re.I)
ROUNDUP_RE = re.compile(r"(?:\b[A-ZÄÖÜÉ][\w-]+\s*,\s*){2,}|" + LEAD_RE.pattern, re.I)
RARE_WORD_MAX = 8  # a word in at most this many stored titles is treated as a name
GENERIC_WORDS = set("""
cyberangriff cyberangriffe cyberattaque cyberattaques hackerangriff ransomware angriff attaque update suisse schweiz schweizer
daten donnees datenabfluss datenleck kundendaten cyberkriminelle hacker betroffen folgen dienste services systeme
interview phishing malware schwachstelle schwachstellen faille sicherheitslucke cybersecurite cybersicherheit
cybervorfall cybervorfalle cyberincident cyberincidents sicherheitsvorfall vorfall incident incidents
swiss cyber security cyber-attack cyberattack
microsoft google apple windows linux android chatgpt bundesrat conseil federal federale confederation
""".split())


TICKER_LATE = dt.timedelta(hours=6)


def story_number(item: dict) -> tuple[str, str] | None:
    """The outlet and the number it gives the article, in its address: "...-103690284" (20 Minutes), "/984206371-..."
    (watson). It stays when the headline, and the address with it, is rewritten.
    Nine digits at least: eight are a date at Inside IT."""
    found = re.search(r"(?:^|-)(\d{9,})(?:-|$)", item["link"].split("?")[0].rstrip("/").rsplit("/", 1)[-1])
    return (item["source"], found[1]) if found else None


def merge(existing: list[dict], new: list[dict], now: dt.datetime) -> list[dict]:
    """Add new items, keep first_seen, drop expired ones. A new article is a story of its own until events.group."""
    by_id = {item["id"]: item for item in existing}
    for item in new:
        if item["id"] in by_id:
            old = by_id[item["id"]]
            # Keep history fields; refresh what the feed may have corrected.
            old.update({k: item[k] for k in ("title", "category", "swiss")})
            continue
        item["first_seen"], item["cluster"] = iso(now), item["id"]
        by_id[item["id"]] = item

    # An article rewritten for each new attack keeps the date it was opened: its headline is dated from when it was read,
    # or today's incident would begin days ago. Told by a live ticker's "+++" (22.12.2026: the Vaudoise, then Ikea, "since
    # 20 Dec") or by the outlet's number, already read in another address (23.12.2026: 20 Minutes' article on Ikea and the
    # Vaudoise, rewritten for Visilab, "since 22 Dec").
    opened: dict[tuple, str] = {}
    for item in by_id.values():
        number = story_number(item)
        if number:
            opened[number] = min(opened.get(number, item["first_seen"]), item["first_seen"])
    for item in by_id.values():
        rewritten = "+++" in item["title"] or opened.get(story_number(item), item["first_seen"]) < item["first_seen"]
        if rewritten and parse_iso(item["first_seen"]) - parse_iso(item["published"]) > TICKER_LATE:
            item["published"] = item["first_seen"]
        # Never published after it was read: tio.ch, 28.12.2026, gave the hour of Switzerland as UTC, an hour in the future.
        item["published"] = min(item["published"], item["first_seen"])

    oldest = now - dt.timedelta(days=KEEP_DAYS)
    items = [i for i in by_id.values() if parse_iso(i["published"]) >= oldest]
    items.sort(key=lambda i: (i["published"], i["id"]), reverse=True)
    return items[:MAX_ITEMS]


def apart(a: dict, b: dict) -> bool:
    """Two incidents on different organisations (ai_target) are never one story, however alike their
    headlines: "Swica à son tour victime d'une cyberattaque" and "Le Zoo de Zurich victime à son tour…".
    One organisation written differently is joined in events.py."""
    # A correction "separate": the article is a story of its own (only a "same_as" by hand joins it).
    if a.get("separate") or b.get("separate"):
        return True
    # Two publications of one official source are two notices, however alike their titles (20.12.2026: the OFCS
    # warnings on phishing in the name of the tax administration and of the commercial register).
    if a.get("kind") == "official" and a.get("source") == b.get("source"):
        return True
    ka, kb = org_key(a.get("ai_target") or ""), org_key(b.get("ai_target") or "")
    return bool(ka and kb) and not same_org(ka, kb)


def assign_clusters(items: list[dict], ambiguous: frozenset = frozenset()) -> None:
    """Group stories about the same event (items sorted oldest first).

    1. Near-identical headlines published within a few days share a cluster.
    2. Headlines that share a rare capitalised word (usually a name: 'Bedag', 'Abacus', 'Publica')
       within the same window are merged too, for articles without an organisation from the AI model:
       an incident it named is grouped by that organisation (events.py), not by a capitalised
       word ('Server' tied an Abacus article to a Microsoft advisory). Outlets word the same event differently, and in
       French and German, but they keep the name. A place name ("Zurich": the city, the insurer, the
       zoo) is not a name here (ambiguous: the names of places.json, not the other words listed there).
    Two incidents on different organisations are never joined, nor an article corrected "separate" (apart()).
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
        if not a_words or ROUNDUP_RE.search(a["title"]) or a.get("ai_target") or a.get("separate"):
            continue
        a_when = parse_iso(a["published"])
        for b in incidents[a_idx + 1:]:
            if parse_iso(b["published"]) - a_when > window:
                break
            if (not ROUNDUP_RE.search(b["title"]) and not b.get("ai_target") and not b.get("separate")
                    and not (a.get("kind") == "official" and a.get("source") == b.get("source"))
                    and a_words & names(b["title"])):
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


KNOWN_MAX = 100  # earlier incidents listed in the AI question, newest first: all those of FOLLOW_UP_DAYS (39 on 23.12.2026)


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


def apply_groups(items: list[dict]) -> None:
    """Merge the stories that a correction (same_as) found to be the same."""
    by_link = {i["link"]: i for i in items}
    parent: dict[str, str] = {}

    def find(x):
        while parent.get(x, x) != x:
            x = parent[x]
        return x

    stories = stories_by_cluster(items)
    for item in items:
        other = by_link.get(item.get("same_as")) if item.get("same_as") else None
        if not other:
            continue
        a, b = find(item["cluster"]), find(other["cluster"])
        if a != b:
            # The older story keeps its id: feed entries and links to it stay valid.
            older, newer = sorted((a, b), key=lambda c: min(i["published"] for i in stories[c]))
            parent[newer] = older
    for item in items:
        item["cluster"] = find(item["cluster"])


FOLLOW_UP_DAYS = 90  # a later incident article on the same organisation is a follow-up of the incident
ORG_STOP = {"ag", "sa", "gmbh", "sarl", "ltd", "the", "la", "le", "les", "l", "der", "die", "das", "de", "du", "des",
            "swiss", "schweiz", "suisse", "schweizer"}
# What an organisation is, in one form for every language, kept as a word of its name: "Ville de Lausanne" and "Stadt
# Lausanne" are one, "Stadt Zürich" is not the insurer "Zurich". Dropped until 23.12.2026: the name left was a place,
# too vague to tie two articles, and a town hit would have been one incident per outlet.
KINDS = {word: "=" + kind for kind, words in {
    "town": "stadt ville citta city town gemeinde commune comune stadtverwaltung gemeindeverwaltung",
    "canton": "kanton canton cantone etat staat",
    "hospital": "spital hopital ospedale hospital kantonsspital",
    "school": "schule ecole scuola school primarschule",
    "university": "universitat universite universita university uni"}.items() for word in words.split()}
# The places an authority, a hospital or a university is named by, in one form for every language.
PLACE_ALIASES = {other: name for name, others in {
    "geneve": "genf geneva ginevra", "lausanne": "losanna", "basel": "bale basilea", "bern": "berne berna", "zurich": "zurigo",
    "luzern": "lucerne lucerna", "fribourg": "freiburg friburgo", "valais": "wallis vallese", "vaud": "waadt",
    "ticino": "tessin", "neuchatel": "neuenburg", "biel": "bienne", "sion": "sitten", "jura": "giura",
    "graubunden": "grisons grigioni", "solothurn": "soleure soletta", "aargau": "argovie argovia",
    "thurgau": "thurgovie turgovia", "schaffhausen": "schaffhouse sciaffusa", "zug": "zoug zugo", "glarus": "glaris",
    "schwyz": "schwytz svitto", "chur": "coire coira",
    "delemont": "delsberg", "murten": "morat", "sierre": "siders", "brig": "brigue briga", "nidwalden": "nidwald", "obwalden": "obwald"}.items() for other in others.split()}
SAME_WORD = {**NAME_ALIASES, **PLACE_ALIASES, **KINDS}


@functools.lru_cache(maxsize=50_000)
def org_key(name: str) -> frozenset:
    """The words of an organisation's name, accents and case aside, without legal forms and articles:
    "Abacus Research AG" -> {abacus, research}, "Stadt Bern" and "Ville de Berne" -> {=town, bern}, the same in every
    language (SAME_WORD). Nothing for a kind alone ("Universität", "la commune"): it names nobody."""
    words = (w for w in re.split(r"[^a-z0-9+]+", fold(name)) if len(w) >= 2 and w not in ORG_STOP)
    key = frozenset(SAME_WORD.get(w, w) for w in words)  # "La Mobilière" -> {mobiliar}
    return key if key - kind_of(key) else frozenset()


def kind_of(key: frozenset) -> set[str]:
    return {w for w in key if w.startswith("=")}


def same_org(a: frozenset, b: frozenset) -> bool:
    """One name is the other, or contained in it: "Abacus" and "Abacus Research", "Abacus-Systeme"; or the same letters
    in one word or several: "NonStopGym" and "NonStop Gym" (23.12.2026, two incidents for one). Never two kinds: the
    canton of Zürich, its university and the city are three."""
    if kind_of(a) and kind_of(b) and kind_of(a) != kind_of(b):
        return False
    return bool(a and b) and (a <= b or b <= a or bool(_joined(a) & _joined(b)))


@functools.lru_cache(maxsize=50_000)
def _joined(key: frozenset) -> frozenset:
    return frozenset("".join(words) for words in itertools.permutations(key)) if len(key) <= 4 else frozenset()


def place_words(places_cfg: dict) -> frozenset:
    """The names of the places of places.json ("Zurich", "Bern"): an organisation named by them alone
    ("Zurich", "Stadt Bern") is too ambiguous to tie two incidents together. Only the names: the other
    words listed for a place are mostly companies with their head office there (Abacus, Swica)."""
    return frozenset(fold(p["name"]) for p in places_cfg.get("places", []))


def check_stories(items: list[dict], ambiguous: frozenset = frozenset(), registry=None) -> list[str]:
    """What the grouping must never produce, checked on the real data after every run (meta.json
    "consistency", which pings healthchecks.io /fail with the reason):
    - one Swiss incident story holding incidents on different organisations (seen 17.12.2026: the Zoo
      de Zurich inside the Swica story), unless the AI model or a correction tied them;
    - two Swiss incident stories on the same organisation that started within FOLLOW_UP_DAYS of each
      other (seen 17.12.2026: Axpo counted as five incidents).
    registry: the names it knows as one organisation (entities.json, the model's "same") are one here too. A recap names
    several organisations and tells nothing about its story.
    A test checks chosen cases; this checks every story, so a new kind of mistake shows the day it happens."""
    def key_of(name: str) -> frozenset:
        entity = registry.resolve(name) if registry else None
        return org_key(registry.entities[entity]["name"]) if entity else org_key(name)

    problems = []
    stories = stories_by_cluster(items)
    starts = []
    for cid, story in stories.items():
        named = [i for i in story if i["swiss"] and i["category"] == "incident" and i.get("ai_target")
                 and not i.get("recap") and "+++" not in i["title"]]
        if not named or any(i.get("separate") for i in story):
            continue
        tied = any(i.get("ai_same") or i.get("same_as") for i in story)
        keys = {key_of(i["ai_target"]) for i in named} - {frozenset()}
        # Names with no word in common: "Abacus Research" and "Abacus-Systeme" are one organisation.
        if not tied and any(not a & b and not same_org(a, b) for a in keys for b in keys):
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
