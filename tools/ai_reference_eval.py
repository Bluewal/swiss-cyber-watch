"""Reference test: the AI question on tests/reference.json, real headlines with answers checked by hand.

Changes nothing. Run by .github/workflows/ai-eval.yml with test=reference (manual only). Each model gets
the headline alone (no teaser, as the reference was judged) and is scored on the category, whether the
article is Swiss ("no" and "unsure" both count as not Swiss, unless the line accepts "unsure") and, for
incidents, the organisation as written in the headline. A line may accept two answers: the true
borderline cases. Every miss is listed, to check by eye: a miss can also be a mistake in the reference.

Env: CF_ACCOUNT_ID, CF_AIG_TOKEN, MODELS (comma-separated), REPEATS (runs per model, default 1), HISTORY
("true": with the history rule), VICTIM ("true": with the victim rule), OFFTOPIC ("true": the question with the offtopic
answer), REPORT_MD, REPORT_JSON.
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


def same_name(a: str, b: str) -> bool:
    a, b = collect.org_key(a or ""), collect.org_key(b or "")
    return a == b or collect.same_org(a, b)


def score(line: dict, answer: dict | None) -> list[str]:
    """What the answer gets wrong for this line ([] = right); "no answer" when the model gave none."""
    if not answer:
        return ["no answer"]
    wrong = []
    if answer["category"] not in line["category"]:
        wrong.append(f"category {answer['category']} (expected {' or '.join(line['category'])})")
    swiss = answer["swiss"] if answer["swiss"] in line["swiss"] else None
    if swiss is None and not ("no" in line["swiss"] and answer["swiss"] == "unsure"):
        wrong.append(f"swiss {answer['swiss']} (expected {' or '.join(line['swiss'])})")
    if ai.RECAP and "recap" in line and answer.get("recap") is not line["recap"]:
        wrong.append(f"recap {answer.get('recap')} (expected {line['recap']})")
    if line.get("org") and answer["category"] == "incident" and not same_name(answer["org"], line["org"]):
        wrong.append(f"org {answer['org'] or '—'} (expected {line['org']})")
    return wrong


def main() -> int:
    from ai_unified_eval import run  # sets the manual test's call budget: only when a test runs
    lines = json.loads((ROOT / "tests" / "reference.json").read_text(encoding="utf-8"))["titles"]
    # The question with the offtopic answer (ai.OFFTOPIC), to test it before it is turned on.
    ai.REASONING = os.environ.get("REASONING") or ai.REASONING
    ai.RECAP = ai.RECAP or os.environ.get("RECAP") == "true"
    ai.OFFTOPIC = ai.OFFTOPIC or os.environ.get("OFFTOPIC") == "true"
    ai.VICTIM = ai.VICTIM or os.environ.get("VICTIM") == "true"
    ai.SUPPLIER = ai.SUPPLIER or os.environ.get("SUPPLIER") == "true"
    ai.SWISS_REPORTS = ai.SWISS_REPORTS or os.environ.get("SWISS_REPORTS") == "true"
    ai.HISTORY = ai.HISTORY or os.environ.get("HISTORY") == "true"
    repeats = int(os.environ.get("REPEATS") or 1)
    models = [m.strip() for m in (os.environ.get("MODELS") or ",".join(ai.UNIFIED_MODELS)).split(",") if m.strip()]
    md = [f"# Reference test: {len(lines)} headlines checked by hand"
          f"{' (offtopic answer on)' if ai.OFFTOPIC else ''}{' (victim rule on)' if ai.VICTIM else ''}{' (history rule on)' if ai.HISTORY else ''}{' (supplier rule on)' if ai.SUPPLIER else ''}{' (Swiss reports rule on)' if ai.SWISS_REPORTS else ''}{' (recap answer on)' if ai.RECAP else ''} (reasoning {ai.REASONING})\n"]
    results = {}
    scores = {}
    for model, r in [(m, r) for m in models for r in range(repeats)]:
        print(f"Model {model}, run {r + 1}", file=sys.stderr)
        answers, usage, errors, seconds = run(model, [{"title": line["title"], "teaser": ""} for line in lines])
        misses = [(line, score(line, a)) for line, a in zip(lines, answers)]
        misses = [(line, w) for line, w in misses if w]
        cat = sum(1 for line, a in zip(lines, answers) if a and a["category"] in line["category"])
        false_inc = [line for line, a in zip(lines, answers)
                     if a and a["category"] == "incident" and "incident" not in line["category"]]
        scores.setdefault(model, []).append((len(lines) - len(misses), len(false_inc)))
        results[f"{model} run {r + 1}"] = [{"n": line["n"], "answer": a, "wrong": score(line, a)} for line, a in zip(lines, answers)]
        md.append(f"\n## {model}" + (f", run {r + 1}" if repeats > 1 else "") + "\n\n"
                  f"- **All right: {len(lines) - len(misses)}/{len(lines)}**; category right: {cat}/{len(lines)}; "
                  f"false incidents: {len(false_inc)}\n"
                  f"- Errors: {len(errors)}; time: {seconds:.0f} s; tokens: {usage['prompt_tokens']} in, "
                  f"{usage['completion_tokens']} out\n")
        md.append(f"\n### Misses ({len(misses)})\n")
        md += [f"- {line['n']}. {line['title']}: {'; '.join(w)}" for line, w in misses] or ["- none"]
        if errors:
            md.append("\nErrors: " + "; ".join(errors[:3]))
    if repeats > 1:  # one run varies by 2 to 3 points: compare means
        md.insert(1, "\n| Model | Runs (right, false incidents) | Mean |\n|---|---|---|\n" + "\n".join(
            f"| {m} | {'; '.join(f'{a}, {b}' for a, b in v)} | **{sum(a for a, _ in v) / len(v):.1f}**, "
            f"{sum(b for _, b in v) / len(v):.1f} |" for m, v in scores.items()) + "\n")
    report = "\n".join(md) + "\n"
    print(report)
    Path(os.environ["REPORT_MD"]).write_text(report, encoding="utf-8")
    Path(os.environ["REPORT_JSON"]).write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
