"""Draw the logo and the app icons: a mountain made of dots, and one of them lights up, like an incident on the map.

Run after changing the design:
    python3 tools/icons.py        (needs: pip install cairosvg)
Writes site/favicon.svg and site/icon-32/48/64.png (small: the ridge and the light alone, the dots blur there),
site/logo.svg (the top bar: fewer dots, larger, straight on the page), site/mark.svg (the whole logo in a disc, for the pages), site/icon-192.png, site/icon-512.png and
site/apple-touch-icon.png (the whole logo, full bleed: the phone rounds the corners) and site/icon-maskable-512.png
(Android: content inside the safe circle).
The dots sit on a lattice whose diagonals are the slopes. Tried on 2027-01-01 and dropped: the light on the summit
(a volcano), in the sky (a sunset), its heat on the dots around it (a volcano again), a ring around it all (the
phone and X already cut a shape), the ridge as a monitored signal (a heartbeat), a viewfinder (a camera),
a radar behind the mountain (too much, or a beam of light when kept soft). The ring around the light is what stays of the radar.
"""
import math
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent / "site"
BLUE, LIT = "#5AA2FF", "#FF6A3D"
DX, DY = 22, 27  # half a column and a row: every other node, so the slopes run along the dots
PEAK, SECOND = (220, 122), (220 + 7 * DX, 122 + 3 * DY)
LIGHT = (PEAK[0], PEAK[1] + 6 * DY)
LIGHT_MEDIUM = (PEAK[0], PEAK[1] + 4 * 48)
BACK = '<rect width="512" height="512" fill="url(#b)"/>'


def mix(a: str, b: str, t: float) -> str:
    t = max(0, min(1, t))
    pair = ((int(a[i:i + 2], 16), int(b[i:i + 2], 16)) for i in (1, 3, 5))
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in pair)


def ridge(foot: float = 0) -> str:
    """The two peaks, drawn well past the edges so that a smaller icon still runs off them, or down to a foot."""
    slope, far = DY / DX, 300
    dip = (PEAK[0] + SECOND[0]) / 2 + (SECOND[1] - PEAK[1]) / slope / 2
    left = PEAK[0] - (foot - PEAK[1]) / slope if foot else -far
    right = SECOND[0] + (foot - SECOND[1]) / slope if foot else 512 + far
    points = ((left, PEAK[1] + (PEAK[0] - left) * slope), PEAK, (dip, PEAK[1] + (dip - PEAK[0]) * slope), SECOND,
              (right, SECOND[1] + (right - SECOND[0]) * slope))
    return " ".join(f"{x:.1f},{y:.1f}" for x, y in points)


def dots() -> str:
    out = []
    for row in range(2, 15):
        y = PEAK[1] + row * DY
        for col in range(-20, 24):
            x = PEAK[0] + col * DX
            inside = max(y - py - abs(x - px) * DY / DX for px, py in (PEAK, SECOND)) >= 2 * DY - .5
            away = math.dist((x, y), LIGHT)
            if (row + col) % 2 or not inside or away < 46 or math.dist((x, y), (256, 256)) > 226:
                continue
            colour = mix("#3F78D0", "#1E3E78", (y - 250) / 190)
            out.append(f'<circle cx="{x}" cy="{y}" r="{10.2 * (1 - .3 * max(0, (y - 300) / 170)):.1f}" fill="{colour}"/>')
    return "".join(out)


def dots_medium() -> str:
    """The same mountain on a lattice nearly twice as wide, for 36 pixels; the dots narrow to a round foot."""
    out = []
    for row in range(2, 8):
        y = PEAK[1] + row * 48
        for col in range(-8, 9):
            x, away = PEAK[0] + col * 39, math.dist((PEAK[0] + col * 39, y), LIGHT_MEDIUM)
            inside = max(y - py - abs(x - px) * DY / DX for px, py in (PEAK, SECOND)) >= 62
            if (row + col) % 2 or not inside or away < 64 or math.dist((x, y), (282, 278)) > 220:
                continue
            colour = mix("#4A86E0", "#28509A", (y - 250) / 220)
            out.append(f'<circle cx="{x}" cy="{y}" r="{19 * (1 - .16 * max(0, (y - 330) / 130)):.1f}" fill="{colour}"/>')
    return "".join(out)


def svg(size: str = "large", shape: str = "", scale: float = 1.0) -> str:
    """The logo on 512 x 512. Small: no dots, a thicker ridge, a larger light. Medium: fewer dots, short slopes, no background.
    Shape: the clip, when nothing rounds it."""
    bare = size == "medium"
    (x, y), light, line, glow, reach, grid = {
        "small": ((226, 300), 50, 40, 150, 330, ""),
        "medium": (LIGHT_MEDIUM, 27, 30, 125, 270, dots_medium()),
        "large": (LIGHT, 23, 23, 105, 270, dots())}[size]
    around, width = {"small": (0, 0), "medium": (46, 10), "large": (37, 6.5)}[size]  # a tab is too small for the ring
    ring = f'<circle cx="{x}" cy="{y}" r="{around}" fill="none" stroke="#FF8A5E" stroke-width="{width}"/>' if around else ""
    shift = 256 * (1 - scale)
    clip = f'<clipPath id="c">{shape}</clipPath>' if shape else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{"34 98 484 414" if bare else "0 0 512 512"}"><defs>{clip}'
            f'<radialGradient id="b" cx=".42" cy=".36" r=".8"><stop offset="0" stop-color="#1A2848"/>'
            f'<stop offset="1" stop-color="#0B1222"/></radialGradient>'
            f'<radialGradient id="g"><stop offset="0" stop-color="{LIT}" stop-opacity=".7"/>'
            f'<stop offset=".38" stop-color="{LIT}" stop-opacity=".43"/><stop offset=".7" stop-color="{LIT}" stop-opacity=".11"/>'
            f'<stop offset="1" stop-color="{LIT}" stop-opacity="0"/></radialGradient>'
            f'<radialGradient id="k"><stop offset="0" stop-color="#FFF6F0"/><stop offset=".35" stop-color="#FFDCCB"/>'
            f'<stop offset=".72" stop-color="#FF9F7C"/><stop offset="1" stop-color="#FF7049"/></radialGradient>'
            f'<radialGradient id="l" gradientUnits="userSpaceOnUse" cx="{x}" cy="{y}" r="{reach}">'
            f'<stop offset="0" stop-color="#A9CCFF"/><stop offset=".4" stop-color="#7DB5FF"/>'
            f'<stop offset=".72" stop-color="{BLUE}"/></radialGradient></defs>'
            f'<g{" clip-path=" + chr(34) + "url(#c)" + chr(34) if shape else ""}>{"" if bare else BACK}'
            f'<g transform="translate({shift:.1f} {shift:.1f}) scale({scale})"><circle cx="{x}" cy="{y}" r="{glow}" fill="url(#g)"/>'
            f'<polyline points="{ridge(324 if bare else 0)}" fill="none" stroke="url(#l)" stroke-width="{line}" stroke-linejoin="round" stroke-linecap="round"/>'
            f'{grid}{ring}<circle cx="{x}" cy="{y}" r="{light}" fill="url(#k)"/></g></g></svg>\n')


def main() -> None:
    import cairosvg
    rounded = '<rect width="512" height="512" rx="112"/>'
    tile = svg("small", rounded)
    (SITE / "favicon.svg").write_text(tile, encoding="utf-8")
    (SITE / "logo.svg").write_text(svg("medium"), encoding="utf-8")
    (SITE / "mark.svg").write_text(svg(shape='<circle cx="256" cy="256" r="256"/>'), encoding="utf-8")
    for name, size, source in (("icon-32.png", 32, tile), ("icon-48.png", 48, tile), ("icon-64.png", 64, tile),
                               ("icon-192.png", 192, svg()), ("icon-512.png", 512, svg()),
                               ("icon-maskable-512.png", 512, svg(scale=.8)), ("apple-touch-icon.png", 180, svg())):
        cairosvg.svg2png(bytestring=source.encode(), write_to=str(SITE / name), output_width=size, output_height=size)
        print("wrote", name)


if __name__ == "__main__":
    main()
