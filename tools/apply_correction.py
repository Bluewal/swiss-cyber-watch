"""Turn a correction issue (.github/ISSUE_TEMPLATE/correction.yml) into a line of collector/corrections.json.

Run by .github/workflows/correction.yml, for issues opened by the repository owner only. Opened: the
correction is checked (the article is on the site, the values are allowed, the organisation to join is one
recent incident) and written. Reopened: the correction written for that issue is taken out again; an issue
never written (refused, or made before the workflow ran) is written as if just opened. Writes
nothing when the correction is refused; the reason goes back to the issue as a comment.

Env: ISSUE_BODY, ISSUE_NUMBER, EVENT ("opened" or "reopened"), RESULT (file for the comment).
Prints "changed now", "changed" or "unchanged" as the last line; exit code 0 in both cases, 1 on a bug.
"""
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "collector"))
import collect  # noqa: E402

CORRECTIONS = ROOT / "collector" / "corrections.json"
DATA = ROOT / "site" / "data"
CATEGORIES = ("incident", "law", "advisory", "policy", "other")

# The form's choices (correction.yml), and what each writes.
KINDS = {
    "Not an incident": "not_incident",
    "Off topic: hide it": "hide",
    "Change the category": "category",
    "Missed incident": "missed",
    "Wrong organisation": "organisation",
    "Wrong place: where the incident hit": "place",
    "Wrong place: the organisation's head office": "seat",
    "Swiss: yes": "swiss_yes",
    "Swiss: no": "swiss_no",
    "Join an incident": "join",
    "Separate: a story of its own": "separate",
    "Put back an article dropped as off topic": "put_back",
}
LABELS = {"link": "Article link", "what": "What is wrong", "value": "Value", "note": "Why",
          "now": "When"}


class Refused(Exception):
    pass


def parse_form(body: str) -> dict[str, str]:
    """The answers of an issue form: "### Label" followed by the answer ("_No response_" when empty)."""
    out = {}
    for key, label in LABELS.items():
        found = re.search(rf"^###\s*{re.escape(label)}\s*$(.*?)(?=^###\s|\Z)", body or "", re.M | re.S)
        text = found.group(1).strip() if found else ""
        out[key] = "" if text == "_No response_" else text
    return out


def find_link(link: str, items: list[dict], dropped: list[dict]) -> tuple[str, dict]:
    """The article's link exactly as stored, and the article: the link as pasted, or without its query."""
    link = link.strip().strip("<>")
    known = {i["link"]: i for i in items} | {o["link"]: {**o, "dropped": True} for o in dropped}
    if link in known:
        return link, known[link]
    bare = link.split("?")[0].split("#")[0].rstrip("/")
    for stored, item in known.items():
        if stored.split("?")[0].split("#")[0].rstrip("/") == bare:
            return stored, item
    raise Refused("this link is not an article of the site (copy it from the site or from the outlet's page)")


def incident_to_join(value: str, link: str, items: list[dict]) -> str:
    """The link to join: another article's link, or the organisation of one recent incident."""
    if value.startswith("http"):
        other, _ = find_link(value, items, [])
        if other == link:
            raise Refused("an article cannot be joined to itself")
        return other
    key = collect.org_key(value)
    if not key:
        raise Refused("give the organisation of the incident to join (as shown on the site) or an article link")
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=collect.FOLLOW_UP_DAYS)
    stories = {}
    for i in items:
        if (i.get("category") == "incident" and i.get("ai_target") and collect.parse_iso(i["published"]) >= since
                and collect.same_org(collect.org_key(i["ai_target"]), key) and i["link"] != link):
            stories.setdefault(i["cluster"], []).append(i)
    if not stories:
        raise Refused(f"no recent incident on {value!r}: check the name shown on the site, or give an article link")
    if len(stories) > 1:
        names = "; ".join(sorted({s[0]["ai_target"] for s in stories.values()}))
        raise Refused(f"{len(stories)} incidents match {value!r} ({names}): give an article link instead")
    story = next(iter(stories.values()))
    return min(story, key=lambda i: i["published"])["link"]


def build(form: dict, items: list[dict], dropped: list[dict], communes: dict) -> tuple[str, dict]:
    kind = KINDS.get(form["what"].strip())
    if not kind:
        raise Refused("choose what is wrong in the list")
    link, article = find_link(form["link"], items, dropped)
    value = form["value"].strip()
    if article.get("dropped") and kind != "put_back":
        raise Refused("this article was dropped as off topic: choose \"Put back an article dropped as off topic\"")
    if kind == "not_incident":
        category = value.lower() or "other"
        if category not in CATEGORIES or category == "incident":
            raise Refused("value: other (default), advisory, law or policy")
        return link, {"category": category}
    if kind == "hide":
        return link, {"hide": True}
    if kind in ("category", "put_back"):
        if value.lower() not in CATEGORIES:
            raise Refused("value: one of " + ", ".join(CATEGORIES))
        return link, {"category": value.lower()}
    if kind == "missed":
        return link, {"category": "incident", **({"organisation": value} if value else {})}
    if kind == "organisation":
        if not value:
            raise Refused("value: the organisation hit, as written in the article (\"none\" for no organisation)")
        return link, {"organisation": "" if value.lower() == "none" else value}
    if kind in ("seat", "place"):
        index = collect.commune_index(communes)
        hit = index.get(collect.fold(value))
        if not hit:
            raise Refused(f"{value!r} is not a Swiss municipality as officially written (e.g. Zürich, Biel/Bienne,"
                          " Saanen for Gstaad); the map shows Switzerland only")
        # "place": where it hit, shown as a place (20.12.2026: Feratel, Innsbruck, hit Swiss resorts such as
        # Gstaad); "seat": where the organisation is based, shown "(head office)". The other one is cleared.
        return link, ({"place": hit[0], "seat": None} if kind == "place" else {"seat": hit[0], "place": None})
    if kind in ("swiss_yes", "swiss_no"):
        return link, {"swiss": kind == "swiss_yes"}
    if kind == "join":
        return link, {"same_as": incident_to_join(value, link, items)}
    if kind == "separate":
        return link, {"separate": True}
    raise Refused("unknown correction")


def story_links(link: str, items: list[dict]) -> list[str]:
    """"Not an incident" and "Wrong organisation" are about the incident, not one article: they apply to
    every article of its story that is an incident (from a notification, the link is the story's headline
    article). The other corrections apply to the article alone."""
    cluster = next((i.get("cluster") for i in items if i["link"] == link), None)
    others = [i["link"] for i in items if cluster and i.get("cluster") == cluster and i["link"] != link
              and i.get("category") == "incident"]
    return [link] + others


def dump(corrections: dict) -> str:
    """One line per article, so that every correction is one line in the history."""
    lines = [f"    {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}"
             for k, v in corrections["items"].items()]
    given = [f"    {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}"
             for k, v in corrections.get("added", {}).items()]
    added = ",\n  \"added\": {\n" + ",\n".join(given) + "\n  }" if given else ""
    return ("{\n  \"_comment\": " + json.dumps(corrections["_comment"], ensure_ascii=False) + ",\n  \"items\": {\n"
            + ",\n".join(lines) + "\n  }" + added + "\n}\n")


def main() -> int:
    body, number, event = os.environ.get("ISSUE_BODY", ""), os.environ["ISSUE_NUMBER"], os.environ.get("EVENT", "opened")
    corrections = json.loads(CORRECTIONS.read_text(encoding="utf-8"))
    tag = f"(#{number})"
    message, changed, now = "", False, False
    try:
        mine = [k for k, v in corrections["items"].items() if tag in (v.get("note") or "")]
        if event == "reopened" and mine:  # reopened after it was written: undo what this issue wrote
            try:  # the fields this issue set: another correction of the same article stays
                _, fix = build(parse_form(body), collect.load_json(DATA / "items.json", []),
                               collect.load_json(DATA / "offtopic.json", []),
                               collect.load_json(ROOT / "collector" / "communes.json", {}))
            except Refused:
                fix = None  # the article or the incident it joined is gone: take the whole line out
            for k in mine:
                entry = corrections["items"][k]
                rest = {f: v for f, v in entry.items() if fix is not None and f not in fix and f != "note"}
                if rest:
                    corrections["items"][k] = {**rest, "note": entry["note"].replace(tag, "").strip() + " (part undone)"}
                else:
                    del corrections["items"][k]
            message, changed = "Taken out: the article is back as the automatic rules and the AI model have it.", True
        else:
            form = parse_form(body)
            items = collect.load_json(DATA / "items.json", [])
            dropped = collect.load_json(DATA / "offtopic.json", [])
            communes = collect.load_json(ROOT / "collector" / "communes.json", {})
            link, fix = build(form, items, dropped, communes)
            note = (form["note"] or form["what"]).replace("\n", " ").strip()
            story_wide = KINDS.get(form["what"].strip()) in ("not_incident", "organisation")
            links = story_links(link, items) if story_wide else [link]
            for each in links:
                # A field set to None by the fix is taken out (a place by hand replaces a head office, and back).
                entry = {k: v for k, v in {**corrections["items"].get(each, {}), **fix}.items() if v is not None}
                entry["note"] = f"{note} {tag}"
                corrections["items"][each] = entry
            # At once by default since 20.12.2026 (the box asks to wait); an older form's box asked to apply now.
            when_text = form["now"].lower()
            now = ("[x]" not in when_text) if "wait" in when_text else ("[x]" in when_text)
            when = "now (a collection run starts)" if now else "at the next collection, within 30 minutes"
            more = f" and the {len(links) - 1} other article(s) of its story" if len(links) > 1 else ""
            shown = {k: v for k, v in fix.items() if v is not None}
            message = (f"Written: `{json.dumps(shown, ensure_ascii=False)}` for {link}{more}. Applied {when}. "
                       "Reopen this issue to undo.")
            changed = True
    except Refused as exc:
        message = f"Not written: {exc}."
    if changed:
        text = dump(corrections)
        json.loads(text)  # never write a file the collector cannot read
        CORRECTIONS.write_text(text, encoding="utf-8")
    Path(os.environ.get("RESULT", "/dev/stdout")).write_text(message + "\n", encoding="utf-8")
    print(("changed now" if now else "changed") if changed else "unchanged")
    return 0


if __name__ == "__main__":
    sys.exit(main())
