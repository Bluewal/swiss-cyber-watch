"""Page check: the figures the page shows agree with each other, for 7, 30 and 90 days.

Opens the dashboard (site/ with the data in site/data) in a headless Chromium and checks, per period:
  - each tile's number is the collector's figure (stats.json, periods) or the same claims count;
  - each tile's bars add up to its number (stories: to the "from N articles" under it);
  - the "Stories per day" chart adds up to the incidents figure and to the stories begun in the period;
  - the web-attacks tile shows the same rank as the sentence under the Radar chart.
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
  const since = dataTime() - state.days * 86400e3, starts = storyStarts((i) => i.swiss);
  let begun = 0;
  for (const c of clusters(inPeriod(ITEMS).filter((i) => i.swiss))) if (starts.get(c.items[0].cluster) >= since) begun++;
  const meta = tile("k-sto") ? tile("k-sto").querySelector(".k-meta").textContent : "";
  return {
    F, claims: claimsInPeriod(), begun,
    inc: num("k-inc"), incSum: sum("k-inc"), rw: num("k-rw"), rwSum: sum("k-rw"),
    sto: num("k-sto"), stoSum: sum("k-sto"), stoArticles: (meta.match(/from (\d+) articles/) || [])[1],
    web: num("k-web"), radarText: document.getElementById("radar-sum").textContent,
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
            page.click(f'.periods button[data-days="{days}"]')
            page.wait_for_timeout(1500)
            r = page.evaluate(PER_PERIOD)
            F, d = r["F"], f"{days}d"
            check(f"{d} incidents tile", r["inc"] == str(F.get("incidents")) == str(r["incSum"]),
                  f"tile {r['inc']}, figure {F.get('incidents')}, bars {r['incSum']}")
            if r["rw"] is not None:
                check(f"{d} ransomware tile", r["rw"] == str(r["claims"]) == str(r["rwSum"]),
                      f"tile {r['rw']}, claims {r['claims']}, bars {r['rwSum']}")
            check(f"{d} stories tile", r["sto"] == str(F.get("stories")) and str(r["stoSum"]) == r["stoArticles"],
                  f"tile {r['sto']}, figure {F.get('stories')}, bars {r['stoSum']}, articles {r['stoArticles']}")
            check(f"{d} stories chart", r["chartInc"] == F.get("incidents") and r["chartInc"] + r["chartOther"] == r["begun"],
                  f"incidents {r['chartInc']} (figure {F.get('incidents')}), stories {r['chartInc'] + r['chartOther']} (begun {r['begun']})")
            if r["web"] is not None:
                m = re.search(r"(?:Usually the|Typically) (\d+(?:st|nd|rd|th))", r["radarText"])
                check(f"{d} web attacks tile", bool(m) and m.group(1) == r["web"],
                      f"tile {r['web']}, Radar panel {m.group(1) if m else 'no rank'}")
        check("page errors", not errors, "; ".join(errors) or "none")
        browser.close()
    server.shutdown()
    return 1 if looks else 0


if __name__ == "__main__":
    sys.exit(main())
