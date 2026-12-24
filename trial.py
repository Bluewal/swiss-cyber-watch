import re, sys, time, html
sys.path.insert(0, "collector"); sys.path.insert(0, "tools")
import collect
from preview_source import allowed
N = {"Kambly": r"kambly", "dbmilch": r"dbmilch|tsm solutions|milchdatenbank|milchwirtschaft.{0,40}cyber|cyber.{0,60}milch", "Guebelin": r"g(ü|ue|u)belin", "Transa": r"\btransa\b", "Bernexpo": r"bernexpo", "Interdiscount": r"interdiscount"}
cy = re.compile(r"hack|cyber|datenleck|datendieb|ransom|piratage", re.I)
T = "https://partner-feeds.publishing.tamedia.ch/rss/"
F = {"bernerzeitung": [T+"bernerzeitung/bern", T+"bernerzeitung/wirtschaft", T+"bernerzeitung", "https://www.bernerzeitung.ch/rss.xml"], "derbund": [T+"derbund/wirtschaft", T+"derbund"], "tagesanzeiger": [T+"tagesanzeiger", "https://partner-feeds.publishing.tamedia.ch/rss/tagesanzeiger/ticker"],
 "neo1": ["https://www.neo1.ch/rss.xml", "https://www.neo1.ch/rss", "https://www.neo1.ch/feed", "https://www.neo1.ch/index.php?type=100"], "schweizerbauer": ["https://www.schweizerbauer.ch/feed/", "https://www.schweizerbauer.ch/feed", "https://www.schweizerbauer.ch/rss.xml"],
 "bauernzeitung": ["https://www.bauernzeitung.ch/rss", "https://www.bauernzeitung.ch/feed", "https://www.bauernzeitung.ch/rss.xml"], "presseportal.ch": ["https://www.presseportal.ch/rss/presseportal.rss2", "https://www.presseportal.ch/rss/presseportal.rss2?langid=1"],
 "moneycab": ["https://www.moneycab.com/feed/"], "ictk": ["https://ictk.ch/rss.xml", "https://ictk.ch/feed"], "foodaktuell": ["https://www.foodaktuell.ch/feed/"], "bluewin": ["https://www.bluewin.ch/de/index.rss.xml", "https://www.bluewin.ch/news-sitemap.xml"], "nau": ["https://www.nau.ch/sitemap"],
 "baerntoday": ["https://www.baerntoday.ch/rss", "https://www.baerntoday.ch/feed"], "handelszeitung": ["https://www.handelszeitung.ch/feed", "https://www.handelszeitung.ch/news-sitemap.xml"], "awp/finanznachrichten": ["https://www.cash.ch/feeds/latest/news"], "swissinfo-de": ["https://www.swissinfo.ch/ger/feed/"], "detailhandel": ["https://www.retail-news.ch/feed/", "https://www.gastrojournal.ch/feed/"]}
for name, urls in F.items():
    for u in urls:
        try:
            r = allowed(u)
            if "REFUSED" in r: print("SRC", name, "| robots refuses", u); continue
            t = html.unescape(collect.fetch(u).decode("utf-8", "replace"))
            b = re.findall(r"<(?:item|entry|url)\b.*?</(?:item|entry|url)>", t, re.S)
            if not b: print("SRC", name, "| no feed at", u, len(t)); continue
            ds = re.findall(r"<(?:pubDate|published|news:publication_date|updated)>(.*?)</", " ".join(b)) or ["?"]
            hits = {k: sum(bool(re.search(v, x, re.I | re.S)) for x in b) for k, v in N.items()}
            print("SRC", name, "|", len(b), "items |", ds[-1][:22], "->", ds[0][:22], "| cyber", sum(bool(cy.search(x)) for x in b), "|", {k: v for k, v in hits.items() if v}, "|", r.split(";")[-1].strip(), "|", u[-40:])
        except Exception as e: print("SRC", name, "|", u, "|", str(e)[:70])
        time.sleep(.4)
