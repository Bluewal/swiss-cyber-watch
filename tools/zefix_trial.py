import json, sys, time, copy
from pathlib import Path
R = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(R/"collector"))
import events, zefix
from common import fetch, as_read
items = json.load(open(R/"site/data/items.json")); names = json.load(open(R/"collector/entities.json"))
for i in items: i["places"] = [] if i.get("place_seat") else i["places"]
todo = copy.deepcopy(items); ids = events.known_seats(todo, names["seats"], names["entities"])
zefix.MAX_PER_RUN = 40
t = [time.time()]
def f(url, headers=None):
    a = time.time()
    try: return fetch(url, headers)
    finally: t.append(round(time.time() - a, 1)); time.sleep(1)
print("R|", zefix.check(todo, ids, f), "seconds", t[1:])
seen = set()
for i in todo:
    if "zefix" in i and (i["ai_target"], i["ai_seat"]) not in seen:
        seen.add((i["ai_target"], i["ai_seat"])); s = i.get("read", {}).get("ai_seat") or i["ai_seat"]
        print("R|", "REFUSED " if zefix.refused(i) else "not found" if not i["zefix"] else "confirmed", i["ai_target"], "| AI:", s, "| register:", i["zefix"])
for n, seat in (("Visilab", "Dietikon"), ("Helsana", "Zürich"), ("Galliker", "Altishofen"), ("Swica", "Winterthur"), ("Läderach", "Bilten")):
    x = [{"id": n, "swiss": True, "category": "incident", "ai_target": n, "ai_place": "", "ai_seat": seat, "places": [], "published": "x"}]
    print("R|", n, seat, zefix.check(x, set(), f), "->", x[0].get("zefix"), "refused" if zefix.refused(x[0]) else "kept")
