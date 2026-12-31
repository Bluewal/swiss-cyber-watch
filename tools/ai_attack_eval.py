"""Test: does the start of the article take back a false incident, and no real one (ai.confirm)?

Real incidents: the first stored articles of each Swiss incident (FIRST), at the outlets that may be read: the ones the
collection asks about. None may be answered "no": the report also lists those answered "unsure". 20 Minuten and Blick are
read only for the very first one: not in bulk. False ones: the articles corrected by hand to another category, and the stored
Swiss headlines about precautions (PRECAUTION), whatever the model made of them.

Changes nothing. Run by ai-eval.yml with test=attack. DRY=1 counts the articles and their size, and asks nothing.
Env: CF_ACCOUNT_ID, CF_AIG_TOKEN, REPEATS, REPORT_MD.
"""
from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "collector"))
import ai  # noqa: E402
import pages  # noqa: E402

FIRST_ONLY = ("20min-", "blick-")
PRECAUTION = re.compile(r"pr[ée]caution|vorsorglich|pr[äa]ventiv|schränken .* ein|restreint|se barricade|schalten ihre", re.I)
BATCH = 8
FIRST = 2  # articles per incident


def cases() -> list[dict]:
    load = lambda *path: json.loads(ROOT.joinpath(*path).read_text(encoding="utf-8"))
    readable = {s["id"] for s in load("collector", "sources.json")["feeds"] if s.get("pages")}
    fixes = load("collector", "corrections.json")["items"]
    out, begun, kept = [], set(), Counter()
    for item in sorted(load("site", "data", "items.json"), key=lambda i: i["published"]):
        if not item.get("swiss"):
            continue
        real = item["category"] == "incident"
        first = item["cluster"] not in begun
        if real:
            begun.add(item["cluster"])
        if item["source"] not in readable:
            continue
        false = not real and (fixes.get(item["link"], {}).get("category") in ("other", "policy", "advisory") or PRECAUTION.search(item["title"]))
        if false or real and kept[item["cluster"]] < FIRST and (first or not item["source"].startswith(FIRST_ONLY)):
            kept[item["cluster"]] += real
            out.append({"title": item["title"], "link": item["link"], "source": item["source"], "real": real, "first": first})
    return out


def main() -> int:
    ai.CALL_BUDGET = 10**6
    found, repeats, use = cases(), int(os.environ.get("REPEATS") or 3), Counter()
    if os.environ.get("DRY"):
        print(f"{sum(c['real'] for c in found)} real, {sum(not c['real'] for c in found)} false")
        print("\n".join(f"  {c['source']}: {c['title']}" for c in found if not c["real"]))
        return 0
    for case in found:
        case["article"], case["answers"] = pages.lead(case["link"]), []
    read = [c for c in found if c["article"]]
    for _ in range(repeats):
        for start in range(0, len(read), BATCH):
            chunk = read[start:start + BATCH]
            try:
                answers, tokens = ai.ask_attack([{"headline": c["title"], "article": c["article"]} for c in chunk],
                                                os.environ["CF_ACCOUNT_ID"], os.environ["CF_AIG_TOKEN"])
            except (ai.AIError, KeyError, IndexError, TypeError) as exc:
                print(f"batch not answered: {exc}", file=sys.stderr)
                answers, tokens = [""] * len(chunk), {}
            use.update({"in": tokens.get("prompt_tokens") or 0, "out": tokens.get("completion_tokens") or 0})
            for case, answer in zip(chunk, answers):
                case["answers"].append(answer)
    cost = (use["in"] * 27273 + use["out"] * 109091) / 1e6 * 0.011 / 1000
    md = ["# The article read before a new incident is shown\n",
          f"{len(read)} articles read of {len(found)}; {repeats} runs; {dict(use)}, {cost:.3f} USD\n",
          "| | articles | no | yes | unsure | no answer |", "|---|---|---|---|---|---|"]
    for name, group in (("real incidents (no = hidden by mistake)", [c for c in read if c["real"]]),
                        ("not incidents (no = right)", [c for c in read if not c["real"]])):
        n = Counter(a for c in group for a in c["answers"])
        md.append(f"| {name} | {len(group)} | {n['no']} | {n['yes']} | {n['unsure']} | {n['']} |")
    md.append("\n## Real incidents answered no at least once\n")
    md += [f"- {'FIRST ' if c['first'] else ''}{c['source']}: {c['title']} -> {c['answers']}" for c in read if c["real"] and "no" in c["answers"]] or ["none"]
    md.append("\n## Real incidents answered unsure at least once\n")
    md += [f"- {'FIRST ' if c['first'] else ''}{c['source']}: {c['title']} -> {c['answers']}" for c in read if c["real"] and "unsure" in c["answers"]] or ["none"]
    md.append("\n## Not incidents\n")
    md += [f"- {c['source']}: {c['title']} -> {c['answers']}" for c in read if not c["real"]]
    report = "\n".join(md) + "\n"
    print(report)
    if os.environ.get("REPORT_MD"):
        Path(os.environ["REPORT_MD"]).write_text(report, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
