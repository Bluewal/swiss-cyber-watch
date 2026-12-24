import re, sys, html, json
sys.path.insert(0, "collector")
import collect
U = "https://www.20min.ch/story/cyberangriffe-weltweit-schweiz-unternehmen-datenklau-liveticker-103663215"
t = collect.fetch(U).decode("utf-8", "replace")
for s in re.findall(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', t, re.S):
    try: d = json.loads(s)
    except ValueError: print("SRC bad json"); continue
    for x in (d if isinstance(d, list) else d.get("@graph", [d])):
        ups = x.get("liveBlogUpdate")
        if not ups: continue
        print("SRC", x.get("@type"), "coverage", x.get("coverageStartTime"), x.get("coverageEndTime"), len(ups), "updates; keys", sorted(ups[0]))
        for u in ups: print("  UP", (u.get("datePublished") or "?")[:16], "|", html.unescape(u.get("headline") or "").strip()[:110], "|", (u.get("url") or "")[-40:], "|", len(u.get("articleBody") or ""))
