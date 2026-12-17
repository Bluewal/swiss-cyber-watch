"""What the ransomware.live PRO API offers for Switzerland: structure only, never a victim's name.

Changes nothing. Run by .github/workflows/ai-eval.yml with test=ransomware-pro (manual only).
The run log of this public repository is public: the report lists endpoints, HTTP status, field names,
how often each field is filled, and the values of fields that name no victim (group, sector, country,
dates as months, geolocation precision). Values of any other field are never printed.

Env: RANSOMWARE_LIVE_TOKEN, REPORT_MD.
"""
import json
import os
import sys
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

BASE = "https://api-pro.ransomware.live"
SAFE = {"group", "group_name", "activity", "sector", "country", "country_code", "infostealer", "type",
        "attack_type", "status", "source", "precision", "geo_precision", "region", "canton", "state"}
CANDIDATES = ["/validate", "/openapi.json", "/swagger.json", "/apispec_1.json", "/stats", "/countries",
              "/victims/?country=CH", "/victims?country=CH", "/countryvictims/CH", "/victims/country/CH",
              "/victims/recent?country=CH", "/press/recent", "/press/country/CH", "/groups", "/sectors",
              "/listcountries", "/countrystats/CH", "/negotiations"]


def get(path: str, token: str):
    request = urllib.request.Request(BASE + path, headers={
        "X-API-KEY": token, "Accept": "application/json",
        "User-Agent": "swiss-cyber-watch/1.0 (+https://swisscyberwat.ch)"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status, json.loads(response.read(20_000_000) or b"null")
    except urllib.error.HTTPError as exc:
        return exc.code, None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        return type(exc).__name__, None


def records(data):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("victims", "data", "results", "items", "press", "groups"):
            if isinstance(data.get(key), list):
                return data[key]
    return None


def describe(data, depth=0) -> list[str]:
    out = []
    rows = records(data)
    if rows is None:
        if isinstance(data, dict):
            out.append(f"object with keys: {', '.join(list(data)[:40])}")
        return out
    dicts = [r for r in rows if isinstance(r, dict)]
    out.append(f"{len(rows)} records")
    fields = Counter(k for r in dicts for k, v in r.items() if v not in (None, "", [], {}))
    for field, n in fields.most_common():
        line = f"- `{field}`: filled in {n}/{len(dicts)}"
        values = [r.get(field) for r in dicts if r.get(field) not in (None, "", [], {})]
        if field.lower() in SAFE and all(isinstance(v, (str, int, float, bool)) for v in values):
            line += " · " + ", ".join(f"{v} ({c})" for v, c in Counter(map(str, values)).most_common(12))
        elif values and isinstance(values[0], dict):
            line += " · object with keys " + ", ".join(sorted({k for v in values if isinstance(v, dict) for k in v})[:20])
        elif values:
            line += f" · {type(values[0]).__name__}"
        out.append(line)
    return out


def main() -> int:
    token = os.environ.get("RANSOMWARE_LIVE_TOKEN", "").strip()
    md = ["# ransomware.live PRO API: what it offers (structure only, no victim names)\n"]
    if not token:
        md.append("RANSOMWARE_LIVE_TOKEN missing.")
    else:
        for path in CANDIDATES:
            status, data = get(path, token)
            md.append(f"\n## `{path}`: {status}\n")
            if data is None:
                continue
            if path.endswith(("openapi.json", "swagger.json", "apispec_1.json")) and isinstance(data, dict):
                md += [f"- {p}" for p in sorted(data.get("paths", {}))] or ["- (no paths)"]
                continue
            if path == "/validate":
                md.append("token accepted" if status == 200 else "token refused")
                continue
            md += describe(data)
    report = "\n".join(md) + "\n"
    print(report)
    Path(os.environ["REPORT_MD"]).write_text(report, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
