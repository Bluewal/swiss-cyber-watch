import json, sys, time, urllib.parse, urllib.request
UA = "swiss-cyber-watch/1.0 (+https://swisscyberwat.ch; seat check trial)"
def q(ep, s, t=60):
    r = urllib.request.Request(ep, data=urllib.parse.urlencode({"query": s}).encode(), headers={"User-Agent": UA, "Accept": "application/sparql-results+json", "Content-Type": "application/x-www-form-urlencoded"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(r, timeout=t) as f: d = json.load(f)
        b = d["results"]["bindings"]; return [{k: v["value"] for k, v in x.items()} for x in b], round(time.time() - t0, 1)
    except urllib.error.HTTPError as e: return f"HTTP {e.code} {e.read()[:200]}", round(time.time() - t0, 1)
    except Exception as e: return repr(e)[:200], round(time.time() - t0, 1)

import re
from collections import Counter, defaultdict
from pathlib import Path
R = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(R/"collector"))
from stories import org_key, _joined
from common import fold
from places import commune_index, km
G, EP = "https://lindas.admin.ch/foj/zefix", "https://register.ld.admin.ch/query"
L = lambda f: json.load(open(R/f)); C = L("collector/communes.json"); idx = commune_index(C)
reg = L("site/data/register-2026.json"); reg = reg if isinstance(reg, list) else next(v for v in reg.values() if isinstance(v, list))
t = {i["id"]: i for i in L("site/data/items.json")}
A = {"geneva": "geneve", "biel": "biel/bienne"}
com = lambda n: idx.get(A.get(fold(n), fold(n)))
def fits(name, k):
    f = org_key(name)
    return bool(k) and (k <= f or bool(_joined(k) & {w for w in f}) or any(j and w.startswith(j) for j in _joined(k) if len(j) >= 6 for w in f))
rows, n = [], Counter()
for r in reg:
    if not r["org"]: continue
    names = list(dict.fromkeys([r["org"]] + [t[a["id"]].get("ai_target") for a in r["articles"] if a["id"] in t and t[a["id"]].get("ai_target")]))
    found = {}; secs = 0
    for name in names:
        words = sorted((w for w in re.split(r"[^\w&]+", name.lower()) if fold(w) in org_key(name)), key=len, reverse=True)
        if not words: continue
        flt = " && ".join(f'CONTAINS(LCASE(STR(?n)), "{w}")' for w in words[:3])
        res, s = q(EP, f'SELECT ?n ?m ?l WHERE {{ GRAPH <{G}> {{ ?s <http://schema.org/legalName> ?n FILTER({flt}) ?s <https://schema.ld.admin.ch/municipality> ?m . ?s <http://schema.org/address>/<http://schema.org/addressLocality> ?l }} }} LIMIT 400')
        secs += s; time.sleep(.5)
        if isinstance(res, str): print("R| ERR", name, res); continue
        for x in res:
            if fits(x["n"], org_key(name)): found[x["n"]] = (x["m"].rsplit("/", 1)[-1], x["l"])
    rows.append((r, names, found, secs))
ids = sorted({m for *_, f, _ in rows for m, _ in f.values()})
mun = {}
for i in range(0, len(ids), 100):
    v = " ".join(f"<https://ld.admin.ch/municipality/{m}>" for m in ids[i:i+100])
    res, s = q(EP, f"SELECT ?m ?n WHERE {{ VALUES ?m {{ {v} }} ?m <http://schema.org/name> ?n }}")
    if isinstance(res, str): print("R| ERR communes", res)
    else:
        for x in res: mun.setdefault(x["m"].rsplit("/", 1)[-1], x["n"])
print("R| communes", len(ids), len(mun), list(mun.items())[:3])
places = {r["place"]: com(r["place"]) for r, *_ in rows if r["place"] and com(r["place"])}
wrong_same = wrong_near = tested = 0
for r, names, f, s in rows:
    seats = {mun.get(m, m) for m, _ in f.values()}; pts = [com(x) for x in seats if com(x)]
    w = com(r["place"]) if r["place"] else None
    same = bool(w) and any(fold(p[0]) == fold(w[0]) for p in pts); near = bool(w) and any(km(p[1], p[2], w[1], w[2]) <= 15 for p in pts)
    k = "absent" if not f else "CONFIRME" if same else "proche" if near else "CONTREDIT"
    n[k] += 1
    if f and w:
        for pl, q_ in places.items():
            if km(q_[1], q_[2], w[1], w[2]) > 5:
                tested += 1; wrong_same += any(fold(p[0]) == fold(q_[0]) for p in pts); wrong_near += any(km(p[1], p[2], q_[1], q_[2]) <= 15 for p in pts)
    print(f"R| {k:9}| {r['org']} | {r['place']} | {len(f)} societes {s:.0f}s | " + "; ".join(f"{a} -> {mun.get(b[0], b[0])}" for a, b in list(f.items())[:7]), flush=True)
print("R| total", dict(n)); print("R| faux sieges essayes", tested, "acceptes commune exacte", wrong_same, "a 15 km", wrong_near)
v = next(f for r, _, f, _ in rows if r["org"] == "Visilab"); d = com("Dietikon")
print("R| Visilab a Dietikon:", any(mun.get(m) == "Dietikon" for m, _ in v.values()), "| a 15 km:", [a for a, (m, _) in v.items() if com(mun.get(m, "")) and km(com(mun[m])[1], com(mun[m])[2], d[1], d[2]) <= 15])
