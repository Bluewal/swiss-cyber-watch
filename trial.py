import re, sys, html, time
sys.path.insert(0, "collector"); sys.path.insert(0, "tools")
import collect
from preview_source import allowed
B = "https://partner-feeds.20min.ch/rss/20minuten"
word = re.compile(r"g(ü|ue|u|&#252;|&uuml;|\\u00fc)belin", re.I)
for u in (B, B+"/schweiz", B+"/wirtschaft", B+"/digital", "https://partner-feeds.20min.ch/rss/20minutes"):
    try:
        t = collect.fetch(u).decode("utf-8", "replace")
        blocks = re.findall(r"<item>.*?</item>", t, re.S)
        hits = [b for b in blocks if word.search(b)]
        print("FEED", u, len(blocks), "items,", len(hits), "with the name")
        for b in hits:
            print("   ", re.search(r"<title>(.*?)</title>", b, re.S).group(1)[:150], "|", re.search(r"<link>(.*?)</link>", b, re.S).group(1), "|", re.search(r"<pubDate>(.*?)</pubDate>", b, re.S).group(1), "| in title:", bool(word.search(re.search(r"<title>(.*?)</title>", b, re.S).group(1))))
    except Exception as e: print("FEED", u, repr(e))
P = "https://www.20min.ch/story/hackerangriffe-2026-in-der-schweiz-alle-faelle-im-ueberblick-103680965"
print(allowed(P))
if "REFUSED" not in allowed(P):
    t = collect.fetch(P).decode("utf-8", "replace")
    m = [x.start() for x in word.finditer(t)]
    print("PAGE", len(t), "characters, name found", len(m), "times")
    for w in ("dateModified", "datePublished"):
        x = re.search(w + r'"\s*:\s*"([^"]+)', t); print(w, x and x.group(1))
    if m:
        a = re.sub(r"<[^>]+>", " ", html.unescape(t[max(0, m[0]-150):m[0]+120])); print("CONTEXT", " ".join(a.split())[:160])
