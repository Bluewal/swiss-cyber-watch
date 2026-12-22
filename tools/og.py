# Builds site/og.png (1200x630) in the site's style. Static content only: no figures that could go stale.
# Fonts: site/fonts/{JetBrainsMono-Regular,JetBrainsMono-Bold,SpaceMono-Bold}.woff2 converted to /tmp/*.ttf (fonttools).
from PIL import Image, ImageDraw, ImageFont
W, H = 1200, 630
BG, ELEV, BORDER = (10, 14, 23), (15, 21, 36), (35, 46, 66)
FG, DIM, BLUE, OK, CRIT = (234, 241, 251), (124, 139, 166), (90, 162, 255), (63, 185, 80), (240, 86, 58)
im = Image.new("RGB", (W, H), BG)
d = ImageDraw.Draw(im)
for x in range(0, W, 44):
    d.line([(x, 0), (x, H)], fill=(16, 22, 34))
for y in range(0, H, 44):
    d.line([(0, y), (W, y)], fill=(16, 22, 34))
# glow
glow = Image.new("L", (W, H), 0)
gd = ImageDraw.Draw(glow)
for r in range(320, 0, -8):
    gd.ellipse([W // 2 - r * 2, -r - 80, W // 2 + r * 2, r - 80], fill=int(40 * (1 - r / 320)))
im.paste(Image.new("RGB", (W, H), (46, 107, 212)), (0, 0), glow)
d = ImageDraw.Draw(im)
f = lambda n, s: ImageFont.truetype(f"/tmp/{n}.ttf", s)
# console window
x0, y0, x1, y1 = 70, 80, W - 70, H - 90
d.rounded_rectangle([x0, y0, x1, y1], 18, fill=ELEV, outline=BORDER, width=2)
d.line([(x0, y0 + 52), (x1, y0 + 52)], fill=BORDER, width=2)
for i, c in enumerate([(60, 71, 89), (60, 71, 89), BLUE]):
    d.ellipse([x0 + 24 + i * 24, y0 + 19, x0 + 38 + i * 24, y0 + 33], fill=c)
d.text((x0 + 108, y0 + 15), "~/watch · zsh", font=f("JetBrainsMono-Regular", 20), fill=DIM)
# the app icon (radar over an Alpine ridge, drawn by tools/icons.py), in a rounded tile
import io, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import cairosvg, icons
cx, cy, px = x0 + 50, y0 + 100, 10
R = 50
tile = Image.open(io.BytesIO(cairosvg.svg2png(bytestring=icons.svg().encode(), output_width=2 * R, output_height=2 * R))).convert("RGB")
mask = Image.new("L", (2 * R, 2 * R), 0)
ImageDraw.Draw(mask).rounded_rectangle([0, 0, 2 * R - 1, 2 * R - 1], 22, fill=255)
im.paste(tile, (cx, cy), mask)
d = ImageDraw.Draw(im)
d.rounded_rectangle([cx, cy, cx + 2 * R, cy + 2 * R], 22, outline=BORDER, width=2)
tx = cx + 10 * px + 34
# The prompt line shrinks to fit inside the window.
size = 26
while size > 14 and ImageDraw.Draw(im).textlength("blueteam@swisscyberwat.ch:~$ watch -n 1800 cyber --country CH", font=f("JetBrainsMono-Regular", size)) > x1 - 40 - tx:
    size -= 1
mono = f("JetBrainsMono-Regular", size)
d.text((tx, cy + 4), "blueteam", font=mono, fill=OK)
w = d.textlength("blueteam", font=mono)
d.text((tx + w, cy + 4), "@", font=mono, fill=DIM)
w2 = d.textlength("blueteam@", font=mono)
d.text((tx + w2, cy + 4), "swisscyberwat.ch", font=mono, fill=BLUE)
w3 = d.textlength("blueteam@swisscyberwat.ch", font=mono)
d.text((tx + w3, cy + 4), ":~$ watch -n 1800 cyber --country CH", font=mono, fill=FG)
d.text((tx, cy + 44), "Swiss Cyber Watch", font=f("SpaceMono-Bold", 64), fill=FG)
d.text((x0 + 50, cy + 150), "Swiss cyber incidents from the press:", font=f("JetBrainsMono-Regular", 28), fill=DIM)
d.text((x0 + 50, cy + 190), "who was hit, where and when.", font=f("JetBrainsMono-Regular", 28), fill=DIM)
# status pills
py = y1 - 78
x = x0 + 50
for lamp, label, value in [(OK, "sources", "FR · DE · IT · EN"), (BLUE, "updated", "every 30 min"), (CRIT, "tracking", "none")]:
    lf, vf = f("JetBrainsMono-Regular", 22), f("JetBrainsMono-Bold", 22)
    wl, wv = d.textlength(label, font=lf), d.textlength(value, font=vf)
    wbox = 44 + wl + 12 + wv + 20
    d.rounded_rectangle([x, py, x + wbox, py + 46], 9, outline=BORDER, width=2)
    d.ellipse([x + 18, py + 17, x + 30, py + 29], fill=lamp)
    d.text((x + 44, py + 10), label, font=lf, fill=DIM)
    d.text((x + 44 + wl + 12, py + 10), value, font=vf, fill=FG)
    x += wbox + 14
d.text((W - 70 - d.textlength("swisscyberwat.ch", font=f("JetBrainsMono-Bold", 24)), H - 62), "swisscyberwat.ch",
       font=f("JetBrainsMono-Bold", 24), fill=BLUE)
im.save("site/og.png")
print("saved")
