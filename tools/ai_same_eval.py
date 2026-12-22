"""Test: does the second question tie an article to the right earlier incident? Three versions compared.

- today: the question as it is, the earlier incidents given by the organisation's name only ("FMEP");
- people: plus "a group of people is never the organisation" (canal9, 22.12.2026: "Walliser Kantonsangestellten");
- headlines: plus each earlier incident's headline ("FMEP" - "Cyberattaque: données de fonctionnaires valaisans ...").

Asked of the articles a person had to join by hand (corrections "same_as"), of those with no organisation, and of the
FIRST article of every Swiss incident, which must be tied to nothing: a wrong tie hides an incident, which is worse than
a duplicate. Each article gets the incidents known before it. Changes nothing. Run by ai-eval.yml with test=same.

Env: CF_ACCOUNT_ID, CF_AIG_TOKEN, REPEATS, REPORT_MD.
"""
from __future__ import annotations

import concurrent.futures
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "collector"))
sys.path.insert(0, str(ROOT / "tools"))
import ai  # noqa: E402
import collect  # noqa: E402
import pages  # noqa: E402

VERSIONS = ("today", "people", "headlines")
PEOPLE = (" A group of people (civil servants, staff, customers, patients, residents) is never it, nor is a trade or a region:"
          " give the organisation whose data it is if one is named, else null.")
SAME = (" Each earlier incident is given with its organisation and a headline about it: use both. The same people hit in the same"
        " place by the same theft are the same incident, whatever the language; another organisation hit in the same wave is not.")
EXTRA = [{"id": "canal9", "source": "canal9", "published": "2026-12-21T12:00:00Z", "expect": "FMEP",
          "title": "Cyberangriff: Tausende persönliche Daten von Walliser Kantonsangestellten wurden von Hackern gestohlen, "
                   "auch weitere Organisationen sind betroffen.", "link": "https://canal9.ch/de/cyberangriff-tausende-personliche-daten"}]


def prompt(version: str) -> str:
    text = ai.SECOND_PROMPT
    anchor = "whose data was stolen at a supplier counts."
    assert anchor in text and "null when none or unsure." in text
    if version != "today":
        text = text.replace(anchor, anchor + PEOPLE, 1)
    if version == "headlines":
        text = text.replace("null when none or unsure.", "null when none or unsure." + SAME, 1)
    return text


def main() -> int:
    ai.CALL_BUDGET = 10**6
    items = [i for i in json.loads((ROOT / "site" / "data" / "items.json").read_text(encoding="utf-8")) if i["swiss"] and i["category"] == "incident"]
    fixes = json.loads((ROOT / "collector" / "corrections.json").read_text(encoding="utf-8"))["items"]
    sources = {s["id"]: s for s in json.loads((ROOT / "collector" / "sources.json").read_text(encoding="utf-8"))["feeds"]}
    items.sort(key=lambda i: i["published"])
    clusters: dict[str, list[dict]] = {}
    for i in items:
        clusters.setdefault(i["cluster"], []).append(i)
    names = {c: next((i["ai_target"] for i in g if i.get("ai_target")), "") for c, g in clusters.items()}
    cases = []
    for c, group in clusters.items():
        cases.append({**group[0], "expect": None, "kind": "first"})
        cases += [{**i, "expect": c, "kind": "follow"} for i in group[1:] if "same_as" in fixes.get(i["link"], {}) or not i.get("ai_target")]
    cases += [{**e, "expect": next(c for c, n in names.items() if n == e["expect"]), "kind": "follow"} for e in EXTRA]
    for case in cases:
        case["lead"] = pages.lead(case["link"]) if sources.get(case["source"], {}).get("pages") else ""
        case["known"] = [(names[c], c, g[0]["title"]) for c, g in clusters.items()
                         if names[c] and g[0]["published"] < case["published"] and g[0]["id"] != case["id"]]
    account, token = os.environ["CF_ACCOUNT_ID"], os.environ["CF_AIG_TOKEN"]
    url = ai.URL.format(account=account, gateway=ai.GATEWAY)
    use = {"in": 0, "out": 0}

    def one(job):
        version, _run, case = job
        known = "\n".join(f"K{n}. {json.dumps({'organisation': o, 'headline': t} if version == 'headlines' else o, ensure_ascii=False)}"
                          for n, (o, _c, t) in enumerate(case["known"]))
        entry = {"headline": case["title"], "teaser": None, "url": ai.url_path(case["link"]), "article": case["lead"] or None}
        payload = {"model": ai.UNIFIED_MODELS[0], "temperature": 0, "max_tokens": 6000, "reasoning_effort": ai.REASONING,
                   "messages": [{"role": "system", "content": prompt(version)},
                                {"role": "user", "content": f"Earlier incidents (organisation hit):\n{known}\n\nEntries:\n0. {json.dumps(entry, ensure_ascii=False)}"}]}
        try:
            data = ai.post(url, token, payload)
            got = data.get("usage") or {}
            use["in"] += got.get("prompt_tokens") or 0
            use["out"] += got.get("completion_tokens") or 0
            answer = ai.entries_of(data["choices"][0]["message"].get("content") or "", 1).get(0)
        except (ai.AIError, KeyError, IndexError, TypeError) as exc:
            print(f"{case['title'][:50]}: {exc}", file=sys.stderr)
            answer = None
        if not answer:
            return job, None
        same = ai.same_index(answer.get("same"), len(case["known"]))
        return job, (case["known"][same][1] if same is not None else None, answer.get("org"))

    repeats = int(os.environ.get("REPEATS") or 1)
    jobs = [(v, r, c) for v in VERSIONS for r in range(repeats) for c in cases if c["known"]]
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        results = list(pool.map(one, jobs))
    firsts = sum(1 for c in cases if c["known"] and c["kind"] == "first")
    follows = sum(1 for c in cases if c["known"] and c["kind"] == "follow")
    cost = (use["in"] * 27273 + use["out"] * 109091) / 1e6 * 0.011 / 1000
    md = ["# Second question: tied to the right incident?\n", f"{firsts} first articles (must be tied to nothing), {follows} follow-ups joined by hand "
          f"or with no organisation; {repeats} runs; {use}, {cost:.3f} USD\n", "| Version | follow-ups tied right | tied to a wrong incident | first articles wrongly tied | no answer |", "|---|---|---|---|---|"]
    lines = []
    for v in VERSIONS:
        mine = [(j[2], r) for j, r in results if j[0] == v]
        right = [c for c, r in mine if r and c["kind"] == "follow" and r[0] == c["expect"]]
        wrong = [(c, r) for c, r in mine if r and c["kind"] == "follow" and r[0] not in (None, c["expect"])]
        false = [(c, r) for c, r in mine if r and c["kind"] == "first" and r[0] is not None]
        md.append(f"| {v} | {len(right)}/{follows * repeats} | {len(wrong)} | {len(false)}/{firsts * repeats} | {sum(1 for _, r in mine if not r)} |")
        lines += [f"\n## {v}\n"]
        lines += [f"- WRONG TIE ({c['kind']}): {c['title'][:90]} -> {names.get(r[0])}" for c, r in wrong + false]
        lines += [f"- not tied: {c['title'][:90]} (expected {names.get(c['expect'])}, org {r[1]})" for c, r in mine if r and c["kind"] == "follow" and r[0] is None]
    report = "\n".join(md + lines) + "\n"
    print(report)
    if os.environ.get("REPORT_MD"):
        Path(os.environ["REPORT_MD"]).write_text(report, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
