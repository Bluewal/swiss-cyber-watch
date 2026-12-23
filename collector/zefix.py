"""Where is an organisation based? Asked of the commercial register (Zefix, Federal Office of Justice), in its open data
(LINDAS, no account): one search per organisation, once, kept with the article ("zefix": the municipalities found). One
municipality: it is the head office, whatever the AI model said or not. Several: the model's answer if it is one of them,
else none is shown. Not found: the model's answer. A head office or a place given by hand is not asked. On the 41
organisations of 23.12.2026: 15 with one municipality, 14 right (Feratel: its Swiss company, not where it hit); 7 with
several, the right one always among them; 19 not found.

Strict: only companies whose name is the organisation's, legal or generic words aside ("Visilab" / "VisilabGroup SA", not
"Visilab Sion SA"), and the exact municipality ("Visilab Zürich AG", 12 km away, would have confirmed Dietikon). Tried on
23.12.2026 on 168 organisations: 7 right seats of 101 refused, 0.4 % of the wrong ones accepted, 67 organisations not
found (hospitals, schools, initials). Not found says nothing: it is not a refusal."""
from __future__ import annotations

import json
import re
import urllib.parse

from common import FeedError, by_hand, fold
from stories import KINDS, ORG_STOP, _joined, kind_of, org_key

API = "https://register.ld.admin.ch/query"
QUERY = """SELECT DISTINCT ?name ?town WHERE {{
  GRAPH <https://lindas.admin.ch/foj/zefix> {{
    ?company <http://schema.org/legalName> ?name . FILTER(CONTAINS(LCASE(STR(?name)), "{word}"))
    ?company <https://schema.ld.admin.ch/municipality> ?m }}
  ?m <http://schema.org/name> ?town }} LIMIT {limit}"""
LIMIT = 5000
MAX_PER_RUN = 3  # organisations a run (about 6 seconds each); the rest waits for the next one
GENERIC = frozenset(fold(w) for w in (
    "ag sa holding group gruppe groupe genossenschaft gmbh schweiz suisse switzerland versicherungen versicherung assurances "
    "services management bund societe cooperative network informatik research software stiftung fondation").split())
SUFFIXES = ("", "group", "gruppe", "holding")


def same_company(organisation: str, company: str) -> bool:
    key, words = org_key(organisation), org_key(company)
    if not key:
        return False
    if key <= words and not (words - key) - GENERIC:
        return True
    own = words - GENERIC
    return len(own) == 1 and next(iter(own)) in {joined + end for joined in _joined(key) for end in SUFFIXES}


def town(name: str) -> str:
    """One way to write a municipality: "Biel/Bienne", "Renens (VD)" -> biel, renens."""
    return fold(name or "").split(" (")[0].split("/")[0].strip()


def search_word(organisation: str) -> str | None:
    """The word of the name to look for, the longest; none for a town or a canton, which are not in the register."""
    if kind_of(org_key(organisation)) & {"=town", "=canton"}:
        return None
    words = [w for w in re.split(r"[\W_]+", organisation.lower())
             if len(w) > 2 and fold(w) not in ORG_STOP and fold(w) not in KINDS and fold(w) not in GENERIC]
    return max(words, key=len, default=None)


def seats(organisation: str, fetcher) -> list[str]:
    """The municipalities where a company of this name is based. FeedError when the register does not answer."""
    word = search_word(organisation)
    if not word:
        return []
    url = API + "?" + urllib.parse.urlencode({"query": " ".join(QUERY.format(word=word, limit=LIMIT).split())},
                                         quote_via=urllib.parse.quote)  # on one line: a line break is refused (HTTP 400)
    try:
        rows = json.loads(fetcher(url, headers={"Accept": "application/sparql-results+json"}))["results"]["bindings"]
        found = {row["town"]["value"] for row in rows if same_company(organisation, row["name"]["value"])}
    except (ValueError, KeyError, TypeError) as exc:
        raise FeedError(f"unexpected answer ({type(exc).__name__})") from None
    return sorted(found) if len(rows) < LIMIT else []  # a word too common: the list is cut, it proves nothing


def refused(item: dict) -> bool:
    """The register knows several companies of this name, and none where the model says."""
    if len(item.get("zefix") or []) < 2:
        return False
    seat = item.get("read", {}).get("ai_seat") or item.get("ai_seat")
    return bool(seat and town(seat) not in {town(t) for t in item["zefix"]})


def check(items: list[dict], by_hand_ids: set, fetcher=None) -> dict | None:
    """The head office of every organisation hit in a Swiss incident, but those given by hand. fetcher: None for a rebuild,
    which only applies the answers kept. Returns {"asked", "error"}, None when nothing was to ask."""
    todo = [i for i in items if i["swiss"] and i["category"] == "incident" and i.get("ai_target")
            and i["id"] not in by_hand_ids]
    known = {org_key(i["ai_target"]): i["zefix"] for i in items if "zefix" in i and i.get("ai_target")}
    asked, error = 0, None
    for item in sorted(todo, key=lambda i: i["published"], reverse=True):
        key = org_key(item["ai_target"])
        if key not in known and fetcher and not error and asked < MAX_PER_RUN:
            asked += 1
            try:
                known[key] = seats(item["ai_target"], fetcher)
            except FeedError as exc:  # the seat is shown meanwhile, and asked again at the next run
                error = str(exc)
        if key in known:
            item["zefix"] = known[key]
            if len(known[key]) == 1 and town(item.get("ai_seat")) != town(known[key][0]):
                by_hand(item, "ai_seat", known[key][0])
            elif len(known[key]) == 1 and item["ai_seat"] != known[key][0] and "(" in known[key][0]:
                by_hand(item, "ai_seat", known[key][0])  # "Kilchberg" is two municipalities, "Kilchberg (ZH)" is one
            elif refused(item):
                by_hand(item, "ai_seat", "")
    return {"asked": asked, "error": error} if asked else None
