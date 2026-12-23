import json, re, sys, time, urllib.parse, urllib.request
from pathlib import Path
R = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(R/"collector"))
from common import fold
UA = "swiss-cyber-watch/1.0 (+https://swisscyberwat.ch; one-time check of head offices)"
G, EP = "https://lindas.admin.ch/foj/zefix", "https://register.ld.admin.ch/query"
def q(s):
    r = urllib.request.Request(EP, data=urllib.parse.urlencode({"query": s}).encode(), headers={"User-Agent": UA, "Accept": "application/sparql-results+json", "Content-Type": "application/x-www-form-urlencoded"})
    for w in (5, 20, 0):
        try:
            with urllib.request.urlopen(r, timeout=90) as f: return [{k: v["value"] for k, v in x.items()} for x in json.load(f)["results"]["bindings"]]
        except Exception as e: err = e; time.sleep(w)
    print("ERR", err); return []

from stories import org_key, _joined
from collections import Counter
load = lambda f: json.load(open(R/f))
reg = load("site/data/register-2026.json"); reg = reg if isinstance(reg, list) else next(v for v in reg.values() if isinstance(v, list))
EN = {"Geneva": "Genève", "Zurich": "Zürich", "Lucerne": "Luzern", "Biel": "Biel/Bienne"}
seats = {r["org"]: EN.get(r["place"], r["place"]) for r in reg if r["org"] and r["head_office"]}
known = set(seats); seats = {**load("collector/entities.json")["seats"], **seats}
base = lambda c: fold(c).split(" (")[0].split("/")[0].strip()
words = {n: sorted((w for w in re.split(r"[^\w]+", n.lower()) if len(w) > 1 and fold(w) in org_key(n)), key=len)[-1:] for n in seats}
rows, names = [], [n for n in seats if words[n]]
for i in range(0, len(names), 12):
    f = " || ".join(sorted({f'CONTAINS(LCASE(STR(?n)), "{words[n][0]}")' for n in names[i:i+12]}))
    rows += q(f'SELECT DISTINCT ?n ?c WHERE {{ GRAPH <{G}> {{ ?s <http://schema.org/legalName> ?n FILTER({f}) ?s <https://schema.ld.admin.ch/municipality> ?m }} ?m <http://schema.org/name> ?c }} LIMIT 40000')
    time.sleep(2)
rows = [(org_key(x["n"]), x["n"], base(x["c"])) for x in rows]; print("R| lignes", len(rows), "organisations", len(seats))
LEGAL = {fold(w) for w in "ag sa holding group gruppe groupe genossenschaft gmbh schweiz suisse switzerland versicherungen versicherung assurances services management bund societe cooperative network informatik research software stiftung fondation".split()}
def wide(n):   # every company whose name holds the organisation's words
    k = org_key(n); j = {w for w in _joined(k) if len(w) >= 6}
    return [(x, c) for f, x, c in rows if k <= f or any(w.startswith(y) for w in f for y in j)]
def strict(n):  # the organisation's words and nothing but legal or generic ones
    k = org_key(n); j = _joined(k)
    return [(x, c) for f, x, c in rows if (k <= f and not (f - k) - LEGAL) or (f - LEGAL and any(w in j or any(w == y + g for y in j for g in ("group", "gruppe", "holding")) for w in f) and len(f - LEGAL) <= 1)]
towns = sorted({base(c) for c in seats.values()})
for label, find in (("large", wide), ("strict", strict)):
    n = Counter(); bad = tried = 0; ko = []
    for org, seat in seats.items():
        f = find(org); cs = {c for _, c in f}
        r = "absent" if not f else "confirme" if base(seat) in cs else "refuse"; n[r] += 1
        if r == "refuse": ko.append(f"{org} ({seat}): " + ", ".join(f"{a}->{b}" for a, b in f[:3]))
        if f:
            w = [t for t in towns if t != base(seat)]; tried += len(w); bad += sum(t in cs for t in w)
    t = n["confirme"] + n["refuse"]
    print(f"R| {label}: {dict(n)} | bons refuses {n['refuse']}/{t} = {100*n['refuse']/t:.1f} % | faux acceptes {bad}/{tried} = {100*bad/tried:.1f} %")
    print("R|   refuses:", " ; ".join(ko)[:2500])
v = strict("Visilab"); print("R| Visilab strict", v)
