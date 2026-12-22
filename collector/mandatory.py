"""The attacks that critical infrastructure must report to the OFCS by law (since 1 April 2025): how many per month,
and their types over the year.

The OFCS publishes these figures as images only (PAGE): one bar chart and one pie chart per year. The main AI model
copies the numbers written in them. Tested on 22.12.2026 on the two bar charts: right six times out of six.
Nothing is taken on trust: an image is read twice, both answers must be the same, the months must follow each other
and add up to the total written under the chart, the types must add up to 100 %. Otherwise the last good figures stay
and the source shows as failing (healthchecks.io after 48 h).

An image is read once, when it is new on the page (two calls, about twice a month). Without the AI model: figures kept.
"""
from __future__ import annotations

import base64
import datetime as dt
import html
import json
import os
import re

import ai
from common import FeedError, fetch

PAGE = "https://www.bacs.admin.ch/en/statistics-reporting-obligation"
SOURCE_ID = "ofcs-reports"
# .../statistik-meldepflicht-anzahl-2026-11-en.png (per month), .../Statistik-Meldepflicht-Angriffstyp-2025-en.png (types)
IMAGE_RE = re.compile(r"https://[\w.-]+/dam/[\w/.-]*statistik-meldepflicht-(anzahl|angriffstyp)-(\d{4})(?:-\d{2})?-[a-z]{2}\.png", re.I)
RULES = "Copy the numbers written in the image. Never estimate one from the drawing: null when it is not readable. Answer with JSON only: "
PROMPTS = {
    "anzahl": "The image is a bar chart: one bar per month of one year, its value written above it, the months below, "
              "and a total written under the chart. Leave out the months that have no bar.\n" + RULES
              + '{"months": [{"month": <1 to 12>, "value": <number> | null}, ...], "total": <number> | null}',
    "angriffstyp": "The image is a pie chart of the types of cyberattack reported in one year: each slice has its type "
                   "and its percentage written beside it.\n" + RULES
                   + '{"types": [{"type": "<as written>", "percent": <number> | null}, ...]}',
}


def ask(kind: str, image: bytes) -> dict:
    """One reading of an image by the main AI model (the fallback model reads no images)."""
    account, token = os.environ.get("CLOUDFLARE_ACCOUNT_ID"), os.environ.get("CF_AIG_TOKEN")
    if not account or not token:
        raise ai.AIError("not configured")
    url = ai.URL.format(account=account, gateway=os.environ.get("CF_AIG_GATEWAY") or ai.GATEWAY)
    data = ai.post(url, token, {"model": ai.UNIFIED_MODELS[0], "temperature": 0, "max_tokens": 6000, "messages": [
        {"role": "user", "content": [
            {"type": "text", "text": PROMPTS[kind]},
            {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(image).decode()}}]}]})
    found = re.search(r"\{.*\}", data["choices"][0]["message"].get("content") or "", re.S)
    if not found:
        raise ValueError("no JSON in the answer")
    return json.loads(found.group(0))


def whole(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def months_of(answer: dict) -> dict[int, int]:
    """{month: reports}, only if the months follow each other and add up to the total written under the chart."""
    rows = [(r["month"], r["value"]) for r in answer["months"] if r["value"] is not None]
    months = dict(rows)
    if not months or len(months) != len(rows) or not all(whole(v) and whole(m) and 1 <= m <= 12 for m, v in rows):
        raise ValueError("months not readable")
    if sorted(months) != list(range(min(months), max(months) + 1)) or sum(months.values()) != answer["total"]:
        raise ValueError("months do not add up to the total")
    return months


def types_of(answer: dict) -> list[dict]:
    """[{"name", "percent"}], the largest first, "other" and "unknown" last, only if they add up to 100 % (rounding aside)."""
    rows = [{"name": " ".join(str(r["type"]).split())[:30], "percent": r["percent"]} for r in answer["types"]]
    if len(rows) < 3 or not all(r["name"] and whole(r["percent"]) for r in rows):
        raise ValueError("types not readable")
    if abs(sum(r["percent"] for r in rows) - 100) > 3 or len({r["name"].lower() for r in rows}) != len(rows):
        raise ValueError("types do not add up to 100 %")
    return sorted(rows, key=lambda r: (r["name"].lower() in ("other", "unknown"), -r["percent"], r["name"].lower()))


def collect_mandatory(previous: dict | None, now: dt.datetime, fetcher=fetch, reader=ask) -> tuple[dict | None, dict]:
    """(figures, source status). At most one new image a run: a slow model never holds up the news."""
    health = {"id": SOURCE_ID, "name": "OFCS, mandatory reports", "kind": "statistics", "verified": True, "ok": False,
              "url": PAGE, "entries": 0, "kept": 0, "error": None}
    data = {"months": {}, "types": {}, "images": {}, "attribution": PAGE, **(previous or {})}
    try:
        page = html.unescape(fetcher(PAGE).decode("utf-8", "replace")).replace("\\u002F", "/").replace("\\/", "/")
        charts = {(m[1].lower(), m[2]): m[0] for m in reversed(list(IMAGE_RE.finditer(page)))}  # the first of a kind wins
        if not {kind for kind, _ in charts} >= set(PROMPTS):
            raise FeedError("charts not found on the page")
        # The newest year first, its months before its types.
        new = sorted((key for key, url in charts.items() if data["images"].get("-".join(key)) != url),
                     key=lambda key: (-int(key[1]), key[0] != "anzahl"))
        for kind, year in new[:1]:
            image = fetcher(charts[kind, year] + "?w=1024")
            check = months_of if kind == "anzahl" else types_of
            first, second = check(reader(kind, image)), check(reader(kind, image))
            if first != second:
                raise ValueError("two readings differ")
            if kind == "anzahl":
                kept = {k: v for k, v in data["months"].items() if not k.startswith(year)}
                data["months"] = dict(sorted({**kept, **{f"{year}-{m:02d}": n for m, n in first.items()}}.items()))
            else:
                data["types"] = {**data["types"], year: first}
            data["images"] = {**data["images"], f"{kind}-{year}": charts[kind, year]}
            health["entries"] = 1
    except (FeedError, ai.AIError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        health["error"] = str(exc)[:200] or type(exc).__name__
    health["ok"] = health["error"] is None
    return (data if data["months"] else None), health
