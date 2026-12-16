"""Draw the app icons: a radar with a red ping (the browser-tab favicon, detailed for large sizes).

Run after changing the design:
    python3 tools/icons.py        (needs: pip install cairosvg)
Writes site/icon-32/48/64.png (small: the favicon, site/favicon.svg, as is), site/icon-192.png,
site/icon-512.png, site/icon-maskable-512.png (Android: content inside the safe circle) and
site/apple-touch-icon.png (large: the same radar with a reticle, a fading sweep and a ping ring).
A Swiss map in dots was tried on 2026-12-16 and dropped: it blurs at taskbar size.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"

BG, BLUE, WHITE, RED = "#0A0E17", "#5AA2FF", "#EAF1FB", "#F0563A"
SMALL = (32, 48, 64)


def svg(content_scale: float = 1.0) -> str:
    """The large icon on a 160 x 160 full-bleed square (the phone or the OS rounds the corners)."""
    shift = 80 * (1 - content_scale)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 160 160">'
            f'<defs><linearGradient id="sweep" x1="0" y1="1" x2="1" y2="0">'
            f'<stop offset="0" stop-color="{BLUE}" stop-opacity="0"/>'
            f'<stop offset="1" stop-color="{BLUE}" stop-opacity=".55"/></linearGradient></defs>'
            f'<rect width="160" height="160" fill="{BG}"/>'
            f'<g transform="translate({shift:.1f} {shift:.1f}) scale({content_scale})">'
            f'<g stroke="{BLUE}" stroke-width="2" opacity=".35">'
            f'<line x1="22" y1="80" x2="138" y2="80"/><line x1="80" y1="22" x2="80" y2="138"/></g>'
            f'<circle cx="80" cy="80" r="58" fill="none" stroke="{BLUE}" stroke-width="4" opacity=".5"/>'
            f'<circle cx="80" cy="80" r="36" fill="none" stroke="{BLUE}" stroke-width="4" opacity=".8"/>'
            f'<path d="M80 80 L80 22 A58 58 0 0 1 135 62 Z" fill="url(#sweep)"/>'
            f'<circle cx="80" cy="80" r="7" fill="{WHITE}"/>'
            f'<circle cx="112" cy="50" r="19" fill="none" stroke="{RED}" stroke-width="3" opacity=".5"/>'
            f'<circle cx="112" cy="50" r="10" fill="{RED}"/></g></svg>\n')


def main() -> None:
    import cairosvg
    for name, size, source in (("icon-192.png", 192, svg()), ("icon-512.png", 512, svg()),
                               ("icon-maskable-512.png", 512, svg(content_scale=0.8)),
                               ("apple-touch-icon.png", 180, svg())):
        cairosvg.svg2png(bytestring=source.encode(), write_to=str(SITE / name), output_width=size, output_height=size)
        print("wrote", name)
    radar = (SITE / "favicon.svg").read_bytes()
    for size in SMALL:
        cairosvg.svg2png(bytestring=radar, write_to=str(SITE / f"icon-{size}.png"), output_width=size, output_height=size)
        print(f"wrote icon-{size}.png")


if __name__ == "__main__":
    main()
