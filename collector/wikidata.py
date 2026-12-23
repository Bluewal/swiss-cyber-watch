"""Where the organisation of an incident is based, from Wikidata (CC0), when no article says it and the AI model
does not know: the "seat" of ai.py, one organisation at a time, a few a month. Strict, since a point missing on the
map is better than a wrong one: an entry with exactly this name, not dissolved, its head office in Switzerland, and
one municipality only over all the entries found ("SIG" is a utility in Geneva and a company in Neuhausen: none).
Trial of 23.12.2026 on the register's 35 organisations: 20 found, none wrong (TCS and Visilab among them)."""
from __future__ import annotations

import json
import re
import sys
import urllib.parse

from common import FeedError, fold
from places import km

API = "https://www.wikidata.org/w/api.php?"
LANGS = ("de", "fr", "en", "it")
SWITZERLAND = "Q39"
LEGAL = re.compile(r" (ag|sa|gmbh|sarl|ltd|group|gruppe|groupe|holding)$")
MAX_PER_RUN = 3
NEAR_KM = 5  # a head office in a locality ("Glattbrugg") counts at the municipality whose centre is nearest


def key(name: str) -> str:
    name = re.sub(r"[^a-z0-9&]+", " ", fold(name)).strip()
    while LEGAL.search(name):
        name = LEGAL.sub("", name)
    return name


def values(entity: dict, prop: str) -> list:
    """The current values of a property: the preferred ones if any, none deprecated nor ended (P582)."""
    claims = [c for c in (entity.get("claims") or {}).get(prop, [])
              if c.get("rank") != "deprecated" and "datavalue" in c["mainsnak"] and "P582" not in (c.get("qualifiers") or {})]
    claims = [c for c in claims if c.get("rank") == "preferred"] or claims
    return [c["mainsnak"]["datavalue"]["value"] for c in claims]


def seat(name: str, communes: dict, fetcher) -> str:
    """The Swiss municipality where the organisation is based, "" when unknown or in doubt. Raises FeedError when
    Wikidata does not answer."""
    def ask(**params) -> dict:
        try:
            data = json.loads(fetcher(API + urllib.parse.urlencode({**params, "format": "json", "maxlag": 5})))
        except ValueError:
            raise FeedError("invalid JSON") from None
        if "error" in data:
            raise FeedError(str(data["error"].get("code")))
        return data

    def entities(ids: list[str]) -> list[dict]:
        found = []
        for n in range(0, len(ids), 50):
            found += ask(action="wbgetentities", ids="|".join(ids[n:n + 50]), props="labels|aliases|claims")["entities"].values()
        return found

    ids = dict.fromkeys(hit["id"] for lang in LANGS[:3] for hit in
                        ask(action="wbsearchentities", search=name, language=lang, type="item", limit=20)["search"])
    offices = {}
    for entity in entities(list(ids)):
        names = [label["value"] for label in (entity.get("labels") or {}).values()]
        names += [alias["value"] for group in (entity.get("aliases") or {}).values() for alias in group]
        if key(name) in map(key, names) and not values(entity, "P576"):
            offices.update((v["id"], None) for v in values(entity, "P159"))
    towns = set()
    for office in entities(list(offices)):
        if not any(v.get("id") == SWITZERLAND for v in values(office, "P17")):
            continue
        labels = {fold(label["value"]) for label in (office.get("labels") or {}).values()}
        at = next(iter(values(office, "P625")), None)
        if not at:
            return ""
        lon, lat = at["longitude"], at["latitude"]
        near = sorted((km(lon, lat, c[2], c[3]), c[0]) for c in communes.get("communes", []))[:12]
        # Its own name first: the centre of a large municipality can be further than that of a neighbour.
        town = next((n for _d, n in near if fold(n) in labels), None) or (near[0][1] if near and near[0][0] <= NEAR_KM else "")
        if not town:
            return ""
        towns.add(town)
    return towns.pop() if len(towns) == 1 else ""


def find_seats(items: list[dict], communes: dict, fetcher) -> None:
    """Fills ai_seat of the Swiss incidents with an organisation and no place at all, each asked once (ai_seat_q 2)."""
    answers: dict[str, str] = {}
    for item in sorted(items, key=lambda i: i["published"], reverse=True):
        name = item.get("ai_target")
        if (item["category"] != "incident" or not item["swiss"] or not name or item.get("places") or item.get("ai_place")
                or item.get("ai_seat") or (item.get("ai_seat_q") or 0) >= 2):
            continue
        if name not in answers:
            if len(answers) >= MAX_PER_RUN:
                break
            try:
                answers[name] = seat(name, communes, fetcher)
            except (FeedError, KeyError, TypeError, AttributeError) as exc:
                print(f"[ERR] wikidata: {name}: {exc or type(exc).__name__} (asked again next run)", file=sys.stderr)
                return
            print(f"[ok ] wikidata: {name}: {answers[name] or 'no sure answer'}", file=sys.stderr)
        item["ai_seat"], item["ai_seat_q"] = answers[name], 2
