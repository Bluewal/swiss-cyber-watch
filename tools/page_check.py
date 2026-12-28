"""Page check: the figures the page shows agree with each other; the log, for 7, 30 and 90 days.

Opens the dashboard (site/ with the data in site/data) in a headless Chromium and checks, per period:
  - each tile's number is the collector's figure (stats.json, periods) or the same claims count;
  - the bars of the incidents and ransomware tiles add up to their number;
  - the mandatory reports: the tile, the panel and the last bar show the same month and number;
  - the "Stories per day" chart adds up to the incidents and the stories begun since the collection started;
  - the web-attacks tile shows the same rank as the line above the Radar chart.
Read-only. Needs Playwright with Chromium (pip install playwright; python -m playwright install chromium).

    python3 tools/page_check.py
Prints one line per check, OK or LOOK, and exits 1 if any is LOOK.
"""
import functools
import http.server
import re
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

SITE = Path(__file__).resolve().parent.parent / "site"

PER_PERIOD = r"""() => {
  const F = figures() || {}, tile = (id) => document.getElementById(id);
  const num = (id) => tile(id) ? tile(id).querySelector(".num").textContent.trim() : null;
  const sum = (id) => { const s = tile(id) && tile(id).querySelector(".spark svg"); return s ? Number(s.dataset.sum) : null; };
  const tips = [...document.querySelectorAll("#daily-chart rect.bar title")].map((t) => t.textContent);
  const count = (re) => tips.reduce((a, t) => { const m = t.match(re); return a + (m ? Number(m[1]) : 0); }, 0);
  const since = Math.max(dataTime() - 90 * 86400e3, coverageStart() || 0), starts = storyStarts((i) => i.swiss);
  let begun = 0;
  for (const c of clusters(ITEMS.filter((i) => i.swiss))) if (starts.get(c.items[0].cluster) >= since) begun++;
  const incSince = Object.values(figures(90).incident_started).filter((t) => Date.parse(t) >= since).length;
  const follow = document.querySelector("#incidents .inc-count");
  return {
    F, F7: figures(7), claims: claimsInPeriod(), begun, incSince, stories: F.incident_stories.length,
    listed: (() => { state.incOpen = true; renderIncidents(inPeriod(ITEMS)); const n = new Set([...document.querySelectorAll("#incidents .inc-row, #incidents .inc-upd")].map((r) => r.dataset.ids)).size; state.incOpen = false; renderIncidents(inPeriod(ITEMS)); return n; })(),
    follow: follow ? follow.textContent : "", map: document.querySelector(".map-panel .per.on").textContent,
    inc: num("k-inc"), incSum: sum("k-inc"), rw: tile("k-rw") ? tile("k-rw").querySelector(".num .v").textContent.trim() : null, rwSum: sum("k-rw"),
    rep: num("k-ofcs"), repHead: document.getElementById("reports-head").textContent,
    repBar: [...document.querySelectorAll("#reports-chart rect.bar")].sort((a, b) => a.getBBox().x - b.getBBox().x).pop().textContent,  // a lit bar is drawn first
    fit: ["reports-chart", "daily-chart", "rw-chart", "radar-chart"].filter((id) => {
      const box = document.getElementById(id), drawn = box.querySelector("svg");
      return drawn && Math.abs(drawn.viewBox.baseVal.height - box.clientHeight) > 2;
    }),
    web: num("k-web"), radarText: document.getElementById("radar-head").textContent,
    chartInc: count(/: (\d+) incidents?$/), chartOther: count(/: (\d+) other stor/),
  };
}"""


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def serve():
    handler = functools.partial(Quiet, directory=str(SITE))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def main() -> int:
    server = serve()
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    looks = 0

    def check(label, ok, detail):
        nonlocal looks
        looks += not ok
        print(f"{'OK  ' if ok else 'LOOK'} {label}: {detail}")

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url)
        page.wait_for_timeout(3000)
        for days in (7, 30, 90):
            page.evaluate(f"document.querySelector('.periods button[data-days=\"{days}\"]').click()")  # 90d: hidden until February
            page.evaluate("document.querySelector('#radar-pick button[data-span=\"30\"]').click()")  # the period of the tile
            page.wait_for_timeout(1500)
            r = page.evaluate(PER_PERIOD)
            F, d = r["F"], f"{days}d"
            check(f"{d} incidents tile", r["inc"] == str(r["F7"]["incidents"]) == str(r["incSum"]),
                  f"tile {r['inc']}, 7-day figure {r['F7']['incidents']}, bars {r['incSum']}")
            check(f"{d} incident log", r["listed"] >= r["stories"] and (not r["follow"] or r["follow"].startswith(str(F["incidents"]))) and r["map"] == d,
                  f"listed {r['listed']}, stories {r['stories']}, line {r['follow']!r}, map {r['map']}")
            if r["rw"] is not None:
                check(f"{d} ransomware tile", r["rw"] == str(r["claims"]) == str(r["rwSum"]),
                      f"tile {r['rw']}, claims {r['claims']}, bars {r['rwSum']}")
            if r["rep"] is not None:
                check(f"{d} mandatory reports", r["repHead"].startswith(r["rep"]) and f": {r['rep']} reports" in r["repBar"],
                      f"tile {r['rep']}, panel {r['repHead']!r}, last bar {r['repBar']!r}")
            check(f"{d} stories chart", r["chartInc"] == r["incSince"] and r["chartInc"] + r["chartOther"] == r["begun"],
                  f"incidents {r['chartInc']} (begun since the start {r['incSince']}), stories {r['chartInc'] + r['chartOther']} (begun {r['begun']})")
            if r["web"] is not None:
                m = re.search(r"^(\d+(?:st|nd|rd|th))", r["radarText"])
                check(f"{d} web attacks tile", bool(m) and m.group(1) == r["web"],
                      f"tile {r['web']}, Radar panel {m.group(1) if m else 'no rank'}")
        check("charts fill their panel", not r["fit"], ", ".join(r["fit"]) or "all")
        check("page errors", not errors, "; ".join(errors) or "none")
        browser.close()
    server.shutdown()
    return 1 if looks else 0


if __name__ == "__main__":
    sys.exit(main())
