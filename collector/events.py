"""Incidents as events (prototype, 20.12.2026; not wired into collect.py yet).

One incident = one organisation attacked (an entity of the registry) within FOLLOW_UP_DAYS. Every article
that names that organisation as attacked belongs to it; a roundup or a live ticker names several and
belongs to each of them, but leads none. Grouping is a look-up in the registry, not a guess on words.

Steps:
1. clean_title: the outlet's kicker off ("Cyberangriffe und Datenlecks – …" at SRF), the format read
   (article, roundup, ticker "+++").
2. Registry.resolve: the organisation's name, however written, to one entity (aliases learned from the
   AI model's "same" answers and from corrections, kept in entities.json).
3. build_events: entity + time window -> event; articles of another category join the event whose
   organisation their headline names (one only, within CLUSTER_WINDOW_DAYS).
"""
from __future__ import annotations

import datetime as dt
import re

from common import fold, jaccard, parse_iso, tokens
from stories import CLUSTER_WINDOW_DAYS, FOLLOW_UP_DAYS, ROUNDUP_RE, org_key, same_org

# The kicker some outlets put before the headline in their feed: SRF "Thema – Titel" (one en dash),
# NZZ "INTERVIEW - …" / "MELDUNGEN SCHWEIZ - …" (capitals). It names a dossier, not the event, and tied
# unrelated stories ("Datenlecks", 18.12.2026) or changed the category ("Anstieg wegen KI-Agenten").
KICKER = {"srf": re.compile(r"^[^–]{2,60}\s–\s(?=\S)"),
          "nzz-tech": re.compile(r"^[A-ZÄÖÜ][A-ZÄÖÜ ]{3,40}\s-\s")}
TICKER_RE = re.compile(r"\+\+\+")


def clean_title(title: str, source: str) -> str:
    rx = KICKER.get(source)
    return rx.sub("", title, count=1) if rx else title


def title_format(title: str) -> str:
    if TICKER_RE.search(title):
        return "ticker"
    if ROUNDUP_RE.search(title):
        return "roundup"
    return "article"


class Registry:
    """Organisations by entity key. An entity has a display name and its aliases (as written in articles,
    any language). Resolution by name words (org_key), the same rule as the follow-ups."""

    def __init__(self, data: dict | None = None, ambiguous: frozenset = frozenset()):
        self.entities: dict[str, dict] = {k: dict(v) for k, v in (data or {}).items()}
        self.ambiguous = ambiguous

    def _keys(self, key: str):
        e = self.entities[key]
        return [k for k in (org_key(a) for a in [e["name"], *e.get("aliases", [])]) if k]

    def resolve(self, name: str) -> str | None:
        k = org_key(name or "")
        if not k or k <= self.ambiguous:
            return None
        exact = [key for key in self.entities if k in self._keys(key)]
        if exact:
            return exact[0]
        near = [key for key in self.entities if any(same_org(k, a) for a in self._keys(key))]
        return near[0] if len(near) == 1 else None

    def add(self, name: str, key: str | None = None) -> str:
        """Add name as an alias of key, or as a new entity; returns the entity key."""
        if key is None:
            key = self.resolve(name)
        if key is None:
            key = re.sub(r"[^a-z0-9]+", "-", fold(name)).strip("-") or "unnamed"
            while key in self.entities:
                key += "-2"
            self.entities[key] = {"name": name, "aliases": []}
        elif name and name != self.entities[key]["name"] and name not in self.entities[key]["aliases"]:
            self.entities[key]["aliases"].append(name)
        return key

    def merge(self, keep: str, gone: str) -> None:
        """One organisation found under two entities (a late "same" answer, a correction): one entity."""
        if keep == gone or gone not in self.entities:
            return
        g = self.entities.pop(gone)
        e = self.entities[keep]
        e["aliases"] += [a for a in [g["name"], *g.get("aliases", [])] if a != e["name"] and a not in e["aliases"]]

    def named_in(self, title: str) -> set[str]:
        """Entities whose whole name (or an alias) is in the title's words."""
        words = org_key(title)
        return {key for key in self.entities
                if any(k <= words and not k <= self.ambiguous for k in self._keys(key))}


def build_events(items: list[dict], answers: dict[str, dict], registry: Registry) -> dict[str, dict]:
    """answers[id]: {"category", "format", "victims": [names attacked], "same": id of an earlier article on
    the same organisation or None}. Sets item["events"] (event ids) and item["cluster"]; returns the events
    {id: {"entity", "start", "items"}}. Only Swiss items make events."""
    items = sorted(items, key=lambda i: (i["published"], i["id"]))
    by_id = {i["id"]: i for i in items}
    entity_of: dict[str, set[str]] = {}
    anonymous: list[dict] = []
    def concerned(item) -> bool:
        a = answers.get(item["id"], {})
        return item["swiss"] and (a.get("category") == "incident" or (a.get("format") or "article") != "article")

    # 1. The registry first, over all articles: names, and the model's "same" links, which merge two
    #    entities when one organisation was found under two names (in any order of publication).
    first: dict[str, set[str]] = {}
    for item in items:
        if concerned(item):
            first[item["id"]] = {registry.add(n) for n in answers.get(item["id"], {}).get("victims") or []}
    for item in items:
        same = answers.get(item["id"], {}).get("same")
        if item["id"] in first and same in first and len(first[item["id"]]) == 1 and len(first[same]) == 1:
            keep, gone = next(iter(first[same])), next(iter(first[item["id"]]))
            if keep in registry.entities and gone in registry.entities:
                registry.merge(keep, gone)
    # 2. Who was attacked, as registry entities.
    for item in items:
        if not concerned(item):
            continue
        a = answers.get(item["id"], {})
        ents = {registry.resolve(n) for n in a.get("victims") or []} - {None}
        if not ents and a.get("same") in entity_of:
            ents = set(entity_of[a["same"]])
        if not ents or (a.get("format") or "article") != "article":
            ents |= registry.named_in(item["clean_title"])
        if ents:
            entity_of[item["id"]] = ents
        elif a.get("category") == "incident":
            anonymous.append(item)
    # 3. Events: entity + window, chained (a follow-up within FOLLOW_UP_DAYS of the last article).
    events: dict[str, dict] = {}
    current: dict[str, str] = {}
    window = dt.timedelta(days=FOLLOW_UP_DAYS)
    for item in items:
        item["events"] = []
        for ent in sorted(entity_of.get(item["id"], ())):
            eid = current.get(ent)
            if eid is None or parse_iso(item["published"]) - parse_iso(events[eid]["last"]) > window:
                eid = item["id"]
                events[eid] = {"entity": ent, "start": item["published"], "items": []}
                current[ent] = eid
            events[eid]["items"].append(item["id"])
            events[eid]["last"] = item["published"]
            item["events"].append(eid)
    # 4. Incidents with no organisation at all: grouped among themselves by headline (4 days), or by the
    #    model's "same".
    near = dt.timedelta(days=CLUSTER_WINDOW_DAYS)
    for n, item in enumerate(anonymous):
        same = answers.get(item["id"], {}).get("same")
        if same in by_id and by_id[same].get("events"):
            item["events"] = list(by_id[same]["events"])
            for e in item["events"]:
                events[e]["items"].append(item["id"])
            continue
        best = max(((jaccard(tokens(item["clean_title"]), tokens(o["clean_title"])), o) for o in anonymous[:n]
                    if parse_iso(item["published"]) - parse_iso(o["published"]) <= near and o.get("events")),
                   default=(0, None), key=lambda t: t[0])
        if best[1] is not None and best[0] >= 0.5:
            item["events"] = list(best[1]["events"])
        else:
            events[item["id"]] = {"entity": None, "start": item["published"], "items": []}
            item["events"] = [item["id"]]
        for e in item["events"]:
            events[e]["items"].append(item["id"])
    # 5. Articles of another category (a warning by the company after its attack): the one event whose
    #    organisation the headline names, started within CLUSTER_WINDOW_DAYS.
    for item in items:
        a = answers.get(item["id"], {})
        if item["events"] or not item["swiss"] or (a.get("format") or "article") != "article":
            continue
        same = by_id.get(a.get("same") or "")
        if same is not None and same.get("events"):
            item["events"] = list(same["events"])
            for e in item["events"]:
                events[e]["items"].append(item["id"])
            continue
        when = parse_iso(item["published"])
        # The organisation named in its headline, or given by the model as attacked (read in the teaser).
        named = registry.named_in(item["clean_title"]) | ({registry.resolve(n) for n in a.get("victims") or []} - {None})
        hits = {eid for eid, e in events.items() if e["entity"] in named and abs(when - parse_iso(e["start"])) <= near}
        if len(hits) == 1:
            item["events"] = [hits.pop()]
            events[item["events"][0]]["items"].append(item["id"])
    for item in items:
        item["cluster"] = item["events"][0] if len(item["events"]) == 1 else item["id"]
    return events
