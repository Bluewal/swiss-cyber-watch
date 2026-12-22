"""Test: can a model read the monthly chart of the reports made to the OFCS under the duty to report?

The OFCS publishes these figures as an image only (PAGE). Each chart is read REPEATS times per model and compared with the
values read by eye on 22.12.2026. "accepted": what the collector could check alone, without knowing the answer: the
months follow each other and add up to the total written under the chart.

Changes nothing. Run by ai-eval.yml with test=ofcs-chart. Env: CF_ACCOUNT_ID, CF_AIG_TOKEN, MODELS, REPEATS, REPORT_MD.
"""
from __future__ import annotations

import base64
import html
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "collector"))
import ai  # noqa: E402
from common import fetch  # noqa: E402

PAGE = "https://www.bacs.admin.ch/fr/statistiques-obligation-de-signaler"
IMAGE_RE = re.compile(r"https://[\w.-]+/dam/[\w/.-]*statistik-meldepflicht-anzahl-(\d{4})(?:-(\d{2}))?-fr\.png", re.I)
KNOWN = {"2026": {1: 46, 2: 23, 3: 38, 4: 34, 5: 33, 6: 26, 7: 39, 8: 40, 9: 63, 10: 47, 11: 82},
         "2025": {3: 7, 4: 23, 5: 20, 6: 26, 7: 21, 8: 14, 9: 34, 10: 27, 11: 24, 12: 26}}
PROMPT = """The image is a bar chart: one bar per month of one year, its value written above it, the months below in French, and a total written under the chart.
Copy the numbers written in the image. Never estimate a value from the height of a bar: null when it is not readable.
Answer with JSON only: {"months": [{"month": <1 to 12>, "value": <number> | null}, ...], "total": <number> | null}"""


def read_chart(model: str, image: bytes) -> tuple[dict[int, int | None], int | None, dict]:
    """({month: value}, total, tokens)."""
    url = f"https://gateway.ai.cloudflare.com/v1/{os.environ['CF_ACCOUNT_ID']}/default/workers-ai/v1/chat/completions"
    data = ai.post(url, os.environ["CF_AIG_TOKEN"], {"model": model, "temperature": 0, "max_tokens": 6000, "messages": [
        {"role": "user", "content": [
            {"type": "text", "text": PROMPT},
            {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(image).decode()}}]}]})
    text = data["choices"][0]["message"].get("content") or ""
    found = re.search(r"\{.*\}", text, re.S)
    if not found:
        raise ValueError(f"no JSON: {text[:80]!r}")
    answer = json.loads(found.group(0))
    return {int(m["month"]): m["value"] for m in answer["months"]}, answer.get("total"), data.get("usage") or {}


def accepted(months: dict[int, int | None], total: int | None) -> bool:
    """What can be checked without knowing the answer."""
    if not months or not all(isinstance(v, int) for v in months.values()):
        return False
    return sorted(months) == list(range(min(months), max(months) + 1)) and sum(months.values()) == total


def main() -> int:
    page = html.unescape(fetch(PAGE).decode("utf-8", "replace")).replace("\\u002F", "/").replace("\\/", "/")
    charts = {m.group(1): m.group(0) for m in IMAGE_RE.finditer(page)}
    lines = ["# The OFCS chart, read by a model\n", f"Charts found: {', '.join(u.rsplit('/', 1)[-1] for u in charts.values()) or 'NONE'}\n",
             "| Model | Chart | Run | Right | Accepted | Read |", "|---|---|---|---|---|---|"]
    images = {year: fetch(url + "?w=1024") for year, url in charts.items()}
    for model in [m.strip() for m in (os.environ.get("MODELS") or ai.UNIFIED_MODELS[0]).split(",") if m.strip()]:
        for year, image in images.items():
            for run in range(int(os.environ.get("REPEATS") or 1)):
                try:
                    months, total, use = read_chart(model, image)
                except (ai.AIError, ValueError, KeyError, TypeError, IndexError) as exc:
                    lines.append(f"| {model} | {year} | {run + 1} | — | — | {type(exc).__name__}: {str(exc)[:120]} |")
                    continue
                shown = " ".join(f"{m}:{v}" for m, v in sorted(months.items()))
                lines.append(f"| {model} | {year} | {run + 1} | {'yes' if months == KNOWN.get(year) else '**NO**'} | "
                             f"{'yes' if accepted(months, total) else 'no'} | {shown} = {total} ({use.get('prompt_tokens')} + "
                             f"{use.get('completion_tokens')} tokens, {len(image) // 1024} KB) |")
    report = "\n".join(lines) + "\n"
    print(report)
    if os.environ.get("REPORT_MD"):
        Path(os.environ["REPORT_MD"]).write_text(report, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
