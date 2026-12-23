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
G = "https://lindas.admin.ch/foj/zefix"
for ep in ("https://lindas.admin.ch/query", "https://register.ld.admin.ch/query", "https://ld.admin.ch/query"):
    print("R|", ep, q(ep, "SELECT ?s ?p ?o WHERE { GRAPH <%s> { ?s ?p ?o } } LIMIT 3" % G), flush=True)
ep = "https://lindas.admin.ch/query"
print("R| types", q(ep, "SELECT ?t (COUNT(?s) AS ?n) WHERE { GRAPH <%s> { ?s a ?t } } GROUP BY ?t LIMIT 20" % G))
print("R| one", q(ep, "SELECT ?s ?p ?o WHERE { { SELECT ?s WHERE { GRAPH <%s> { ?s a <https://schema.ld.admin.ch/ZefixOrganisation> } } LIMIT 1 } ?s ?p ?o } LIMIT 60" % G))
print("R| contains", q(ep, 'SELECT ?s ?n WHERE { GRAPH <%s> { ?s <http://schema.org/legalName> ?n FILTER(CONTAINS(LCASE(STR(?n)), "visilab")) } } LIMIT 20' % G))
