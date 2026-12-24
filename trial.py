import re, sys, html, time, json
sys.path.insert(0, "collector"); sys.path.insert(0, "tools")
import collect
from preview_source import allowed
word = re.compile(r"g(ü|ue|u|&#252;|&uuml;|\\u00fc)belin", re.I)
d = json.load(open("site/data/items.json")); it = d if isinstance(d, list) else d["items"]
links = {i["link"]: i for i in it if i["source"] in ("20min-de", "20min-fr") and i["published"] >= "2026-12-09"}
ok = "REFUSED" not in allowed(next(iter(links)))
n = bad = 0
for l, i in links.items():
    if not ok: break
    try: t = collect.fetch(l).decode("utf-8", "replace")
    except Exception: bad += 1; continue
    n += 1
    m = word.search(t)
    if m:
        x = re.search(r'dateModified"\s*:\s*"([^"]+)', t)
        print("HIT", i["published"], i["category"], i["title"], "|", l, "| modified", x and x.group(1))
        a = re.sub(r"<[^>]+>", " ", html.unescape(t[max(0, m.start()-200):m.start()+150])); print("CONTEXT", " ".join(a.split())[:180])
    time.sleep(1)
print("READ", n, "of", len(links), "failed", bad)
