"""Second door test: articles whose headline has no cyber word but whose teaser has one, asked of the AI model.

Changes nothing. Run by .github/workflows/ai-eval.yml with test=teaser (manual only). Reads the general feeds once,
takes the articles the title filter refuses (BEFORE=true: with the words added on 21.12.2026 left out, so that the
articles missed that day are in the test) whose teaser has a strong cyber word, asks the collector's own question
REPEATS times and says which would come in: incident and Swiss "yes". The teasers are never printed.

Env: CF_ACCOUNT_ID, CF_AIG_TOKEN, REPEATS, REPORT_MD, REPORT_JSON.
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

STRONG = re.compile(r"cyber(?!cab|truck|punk|[ -]?monday|[ -]?week)|hacker|gehackt|ransomware|rancongiciel|piratage|pirates? informatique|datenleck"
                    r"|datendiebstahl|fuite de donnees|attaque informatique|attacco informatico|pirati informatici|losegeld|malware|phishing|hameconnage")


def main() -> int:
    words = json.loads((ROOT / "collector" / "keywords.json").read_text(encoding="utf-8"))
    if os.environ.get("BEFORE", "true") == "true":
        words["cyber"] = words["cyber"][:words["cyber"].index("virus informatic") + 1]
    rules = collect.Rules(words)
    feeds = json.loads((ROOT / "collector" / "sources.json").read_text(encoding="utf-8"))["feeds"]
    found, total, unread = {}, 0, []
    for s in feeds:
        if s["scope"] == "security":
            continue
        for url in s["urls"] + s.get("also", []):
            try:
                data = collect.fetch(url)
                entries = collect.pages.PARSERS[s["format"]](data, url) if s.get("format") else collect.parse_feed(data)
            except Exception as exc:  # noqa: BLE001
                unread.append(f"{s['id']} ({exc})")
                continue
            for e in entries:
                title, teaser = collect.clean_text(e["title"]), collect.clean_text(e.get("summary") or "")
                total += 1
                if title and not rules.is_cyber(title) and STRONG.search(collect.fold(teaser)):
                    found[e["link"]] = {"title": title, "teaser": teaser, "link": e["link"], "source": s["id"]}
    entries = list(found.values())
    account, token = os.environ["CF_ACCOUNT_ID"], os.environ["CF_AIG_TOKEN"]
    runs = []
    md = [f"# Second door: {len(entries)} articles of {total} read\n", f"Not read: {', '.join(unread) or 'none'}\n"]
    for _ in range(int(os.environ.get("REPEATS") or 1)):
        answers, error, model, _ho = ai.ask_unified(entries, account, token)
        runs.append(answers)
        md.append(f"- run: {model}, error: {error}")
    md.append("\n| in | source | headline | answers |\n|---|---|---|---|")
    rows = []
    for n, e in enumerate(entries):
        a = [r[n] or {} for r in runs]
        ins = sum(x.get("category") == "incident" and x.get("swiss") == "yes" for x in a)
        rows.append((ins, f"| {ins}/{len(a)} | {e['source']} | {e['title']} | " + "; ".join(f"{x.get('category')}/{x.get('swiss')}/{x.get('org') or '-'}" for x in a) + " |"))
    md += [r for _, r in sorted(rows, key=lambda r: -r[0])]
    # The seat, asked again three times for the incidents with an organisation and no place (TCS).
    items = json.loads((ROOT / "site" / "data" / "items.json").read_text(encoding="utf-8"))
    gaps = [i for i in items if i["swiss"] and i["category"] == "incident" and i.get("ai_target") and (not i["places"] or i["ai_target"] == "TCS")]
    if gaps:
        seats = [ai.ask_unified([dict(i) for i in gaps], account, token)[0] for _ in range(3)]
        md.append("\n## Head office asked again\n")
        md += [f"- {i['ai_target']}: " + "; ".join(str((r[n] or {}).get("seat")) for r in seats) for n, i in enumerate(gaps)]
    report = "\n".join(md) + "\n"
    print(report)
    Path(os.environ["REPORT_MD"]).write_text(report, encoding="utf-8")
    Path(os.environ["REPORT_JSON"]).write_text("{}", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
