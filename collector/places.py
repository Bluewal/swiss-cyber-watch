"""Places: the places named in headlines (places.json) and the ones the AI model read.
"""
from __future__ import annotations

import math
import re

from common import SPACE_RE, fold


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


COMMUNE_KM = 15  # a municipality this close to a map place of its canton counts at that place (as head offices do)
BORDER_KM = 7  # and this close to one of another canton: Allschwil (BL) is Basel, but Olten (SO) is not Aarau


def commune_index(communes: dict) -> dict[str, tuple[str, float, float]]:
    """Folded name -> (name, lon, lat) of the municipalities whose name is unique ("Buchs" is not);
    "Chapelle (Glâne)" is also found as "Chapelle" when that is unique. Cantons are found at their capital."""
    rows = communes.get("communes", []) if isinstance(communes, dict) else []
    seen: dict[str, list] = {}
    for name, _canton, lon, lat in rows:
        keys = {fold(name), f"{fold(name)} ({_canton.lower()})"}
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


def map_cantons(base: list[dict], rows: list) -> dict[str, str]:
    """Map place -> its canton: that of the municipality of the same name there, else of the nearest."""
    out = {}
    for place in base:
        words = {fold(place["name"]), *map(fold, place.get("words", []))}
        for name, canton, lon, lat in rows:
            if {fold(name), *fold(name).split("/")} & words and km(lon, lat, place["lon"], place["lat"]) <= 5:
                out.setdefault(place["name"], canton)
        if place["name"] not in out and rows:  # "Brig" is in "Brig-Glis": the canton of the nearest one
            out[place["name"]] = min(rows, key=lambda r: km(r[2], r[3], place["lon"], place["lat"]))[1]
    return out


def map_place(lon: float, lat: float, base: list[dict], cantons: dict[str, str], canton: str | None) -> str | None:
    """The map place a municipality counts at: the nearest of its canton within COMMUNE_KM, else one of another
    canton within BORDER_KM, else none: it is a place of its own (Obergerlafingen, SO, was at Burgdorf, BE, 29.12.2026)."""
    near = sorted((km(lon, lat, p["lon"], p["lat"]), p["name"]) for p in base)
    own = [n for d, n in near if d <= COMMUNE_KM and cantons.get(n) == canton]
    return next(iter(own), None) or next((n for d, n in near if d <= BORDER_KM), None)


def ai_places(items: list[dict], places_cfg: dict, patterns, communes: dict, index: dict | None = None) -> list[dict]:
    """For the articles whose headline names no map place, the place the AI model read in the headline or
    teaser (ai_place): a map place it names (city, canton, head office: places.json), else a Swiss
    municipality (communes.json), counted at a map place near it (map_place), or as a place of its own.
    Returns those places of their own, to add to the map. index: commune_index(communes), when already built."""
    index = commune_index(communes) if index is None else index
    base = places_cfg.get("places", [])
    rows = communes.get("communes", []) if isinstance(communes, dict) else []
    cantons, canton_at = map_cantons(base, rows), {(lon, lat): canton for _name, canton, lon, lat in rows}
    extra: dict[str, dict] = {}
    for item in items:
        # The place written in the headline or teaser, else where the organisation hit is based (ai_seat).
        where = item.get("ai_place") or item.get("ai_seat")
        # A live ticker ("Uni Basel +++ Galaxus") joins several events; it is shown under one of them, whose
        # place it would give wrongly (20.12.2026: Galaxus at Basel). Its stories are placed by their other articles.
        if item["places"] or not where or "+++" in item["title"]:
            continue
        # A municipality whose name only holds a word of the map is itself: "Le Vaud", "Port-Valais", "Biel-Benken" are
        # not Lausanne, Sion and Biel.
        key = SPACE_RE.sub(" ", fold(where)).strip()
        commune = index.get(key) or index.get(CANTON_PREFIX.sub("", key))
        named = places_in(where, patterns)
        if commune and (not named or not any(key == fold(w) for p in base if p["name"] in named for w in (p["name"], *p["words"]))):
            name, lon, lat = commune
            near = map_place(lon, lat, base, cantons, canton_at.get((lon, lat)))
            if near:
                named = [near]
            else:
                extra.setdefault(name, {"name": name, "lon": lon, "lat": lat, "words": [], "ai": True})
                named = [name]
        item["places"] = named
        if named and not item.get("ai_place"):
            item["place_seat"] = True  # placed at the organisation's head office: said on the page
    return sorted(extra.values(), key=lambda p: p["name"])



def in_title(name: str, title: str) -> bool:
    """The name appears in the headline as written (accents and case aside), e.g. "Feldschlösschen" in
    "Feldschlösschen-Geschäftskunden": the model may pick a name, never invent or translate one."""
    name = SPACE_RE.sub(" ", fold(name)).strip()
    return len(name) >= 2 and name in SPACE_RE.sub(" ", fold(title))
