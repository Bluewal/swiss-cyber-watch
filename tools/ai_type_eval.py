"""Test: what the AI model makes of the type of an attack and the way in (ai.ask_types), beside the headline rules.

The first stored articles of each Swiss incident (FIRST), at the outlets that may be read. There is no answer key: the
report lists every answer with its headline, to be read by hand, and counts what matters before the question is used:
how often the runs disagree, and how often the model contradicts a headline that says the type itself.

Changes nothing. Run by ai-eval.yml with test=type. DRY=1 lists the articles and asks nothing.
Env: CF_ACCOUNT_ID, CF_AIG_TOKEN, REPEATS, REPORT_MD.
"""
from __future__ import annotations

import json
import os
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "collector"))
import ai  # noqa: E402
import attacks  # noqa: E402
import pages  # noqa: E402

FIRST_ONLY = ("20min-", "blick-")  # not read in bulk
FIRST = 2  # articles per incident


def cases() -> list[dict]:
    load = lambda *path: json.loads(ROOT.joinpath(*path).read_text(encoding="utf-8"))
    readable = {s["id"] for s in load("collector", "sources.json")["feeds"] if s.get("pages")}
    out, kept = [], Counter()
    for item in sorted(load("site", "data", "items.json"), key=lambda i: i["published"]):
        if (item.get("swiss") and item["category"] == "incident" and not item.get("recap") and item["source"] in readable
                and not item["source"].startswith(FIRST_ONLY) and kept[item["cluster"]] < FIRST):
            kept[item["cluster"]] += 1
            out.append({"title": item["title"], "link": item["link"], "source": item["source"], "rule": attacks.of_headline(item["title"])})
    return out


def main() -> int:
    ai.CALL_BUDGET = 10**6
    found, repeats = cases(), int(os.environ.get("REPEATS") or 3)
    if os.environ.get("DRY"):
        print(f"{len(found)} articles")
        print("\n".join(f"  {c['rule']['type']:12} {c['rule']['route'] or '-':9} {c['source']}: {c['title']}" for c in found))
        return 0
    for case in found:
        case["article"], case["answers"] = pages.lead(case["link"]), []
    read = [c for c in found if c["article"]]
    for _ in range(repeats):
        for start in range(0, len(read), ai.TYPE_MAX):
            chunk = read[start:start + ai.TYPE_MAX]
            try:
                answers, _use = ai.ask_types([{"headline": c["title"], "article": c["article"]} for c in chunk],
                                             os.environ["CF_ACCOUNT_ID"], os.environ["CF_AIG_TOKEN"])
            except (ai.AIError, KeyError, IndexError, TypeError) as exc:
                print(f"batch not answered: {exc}", file=sys.stderr)
                answers = [None] * len(chunk)
            for case, answer in zip(chunk, answers):
                case["answers"].append((answer["type"], answer["route"]) if answer else ("no answer", ""))
    unsteady = [c for c in read if len(set(c["answers"])) > 1]
    against = [c for c in read if c["rule"]["type"] != "unknown" and any(t not in (c["rule"]["type"], "no answer") for t, _ in c["answers"])]
    line = lambda c: f"- {c['source']}: {c['title']} -> {c['answers']} (headline: {c['rule']['type']})"
    md = ["# The type of the attack, read in the article\n", f"{len(read)} articles read of {len(found)}; {repeats} runs",
          f"answers: {dict(Counter(t for c in read for t, _ in c['answers']))}",
          f"way in: {dict(Counter(r or 'not said' for c in read for _, r in c['answers']))}",
          f"\n## Runs that disagree: {len(unsteady)}\n", *map(line, unsteady),
          f"\n## Against a headline that says the type: {len(against)}\n", *map(line, against), "\n## All\n", *map(line, read)]
    report = "\n".join(md) + "\n"
    print(report)
    if os.environ.get("REPORT_MD"):
        Path(os.environ["REPORT_MD"]).write_text(report, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
