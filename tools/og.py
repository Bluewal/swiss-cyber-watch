"""Builds site/og.png (1200x630), the picture shown when a link to the site is shared: the name and the map, drawn by
the site itself. No figure and no place name, so nothing goes stale. pip install playwright pillow, then python3 tools/og.py."""
import functools
import http.server
import io
import os
import threading
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

SITE = Path(__file__).resolve().parent.parent / "site"
CSS = """
body { width: 1200px; height: 630px; overflow: hidden; }
#og { position: fixed; inset: 0; z-index: 999; overflow: hidden; background:
  radial-gradient(760px 520px at 70% 44%, color-mix(in srgb, var(--blue-deep) 22%, transparent), transparent 72%), var(--bg); }
#og .map { position: absolute; left: 352px; top: 52px; width: 836px; height: 522px; aspect-ratio: auto; }
#og .map text, #og .map .scan, #og .map .echo { display: none; }
#og .l { position: absolute; left: 72px; top: 0; bottom: 0; display: flex; flex-direction: column; justify-content: center; padding-bottom: 46px; }
#og img { width: 92px; height: 92px; }
#og h1 { margin: 20px 0 0; font: 700 72px/1.02 var(--display); letter-spacing: -.045em; color: var(--fg-strong); }
#og p { margin: 20px 0 0; font: 26px/1.4 var(--read); color: var(--fg); text-shadow: 0 0 14px var(--bg), 0 0 6px var(--bg); }
#og .u { position: absolute; left: 72px; bottom: 44px; font: 500 22px/1 var(--mono); color: var(--blue); }
"""
JS = """() => {
  const og = document.createElement("div"); og.id = "og";
  og.innerHTML = '<div class="l"><img src="mark.svg" alt=""><h1>Swiss<br>Cyber<br>Watch</h1><p>Cyberattacks<br>in Switzerland:<br>who, where, when.</p></div><span class="u">swisscyberwat.ch</span>';
  og.prepend(document.getElementById("map")); document.body.append(og);
}"""


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def main() -> None:
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=SITE))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROME") or None, args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 1200, "height": 630}, reduced_motion="reduce")
        page.goto(f"http://127.0.0.1:{server.server_port}/")
        page.wait_for_selector(".map .city")
        page.locator('.board .pick button[data-days="30"]').click()
        page.add_style_tag(content=CSS)
        page.evaluate(JS)
        page.wait_for_timeout(800)
        shot = Image.open(io.BytesIO(page.screenshot())).convert("RGB")
    # 256 colours: a fifth of the weight, and the messengers that skip a heavy picture show it.
    shot.quantize(256, method=Image.Quantize.MEDIANCUT).save(SITE / "og.png", optimize=True)


if __name__ == "__main__":
    main()
