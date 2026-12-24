import re, sys, time, html
sys.path.insert(0, "collector"); sys.path.insert(0, "tools")
import collect
from preview_source import allowed
N = {"Kambly": r"kambly", "dbmilch": r"dbmilch|tsm solutions", "Guebelin": r"g(ü|ue|u|\\u00fc)belin", "Transa": r"\btransa\b", "Bernexpo": r"bernexpo", "Interdiscount": r"interdiscount", "Swiss Golf": r"swiss ?golf", "Fenaco/Landi": r"\bfenaco\b|\blandi\b", "HSLU": r"hochschule luzern|hslu"}
for name, u in {"20min ticker": "https://www.20min.ch/story/cyberangriffe-weltweit-schweiz-unternehmen-datenklau-liveticker-103663215", "watson overview": "https://www.watson.ch/wirtschaft/schweiz/984206371-cyberangriffe-auf-die-schweiz-interdiscount-offenbar-opfer-von-angriff"}.items():
    r = allowed(u); print("SRC", name, r)
    if "REFUSED" in r: continue
    t = html.unescape(collect.fetch(u).decode("utf-8", "replace"))
    print("SRC", name, len(t), {k: len(re.findall(v, t, re.I)) for k, v in N.items()})
    x = [re.search(w + r'"\s*:\s*"([^"]+)', t) for w in ("datePublished", "dateModified")]; print("SRC", [y and y.group(1) for y in x])
    m = re.search(N["Guebelin"], t, re.I)
    if m: print("CTX", " ".join(re.sub(r"<[^>]+>", " ", t[max(0, m.start()-120):m.start()+100]).split())[:170])
    m = re.search(r'liveBlogUpdate|"headline"', t); print("SRC live blog data:", "liveBlogUpdate" in t, "headlines:", len(re.findall(r'"headline"\s*:', t)))
    for y in re.findall(r'\{[^{}]*"@type"\s*:\s*"BlogPosting"[^{}]*', t)[:3]: print("BP", y[:260])
    time.sleep(1)
for u in ("https://www.bernerzeitung.ch/x", "https://www.schweizerbauer.ch/x", "https://www.neo1.ch/x"): print("SRC", u, allowed(u))
