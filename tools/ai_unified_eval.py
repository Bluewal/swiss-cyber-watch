"""Shadow test: one question per article (ai.UNIFIED_PROMPT) against what the site shows today.

Changes nothing. Run by .github/workflows/ai-eval.yml with test=unified (manual only).
For every stored article, each model is asked, from the headline and the outlet's teaser (read from the
feeds now; older articles no longer in a feed get the headline only), for its category, whether it is
Swiss, the organisation hit, the place, and whether an incident hits the same organisation as one of the
earlier incidents (articles are asked oldest first, each batch with the incidents the site had before it).
An org or place not written in the headline or the teaser is dropped, as the collector would. The report compares with the current answers (separate questions and
keyword rules) and lists every difference to check by eye, plus the reference titles of tests/titles.json.

Env: CF_ACCOUNT_ID, CF_AIG_TOKEN, MODELS (comma-separated), REPORT_MD, REPORT_JSON.
"""
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "collector"))
import ai  # noqa: E402
import collect  # noqa: E402

ai.CALL_BUDGET = 10**6  # a manual test, not a collector run
if os.environ.get("VICTIM") == "true":  # the rule on who the organisation is (ai.VICTIM), to test it
    ai.VICTIM = True
if os.environ.get("SUPPLIER") == "true":  # the supplier rule (ai.SUPPLIER), to test it
    ai.SUPPLIER = True
if os.environ.get("SWISS_REPORTS") == "true":  # the wider Swiss rule (ai.SWISS_REPORTS), to test it
    ai.SWISS_REPORTS = True
if os.environ.get("URLS") == "true":  # the article's web address given to the model (ai.URLS), to test it
    ai.URLS = True
if os.environ.get("SEAT") == "0":  # the question without the seat line, to compare
    ai.SEAT = False

BATCH = 15
# Neurons per million tokens (input, output), Workers AI pricing page, 2026-12-16.
PRICES = {"@cf/openai/gpt-oss-120b": (31818, 68182), "@cf/openai/gpt-oss-20b": (18182, 27273),
          "@cf/mistralai/mistral-small-3.1-24b-instruct": (31876, 50488),
          "@cf/meta/llama-3.3-70b-instruct-fp8-fast": (26668, 204805), "@cf/qwen/qwen3.8-27b": (40909, 290909),
          "@cf/deepseek-ai/deepseek-v4.1-flash-1214": (27273, 109091)}
# apertus-v1.5-8b (@cf/swiss-ai): price not published on 2026-12-16; the tokens are reported.
STOP = ("HTTP 400", "HTTP 401", "HTTP 402", "HTTP 403", "HTTP 404", "HTTP 410")


def teasers() -> dict[str, str]:
    """Link -> teaser, from every feed now."""
    out = {}
    sources = json.loads((ROOT / "collector" / "sources.json").read_text(encoding="utf-8"))
    for source in sources["feeds"]:
        for url in source["urls"][:1] + source.get("also", []):
            try:
                for entry in collect.parse_feed(collect.fetch(url)):
                    link = collect.safe_link(entry.get("link"))
                    if link and entry.get("summary"):
                        out[link] = entry["summary"]
            except Exception as exc:  # a feed down only means fewer teasers
                print(f"  {source['id']}: {type(exc).__name__}", file=sys.stderr)
    return out


def ask(model: str, entries: list[dict], known: list[str]) -> tuple[dict[int, dict], dict]:
    payload = {"model": model, "temperature": 0, "max_tokens": 12000,
               "messages": [{"role": "system", "content": ai.unified_prompt()},
                            {"role": "user", "content": ai.user_message(entries, known)}]}
    if "gpt-oss" in model or "qwen3" in model or "deepseek" in model:  # reasoning: low is enough, far cheaper
        payload["reasoning_effort"] = ai.REASONING  # "low" in the collector; the reference test can ask more
    data = ai.post(ai.URL.format(account=os.environ["CF_ACCOUNT_ID"], gateway=ai.GATEWAY),
                   os.environ["CF_AIG_TOKEN"], payload)
    text = data["choices"][0]["message"].get("content") or ""
    found = re.search(r"\{.*\}", text, re.S)
    out = {}
    if found:
        for entry in json.loads(found.group(0)).get("items", []):
            n = entry.get("i")
            if isinstance(n, int) and not isinstance(n, bool) and 0 <= n < len(entries):
                out[n] = entry
    return out, data.get("usage") or {}


def checked(answer: dict | None, entry: dict) -> dict | None:
    """The answer as the collector would keep it: org and place only if written in the text."""
    if not answer:
        return None
    text = entry["title"] + " " + (entry.get("teaser") or "") + (" " + ai.url_words(entry.get("link")) if ai.URLS else "")
    cat = answer.get("category") if answer.get("category") in ai.categories() else None
    swiss = answer.get("swiss") if answer.get("swiss") in ai.SWISS_ANSWERS else None
    org = answer.get("org") if isinstance(answer.get("org"), str) and collect.in_title(answer["org"], text) else None
    place = answer.get("place") if isinstance(answer.get("place"), str) and collect.in_title(answer["place"], text) else None
    return {"category": cat, "swiss": swiss, "org": org if cat == "incident" else None, "place": place,
            "same": ai.same_index(answer.get("same"), len(entry.get("known") or [])) if cat == "incident" else None,
            "dropped": [k for k in ("org", "place") if answer.get(k) and not {"org": org, "place": place}[k]],
            "seat": answer.get("seat") if cat == "incident" and isinstance(answer.get("seat"), str) else None,
            "recap": answer.get("recap") if isinstance(answer.get("recap"), bool) else None}


def run(model: str, entries: list[dict], items: list[dict] | None = None) -> tuple[list, dict, list, float]:
    answers, errors, usage, start = [], [], {"prompt_tokens": 0, "completion_tokens": 0}, time.time()
    for at in range(0, len(entries), BATCH):
        chunk = entries[at:at + BATCH]
        known = []
        if items:  # the incidents the site had before this batch, as the collector would list them
            first = chunk[0]["published"]
            known = collect.known_incidents([i for i in items if i["published"] < first], collect.parse_iso(first))
        for e in chunk:
            e["known"] = known
        try:
            got, used = ask(model, chunk, [name for name, _ in known])
            for key in usage:
                usage[key] += used.get(key, 0) or 0
        except (ai.AIError, KeyError, IndexError, TypeError, ValueError) as exc:
            errors.append(str(exc)[:200])
            got = {}
            if str(exc).startswith(STOP):
                answers += [None] * (len(entries) - len(answers))
                break
        answers += [checked(got.get(n), e) for n, e in enumerate(chunk)]
    return answers, usage, errors, time.time() - start


def main() -> int:
    items = json.loads((ROOT / "site" / "data" / "items.json").read_text(encoding="utf-8"))
    places_cfg = json.loads((ROOT / "site" / "data" / "places.json").read_text(encoding="utf-8"))
    patterns = collect.place_patterns(places_cfg)
    found = teasers()
    entries = sorted(({**i, "teaser": found.get(i["link"], "")} for i in items), key=lambda e: e["published"])
    communes = json.loads((ROOT / "collector" / "communes.json").read_text(encoding="utf-8"))
    reference = [t for t in json.loads((ROOT / "tests" / "titles.json").read_text(encoding="utf-8"))["titles"]
                 if t.get("category") in ai.CATEGORIES]
    models = [m.strip() for m in (os.environ.get("MODELS") or ",".join(ai.UNIFIED_MODELS)).split(",") if m.strip()]
    with_teaser = sum(1 for e in entries if e["teaser"])
    md = [f"# Unified question: shadow test{' (victim rule on)' if ai.VICTIM else ''}\n\n{len(entries)} stored articles, {with_teaser} with a teaser from "
          f"their feed today; {len(reference)} reference titles with a known category.\n"]
    results = {}
    for model in models:
        print(f"Model {model}", file=sys.stderr)
        answers, usage, errors, seconds = run(model, entries, items)
        ref_answers, ref_usage, ref_errors, _ = run(model, [{"title": t["title"], "teaser": ""} for t in reference])
        price = PRICES.get(model)
        neurons = (round((usage["prompt_tokens"] * price[0] + usage["completion_tokens"] * price[1]) / 1e6)
                   if price else None)
        ok = [(e, a) for e, a in zip(entries, answers) if a]
        cat_diff = [(e, a) for e, a in ok if a["category"] and a["category"] != e["category"]]
        swiss_add = [(e, a) for e, a in ok if not e["swiss"] and a["swiss"] == "yes"]
        swiss_no = [(e, a) for e, a in ok if e["swiss"] and a["swiss"] == "no"]
        inc = [(e, a) for e, a in ok if e["swiss"] and e["category"] == "incident"]
        org_diff = [(e, a) for e, a in inc if (a["org"] or "") != (e.get("ai_target") or "")]
        unplaced_found = [(e, a) for e, a in ok if e["swiss"] and not e.get("places") and a["place"]]
        place_unknown = [(e, a) for e, a in unplaced_found if not collect.places_in(a["place"], patterns)]
        dropped = sum(1 for _, a in ok if a["dropped"])
        # Places as the collector would set them, for the Swiss articles whose headline names none.
        trial = [{"title": e["title"], "places": [], "ai_place": a["place"] or ""} for e, a in unplaced_found]
        extra = collect.ai_places(trial, places_cfg, patterns, communes)
        # Same organisation: what the model says against the site's incident stories.
        cluster = {i["id"]: i["cluster"] for i in items}
        joins = [(e, e["known"][a["same"]]) for e, a in inc if a["same"] is not None]
        new_joins = [(e, k) for e, k in joins if cluster.get(k[1]) != e["cluster"]]
        missed = [e for e, a in inc if a["same"] is None
                  and any(cluster.get(i) == e["cluster"] for _, i in e["known"])]
        ref_ok = sum(1 for t, a in zip(reference, ref_answers) if a and a["category"] == t["category"])
        ref_false_inc = [t["title"] for t, a in zip(reference, ref_answers)
                         if a and a["category"] == "incident" and t["category"] != "incident"]
        results[model] = [{"title": e["title"], "teaser": bool(e["teaser"]), "now": {
            "category": e["category"], "swiss": e["swiss"], "org": e.get("ai_target"), "places": e.get("places")},
            "model": a} for e, a in zip(entries, answers)]
        for e in entries:
            e.pop("known", None)
        md.append(f"\n## {model}\n\n"
                  f"- Answered: {len(ok)}/{len(entries)}; errors: {len(errors)}; time: {seconds:.0f} s\n"
                  f"- Tokens: {usage['prompt_tokens']} in, {usage['completion_tokens']} out"
                  + (f" ≈ {neurons} Neurons for {len(entries)} articles" if neurons is not None else "") + "\n"
                  f"- **Reference titles: {ref_ok}/{len(reference)} right**, false incidents: {len(ref_false_inc)}"
                  + (f" ({'; '.join(ref_false_inc)})" if ref_false_inc else "") + "\n"
                  f"- Org or place not written in the text, dropped: {dropped}\n")
        md.append(f"\n### Category differs from the site ({len(cat_diff)})\n")
        md += [f"- {e['category']} → **{a['category']}**: {e['title']}" for e, a in cat_diff] or ["- none"]
        md.append(f"\n### Would add to Swiss-related ({len(swiss_add)})\n")
        md += [f"- {e['title']} ({e['source']})" for e, a in swiss_add] or ["- none"]
        md.append(f"\n### Swiss on the site, \"no\" for the model ({len(swiss_no)}; for information)\n")
        md += [f"- {e['title']}" for e, a in swiss_no] or ["- none"]
        md.append(f"\n### Organisation differs, Swiss incidents ({len(org_diff)} of {len(inc)})\n")
        md += [f"- site: {e.get('ai_target') or '—'} / model: **{a['org'] or '—'}**: {e['title']}" for e, a in org_diff] or ["- none"]
        md.append(f"\n### Place found for Swiss articles with no place today ({len(unplaced_found)}; "
                  f"{len(place_unknown)} not in places.json)\n")
        md += [f"- **{a['place']}** → {', '.join(t['places']) or 'not placed (unknown or ambiguous)'}: {e['title']}"
               for (e, a), t in zip(unplaced_found, trial)] or ["- none"]
        md.append(f"\nNew map places: {', '.join(p['name'] for p in extra) or 'none'}\n")
        if ai.SEAT:  # where the organisation is based, for Swiss incidents with no place written
            seated = [(e, a) for e, a in inc if a["seat"] and not e.get("places") and not a["place"]]
            seat_trial = [{"title": e["title"], "places": [], "ai_place": "", "ai_seat": a["seat"]} for e, a in seated]
            collect.ai_places(seat_trial, places_cfg, patterns, communes)
            checks = [(e, a) for e, a in inc if a["seat"] and e.get("places")]
            check_trial = [{"title": e["title"], "places": [], "ai_place": "", "ai_seat": a["seat"]} for e, a in checks]
            collect.ai_places(check_trial, places_cfg, patterns, communes)
            off = [((e, a), t) for (e, a), t in zip(checks, check_trial) if t["places"] and not set(t["places"]) & set(e["places"])]
            md.append(f"\n### Seat: Swiss incidents with no place, placed by the seat ({len(seated)})\n")
            md += [f"- **{a['seat']}** → {', '.join(t['places']) or 'not placed'}: {e['title']}"
                   for (e, a), t in zip(seated, seat_trial)] or ["- none"]
            md.append(f"\n### Seat elsewhere than the site's place ({len(off)} of {len(checks)} with a place)\n")
            md += [f"- {e.get('ai_target') or '—'}: seat **{a['seat']}** → {', '.join(t['places'])} (site: {', '.join(e['places'])})"
                   for (e, a), t in off] or ["- none"]
        md.append(f"\n### Same organisation as an earlier incident, not joined on the site ({len(new_joins)} of {len(joins)} answers)\n")
        md += [f"- **{k[0]}** ← {e['title']}" for e, k in new_joins] or ["- none"]
        md.append(f"\n### Joined on the site, the model says new ({len(missed)})\n")
        md += [f"- {e['title']}" for e in missed] or ["- none"]
        if errors or ref_errors:
            md.append("\nErrors: " + "; ".join((errors + ref_errors)[:3]))
    report = "\n".join(md) + "\n"
    print(report)
    Path(os.environ["REPORT_MD"]).write_text(report, encoding="utf-8")
    Path(os.environ["REPORT_JSON"]).write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
