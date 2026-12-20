"""Shadow test: the articles corrected by hand (collector/corrections.json), asked again with today's question.

Would the question as it is now (offtopic, victim and history rules on) have avoided the mistakes that were
corrected by hand? For each corrected article still stored (or dropped as off topic), the expected answer is
what the correction says: its category (a hidden article: offtopic), Swiss, organisation. A correction of
the grouping alone (same_as, separate) is not about the AI answer: those articles are left out.
Each article is asked with the teaser its feed gives today, if it still lists it. REPEATS runs.

Changes nothing. Run by .github/workflows/ai-eval.yml with test=cases (manual only).
Env: CF_ACCOUNT_ID, CF_AIG_TOKEN, MODELS (first one used), REPEATS (default 3), REPORT_MD, REPORT_JSON.
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "collector"))
sys.path.insert(0, str(ROOT / "tools"))
import ai  # noqa: E402
import collect  # noqa: E402
import ai_unified_eval as uni  # noqa: E402  (sets the manual test's call budget)
from ai_reference_eval import same_name  # noqa: E402


def cases() -> list[dict]:
    """One line per corrected article: the article, and what its correction expects of the AI answer."""
    fixes = json.loads((ROOT / "collector" / "corrections.json").read_text(encoding="utf-8"))["items"]
    stored = {i["link"]: i for i in collect.load_json(ROOT / "site" / "data" / "items.json", [])}
    stored |= {o["link"]: o for o in collect.load_json(ROOT / "site" / "data" / "offtopic.json", [])}
    out = []
    for link, fix in fixes.items():
        item = stored.get(link)
        if not item:  # expired, or hidden before it was stored
            continue
        # Only what the correction itself says about the AI answer: a correction of the grouping alone
        # (same_as, separate) says nothing about it, and such an article is left out.
        expect = {}
        if fix.get("hide"):
            expect["category"] = "offtopic"
        elif fix.get("category"):
            expect["category"] = fix["category"]
        if isinstance(fix.get("swiss"), bool):
            expect["swiss"] = fix["swiss"]
        if isinstance(fix.get("organisation"), str):
            expect["org"] = fix["organisation"]
        if not expect:
            continue
        out.append({"link": link, "title": item["title"], "published": item["published"], "expect": expect,
                    "note": fix.get("note", "")})
    return out


def wrong(expect: dict, answer: dict | None) -> list[str]:
    if not answer:
        return ["no answer"]
    out = []
    if "category" in expect and answer["category"] != expect["category"]:
        out.append(f"category {answer['category']} (expected {expect['category']})")
    if "swiss" in expect and (answer["swiss"] == "yes") != expect["swiss"]:
        out.append(f"swiss {answer['swiss']} (expected {'yes' if expect['swiss'] else 'no'})")
    if "org" in expect and answer["category"] == "incident" and answer["org"] \
            and not same_name(answer["org"], expect["org"]):
        out.append(f"org {answer['org']} (expected {expect['org'] or '—'})")
    return out


def missing_org(expect: dict, answer: dict | None) -> bool:
    """No organisation where the correction gives one: no wrong victim named, but none shown either."""
    return bool(answer and expect.get("org") and answer["category"] == "incident" and not answer["org"])


def main() -> int:
    model = [m.strip() for m in (os.environ.get("MODELS") or ai.UNIFIED_MODELS[0]).split(",") if m.strip()][0]
    repeats = int(os.environ.get("REPEATS") or 3)
    lines = cases()
    found = uni.teasers()
    entries = [{"title": c["title"], "teaser": found.get(c["link"], ""), "published": c["published"], "link": c["link"]}
               for c in lines]
    rules = [n for n, on in (("offtopic", ai.OFFTOPIC), ("victim", ai.VICTIM), ("history", ai.HISTORY), ("supplier", ai.SUPPLIER), ("swiss reports", ai.SWISS_REPORTS), ("urls", ai.URLS)) if on]
    md = [f"# Corrected articles asked again: shadow test\n\nModel {model}, today's question (rules on: "
          f"{', '.join(rules) or 'none'}). {len(lines)} corrected articles still stored, "
          f"{sum(1 for e in entries if e['teaser'])} with a teaser today; {repeats} runs.\n",
          "| Article | Correction | " + " | ".join(f"Run {r + 1}" for r in range(repeats)) + " |",
          "|---|---|" + "---|" * repeats]
    runs = []
    for r in range(repeats):
        print(f"Run {r + 1}", file=sys.stderr)
        answers, _, errors, _ = uni.run(model, entries)
        runs.append(answers)
        if errors:
            print("  " + "; ".join(errors[:2]), file=sys.stderr)
    avoided = 0
    for n, c in enumerate(lines):
        verdicts = [wrong(c["expect"], run[n]) for run in runs]
        avoided += all(not v for v in verdicts)
        cells = ["❌ " + "; ".join(v) if v else ("⚠️ no organisation" if missing_org(c["expect"], run[n]) else "✅")
                 for v, run in zip(verdicts, runs)]
        expect = ", ".join(f"{k}={v!r}" for k, v in c["expect"].items())
        md.append(f"| {c['title'][:70]} | {expect} | " + " | ".join(cells) + " |")
    md.append(f"\n**Avoided in every run: {avoided} of {len(lines)}.** ✅: today's question gives the corrected answer by "
              "itself. ⚠️: no wrong victim, but no organisation shown. ❌: the correction is still needed.\n")
    report = "\n".join(md) + "\n"
    print(report)
    Path(os.environ["REPORT_MD"]).write_text(report, encoding="utf-8")
    Path(os.environ["REPORT_JSON"]).write_text(json.dumps({"cases": lines, "runs": runs}, ensure_ascii=False, default=str),
                                               encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
