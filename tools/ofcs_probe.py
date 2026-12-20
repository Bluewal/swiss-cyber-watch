"""Probe: how the OFCS (BACS / NCSC) publishes its alerts and its weekly figures, to read them without a feed.

The OFCS agreed on 17.12.2026 that the site uses its content, with the source "OFCS" and a direct link; it has
no RSS feed. This reads, once: the page of current alerts (in the four languages, found from its hreflang
links) and the page of current figures, and prints what the collector needs: the HTML around the first alerts
(to write the reader), and every address the figures page loads its data from (scripts, data attributes, JSON or
CSV links), with the start of each.

Changes nothing. Run by .github/workflows/ai-eval.yml with test=ofcs (manual only). About 15 requests.

Env: REPORT_MD.
"""
import html
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

UA = "swiss-cyber-watch/1.0 (+https://swisscyberwat.ch; RSS reader)"
ALERTS = "https://www.bacs.admin.ch/en/current-incidents"
FIGURES = "https://www.ncsc.admin.ch/ncsc/en/home/aktuell/aktuelle-zahlen.html"
out: list[str] = []


def say(text: str = "") -> None:
    out.append(text)
    print(text, flush=True)


def get(url: str) -> tuple[int, str, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read(3_000_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, "", ""
    except Exception as exc:  # noqa: BLE001 - a probe reports everything
        return 0, type(exc).__name__, ""


def block(text: str, at: int, before: int = 900, after: int = 1400) -> str:
    snippet = text[max(0, at - before):at + after]
    snippet = re.sub(r"\s+", " ", snippet)
    return snippet


def main() -> int:
    say("# OFCS probe\n")
    status, ctype, page = get(ALERTS)
    say(f"## Alerts page\n\n{ALERTS}: HTTP {status}, {ctype}, {len(page)} characters\n")
    langs = dict(re.findall(r'<link[^>]+rel="alternate"[^>]+hreflang="([a-z-]+)"[^>]+href="([^"]+)"', page))
    langs.update({k: v for v, k in re.findall(r'<link[^>]+href="([^"]+)"[^>]+hreflang="([a-z-]+)"', page)})
    say(f"hreflang: {langs}\n")
    for lang in ("fr", "de", "it"):
        if lang in langs:
            url = urllib.parse.urljoin(ALERTS, langs[lang])
            s, c, p = get(url)
            links = re.findall(r'href="([^"]+)"[^>]*>\s*(?:<[^>]+>\s*)*([^<]{8,160})<', p)
            warn = [(h, html.unescape(t).strip()) for h, t in links if "warn" in h or "alert" in h or "avvis" in h]
            say(f"### {lang}: {url}: HTTP {s}, {len(p)} characters, {len(warn)} alert-like links")
            for h, t in warn[:6]:
                say(f"- {h} | {t}")
            say("")
    # The HTML around the first two alerts, as is (the reader is written from it).
    hits = [m.start() for m in re.finditer(r'href="[^"]*warnung[^"]*"', page)]
    for n, at in enumerate(hits[:2]):
        say(f"### HTML around alert link {n + 1}\n\n```html\n{block(page, at)}\n```\n")
    dates = re.findall(r"\b\d{1,2}\.? (?:January|February|March|April|May|June|July|August|September|October|November|December) \d{4}\b", page)
    say(f"Dates written in the page: {len(dates)}, first: {dates[:5]}\n")
    say(f"Tags with a class near the first alert: {sorted(set(re.findall(r'class=\"([^\"]+)\"', block(page, hits[0] if hits else 0, 3000, 3000))))[:40]}\n")

    status, ctype, page = get(FIGURES)
    say(f"## Figures page\n\n{FIGURES}: HTTP {status}, {ctype}, {len(page)} characters\n")
    candidates = set()
    for pat in (r'<script[^>]+src="([^"]+)"', r'data-[a-z-]+="([^"]+\.(?:json|csv)[^"]*)"',
                r'["\']([^"\']+\.(?:json|csv)(?:\?[^"\']*)?)["\']', r'["\'](/[^"\']*(?:api|data|chart|zahlen)[^"\']*)["\']',
                r'<iframe[^>]+src="([^"]+)"'):
        candidates.update(re.findall(pat, page, re.I))
    say(f"Addresses the page loads or names ({len(candidates)}):")
    for c in sorted(candidates)[:60]:
        say(f"- {c}")
    say("")
    charts = [m.start() for m in re.finditer(r"chart|highcharts|echarts|plotly|vega|d3|datawrapper|powerbi|tableau", page, re.I)]
    say(f"Chart words in the page: {len(charts)}")
    if charts:
        say(f"\n```html\n{block(page, charts[0], 600, 1500)}\n```\n")
    for c in sorted(candidates):
        if re.search(r"\.(json|csv)|api|data", c, re.I) and not c.endswith(".js"):
            url = urllib.parse.urljoin(FIGURES, c)
            s, ct, body = get(url)
            say(f"### {url}: HTTP {s}, {ct}, {len(body)} characters\n\n```\n{re.sub(chr(10), ' ', body[:600])}\n```\n")
    if os.environ.get("REPORT_MD"):
        with open(os.environ["REPORT_MD"], "w", encoding="utf-8") as f:
            f.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
