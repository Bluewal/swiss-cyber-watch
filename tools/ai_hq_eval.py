"""Shadow test: can the AI model place an organisation by itself (where it is based), when the text names no place?

Changes nothing. Run by .github/workflows/ai-eval.yml with test=hq (manual only).
Every organisation the AI model named in a stored article is asked once, with one of its headlines:
"the Swiss municipality where it is based, only if you are certain, else null". The answer is placed on
the map as the collector places an AI place (collect.ai_places) and compared with the map places the
site already gives that organisation's articles (from their headline or teaser): the reference.
A wrong place on a known organisation is the risk to measure; organisations with no place today show
what would be gained.

Env: CF_ACCOUNT_ID, CF_AIG_TOKEN, MODELS (comma-separated), REPORT_MD, REPORT_JSON.
"""
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "collector"))
import ai  # noqa: E402
import collect  # noqa: E402

ai.CALL_BUDGET = 10**6  # a manual test, not a collector run
BATCH = 20

PROMPT = """You place Swiss cyber news on a map of Switzerland.
For each organisation, give the Swiss municipality where it is based: its head office, or for a hotel,
hospital, school, shop or local authority, where it is. Use the headline only to know which organisation
is meant. Answer only if you are certain. If you are not certain, if the organisation is not based in
Switzerland, or if it is spread over the whole country with no clear seat, answer null. A wrong place is
worse than none. Write the municipality as it is officially written (e.g. "Zürich", "Genève", "Biel/Bienne").
For a cantonal authority whose canton you know, give the canton's capital.
Reply with JSON only: {"items": [{"i": 0, "place": "Zürich"}, {"i": 1, "place": null}]}"""


def ask(model: str, orgs: list[dict]) -> tuple[dict[int, str | None], dict]:
    lines = "\n".join(f'{n}. organisation: "{o["org"]}" - headline: "{o["title"]}"' for n, o in enumerate(orgs))
    payload = {"model": model, "temperature": 0, "max_tokens": 6000,
               "messages": [{"role": "system", "content": PROMPT}, {"role": "user", "content": lines}]}
    if "gpt-oss" in model or "deepseek" in model:
        payload["reasoning_effort"] = "low"
    data = ai.post(ai.URL.format(account=os.environ["CF_ACCOUNT_ID"], gateway=ai.GATEWAY),
                   os.environ["CF_AIG_TOKEN"], payload)
    text = data["choices"][0]["message"].get("content") or ""
    found = re.search(r"\{.*\}", text, re.S)
    out = {}
    if found:
        for entry in json.loads(found.group(0)).get("items", []):
            n, place = entry.get("i"), entry.get("place")
            if isinstance(n, int) and not isinstance(n, bool) and 0 <= n < len(orgs):
                out[n] = place.strip() if isinstance(place, str) and place.strip() else None
    return out, data.get("usage") or {}


def main() -> int:
    items = json.loads((ROOT / "site" / "data" / "items.json").read_text(encoding="utf-8"))
    places_cfg = json.loads((ROOT / "site" / "data" / "places.json").read_text(encoding="utf-8"))
    communes = json.loads((ROOT / "collector" / "communes.json").read_text(encoding="utf-8"))
    patterns = collect.place_patterns(places_cfg)
    orgs: dict[str, dict] = {}
    for item in sorted(items, key=lambda i: i["published"]):
        name = (item.get("ai_target") or "").strip()
        if not name:
            continue
        org = orgs.setdefault(collect.fold(name), {"org": name, "title": item["title"], "places": set(),
                                                   "swiss": False, "incident": False})
        org["places"].update(item.get("places") or [])
        org["swiss"] |= bool(item["swiss"])
        org["incident"] |= item["category"] == "incident"
    rows = list(orgs.values())
    models = [m.strip() for m in (os.environ.get("MODELS") or ",".join(ai.UNIFIED_MODELS)).split(",") if m.strip()]
    md = [f"# Place by the organisation's seat: shadow test\n\n{len(rows)} organisations named by the AI model "
          f"in the stored articles; {sum(1 for r in rows if r['places'])} already have a map place (the reference).\n"]
    results = {}
    for model in models:
        answers, usage, errors = {}, {"prompt_tokens": 0, "completion_tokens": 0}, []
        for at in range(0, len(rows), BATCH):
            try:
                got, used = ask(model, rows[at:at + BATCH])
                answers.update({at + n: p for n, p in got.items()})
                for key in usage:
                    usage[key] += used.get(key, 0) or 0
            except (ai.AIError, KeyError, IndexError, TypeError, ValueError) as exc:
                errors.append(str(exc)[:200])
        trial = [{"title": r["title"], "places": [], "ai_place": answers.get(n) or ""} for n, r in enumerate(rows)]
        collect.ai_places(trial, places_cfg, patterns, communes)
        right, wrong, silent, unresolved, gained, none = [], [], [], [], [], []
        for n, (r, t) in enumerate(zip(rows, trial)):
            said = answers.get(n)
            line = (r, said, t["places"])
            if r["places"]:
                if not said:
                    silent.append(line)
                elif not t["places"]:
                    unresolved.append(line)
                elif set(t["places"]) & r["places"]:
                    right.append(line)
                else:
                    wrong.append(line)
            else:
                (gained if t["places"] else none).append(line)
        results[model] = [{"org": r["org"], "reference": sorted(r["places"]), "answer": s, "map": p}
                          for r, s, p in right + wrong + silent + unresolved + gained + none]
        known = len(right) + len(wrong) + len(silent) + len(unresolved)
        md.append(f"\n## {model}\n\n- Tokens: {usage['prompt_tokens']} in, {usage['completion_tokens']} out; "
                  f"errors: {len(errors)}" + (f" ({'; '.join(errors[:2])})" if errors else "") + "\n"
                  f"- **With a reference ({known}): right {len(right)}, wrong {len(wrong)}**, null {len(silent)}, "
                  f"answer not a known municipality {len(unresolved)}\n"
                  f"- With no place today ({len(gained) + len(none)}): placed {len(gained)}, null {len(none)}\n")

        def lines(rows_, ref=True):
            return [f"- {r['org']}: **{s or 'null'}** → {', '.join(p) or '—'}"
                    + (f" (site: {', '.join(sorted(r['places']))})" if ref else "")
                    + (" · Swiss incident" if r["swiss"] and r["incident"] else "")
                    + f" — {r['title'][:90]}" for r, s, p in rows_] or ["- none"]
        md.append(f"\n### Wrong: a place other than the site's ({len(wrong)})\n")
        md += lines(wrong)
        md.append(f"\n### Would be placed, no place today ({len(gained)})\n")
        md += lines(gained, ref=False)
        md.append(f"\n### Answer not a known municipality ({len(unresolved)})\n")
        md += lines(unresolved)
        md.append(f"\n### Null although the site has a place ({len(silent)})\n")
        md += lines(silent)
        md.append(f"\n### Null, no place today ({len(none)})\n")
        md += lines(none, ref=False)
        md.append(f"\n### Right ({len(right)})\n")
        md += lines(right)
    report = "\n".join(md) + "\n"
    print(report)
    Path(os.environ["REPORT_MD"]).write_text(report, encoding="utf-8")
    Path(os.environ["REPORT_JSON"]).write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
