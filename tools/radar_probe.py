"""Probe: what Cloudflare Radar can say about web attacks on Switzerland, beyond its share of the world.

The site shows Switzerland's daily share of the web attacks that Cloudflare mitigates (from the daily
ranking of target countries). A share falls when other countries are hit harder, even if nothing changed
for Switzerland. This asks Radar for views of Switzerland alone and checks that the target filter is
really applied: the same request with direction=ORIGIN must give a different answer, or the parameter
is ignored.

Changes nothing. Run by .github/workflows/ai-eval.yml with test=radar (manual only). About 15 requests.

Env: RADAR_API_TOKEN, REPORT_MD, REPORT_JSON.
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.cloudflare.com/client/v4/radar/attacks/"
UA = "swiss-cyber-watch-collector"


def get(path: str, **params):
    url = API + path + "?" + urllib.parse.urlencode({"format": "json", **params})
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json",
                                               "Authorization": f"Bearer {os.environ['RADAR_API_TOKEN']}"})
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as exc:
        try:
            body = json.loads(exc.read())
        except ValueError:
            body = {}
        return exc.code, body
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        return 0, {"error": type(exc).__name__}


def series(body: dict) -> list:
    result = body.get("result") or {}
    serie = result.get("serie_0") or {}
    return [float(v) for v in serie.get("values") or serie.get("value") or []]


def top(body: dict, n: int = 8) -> list:
    rows = (body.get("result") or {}).get("top_0") or []
    keys = ("originCountryName", "targetCountryName", "name", "industry", "vertical")
    out = []
    for row in rows[:n]:
        label = next((row[k] for k in keys if row.get(k)), "?")
        out.append(f"{label} {row.get('value')}")
    return out


def summary(body: dict) -> dict:
    return (body.get("result") or {}).get("summary_0") or {}


def errors(body: dict) -> str:
    errs = body.get("errors") or []
    return "; ".join(str(e.get("message", e))[:120] for e in errs) if errs else ""


def main() -> None:
    lines = ["# Cloudflare Radar: views of Switzerland", ""]
    data = {}

    def note(title: str, status: int, body: dict, shown) -> None:
        data[title] = {"status": status, "shown": shown, "meta": (body.get("result") or {}).get("meta")}
        lines.append(f"## {title}\nHTTP {status} {errors(body)}\n")
        lines.append(f"```\n{json.dumps(shown, ensure_ascii=False)[:6000]}\n```\n")

    common = {"dateRange": "91d", "aggInterval": "1d"}
    # 1. Volume of web attacks on Switzerland alone (0 to 100 over the period), target vs origin.
    vol = {}
    for direction in ("TARGET", "ORIGIN"):
        status, body = get("layer7/timeseries", location="CH", direction=direction,
                           normalization="MIN0_MAX", **common)
        vol[direction] = series(body)
        note(f"L7 volume, location=CH, direction={direction} (MIN0_MAX)", status, body,
             {"days": len(vol[direction]), "last14": vol[direction][-14:]})
    same = vol["TARGET"] == vol["ORIGIN"]
    lines.append(f"**Target and origin series identical: {same}** "
                 f"({'the direction parameter looks ignored' if same else 'the target filter works'})\n")

    # 2. Change against the previous period, Switzerland as target.
    status, body = get("layer7/timeseries", location="CH", direction="TARGET",
                       normalization="PERCENTAGE_CHANGE", **common)
    note("L7 volume change, CH target (PERCENTAGE_CHANGE)", status, body, {"last14": series(body)[-14:]})

    # 3. Where the attacks on Switzerland come from (glossary: origin graph of the selected location).
    for name, path in (("Origins of attacks on CH", "layer7/top/locations/origin"),
                       ("Targets of attacks from CH", "layer7/top/locations/target")):
        status, body = get(path, location="CH", dateRange="28d", limit=8)
        note(name, status, body, top(body))

    # 4. How they are mitigated, and against which industries, CH as target.
    for dim in ("MITIGATION_PRODUCT", "INDUSTRY", "VERTICAL", "HTTP_METHOD"):
        status, body = get(f"layer7/summary/{dim}", location="CH", direction="TARGET", dateRange="28d")
        note(f"L7 summary by {dim}, CH target", status, body, summary(body))

    # 5. Network-layer (DDoS) attacks on Switzerland, target vs origin.
    l3 = {}
    for direction in ("TARGET", "ORIGIN"):
        status, body = get("layer3/timeseries", location="CH", direction=direction,
                           normalization="MIN0_MAX", **common)
        l3[direction] = series(body)
        note(f"L3 volume, location=CH, direction={direction}", status, body,
             {"days": len(l3[direction]), "last14": l3[direction][-14:]})
    lines.append(f"**L3 target and origin identical: {l3['TARGET'] == l3['ORIGIN']}**\n")

    # 6. Share of all HTTP traffic to Swiss sites that is mitigated (if Radar offers it).
    status, body = get("layer7/timeseries", location="CH", direction="TARGET",
                       normalization="PERCENTAGE", **common)
    note("L7, CH target (PERCENTAGE)", status, body, {"last14": series(body)[-14:]})

    # 7. World volume (no location: no ambiguity). MIN0_MAX keeps 0 at 0, so values stay proportional:
    # Switzerland's share x world volume = an index of attacks on Switzerland alone.
    status, body = get("layer7/timeseries", normalization="MIN0_MAX", **common)
    world = (body.get("result") or {}).get("serie_0") or {}
    note("L7 world volume (MIN0_MAX)", status, body,
         {"timestamps": world.get("timestamps"), "values": world.get("values")})

    # 8. Do the summaries apply direction? Same request with ORIGIN, and with no direction.
    for direction in ("ORIGIN", None):
        extra = {"direction": direction} if direction else {}
        status, body = get("layer7/summary/INDUSTRY", location="CH", dateRange="28d", **extra)
        note(f"L7 summary by INDUSTRY, CH, direction={direction}", status, body, summary(body))

    report = "\n".join(lines)
    print(report)
    with open(os.environ.get("REPORT_MD", "report.md"), "w") as f:
        f.write(report)
    with open(os.environ.get("REPORT_JSON", "answers.json"), "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
