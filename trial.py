import re, sys, time, html
sys.path.insert(0, "collector"); sys.path.insert(0, "tools")
import collect
from preview_source import allowed
N = {"Guebelin": r"g(ü|ue|u)belin", "Transa": r"\btransa\b", "Swiss Golf": r"swiss ?golf", "Fenaco/Landi": r"\bfenaco\b|\blandi\b", "Linsenmax": r"linsenmax", "Rituals": r"\brituals\b"}
cy = re.compile(r"hack|cyber|datenleck|datendieb|ransom|pirat|vol de données|fuite de données|breach", re.I)
F = {"cyberattaque.org": ["https://www.cyberattaque.org/feed/"], "dcod.ch": ["https://dcod.ch/feed/"], "cyberveille.ch": ["https://cyberveille.ch/index.xml", "https://cyberveille.ch/posts/index.xml", "https://cyberveille.ch/feed/"],
 "fmcybersecurity": ["https://fmcybersecurity.com/feed/", "https://fmcybersecurity.com/fr/feed/", "https://fmcybersecurity.com/rss.xml"], "integrisec.de": ["https://integrisec.de/feed/", "https://integrisec.de/rss.xml"], "kopexa": ["https://kopexa.com/de/cyberangriff-radar/feed.xml", "https://kopexa.com/rss.xml", "https://kopexa.com/feed"],
 "zentralplus": ["https://www.zentralplus.ch/feed/"], "luzernerzeitung": ["https://www.luzernerzeitung.ch/zentralschweiz.rss", "https://www.luzernerzeitung.ch/wirtschaft.rss"], "tagesanzeiger": ["https://partner-feeds.publishing.tamedia.ch/rss/tagesanzeiger/wirtschaft", "https://partner-feeds.publishing.tamedia.ch/rss/tagesanzeiger/schweiz"],
 "aargauerzeitung": ["https://www.aargauerzeitung.ch/wirtschaft.rss"], "bluewin": ["https://www.bluewin.ch/de/news.rss", "https://www.bluewin.ch/rss/de/index.html"], "cash": ["https://www.cash.ch/feeds/latest/news"], "persoenlich": ["https://www.persoenlich.com/rss.xml", "https://www.persoenlich.com/rss"], "handelszeitung": ["https://www.handelszeitung.ch/rss.xml"], "pilatustoday": ["https://www.pilatustoday.ch/feed", "https://www.pilatustoday.ch/rss"], "hodinkee/watch": ["https://watchpro.com/feed/", "https://www.watchtime.net/feed/"], "24heures": ["https://partner-feeds.publishing.tamedia.ch/rss/24heures/economie"], "tdg": ["https://partner-feeds.publishing.tamedia.ch/rss/tdg/economie"]}
for name, urls in F.items():
    done = False
    for u in urls:
        try:
            r = allowed(u)
            if "REFUSED" in r: print("SRC", name, "| robots refuses", u); continue
            t = html.unescape(collect.fetch(u).decode("utf-8", "replace"))
            b = re.findall(r"<(?:item|entry)\b.*?</(?:item|entry)>", t, re.S)
            if not b: print("SRC", name, "| no feed at", u); continue
            ds = re.findall(r"<(?:pubDate|published|updated)>(.*?)</", " ".join(b))
            hits = {k: sum(bool(re.search(v, x, re.I)) for x in b) for k, v in N.items()}
            print("SRC", name, "|", len(b), "items |", ds[-1][:25] if ds else "?", "->", ds[0][:25] if ds else "?", "| cyber", sum(bool(cy.search(x)) for x in b), "|", {k: v for k, v in hits.items() if v}, "|", r.split(";")[1].strip())
            for x in b:
                if re.search(N["Guebelin"], x, re.I): print("HIT", re.search(r"<title.*?>(.*?)</title>", x, re.S).group(1)[:160], "|", re.search(r"<(?:pubDate|published)>(.*?)</", x).group(1))
        except Exception as e: print("SRC", name, "|", u, "|", str(e)[:60])
        time.sleep(.5)
