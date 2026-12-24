import re, sys, html, json, collections
sys.path.insert(0, "collector")
import collect
rules = collect.Rules(json.load(open("collector/keywords.json")))
cy = re.compile(r"hack|cyber|datenleck|datendieb|datenklau|ransom|phishing|online-?dienst|geoblock", re.I)
T = "https://partner-feeds.publishing.tamedia.ch/rss/"
for s in ("bernerzeitung", "bernerzeitung/bern", "bernerzeitung/region", "bernerzeitung/region/emmental", "bernerzeitung/region-bern", "bernerzeitung/emmental", "bernerzeitung/schweiz", "bernerzeitung/wirtschaft", "bernerzeitung/digital", "derbund", "derbund/bern", "tagesanzeiger", "tagesanzeiger/ticker", "tagesanzeiger/wirtschaft", "tagesanzeiger/schweiz", "tagesanzeiger/digital", "tagesanzeiger/zuerich"):
    try: t = html.unescape(collect.fetch(T+s).decode("utf-8", "replace"))
    except Exception as e: print("SRC", s, str(e)[:50]); continue
    rows = []
    for b in re.findall(r"<(?:item|entry)\b.*?</(?:item|entry)>", t, re.S):
        g = lambda k: (re.search(rf"<{k}\b[^>]*>(.*?)</{k}>", b, re.S) or [0, ""])[1].replace("<![CDATA[", "").replace("]]>", "").strip()
        l = re.search(r"https://www\.[a-z]+\.ch/[^\s<\"]+", b)
        rows.append((g("pubDate") or g("published") or g("updated"), g("title"), g("description") or g("summary"), l and l.group(0)))
    d = collections.Counter(r[0][:10] for r in rows)
    print("SRC", s, len(rows), "items, days:", dict(sorted(d.items())[-6:]), "older:", len(d) - 6 if len(d) > 6 else 0)
    for r in rows:
        if cy.search(r[1] + r[2]): print("  CY", r[0][:16], r[1][:120], "|", (r[3] or "")[-60:])
