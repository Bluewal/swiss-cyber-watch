"""Check a candidate source the way the collector would read it. Changes nothing.

Run by .github/workflows/check-feed.yml (manual): fetches FEED_URL with the collector's own fetch()
from a GitHub runner (where the collector runs), parses it with its parser, and reports what the
dashboard would keep: entries, dates, cyber-related titles (keyword filter), Swiss-related ones.
Writes a Markdown report to $GITHUB_STEP_SUMMARY when set, and prints it.
"""
import datetime as dt
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "collector"))
import collect  # noqa: E402


def main() -> int:
    url = os.environ.get("FEED_URL", "").strip()
    if not url.startswith("https://"):
        print("FEED_URL must start with https://")
        return 1
    rules = collect.Rules(json.loads((ROOT / "collector" / "keywords.json").read_text(encoding="utf-8")))
    feeds = json.loads((ROOT / "collector" / "sources.json").read_text(encoding="utf-8"))["feeds"]
    known = {u for s in feeds for u in s["urls"] + s.get("also", [])}
    # A known source with no feed is read with its page reader (sources.json "format", collector/pages.py).
    fmt = next((s.get("format") for s in feeds if url in s["urls"] + s.get("also", [])), None)
    md = [f"# Feed check\n\n`{url}`" + (" (already a source)" if url in known else "") + "\n"]
    try:
        data = collect.fetch(url)
        entries = collect.pages.PARSERS[fmt](data, url) if fmt else collect.parse_feed(data)
    except collect.FeedError as exc:
        md.append(f"**Not usable: {exc}.** The collector would mark this source as down.")
        return report(md, 1)
    dates = sorted(d for d in (collect.parse_date(e["date"]) for e in entries) if d)
    cyber = [e for e in entries if rules.is_cyber(collect.clean_text(e["title"]))]
    swiss = [e for e in cyber if rules.is_swiss(collect.clean_text(e["title"]))]
    span = f"{dates[0]:%Y-%m-%d} to {dates[-1]:%Y-%m-%d}" if dates else "no dates"
    md.append(f"**Readable.** {len(entries)} entries ({span}); {len(cyber)} pass the cyber filter, "
              f"{len(swiss)} of them name Switzerland or a Swiss place/organisation in the title.\n")
    if dates:
        days = max(1, (dates[-1] - dates[0]).total_seconds() / 86400)
        md.append(f"About {len(entries) / days:.0f} entries a day; the collector reads every 30 minutes, or at the source's 'every' in sources.json.\n")
    md.append("Cyber-related titles (what the dashboard would keep, before the AI labels them):\n")
    for e in cyber[:40]:
        flag = "CH " if e in swiss else ""
        md.append(f"- {flag}{collect.clean_text(e['title'])}")
    if not cyber:
        md.append("- none")
    md.append("\nFirst entries of the feed, unfiltered:\n")
    md += [f"- {collect.clean_text(e['title'])}" + (f" ({e['date']}, {e['link']})" if fmt else "") for e in entries[:15]]
    return report(md, 0)


def report(md: list[str], code: int) -> int:
    text = "\n".join(md) + "\n"
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as out:
            out.write(text)
    return code


if __name__ == "__main__":
    sys.exit(main())
