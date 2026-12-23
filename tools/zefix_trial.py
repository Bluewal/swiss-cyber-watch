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
L = [l.split("|") for l in (R/"tools/seats.txt").read_text().split("\n") if l]
words = [(n, sorted((w for w in re.split(r"[^\w]+", n.split(";")[0].lower()) if len(w) > 1), key=len)[-1]) for n, _ in L]
rows = []
for i in range(0, len(L), 12):  # twelve names per question: about ten questions in all
    f = " || ".join(f'CONTAINS(LCASE(STR(?n)), "{w}")' for _, w in words[i:i+12])
    rows += q(f'SELECT ?n ?c WHERE {{ GRAPH <{G}> {{ ?s <http://schema.org/legalName> ?n FILTER({f}) ?s <https://schema.ld.admin.ch/municipality> ?m }} ?m <http://schema.org/name> ?c }} LIMIT 20000')
    time.sleep(2)
print("R| lignes", len(rows))
LEGAL = r"(ag|sa|holding|group|gruppe|groupe|genossenschaft|gmbh|ltd|limited|schweiz|suisse|switzerland|international|versicherungen|versicherung|assurances|services|management|bund|inc|cooperative|societe|cooperativa|zurich|bank|s|a|kommanditgesellschaft)"
key = lambda s: re.sub(r"[^a-z0-9]+", " ", fold(s)).strip()
for n, want in L:
    hits = {}
    for name in n.split(";"):
        k = key(name)
        for x in rows:
            m = re.fullmatch(re.escape(k) + r"(?: " + LEGAL + r")*", key(x["n"]))
            if m: hits.setdefault(x["c"].split(" (")[0], x["n"])
    w = fold(want.split(" (")[0].split("/")[0]); ok = any(fold(c.split("/")[0]) == w for c in hits)
    print("R|", "OK   " if ok else "VIDE " if not hits else "AUTRE", "|", n, "|", want, "|", "; ".join(f"{v} -> {c}" for c, v in list(hits.items())[:6]), flush=True)
