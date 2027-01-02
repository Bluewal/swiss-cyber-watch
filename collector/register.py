"""The register: every Swiss incident reported by the press, kept for good (site/data/register-<year>.json).

Articles leave items.json after KEEP_DAYS; without this file their incidents would leave with them. An entry
follows its story while its articles are stored (same grouping, same corrections), then settles: only a
correction by hand (collector/corrections.json, by article address, as everywhere) still changes it.

An entry is recognised by ANY of its articles, never by the story's id: that id, and the story's start, are
those of its oldest stored article, so both change on the day that article expires (Publica, first reported
on 8.10.2026, would have been entered a second time as an incident of 19.11.2026).

Never here: ransomware claims (Ransomware.live's terms), teasers, or anything the site does not show.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

import attacks
from common import SPACE_RE, fold, write_json
from outputs import lead_item
from places import CANTON_PREFIX, ai_places, commune_index, km, place_patterns, places_in

ARTICLE_FIELDS = ("id", "published", "source", "source_name", "lang", "category", "title", "link")
# More entries than this leaving in one run is a bug or a broken data file, not corrections: nothing is written.
MAX_WITHDRAWN = 3
BY_HAND = ("organisation", "seat", "place", "type", "route")  # what a correction can say of an incident
SAME_KM = 5
COUNTRY_RE = re.compile(r"\s+(schweiz|suisse|svizzera|switzerland)$", re.I)


class RegisterError(Exception):
    """The register could not be read or would lose incidents: its files are left as they are."""


def load_register(data_dir: Path) -> list[dict]:
    """All entries, every year. Unlike load_json, an unreadable file is an error: taken for an empty
    register, it would be written over and years of incidents lost."""
    entries = []
    for path in sorted(data_dir.glob("register-*.json")):
        try:
            entries += json.loads(path.read_text(encoding="utf-8"))["incidents"]
        except (OSError, ValueError, KeyError, TypeError) as e:
            raise RegisterError(f"{path.name} cannot be read ({type(e).__name__})") from e
    return entries


class Gazetteer:
    """A place name as written (ai_place, ai_seat, a map place) -> (municipality, canton)."""

    def __init__(self, communes: dict, places_cfg: dict):
        self.rows = [(name.split(" (")[0], canton, lon, lat) for name, canton, lon, lat in communes.get("communes", [])]
        seen: dict[str, set] = {}
        for full, canton, _lon, _lat in communes.get("communes", []):
            for key in {fold(full), f"{fold(full)} ({canton.lower()})", fold(full.split(" (")[0]), *fold(full).split("/")}:
                seen.setdefault(key.strip(), set()).add((full.split(" (")[0], canton))
        self.communes = {k: next(iter(v)) for k, v in seen.items() if len(v) == 1}  # "Buchs" is several: never used
        self.cantons = {}
        for code, _capital, _lon, _lat, names in communes.get("cantons", []):
            for name in (*names, code):
                self.cantons[fold(name)] = code
        self.map = {p["name"]: p for p in places_cfg.get("places", [])}
        # The site's own names: "Genève" is "Geneva" on the map, "Biel/Bienne" is "Biel", so here too. Only for the
        # municipality at the place itself: places.json also lists others under it (Wilen under St. Gallen).
        self.shown = {}
        for p in places_cfg.get("places", []):
            words = {fold(p["name"]), *map(fold, p.get("words", []))}
            for name, canton, lon, lat in self.rows:
                if {fold(name), *fold(name).split("/")} & words and km(lon, lat, p["lon"], p["lat"]) <= SAME_KM:
                    self.shown[(name, canton)] = p["name"]

    def find(self, name: str | None) -> tuple[str, str] | None:
        key = SPACE_RE.sub(" ", fold(name or "")).strip()
        if not key:
            return None
        if key in self.communes and not CANTON_PREFIX.match(key):
            commune, canton = self.communes[key]
            return self.shown.get((commune, canton), commune), canton
        code = self.cantons.get(CANTON_PREFIX.sub("", key))
        return ("", code) if code else None  # a canton is a canton: its capital was not hit

    def of_map(self, name: str) -> tuple[str, str] | None:
        """A place of the map: its canton is that of the nearest municipality."""
        place = self.map.get(name)
        if not place or not self.rows:
            return None
        near = min(self.rows, key=lambda r: km(place["lon"], place["lat"], r[2], r[3]))
        return name, near[1]


def _most(values: list):
    """The most frequent value, the first one met on a tie."""
    return Counter(values).most_common(1)[0][0] if values else None


def org_name(names: list[str]) -> str:
    """The name to keep for good: the one most articles use, the shorter one on a tie. "Ikea Schweiz" counts as
    "Ikea" when an article also writes "Ikea" alone; "Crédit Suisse" stays whole, nobody writes "Crédit"."""
    alone = {fold(n) for n in names}
    short = [s if fold(s := COUNTRY_RE.sub("", n)) in alone else n for n in names]
    votes = Counter(fold(n) for n in short)
    best = min(votes, key=lambda k: (-votes[k], len(k)), default="")
    return _most([n for n in short if fold(n) == best]) or ""


def describe(story: list[dict], gazetteer: Gazetteer, registry, patterns=()) -> dict:
    """Organisation and place of a live story, from its articles (oldest first). A recap ("En bref: Omega,
    Axpo…") speaks of several incidents: it gives neither, unless the story has nothing else."""
    own = [i for i in story if i["category"] == "incident" and not i.get("recap")] or story
    names = [i["ai_target"] for i in own if i.get("ai_target")]
    keys = [k for k in (registry.resolve(n) for n in names) if k]
    key = _most(keys)
    org = (registry.entities[key]["name"] if key in registry.by_hand
           else org_name([n for n in names if registry.resolve(n) == key] if key else names))
    # A place given by hand, else where the organisation is based (said so, unless an article names that town: the
    # attack is not known to have happened there), else the municipality named in the headline or teaser, else the place
    # of the map. The head office first since 23.12.2026: the town an article names is often another one (its dateline,
    # "Lugano" for NonStop Gym; another victim's, Basel for Galaxus).
    by_hand = _most([p for p in (gazetteer.find(i["ai_place"]) for i in own if i.get("ai_place") and "ai_place" in i.get("read", {})) if p])
    named = _most([p for p in (gazetteer.find(i.get("ai_place")) for i in own) if p])
    written = {gazetteer.find(i.get("ai_place")) for i in own}
    if named and not named[0]:  # only a canton: a map city of it named in a headline says more
        cities = [p for i in own for n in places_in(i["title"], patterns)
                  for p in [gazetteer.of_map(n)] if p and p[1] == named[1] and not i.get("place_seat")]
        named = _most(cities) or named
    seat = None if by_hand else _most([p for p in (gazetteer.find(i.get("ai_seat")) for i in own) if p and p[0]])
    on_map = None if named or seat else _most([p for p in (gazetteer.of_map(n) for i in own for n in i.get("places") or []) if p])
    place, canton = by_hand or seat or named or on_map or ("", "")
    # Whether a headline names it, as the press writes it: what any reader can check without opening the article.
    in_title = any(fold(n) in fold(i["title"]) for n in {org, *names} if n for i in story)
    return {"org": org, "place": place, "canton": canton, "head_office": bool(seat) and seat not in written, "in_title": in_title,
            **attacks.of_story(story)}


def settle_stories(items: list[dict], registry, places_cfg: dict, communes: dict) -> list[dict]:
    """One organisation and one place for an incident, the register's (describe), written on all its articles for the
    map, the list and the digests: "org", "town" (the municipality) and "places" (its point on the map). Each article
    placed on its own put one attack in two towns (23.12.2026: Interdiscount in Basel, for "une filiale de la Coop", and
    in Burgdorf). Returns the places that are not in places.json, to add to the map."""
    gazetteer, patterns, index = Gazetteer(communes, places_cfg), place_patterns(places_cfg), commune_index(communes)
    for item in items:
        for key in ("org", "town", "attack", "route"):
            item.pop(key, None)
    stories: dict[str, list[dict]] = {}
    for item in sorted(items, key=lambda i: (i["published"], i["id"])):
        if item["swiss"]:
            stories.setdefault(item["cluster"], []).append(item)
    extra: dict[str, dict] = {}
    for story in stories.values():
        if lead_item(story)["category"] != "incident":
            continue
        found = describe(story, gazetteer, registry, patterns)
        point = {"title": "", "places": [], "ai_place": found["place"]}
        extra.update((p["name"], p) for p in ai_places([point], places_cfg, patterns, communes, index))
        # No municipality, only a canton: the point its articles name most.
        point = point["places"][:1] or [p for p in [_most([n for i in story for n in i.get("places") or []])] if p]
        for item in story:
            item["places"] = list(point)
            item.pop("place_seat", None)
            if found["head_office"]:
                item["place_seat"] = True
            if found["org"]:
                item["org"] = found["org"]
            if found["place"]:
                item["town"] = found["place"]
            if found["attack"] != "unknown":
                item["attack"] = found["attack"]
            if found["route"]:
                item["route"] = found["route"]
    return list(extra.values())


def _article(item: dict) -> dict:
    """A recap says so: its headline is about several incidents, so it never stands for one of them."""
    return {**{k: item[k] for k in ARTICLE_FIELDS}, **({"recap": True} if item.get("recap") else {})}


def _hand(entry: dict, fixes: dict) -> list[tuple[str, dict]]:
    """The corrections by hand that say something of the incident (BY_HAND), for the articles of an entry."""
    return [(a["link"], {k: f[k] for k in BY_HAND if isinstance(f.get(k), str)})
            for a in entry["articles"] if (f := fixes.get(a["link"])) and any(isinstance(f.get(k), str) for k in BY_HAND)]


def _digest(hand: list) -> str:
    return hashlib.sha256(json.dumps(hand, sort_keys=True).encode()).hexdigest()[:8] if hand else ""


def _apply(entry: dict, hand: list, gazetteer: Gazetteer) -> None:
    for _link, fix in hand:
        if "organisation" in fix:
            entry["org"] = fix["organisation"].strip()
        if fix.get("type") in attacks.TYPES:
            entry["attack"] = fix["type"]
        if fix.get("route") in attacks.ROUTES:
            entry["route"] = fix["route"]
        for key, office in (("seat", True), ("place", False)):
            found = gazetteer.find(fix.get(key))
            if found:
                entry["place"], entry["canton"] = found
                entry["head_office"] = office


def update_register(entries: list[dict], items: list[dict], registry, places_cfg: dict, communes: dict,
                    corrections: dict | None = None, offtopic=()) -> list[dict]:
    """The register after this run. entries: as stored; items: every stored article, grouped (item["cluster"]).

    An entry is live while all its articles are stored: it is then the story as the site shows it. From the
    day its first article expires it is settled: the stories computed from the articles left can no longer
    move, join or rename it (without the expired one, the grouping is another one: in a simulation of
    21.12.2026, Helsana joined Nestlé that way). It only gains the later articles of its story, and changes
    by hand."""
    fixes = {k: v for k, v in ((corrections or {}).get("items") or {}).items() if isinstance(v, dict)}
    gazetteer, patterns = Gazetteer(communes, places_cfg), place_patterns(places_cfg)
    live = {i["id"]: i for i in items}
    links = {i["link"] for i in items}

    def past(entry: dict) -> list[dict]:
        """The articles of an entry that expired, with the category given by hand since. Not those taken out on
        purpose (hidden, not Swiss, off topic), nor a copy of an article stored under another id."""
        out = []
        for a in entry["articles"]:
            fix = fixes.get(a["link"], {})
            if a["id"] in live or a["link"] in links or a["id"] in offtopic or fix.get("hide") or fix.get("swiss") is False:
                continue
            out.append({**a, "category": fix["category"]} if fix.get("category") else a)
        return out

    stories: dict[str, list[dict]] = {}
    for item in sorted(items, key=lambda i: (i["published"], i["id"])):
        if item["swiss"]:
            stories.setdefault(item["cluster"], []).append(item)
    incidents = {cid: s for cid, s in stories.items() if lead_item(s)["category"] == "incident"}

    out, withdrawn, settled, open_ = [], [], [], []
    owner: dict[str, dict] = {}  # article id -> its settled entry
    for entry in entries:
        old = past(entry)
        if not old:
            open_.append(entry)
            continue
        # "separate" by hand takes a live article out of its entry.
        now = [_article(live[a["id"]]) for a in entry["articles"] if a["id"] in live and live[a["id"]]["swiss"]
               and (a["id"] == entry["id"] or not live[a["id"]].get("separate"))]
        kept = {**entry, "articles": [*old, *now]}
        settled.append(kept)
        for a in kept["articles"]:
            owner[a["id"]] = kept
    by_link = {a["link"]: e for e in settled for a in e["articles"]}
    known = {a["id"] for e in open_ for a in e["articles"]}

    # What the settled entries leave of each story: later articles on a settled incident join it (its story still
    # holds one of its articles, or a correction "same_as" points to one, expired or not); the rest is live.
    left: dict[str, list[dict]] = {}
    for cid, story in incidents.items():
        rest = [i for i in story if i["id"] not in owner]
        homes = Counter(owner[i["id"]]["id"] for i in story if i["id"] in owner)
        homes.update(by_link[i["same_as"]]["id"] for i in rest if i.get("same_as") in by_link)
        if homes and not any(i["id"] in known for i in rest):
            home = next(e for e in settled if e["id"] == homes.most_common(1)[0][0])
            home["articles"] += map(_article, rest)
        elif rest and lead_item(rest)["category"] == "incident":
            left[cid] = rest

    # Each live entry goes to one story: the one holding the article it is named after, else the most of its
    # articles (a correction may split an incident in two; the other half is then a new entry).
    claimed: dict[str, list[dict]] = {}
    story_of = {i["id"]: cid for cid, rest in left.items() for i in rest}
    for entry in open_:
        shared = Counter(story_of[a["id"]] for a in entry["articles"] if a["id"] in story_of)
        if shared:
            cid = story_of.get(entry["id"]) or shared.most_common(1)[0][0]
            claimed.setdefault(cid, []).append(entry)
        else:  # judged not to be an incident after all (a correction, a reclassified article)
            withdrawn.append(entry)
    for cid, rest in left.items():
        # Two live entries in one story (joined by a correction or a late alias): one, under the older id.
        mine = min(claimed.get(cid, []), key=lambda e: (e["start"], e["id"]), default=None)
        entry = {"id": mine["id"] if mine else rest[0]["id"], "start": "", **describe(rest, gazetteer, registry, patterns),
                 "fixes": "", "articles": [_article(i) for i in rest]}
        entry["fixes"] = _digest(_hand(entry, fixes))
        out.append(entry)
    for entry in settled:
        if not any(a["category"] == "incident" for a in entry["articles"]):
            withdrawn.append(entry)
            continue
        # Corrections made since it settled, and only those: the earlier ones were weighed with all its articles.
        hand = _hand(entry, fixes)
        if _digest(hand) != entry.get("fixes", ""):
            _apply(entry, hand, gazetteer)
            entry["fixes"] = _digest(hand)
        out.append(entry)
    if len(withdrawn) > MAX_WITHDRAWN:
        raise RegisterError(f"{len(withdrawn)} incidents would leave the register in one run "
                            f"({', '.join(e['org'] or e['id'] for e in withdrawn[:5])}…): nothing written")
    for entry in out:
        if "attack" not in entry:  # settled before the types were read: from its headlines
            entry.update(attacks.of_story(entry["articles"]))
        entry["articles"].sort(key=lambda a: (a["published"], a["id"]))
        entry["start"] = entry["articles"][0]["published"]
    return sorted(out, key=lambda e: (e["start"], e["id"]), reverse=True)


def check_register(entries: list[dict], items: list[dict], stored: list[dict]) -> list[str]:
    """What must always hold: one entry per incident, one incident per article, every incident story of the
    site present, and no archived incident lost since the last run."""
    problems = []
    ids = Counter(e["id"] for e in entries)
    articles = Counter(a["id"] for e in entries for a in e["articles"])
    if any(n > 1 for n in ids.values()):
        problems.append("two register entries with one id")
    twice = [a for a, n in articles.items() if n > 1]
    if twice:
        problems.append(f"{len(twice)} article(s) in two register entries")
    stories: dict[str, list[dict]] = {}
    for i in items:
        if i["swiss"]:
            stories.setdefault(i["cluster"], []).append(i)
    missing = [cid for cid, s in stories.items() if lead_item(s)["category"] == "incident" and cid not in articles]
    if missing:
        problems.append(f"{len(missing)} incident(s) of the site not in the register")
    live = {i["id"] for i in items}
    lost = [e for e in stored if e["id"] not in ids and any(a["id"] not in live for a in e["articles"])]
    if lost:
        problems.append(f"{len(lost)} archived incident(s) left the register: {', '.join(e['org'] or e['id'] for e in lost[:5])} "
                        "(a correction by hand? else restore them from git)")
    return problems


def write_register(data_dir: Path, entries: list[dict]) -> None:
    """One file per year of the first article. A year already on disk is always written, even when emptied."""
    years = {e["start"][:4] for e in entries}
    years |= {m.group(1) for p in data_dir.glob("register-*.json") if (m := re.fullmatch(r"register-(\d{4})\.json", p.name))}
    for year in sorted(years):
        write_json(data_dir / f"register-{year}.json",
                   {"year": int(year), "incidents": [e for e in entries if e["start"].startswith(year)]})
