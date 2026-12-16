"""Draw the app icons: a radar over an Alpine ridge with a red ping (the favicon, detailed when large).

Run after changing the design:
    python3 tools/icons.py        (needs: pip install cairosvg)
Writes site/icon-32/48/64.png (small: the favicon, site/favicon.svg, as is), site/icon-192.png,
site/icon-512.png, site/icon-maskable-512.png (Android: content inside the safe circle) and
site/apple-touch-icon.png (large: the same with a fading sweep and an inner ring behind the ridge, and a ping ring).
Tried on 2026-12-16 and dropped: a Swiss map in dots (blurs at taskbar size), the Matterhorn
(too heavy); a red dot in the top right corner reads as a notification badge.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"

BG, BLUE, WHITE, RED, RIDGE = "#0A0E17", "#5AA2FF", "#EAF1FB", "#F0563A", "#1B3A66"
SMALL = (32, 48, 64)


def svg(content_scale: float = 1.0) -> str:
    """The large icon on a 160 x 160 full-bleed square (the phone or the OS rounds the corners):
    a radar over an Alpine ridge, the ping inside the rings (a dot in a corner reads as a badge)."""
    shift = 80 * (1 - content_scale)
    ridge = "M18 112 L42 92 L52 99 L70 72 L79 84 L86 76 L100 98 L112 88 L142 112"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 160 160">'
            f'<defs><linearGradient id="sweep" x1="0" y1="1" x2="1" y2="0">'
            f'<stop offset="0" stop-color="{BLUE}" stop-opacity="0"/>'
            f'<stop offset="1" stop-color="{BLUE}" stop-opacity=".55"/></linearGradient>'
            f'<clipPath id="radar"><circle cx="80" cy="80" r="58"/></clipPath></defs>'
            f'<rect width="160" height="160" fill="{BG}"/>'
            f'<g transform="translate({shift:.1f} {shift:.1f}) scale({content_scale})">'
            # Back to front: sweep and inner ring in the sky, the ridge in front of them, then the rim and the ping.
            f'<g clip-path="url(#radar)">'
            f'<path d="M80 80 L80 22 A58 58 0 0 1 135 62 Z" fill="url(#sweep)"/>'
            f'<circle cx="80" cy="80" r="36" fill="none" stroke="{BLUE}" stroke-width="3" opacity=".45"/>'
            f'<path d="{ridge} L142 140 L18 140 Z" fill="{RIDGE}"/>'
            f'<path d="{ridge}" fill="none" stroke="{BLUE}" stroke-width="3.5" stroke-linejoin="round"/></g>'
            f'<circle cx="80" cy="80" r="58" fill="none" stroke="{BLUE}" stroke-width="4" opacity=".6"/>'
            f'<circle cx="58" cy="56" r="15" fill="none" stroke="{RED}" stroke-width="3" opacity=".5"/>'
            f'<circle cx="58" cy="56" r="8.5" fill="{RED}"/></g></svg>\n')


def main() -> None:
    import cairosvg
    for name, size, source in (("icon-192.png", 192, svg()), ("icon-512.png", 512, svg()),
                               ("icon-maskable-512.png", 512, svg(content_scale=0.8)),
                               ("apple-touch-icon.png", 180, svg())):
        cairosvg.svg2png(bytestring=source.encode(), write_to=str(SITE / name), output_width=size, output_height=size)
        print("wrote", name)
    # The mark on the page, beside the title: the large icon without its tile, on transparent.
    (SITE / "mark.svg").write_text(svg().replace(f'<rect width="160" height="160" fill="{BG}"/>', ""), encoding="utf-8")
    print("wrote mark.svg")
    radar = (SITE / "favicon.svg").read_bytes()
    for size in SMALL:
        cairosvg.svg2png(bytestring=radar, write_to=str(SITE / f"icon-{size}.png"), output_width=size, output_height=size)
        print(f"wrote icon-{size}.png")


if __name__ == "__main__":
    main()
