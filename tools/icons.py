"""Draw the app icons: Switzerland in dots (the outline of the dashboard map) with a red ping.

Run after changing the design or the outline in site/data/places.json:
    python3 tools/icons.py        (needs: pip install cairosvg)
Writes site/icon-192.png, site/icon-512.png,
site/icon-maskable-512.png (Android: content inside the safe circle) and site/apple-touch-icon.png.
Small sizes (icon-32/48/64.png, for the taskbar and shortcuts) are the radar of site/favicon.svg,
which stays sharp where the dots blur; the favicon itself is not drawn here.
"""
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"

BG, BLUE, RED = "#0A0E17", "#5AA2FF", "#F0563A"
BERN = (7.45, 46.95)   # where the ping sits
SMALL = (32, 48, 64)   # drawn from the radar favicon


def dots(step: float, radius: float, width: float = 124, size: float = 160) -> tuple[str, tuple[float, float]]:
    """Dot grid inside Switzerland, centred in a size x size square; also returns the ping position."""
    outline = json.loads((SITE / "data" / "places.json").read_text(encoding="utf-8"))["outline"]
    k = math.cos(math.radians(46.8))                    # same equirectangular squeeze as the map
    pts = [(lon * k, lat) for lon, lat in outline]
    minx, maxx = min(p[0] for p in pts), max(p[0] for p in pts)
    miny, maxy = min(p[1] for p in pts), max(p[1] for p in pts)
    scale = width / (maxx - minx)
    height = (maxy - miny) * scale
    ox, oy = (size - width) / 2, (size - height) / 2 + 4

    def inside(x: float, y: float) -> bool:
        hit = False
        for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                hit = not hit
        return hit

    out = []
    y = oy + step / 2
    while y < oy + height:
        x = ox + step / 2
        while x < ox + width:
            if inside((x - ox) / scale + minx, maxy - (y - oy) / scale):
                out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius}"/>')
            x += step
        y += step
    ping = ((BERN[0] * k - minx) * scale + ox, (maxy - BERN[1]) * scale + oy)
    return "".join(out), ping


def svg(rounded: bool = True, content_scale: float = 1.0) -> str:
    """The icon on a 160 x 160 canvas. rounded=False: full-bleed square (the phone rounds it)."""
    grid, (px, py) = dots(8.5, 2.6)
    shift = 80 * (1 - content_scale)
    rx = ' rx="36"' if rounded else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 160 160">'
            f'<rect width="160" height="160"{rx} fill="{BG}"/>'
            f'<g transform="translate({shift:.1f} {shift:.1f}) scale({content_scale})">'
            f'<g fill="{BLUE}" opacity=".7">{grid}</g>'
            f'<circle cx="{px:.1f}" cy="{py:.1f}" r="16" fill="none" stroke="{RED}" stroke-width="3.5" opacity=".6"/>'
            f'<circle cx="{px:.1f}" cy="{py:.1f}" r="9" fill="{RED}"/></g></svg>\n')


def main() -> None:
    import cairosvg
    square = svg(rounded=False)
    for name, size, source in (("icon-192.png", 192, square), ("icon-512.png", 512, square),
                               ("icon-maskable-512.png", 512, svg(rounded=False, content_scale=0.86)),
                               ("apple-touch-icon.png", 180, square)):
        cairosvg.svg2png(bytestring=source.encode(), write_to=str(SITE / name), output_width=size, output_height=size)
        print("wrote", name)
    # Small sizes (taskbar, shortcuts): the radar of the favicon, which stays sharp where dots blur.
    radar = (SITE / "favicon.svg").read_bytes()
    for size in SMALL:
        cairosvg.svg2png(bytestring=radar, write_to=str(SITE / f"icon-{size}.png"), output_width=size, output_height=size)
        print(f"wrote icon-{size}.png")


if __name__ == "__main__":
    main()
