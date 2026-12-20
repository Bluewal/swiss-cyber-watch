"""Probe: may the collector read an article's page (its first paragraph, for the AI model only) at each news source?

Asked before any such reading (20.12.2026): for each source of sources.json, from a GitHub runner, with the
collector's own User-Agent, it reads
- robots.txt: is an article address allowed for our User-Agent ("swiss-cyber-watch") and for "*"? Are AI
  crawlers (GPTBot, ClaudeBot, Google-Extended, CCBot) refused, a sign of the outlet's will about AI?
- /.well-known/tdmrep.json and the article page's <meta name="tdm-reservation"> (TDM Reservation Protocol):
  does the outlet reserve its texts against text and data mining?
- the article page's robots meta and X-Robots-Tag header: noai, noimageai?
- ai.txt at the root, if any.
One article page per source (the latest stored one). Changes nothing. Run by ai-eval.yml with test=rights.

Env: REPORT_MD.
"""
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "collector"))
from common import USER_AGENT  # noqa: E402

UA_TOKEN = "swiss-cyber-watch"
AI_BOTS = ("GPTBot", "ClaudeBot", "Google-Extended", "CCBot", "anthropic-ai", "PerplexityBot")


def get(url: str) -> tuple[int, dict, str]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, dict(r.headers), r.read(1_500_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers or {}), ""
    except Exception as exc:  # noqa: BLE001 - a probe reports everything
        return 0, {}, type(exc).__name__


def main() -> int:
    sources = json.loads((ROOT / "collector" / "sources.json").read_text("utf-8"))["feeds"]
    items = json.loads((ROOT / "site" / "data" / "items.json").read_text("utf-8"))
    md = ["# May the collector read article pages?\n",
          "| Source | robots.txt: us / * | AI bots refused | TDM reservation | noai | ai.txt | Verdict |",
          "|---|---|---|---|---|---|---|"]
    for src in sources:
        if src["kind"] != "press":
            continue
        art = next((i["link"] for i in items if i["source"] == src["id"]), None)
        if not art:
            md.append(f"| {src['name']} | no stored article | | | | | — |")
            continue
        p = urllib.parse.urlparse(art)
        root = f"{p.scheme}://{p.netloc}"
        status, _, robots = get(root + "/robots.txt")
        rp = urllib.robotparser.RobotFileParser()
        rp.parse(robots.splitlines() if status == 200 else [])
        us, star = rp.can_fetch(UA_TOKEN, art), rp.can_fetch("*", art)
        refused = [b for b in AI_BOTS if not rp.can_fetch(b, art)]
        s2, _, tdm = get(root + "/.well-known/tdmrep.json")
        tdm_file = s2 == 200 and tdm.strip().startswith("[") and '"tdm-reservation": 1' in tdm.replace("'", '"')
        s3, headers, page = get(art)
        tdm_meta = bool(re.search(r'<meta[^>]+name=["\']tdm-reservation["\'][^>]+content=["\']1', page, re.I))
        robots_meta = " ".join(re.findall(r'<meta[^>]+name=["\']robots["\'][^>]+content=["\']([^"\']+)', page, re.I))
        noai = "noai" in (robots_meta + " " + headers.get("X-Robots-Tag", "")).lower()
        s4, _, aitxt = get(root + "/ai.txt")
        ai_txt = "yes" if s4 == 200 and "<html" not in aitxt[:500].lower() else "no"
        tdm_any = tdm_file or tdm_meta
        ok = us and star and not tdm_any and not noai
        verdict = "allowed" if ok else "NOT allowed"
        md.append(f"| {src['name']} | {'yes' if us else 'no'} / {'yes' if star else 'no'} | "
                  f"{', '.join(refused) or 'none'} | {'yes' if tdm_any else 'no'} | {'yes' if noai else 'no'} | "
                  f"{ai_txt} | {verdict} (page HTTP {s3}) |")
    md.append("\nRead as: a source is usable only if robots.txt allows our User-Agent and '*', no TDM reservation, no noai. "
              "AI bots refused is a sign of the outlet's will about AI training; it does not bind a reader that is not those bots, "
              "but it is weighed.")
    text = "\n".join(md) + "\n"
    print(text)
    if os.environ.get("REPORT_MD"):
        Path(os.environ["REPORT_MD"]).write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
