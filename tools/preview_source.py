"""Preview of a new source: what would the site show with it? Changes nothing.

Run by .github/workflows/ai-eval.yml with test=source and feed_url (manual only), before a source is added or its
address changed. The candidate's articles go through the whole collection (words, AI questions, triage, grouping) on a
copy of the stored data, the other sources left as they are; the report lists the incidents it would add, the ones it
would join and the other Swiss articles. Written on 22.12.2026: watson in German, checked as a feed only, had just
added two wrong incidents.

Env: FEED_URL, CF_ACCOUNT_ID, CF_AIG_TOKEN, REPORT_MD.
"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "collector"))
import collect  # noqa: E402

CANDIDATE = "candidate"


def preview(url: str, data: Path = ROOT / "site" / "data", fetcher=collect.fetch, now=None) -> str:
    load = collect.load_json
    source = {"id": CANDIDATE, "name": "Candidate", "kind": "press", "lang": "", "scope": "general", "urls": [url]}

    def with_candidate(path, default=None):
        got = load(path, default)
        if Path(path).name == "sources.json":
            got = {**got, "feeds": got["feeds"] + [source]}
        return got

    def only_candidate(address, *args, **kwargs):
        if address != url:
            raise collect.FeedError("not read in a preview")
        return fetcher(address, *args, **kwargs)

    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "data"
        shutil.copytree(data, copy)
        read = lambda name: json.loads((copy / name).read_text(encoding="utf-8"))
        collect.run(data_dir=copy, offline=True)
        before = {i["id"]: i for i in read("items.json")}
        count = read("stats.json")["periods"]["90"]["incidents"]
        os.environ["TRIAGE_STATE"] = str(Path(tmp) / "triage.json")
        collect.load_json = with_candidate
        try:
            collect.run(now, only_candidate, copy)
        finally:
            collect.load_json = load
            os.environ.pop("TRIAGE_STATE", None)
        after = {i["id"]: i for i in read("items.json")}
        meta, total = read("meta.json"), read("stats.json")["periods"]["90"]["incidents"]
    status = next(s for s in meta["sources"] if s["id"] == CANDIDATE)
    new = [i for k, i in after.items() if k not in before]
    old = {i["cluster"] for i in before.values()}
    show = lambda i: f"- {i['published'][:10]} **{i.get('ai_target') or '?'}** {i['title']}" + (f" ({', '.join(i['places'])})" if i["places"] else "") + (" [let in by the triage]" if i.get("via") == "ai" else "")
    incidents = [i for i in new if i["swiss"] and i["category"] == "incident"]
    groups = [("Incidents it would ADD: read each one", [i for i in incidents if i["cluster"] not in old]),
              ("Articles joining a known incident", [i for i in incidents if i["cluster"] in old]),
              ("Other Swiss articles", [i for i in new if i["swiss"] and i["category"] != "incident"]),
              ("Not Swiss (hidden by default)", [i for i in new if not i["swiss"]])]
    ai, triage = meta.get("ai") or {}, (meta.get("ai") or {}).get("triage") or {}
    md = [f"# Preview of a source\n\n`{url}`\n",
          f"Read: {status['ok']} ({status['entries']} entries{', ' + status['error'] if status.get('error') else ''}). "
          f"AI: {ai.get('error') or 'ok'}; triage: {triage.get('read')} read, {triage.get('kept')} let in, {triage.get('waiting')} not read (limit of a run).\n",
          f"**Incidents over 90 days: {count} -> {total}**\n"]
    moved = [i for k, i in after.items() if k in before and before[k]["cluster"] != i["cluster"]]
    for name, group in groups + ([("Stored articles whose incident would change", moved)] if moved else []):
        md += [f"\n## {name} ({len(group)})\n"] + ([show(i) for i in group] or ["- none"])
    return "\n".join(md) + "\n"


def main() -> int:
    url = os.environ.get("FEED_URL", "").strip()
    if not url.startswith("https://"):
        print("FEED_URL must start with https://")
        return 1
    os.environ["CLOUDFLARE_ACCOUNT_ID"] = os.environ.get("CF_ACCOUNT_ID", "")
    report = preview(url)
    print(report)
    if os.environ.get("REPORT_MD"):
        Path(os.environ["REPORT_MD"]).write_text(report, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
