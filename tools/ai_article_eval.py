"""Test: is the main question answered better with the start of the article, for every article, not only the doubtful ones?

Each stored article of the outlets named below is asked three ways: headline alone (nau.ch today: its list has no
teaser), headline and the page's own description (close to a feed's teaser, most outlets today), headline and the start
of the article (pages.lead, 900 characters). The answers are compared with what the site shows, corrected by hand where
it was wrong. The site's answers came from headlines and teasers, so a difference is not always a mistake: each one that
comes back in most runs is listed, to read. 20 Minuten and Blick are left out: not a reason to read them in bulk.

Changes nothing. Run by ai-eval.yml with test=article. Env: CF_ACCOUNT_ID, CF_AIG_TOKEN, REPEATS, REPORT_MD.
"""
from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "collector"))
sys.path.insert(0, str(ROOT / "tools"))
import ai  # noqa: E402
import pages  # noqa: E402
from ai_reference_eval import same_name  # noqa: E402

LEFT_OUT = ("20min-", "blick-")
WAYS = ("headline", "description", "article")


def texts(link: str) -> dict[str, str]:
    """The page's description, and the start of the article; one read of the page."""
    page = {}

    def once(url):
        page[url] = pages.fetch(url)
        return page[url]
    start = pages.lead(link, once)
    if not start:
        return {}
    parser = pages._Paragraphs()
    parser.feed(page[link].decode("utf-8", "replace"))
    return {"headline": "", "description": parser.desc[:400], "article": start}


def wrong(item: dict, answer: dict) -> list[str]:
    """What differs from the site."""
    out = []
    if answer["category"] != item["category"]:
        out.append(f"category {answer['category']} (site: {item['category']})")
    if (answer["swiss"] == "yes") != item["swiss"]:
        out.append(f"swiss {answer['swiss']} (site: {'yes' if item['swiss'] else 'no'})")
    if item["category"] == answer["category"] == "incident" and item.get("org"):
        if not answer["org"]:
            out.append(f"no organisation (site: {item['org']})")
        elif not same_name(answer["org"], item["org"]):
            out.append(f"organisation {answer['org']} (site: {item['org']})")
    return out


def main() -> int:
    from ai_unified_eval import run  # sets the manual test's call budget: only when a test runs
    sources = {s["id"]: s for s in json.loads((ROOT / "collector" / "sources.json").read_text(encoding="utf-8"))["feeds"]}
    items = [i for i in json.loads((ROOT / "site" / "data" / "items.json").read_text(encoding="utf-8"))
             if sources.get(i["source"], {}).get("pages") and not i["source"].startswith(LEFT_OUT)]
    read = []
    for item in items:
        got = texts(item["link"])
        if got:
            read.append((item, got))
        time.sleep(1)  # one page a second at most
    repeats = int(os.environ.get("REPEATS") or 1)
    model = ai.UNIFIED_MODELS[0]
    md = [f"# The main question with the start of the article\n\n{len(read)} articles read of {len(items)}; {repeats} runs each way.\n",
          "| Way | Same as the site (mean) | category | swiss | no organisation | other organisation | tokens in, out |", "|---|---|---|---|---|---|---|"]
    details = []
    for way in WAYS:
        seen, kinds, right, used, failed = {}, Counter(), 0, Counter(), 0
        for _ in range(repeats):
            answers, usage, errors, _s = run(model, [{"title": i["title"], "teaser": t[way]} for i, t in read])
            used.update(usage)
            failed += len(errors)
            for (item, _t), answer in zip(read, answers):
                if not answer or not answer["category"]:
                    continue
                w = wrong(item, answer)
                right += not w
                for reason in w:
                    kinds["no" if reason.startswith("no org") else reason.split()[0]] += 1
                    seen.setdefault(item["id"], (item, Counter()))[1][reason] += 1
        mean = lambda n: f"{n / repeats:.1f}"
        md.append(f"| {way} | **{mean(right)}** of {len(read)} | {mean(kinds['category'])} | {mean(kinds['swiss'])} | {mean(kinds['no'])} | "
                  f"{mean(kinds['organisation'])} | {used['prompt_tokens']}, {used['completion_tokens']} |" + (f" {failed} failed calls" if failed else ""))
        often = [(item, [r for r, n in c.items() if n > repeats / 2]) for item, c in seen.values()]
        details += [f"\n## {way}: differences in most runs\n"] + [f"- {i['source']} {i['published'][:10]} {i['title']}: {'; '.join(r)}" for i, r in often if r]
    report = "\n".join(md + details) + "\n"
    print(report)
    if os.environ.get("REPORT_MD"):
        Path(os.environ["REPORT_MD"]).write_text(report, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
