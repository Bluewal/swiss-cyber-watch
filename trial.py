import re, sys, time
sys.path.insert(0, "collector")
import json, collect
word = re.compile(r"g(ü|ue|u|&#252;|&uuml;)belin", re.I)
B = "https://partner-feeds.20min.ch/rss/20minuten/"
rules = collect.Rules(json.load(open("collector/keywords.json")))
seen = set()
for u in (B, B+"schweiz", B+"wirtschaft", B+"digital"):
    try: seen |= set(re.findall(r"<link>(.*?)</link>", collect.fetch(u.rstrip("/")).decode("utf-8", "replace")))
    except Exception as e: print(u, e)
for s in ("zentralschweiz","luzern","region/zentralschweiz","regionen/zentralschweiz","regionen","region","zuerich","bern","basel","ostschweiz","news","front","lifestyle","ausland","people","cyber","hacker"):
    try:
        t = collect.fetch(B+s).decode("utf-8", "replace")
        bl = re.findall(r"<item>.*?</item>", t, re.S)
        new = [b for b in bl if re.search(r"<link>(.*?)</link>", b, re.S) and re.search(r"<link>(.*?)</link>", b, re.S).group(1) not in seen]
        cy = [re.search(r"<title>(.*?)</title>", b, re.S).group(1) for b in new if re.search(r"hack|cyber|datenleck|datendieb|kundendaten|phishing", b, re.I)]
        print("SEC", s, len(bl), "items,", len(new), "not read today, name:", sum(bool(word.search(b)) for b in bl), "cyber:", cy[:12])
        for b in bl:
            if word.search(b): print("HIT", re.sub(r"\s+", " ", b)[:700])
    except Exception as e: print("SEC", s, str(e)[:80])
    time.sleep(1)
