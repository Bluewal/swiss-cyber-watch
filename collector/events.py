"""Stories of Swiss incidents as events (since 20.12.2026; called by collect.run through group()).

One incident = one organisation attacked (an entity of the registry) within FOLLOW_UP_DAYS. Every article
that names that organisation as attacked belongs to it; a roundup or a live ticker names several and
belongs to each of them, but leads none. Grouping is a look-up in the registry, not a guess on words.

Steps:
1. clean_title: the outlet's kicker off ("Cyberangriffe und Datenlecks – …" at SRF), the format read
   (article, roundup, ticker "+++").
2. Registry.resolve: the organisation's name, however written, to one entity: the names the AI model gave,
   merged when its "same" answer joins two names that share a word (near_words) or a correction (same_as) joins them;
   other pairs only when confirmed by hand in collector/entities.json (listed by the weekly check).
3. build_events: entity + time window -> event; articles of another category join the event whose
   organisation their headline names (one only, within CLUSTER_WINDOW_DAYS).
"""
from __future__ import annotations

import datetime as dt
import os
import re

from common import by_hand, fold, jaccard, parse_iso, tokens
from stories import CLUSTER_WINDOW_DAYS, FOLLOW_UP_DAYS, LEAD_RE, ROUNDUP_RE, kind_of, org_key, same_org

# The kicker some outlets put before the headline in their feed: SRF "Thema – Titel" (one en dash),
# NZZ "INTERVIEW - …" / "MELDUNGEN SCHWEIZ - …" (capitals). It names a dossier, not the event, and tied
# unrelated stories ("Datenlecks", 18.12.2026) or changed the category ("Anstieg wegen KI-Agenten").
KICKER = {"srf": re.compile(r"^[^–]{2,60}\s–\s(?=\S)"),
          "nzz-tech": re.compile(r"^[A-ZÄÖÜ][A-ZÄÖÜ ]{3,40}\s-\s")}
TICKER_RE = re.compile(r"\+\+\+")
# An overview of the attacks, in its headline ("Der Überblick: Diese Firmen wurden von Hackern angegriffen",
# "Die grosse Hacker-Übersicht"): a recap like a roundup.
# "La liste des entreprises piratées s'allonge" (LFM, 22.12.2026) stood as the headline of the Ikea incident.
OVERVIEW_RE = re.compile(r"\b(?:überblick|übersicht|tour d'horizon)\b|-übersicht\b"
                         r"|\bliste (?:des|der) (?:\w+ )?(?:entreprises|sociétés|organisations|victimes|firmen|unternehmen|opfer)\b", re.I)


def clean_title(title: str, source: str) -> str:
    rx = KICKER.get(source)
    return rx.sub("", title, count=1) if rx else title


AND_RE = re.compile(r"\s(?:et|und|sowie|and|e|ed|&)\s", re.I)
AFTER_RE = re.compile(r"\b(?:nach|seit|après|depuis|dopo|after|wie|comme|come|like)\b", re.I)


def is_recap(title: str, registry: "Registry") -> bool:
    """An article about several incidents, labelled "recap" on the page: a live ticker, an overview, a roundup
    announced as such ("En bref: …"), or a list of names of which at least two are organisations of the registry.
    A list of plain words ("Winter, Cyberangriffe, Krieg: Bist du gerüstet?") is not one."""
    if TICKER_RE.search(title) or OVERVIEW_RE.search(title) or LEAD_RE.search(title):
        return True
    return bool(ROUNDUP_RE.search(title)) and len(registry.named_in(title)) >= 2


def names_two(title: str, registry: "Registry") -> bool:
    """An incident headline with two organisations of the registry joined by "and" ("Au tour d'Ikea et de Vaudoise
    Assurances d'être piratés"). Not "Après Rolex, Transa victime…": one incident, which cites another."""
    for joint in AND_RE.finditer(title):
        before, after = title[:joint.start()], title[joint.end():]
        left = registry.named_in(" ".join(before.split()[-4:]))
        right = registry.named_in(" ".join(after.split()[:4]))
        if left and right - left and not AFTER_RE.search(before):
            return True
    return False


# Words that announce another attack on an organisation already hit ("Schon wieder Datenklau bei TCS-Camping-
# Dienstleister"). Never applied alone, a follow-up can use them too: the weekly check lists such articles joined
# to an earlier incident, and a "separate" correction splits them.
AGAIN_RE = re.compile(r"\berneut|\bschon wieder|\bzum (?:zweiten|dritten) mal|\b(?:zweite|dritte)\w* .{0,25}(?:angriff|attacke|hack|daten)"
                      r"|\bneue\w* .{0,20}(?:angriff|attacke)|\b(?:de|a) nouveau|\bnouve(?:l|lle|au) .{0,20}(?:attaque|cyber|piratage|vol|fuite)"
                      r"|\b(?:deuxieme|seconde?|troisieme) .{0,20}(?:attaque|cyber|piratage|vol|fuite)|\bdi nuovo"
                      r"|\b(?:nuovo|nuova|secondo|seconda) .{0,20}(?:attacco|ciber)|\b(?:second|another|new) (?:cyber|attack|hack|data|breach)|\bhit again")


def announces_another(title: str) -> bool:
    return bool(AGAIN_RE.search(fold(title)))


def title_format(title: str) -> str:
    if TICKER_RE.search(title):
        return "ticker"
    if ROUNDUP_RE.search(title) or OVERVIEW_RE.search(title):
        return "roundup"
    return "article"


def near_words(a: frozenset, b: frozenset) -> bool:
    """A word in common, the ending aside: "Mobiliar" and "Mobiliare" (tio.ch, 30.12.2026, one incident counted twice).
    Six letters the same and at most two more on each side. Only to confirm a "same" of the AI model, never alone."""
    def near(x: str, y: str) -> bool:
        start = len(os.path.commonprefix((x, y)))
        return start >= 6 and max(len(x), len(y)) - start <= 2
    return bool(a & b) or any(near(x, y) for x in a - kind_of(a) for y in b - kind_of(b))


class Registry:
    """Organisations by entity key. An entity has a display name and its aliases (as written in articles,
    any language). Resolution by name words (org_key), the same rule as the follow-ups."""

    def __init__(self, data: dict | None = None, ambiguous: frozenset = frozenset()):
        self.entities: dict[str, dict] = {k: {"name": v["name"], "aliases": list(v.get("aliases", []))}
                                          for k, v in (data or {}).items() if isinstance(v, dict) and v.get("name")}
        self.by_hand = frozenset(self.entities)  # their name is chosen, the others' is the first one met
        self.ambiguous = ambiguous
        # "same" answers of the AI model between two names with no word in common: not applied, listed for the
        # weekly check (tools/weekly_check.py); a yes adds the alias to collector/entities.json.
        self.pending: list[dict] = []

    def words(self, key: str) -> frozenset:
        return frozenset().union(*self._keys(key)) if key in self.entities else frozenset()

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
        # An entity known by a place name alone ("Zurich", the insurer) is not the city, nor the university.
        near = [key for key in self.entities if any(same_org(k, a) and not a <= self.ambiguous for a in self._keys(key))]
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
        """Entities whose whole name (or an alias) is in the title's words, written as a name: with a capital, unless the
        name has none ("les tl"). "Combien de temps cela va durer" is not about "Le Temps" (31.12.2026)."""
        words = org_key(title)
        capital = {w for t in re.findall(r"[^\W_]+", title) if t != t.lower() for w in org_key(t)}
        return {key for key, e in self.entities.items()
                if any(k and k <= words and not k <= self.ambiguous and (a == a.lower() or k & capital)
                       for a in [e["name"], *e.get("aliases", [])] for k in [org_key(a)])}


def known_seats(items: list[dict], seats: dict | None, entities: dict | None = None) -> set[str]:
    """The head office checked by hand (entities.json, "seats"), for an incident on that organisation: the AI model is not always sure (TCS, 21.12.2026: no answer) nor right (Visilab, 23.12.2026: Dietikon for
    Meyrin), so what was checked by hand wins over its answer. A longer name ("Migros Vaud") may be another organisation:
    it only fills a missing answer. A correction of the article itself wins over both. Returns the ids of the articles
    whose head office is given by hand."""
    checked = set()
    by_key = {org_key(name): seat for name, seat in (seats or {}).items()}
    for entity in (entities or {}).values():  # one name listed is enough for an organisation known under several
        keys = [org_key(n) for n in (entity["name"], *entity.get("aliases", []))]
        seat = next((by_key[k] for k in keys if k in by_key), None)
        by_key.update((k, seat) for k in keys if seat)
    for item in items:
        if (item["category"] != "incident" or not item.get("ai_target") or "ai_seat" in item.get("read", {})):
            if "ai_seat" in item.get("read", {}):
                checked.add(item.get("id"))
            continue
        name = org_key(item["ai_target"])
        near = {seat for k, seat in by_key.items() if len("".join(k)) >= 4 and same_org(name, k)
                and kind_of(name) == kind_of(k)}
        seat = by_key.get(name) or (near.pop() if len(near) == 1 and not item.get("ai_seat") and not item.get("ai_place") else None)
        if seat:
            checked.add(item.get("id"))
            if seat != item.get("ai_seat"):
                by_hand(item, "ai_seat", seat)
    return checked


def title_lead(title: str) -> str:
    """What stands before the colon of a headline, when it is a name rather than a phrase ("Galaxus: ..."), else ""."""
    lead, colon, _rest = title.partition(":")
    words = fold(lead).split()
    return lead if colon and len(words) <= 3 and not set(words) & {"nach", "apres", "after", "dopo", "wie", "comme", "auch"} else ""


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
    # One wrong "same" would merge two organisations and all their articles (20.12.2026 test: Feldschlösschen
    # inside the tl): the model's answer merges only names that share a word (Abacus / Abacus Research; near_words); a
    # "same_as" by hand always does. Other pairs wait for a yes (Registry.pending).
    for item in items:
        a = answers.get(item["id"], {})
        same = a.get("same")
        if item["id"] in first and same in first and len(first[item["id"]]) == 1 and len(first[same]) == 1:
            keep, gone = next(iter(first[same])), next(iter(first[item["id"]]))
            if keep not in registry.entities or gone not in registry.entities or keep == gone:
                continue
            if a.get("hand") or near_words(registry.words(keep), registry.words(gone)):
                registry.merge(keep, gone)
            else:
                registry.pending.append({"id": item["id"], "name": registry.entities[gone]["name"],
                                         "same_as": registry.entities[keep]["name"], "of": same})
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
        # "Galaxus: Hacker erbeuten ...": the model may give the supplier named in the teaser (Bolttech, 22.12.2026), the
        # headline says whose incident it is. Only this form, a known organisation then a colon: "Nach Rolex: ..." is
        # another incident.
        lead = title_lead(item["clean_title"])
        if lead and ents and (a.get("format") or "article") == "article" and not ents & registry.named_in(item["clean_title"]):
            ents = registry.named_in(lead) or ents
        if ents:
            entity_of[item["id"]] = ents
        elif a.get("category") == "incident":
            anonymous.append(item)
    # 3. Events: entity + window, chained (a follow-up within FOLLOW_UP_DAYS of the last article).
    events: dict[str, dict] = {}
    current: dict[str, str] = {}
    window = dt.timedelta(days=FOLLOW_UP_DAYS)
    # The articles on one incident first, then the tickers and roundups, which join them: a ticker older than both
    # opened one event for two organisations.
    for item in sorted(items, key=lambda i: (answers.get(i["id"], {}).get("format") or "article") != "article"):
        item["events"] = []
        for ent in sorted(entity_of.get(item["id"], ())):
            eid = current.get(ent)
            # "separate" by hand: another attack on the same organisation within the window (TCS Camping, October and
            # December 2026) starts an incident of its own; the later articles follow the latest one.
            if (eid is None or item.get("separate")
                    or parse_iso(item["published"]) - parse_iso(events[eid]["last"]) > window):
                eid = item["id"]
                events[eid] = {"entity": ent, "start": item["published"], "items": []}
                current[ent] = eid
            events[eid]["items"].append(item["id"])
            events[eid]["last"] = max(events[eid].get("last", ""), item["published"])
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
        # Near-identical headline (the same news in another outlet) of any Swiss incident article already placed,
        # named or not, within CLUSTER_WINDOW_DAYS: one event only.
        placed = [o for o in items if o is not item and o.get("events") and len(o["events"]) == 1 and o["swiss"]
                  and abs(parse_iso(item["published"]) - parse_iso(o["published"])) <= near]
        best = max(((jaccard(tokens(item["clean_title"]), tokens(o["clean_title"])), o) for o in placed),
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
        # A roundup or ticker belongs to several: shown under the one it started (Omega, known only from a
        # roundup), else the earliest. Never a story of its own: it would count as one more incident.
        evs = item["events"]
        own = [e for e in evs if e == item["id"]]
        item["cluster"] = (own or sorted(evs, key=lambda e: (events[e]["start"], e)) or [item["id"]])[0]
    return events


def answers_from_items(items: list[dict]) -> dict[str, dict]:
    """The stored AI answers (and corrections by hand) in the form build_events reads."""
    by_link = {i["link"]: i["id"] for i in items}
    # Articles joined by hand to one that has expired stay together, around the oldest of them.
    for i in sorted(items, key=lambda i: (i["published"], i["id"])):
        if i.get("same_as"):
            by_link.setdefault(i["same_as"], i["id"])
    out = {}
    for i in items:
        fmt = title_format(i["clean_title"])
        hand = by_link.get(i.get("same_as") or "")
        hand = hand if hand != i["id"] else None
        victims = [i["ai_target"]] if i.get("ai_target") and (i["category"] == "incident" or fmt != "article") else []
        out[i["id"]] = {"category": i["category"], "format": fmt, "victims": victims,
                        "same": hand or i.get("ai_same") or None, "hand": bool(hand)}
    return out


def group(items: list[dict], ambiguous: frozenset = frozenset(), entities: dict | None = None) -> Registry:
    """The stories of a collector run: Swiss incidents as events (one organisation within FOLLOW_UP_DAYS),
    every other article grouped as before (stories.assign_clusters, then the corrections same_as).
    Sets item["cluster"]; returns the registry (its pending links for the weekly check)."""
    from stories import apply_groups, assign_clusters  # noqa: PLC0415 (stories imports nothing from here)
    for item in items:
        item["clean_title"] = clean_title(item["title"], item["source"])
    registry = Registry(entities, ambiguous)
    build_events(items, answers_from_items(items), registry)
    rest = sorted((i for i in items if not i["events"]), key=lambda i: (i["published"], i["id"]))
    for item in rest:
        item.pop("cluster", None)
    assign_clusters(rest, ambiguous)
    apply_groups(rest)
    for item in items:
        # Shown as "recap" on the page (site/js/incidents.js): stored only when true.
        if is_recap(item["clean_title"], registry) or (item["category"] == "incident" and names_two(item["clean_title"], registry)):
            item["recap"] = True
        else:
            item.pop("recap", None)
        item.pop("clean_title", None)
        item.pop("events", None)
    # A recap gives an incident no place and no headline (outputs.lead_item), unless nothing else tells of it: the
    # article on both Ikea and the Vaudoise put Ikea in Lausanne (22.12.2026). It still counts for the date: a recap can
    # be the first to report, and an incident must not begin twice.
    told = {i["cluster"] for i in items if i["swiss"] and i["category"] == "incident" and not i.get("recap")}
    for item in items:
        if item.get("recap") and item["cluster"] in told:
            item["places"] = []
            item.pop("place_seat", None)
    return registry
