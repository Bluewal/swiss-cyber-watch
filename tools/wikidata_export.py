"""Trial, not to be merged: every organisation with a head office in Switzerland, from Wikidata (CC0)."""
import base64, gzip, json, time, urllib.parse, urllib.request
API = "https://query.wikidata.org/sparql"
UA = "SwissCyberWatch/1.0 (https://swisscyberwat.ch; one-off export of Swiss head offices)"
def ask(q):
    for n in range(4):
        try:
            r = urllib.request.Request(API, data=urllib.parse.urlencode({"query": q}).encode(),
                                       headers={"User-Agent": UA, "Accept": "application/sparql-results+json"})
            return json.loads(urllib.request.urlopen(r, timeout=90).read())["results"]["bindings"]
        except Exception as e:
            print("retry", type(e).__name__, str(e)[:120]); time.sleep(20 * (n + 1))
    print("GIVEN UP", q[:80]); return []
v = lambda b, k: b.get(k, {}).get("value", "")
qid = lambda u: u.rsplit("/", 1)[-1]
rows = {}
def add(bs, how):
    for b in bs:
        e = rows.setdefault(qid(v(b, "o")), {"how": how, "at": [], "links": int(v(b, "links") or 0), "end": bool(v(b, "end"))})
        if e["how"] == how:
            at = [v(b, "placeLabel"), v(b, "code"), v(b, "coord")]
            if at not in e["at"]: e["at"].append(at)
LAB = 'SERVICE wikibase:label { bd:serviceParam wikibase:language "de,fr,it,en" }'
add(ask(f"""SELECT ?o ?placeLabel ?code ?coord ?links ?end WHERE {{ ?place wdt:P17 wd:Q39 . ?o p:P159 ?s . ?s ps:P159 ?place ; a wikibase:BestRank .
 FILTER NOT EXISTS {{ ?s pq:P582 ?x }} OPTIONAL {{ ?place wdt:P771 ?code }} OPTIONAL {{ ?place wdt:P625 ?coord }}
 OPTIONAL {{ ?o wdt:P576 ?end }} OPTIONAL {{ ?o wikibase:sitelinks ?links }} {LAB} }}"""), "P159")
print("P159", len(rows))
for name, c in {"hospital":"Q16917","higher education":"Q38723","zoo":"Q43501","hotel":"Q27686","school":"Q3914","enterprise":"Q6881511","government agency":"Q327333"}.items():
    n = len(rows)
    add(ask(f"""SELECT ?o ?placeLabel ?code ?coord ?links ?end WHERE {{ ?o wdt:P17 wd:Q39 ; wdt:P31/wdt:P279* wd:{c} ; wdt:P131 ?place . ?place wdt:P771 ?code .
 OPTIONAL {{ ?place wdt:P625 ?coord }} OPTIONAL {{ ?o wdt:P576 ?end }} OPTIONAL {{ ?o wikibase:sitelinks ?links }} {LAB} }}"""), "P131")
    print(name, len(rows) - n); time.sleep(3)
ids = list(rows)
for i in range(0, len(ids), 300):
    vals = " ".join("wd:" + x for x in ids[i:i + 300])
    for b in ask(f"""SELECT ?o ?n ?k WHERE {{ VALUES ?o {{ {vals} }} {{ ?o rdfs:label ?n BIND("L" AS ?k) }} UNION {{ ?o skos:altLabel ?n BIND("A" AS ?k) }} UNION {{ ?o wdt:P1813 ?n BIND("A" AS ?k) }} FILTER(LANG(?n) IN ("de","fr","it","en","mul","de-ch","gsw")) }}"""):
        rows[qid(v(b, "o"))].setdefault(v(b, "k"), {})[v(b, "n")] = 1
    time.sleep(1)
for e in rows.values():
    for k in "LA": e[k] = list(e.get(k, {}))
out = base64.b64encode(gzip.compress(json.dumps(rows, ensure_ascii=False).encode(), 9)).decode()
print("TOTAL", len(rows), len(out))
for i in range(0, len(out), 4000): print("B64:" + out[i:i + 4000])
