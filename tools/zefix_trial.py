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


G, EP = "https://lindas.admin.ch/foj/zefix", "https://register.ld.admin.ch/query"
P = 'GRAPH <%s> { ?s <http://schema.org/legalName> ?n . ?s <http://schema.org/address> ?a . ?a <http://schema.org/addressLocality> ?l %%s }' % G
for t in ("interdiscount", "coop genossenschaft", "microspot"):
    print("R| nom", t, q(EP, 'SELECT ?n ?l WHERE { ' + P % f'FILTER(CONTAINS(LCASE(STR(?n)), "{t}"))' + ' } LIMIT 60'), flush=True)
print("R| but", q(EP, 'SELECT ?n ?l WHERE { ' + P % '. ?s <http://schema.org/description> ?d FILTER(CONTAINS(LCASE(STR(?d)), "interdiscount"))' + ' } LIMIT 20', 120), flush=True)
print("R| Jegenstorf coop", q(EP, 'SELECT ?n ?l WHERE { ' + P % 'FILTER(CONTAINS(LCASE(STR(?l)), "jegenstorf") && CONTAINS(LCASE(STR(?n)), "coop"))' + ' } LIMIT 20'), flush=True)
