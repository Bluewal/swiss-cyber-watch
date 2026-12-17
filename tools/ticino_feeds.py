"""Test only (branch ticino-test, never merged): which Italian-language Swiss feeds are readable, and how
many Swiss cyber stories they carry, with Italian keywords added for this test only. Changes nothing."""
import os
import re
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "collector"))
import collect  # noqa: E402
import json  # noqa: E402

SITES = ["https://www.rsi.ch/", "https://www.rsi.ch/info/", "https://www.cdt.ch/", "https://www.laregione.ch/",
         "https://www.tio.ch/", "https://www.swissinfo.ch/ita/", "https://www.ticinonews.ch/", "https://www.ticinoonline.ch/"]
GUESSES = ["https://www.swissinfo.ch/ita/sitemap-news.xml", "https://www.swissinfo.ch/ita/rss/top-news",
           "https://www.newsd.admin.ch/newsd/feeds/rss?lang=it&org-nr=1&offer-nr=308",
           "https://www.cdt.ch/rss", "https://www.cdt.ch/feed", "https://www.laregione.ch/rss", "https://www.tio.ch/rss",
           "https://www.rsi.ch/info/?f=rss", "https://www.rsi.ch/rss/info", "https://www.ticinonews.ch/rss"]
IT_CYBER = re.compile(r"\b(attacc\w* (informatic|hacker|cyber)\w*|ciberattacc\w*|cyber\w*|hacker\w*|pirat\w* informatic\w*|"
                      r"ransomware|riscatt\w* (dati|informatic)\w*|fuga di dati|furto di dati|dati rubati|phishing|truffa online|"
                      r"sicurezza informatica|malware|violazione dei dati|criminalit\w* informatica|cybercriminal\w*|"
                      r"furto d.identit\w*|falle informatic\w*)", re.I)
IT_SWISS = re.compile(r"\b(svizzer\w*|svizzera|ticin\w*|lugano|bellinzona|locarno|mendrisio|chiasso|grigioni|"
                      r"confederazione|berna|ginevra|zurigo|basilea|losanna|ufficio federale|ufcs|ncsc)\b", re.I)


def candidates():
    seen = list(GUESSES)
    for site in SITES:
        try:
            html = collect.fetch(site).decode("utf-8", "replace")
        except collect.FeedError as exc:
            print(f"{site}: {exc}", file=sys.stderr)
            continue
        for m in re.finditer(r'<link[^>]+type="application/(?:rss|atom)\+xml"[^>]*>', html, re.I):
            href = re.search(r'href="([^"]+)"', m.group(0))
            if href:
                seen.append(urllib.parse.urljoin(site, href.group(1)))
        try:
            robots = collect.fetch(urllib.parse.urljoin(site, "/robots.txt")).decode("utf-8", "replace")
            seen += [u for u in re.findall(r"(?im)^sitemap:\s*(\S+)", robots) if "news" in u.lower()]
        except collect.FeedError:
            pass
    return list(dict.fromkeys(seen))


def main():
    rules = collect.Rules(json.loads((ROOT / "collector" / "keywords.json").read_text(encoding="utf-8")))
    md = ["# Italian-language feeds: test (Italian keywords for this test only)\n"]
    for url in candidates():
        try:
            entries = collect.parse_feed(collect.fetch(url))
        except collect.FeedError as exc:
            md.append(f"- `{url}`: not usable ({exc})")
            continue
        dates = sorted(d for d in (collect.parse_date(e["date"]) for e in entries) if d)
        span = f"{dates[0]:%Y-%m-%d} to {dates[-1]:%Y-%m-%d}" if dates else "no dates"
        titles = [collect.clean_text(e["title"]) for e in entries]
        cyber = [t for t in titles if IT_CYBER.search(t) or rules.is_cyber(t)]
        md.append(f"\n## `{url}`\n\n{len(entries)} entries ({span}); {len(cyber)} cyber\n")
        md += [f"- {'CH ' if IT_SWISS.search(t) or rules.is_swiss(t) else ''}{t}" for t in cyber[:30]] or ["- none"]
        md.append("\nFirst titles: " + " | ".join(titles[:5]))
    text = "\n".join(md) + "\n"
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8").write(text)


if __name__ == "__main__":
    main()
