"""Draw the logo and the app icons: a radar over the Alps, and the incident it has just found.

Run after changing the design:
    python3 tools/icons.py        (needs: pip install cairosvg)
Three drawings of one idea, each for its size:
  large()    the whole logo: site/mark.svg (pages, and the social preview by tools/og.py), icon-192/512, the phone icons
  small()    the rim, one ridge, the beam and the light: site/favicon.svg and icon-32/48/64 (a thin line blurs there)
  horizon()  site/logo.svg, the top bar: no disc set on the bar, the radar is half risen from the bar's own line
The beam starts at the centre of the disc, on the main summit's shoulder. Tried on 2027-01-01 and dropped: the light
inside a mountain of dots (pretty, but it did not say "watch"), a long fading sweep instead of a beam (a searchlight),
three even summits (a crown), a small version without the beam (the "picture" sign of every phone).
"""
import math
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent / "site"
BLUE,LIT='#5AA2FF','#FF8A5E'
C,RIM=256,240
RIDGE=((-40,470),(96,344),(132,368),(244,230),(312,310),(350,276),(520,420))
HOT,ORBIT=(-48,150)
def at(a,r,c=C): return c+r*math.sin(math.radians(a)),c-r*math.cos(math.radians(a))
P=lambda pts:' '.join(f'{x:g},{y:g}' for x,y in pts)
def arc(a,b,r):
    (x1,y1),(x2,y2)=at(a,r),at(b,r)
    return f'M{x1:.1f} {y1:.1f}A{r} {r} 0 {int(b-a>180)} 1 {x2:.1f} {y2:.1f}'
def stops(*s): return ''.join(f'<stop offset="{o}" stop-color="{c}"'+(f' stop-opacity="{a}"' if a<1 else '')+'/>' for o,c,a in s)
def rad(i,cx,cy,r,*s): return f'<radialGradient id="{i}" gradientUnits="userSpaceOnUse" cx="{cx:.1f}" cy="{cy:.1f}" r="{r}">{stops(*s)}</radialGradient>'
def lin(i,x1,y1,x2,y2,*s): return f'<linearGradient id="{i}" gradientUnits="userSpaceOnUse" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}">{stops(*s)}</linearGradient>'
def hot(x,y,core,ring,w,glow):
    d=rad('g',x,y,glow,(0,'#FF6A3D',.75),(.4,'#FF6A3D',.36),(.72,'#FF6A3D',.1),(1,'#FF6A3D',0))+rad('k',x,y,core,(0,'#FFF8F3',1),(.34,'#FFE0D0',1),(.74,'#FF9F7C',1),(1,'#FF7049',1))
    s=f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{glow}" fill="url(#g)"/>'
    if ring: s+=f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{ring}" fill="none" stroke="{LIT}" stroke-width="{w}"/>'
    return d,s+f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{core}" fill="url(#k)"/>'
def large(back=True,scale=1):
    x,y=at(HOT,ORBIT);hd,hs=hot(x,y,29,48,8,104)
    (a1,b1),(a2,b2)=at(18,RIM),at(62,RIM)
    d=(rad('b',215,185,410,(0,'#1A2848',1),(1,'#0B1222',1))+rad('d',240,170,300,(0,'#1D2F57',1),(.6,'#132140',1),(1,'#0C152B',1))
      +rad('c',C,C,RIM,(0,'#B9D8FF',.8),(.3,'#6FB0FF',.66),(1,BLUE,.26))
      +lin('m',0,235,0,500,(0,'#3A74D2',1),(.45,'#2350A0',1),(1,'#10203F',1))
      +lin('r',0,225,0,440,(0,'#CFE3FF',1),(.3,'#8FC0FF',1),(.75,BLUE,1))
      +rad('w',x,y,205,(.35,'#FFB08F',.85),(1,'#FFB08F',0))
      +lin('o',0,16,0,496,(0,'#8FC1FF',1),(.5,BLUE,1),(1,'#2C5CB0',1))
      +lin('e',C,C,a2,b2,(0,'#E4F0FF',.95),(1,'#9CC9FF',.5))
      +f'<clipPath id="i"><circle cx="{C}" cy="{C}" r="{RIM}"/></clipPath>'+hd)
    shade=lambda p:f'<polygon points="{P(p)}" fill="#0E1D3C" opacity=".34"/>'
    s=(f'<circle cx="{C}" cy="{C}" r="{RIM}" fill="url(#d)"/><g clip-path="url(#i)">'
      f'<path d="M{C} {C}L{a1:.1f} {b1:.1f}A{RIM} {RIM} 0 0 1 {a2:.1f} {b2:.1f}Z" fill="url(#c)"/><path d="M{C} {C}L{a2:.1f} {b2:.1f}" stroke="url(#e)" stroke-width="5"/>'
      f'<path d="{arc(HOT+27,125,ORBIT)}{arc(-130,HOT-27,ORBIT)}" fill="none" stroke="{BLUE}" stroke-width="7" stroke-linecap="round" opacity=".52"/>{hs}'
      f'<polygon points="{P(RIDGE)} 520,520 -40,520" fill="url(#m)"/>'
      +shade([(244,230),(312,310),(350,276),(326,352),(372,520),(300,520),(238,400),(268,322)])
      +shade([(350,276),(520,420),(520,520),(440,520),(382,404),(392,340)])
      +f'<polyline points="{P(RIDGE)}" fill="none" stroke="url(#r)" stroke-width="17" stroke-linejoin="round"/><polyline points="{P(RIDGE)}" fill="none" stroke="url(#w)" stroke-width="17" stroke-linejoin="round"/></g>'
      f'<circle cx="{C}" cy="{C}" r="{RIM}" fill="none" stroke="url(#o)" stroke-width="10"/>')
    t=256*(1-scale)
    if scale!=1: s=f'<g transform="translate({t:.1f} {t:.1f}) scale({scale})">{s}</g>'
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><defs>{d}</defs>'+('<rect width="512" height="512" fill="url(#b)"/>' if back else '')+s+'</svg>\n'
def small():
    """16 to 64 pixels: the rim, one ridge, the light"""
    hd,hs=hot(150,168,50,0,0,112);R=[(-20,520),(250,232),(330,322),(376,278),(540,430)];(a1,b1),(a2,b2)=at(12,236),at(64,236)
    d=hd+rad('c',C,C,236,(0,'#A9CFFF',1),(1,BLUE,.55))+rad('d',240,170,300,(0,'#1D2F57',1),(1,'#0C152B',1))+lin('m',0,230,0,490,(0,'#3A74D2',1),(1,'#14294F',1))+lin('r',0,190,0,420,(0,'#CFE3FF',1),(.6,BLUE,1))+'<clipPath id="i"><circle cx="256" cy="256" r="236"/></clipPath>'
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><defs>{d}</defs><circle cx="256" cy="256" r="236" fill="url(#d)"/><g clip-path="url(#i)"><path d="M{C} {C}L{a1:.1f} {b1:.1f}A236 236 0 0 1 {a2:.1f} {b2:.1f}Z" fill="url(#c)"/>{hs}<polygon points="{P(R)} 540,520 -20,520" fill="url(#m)"/><polyline points="{P(R)}" fill="none" stroke="url(#r)" stroke-width="34" stroke-linejoin="round"/></g><circle cx="256" cy="256" r="236" fill="none" stroke="{BLUE}" stroke-width="26"/></svg>\n'
def horizon() -> str:
    """The top bar, 2 units to the pixel: the same radar, half risen from the bar's own line, as from the horizon.
    The line bends up into the rim, from its own thickness (1 pixel) to the rim's, so that no join shows."""
    cx, line, rim, width, flare = 101, 101, 88, 4.2, 9

    def on(angle, r=rim):
        return cx + r * math.sin(math.radians(angle)), line - r * math.cos(math.radians(angle))

    def rim_arc(a, b):
        (x1, y1), (x2, y2) = on(a), on(b)
        return f"M{x1:.1f} {y1:.1f}A{rim} {rim} 0 0 1 {x2:.1f} {y2:.1f}"

    lift = math.degrees(math.asin(7.5 / rim))  # the rim starts this many degrees above the line

    def foot(side):
        (x, y), slope = on(90 - lift), math.tan(math.radians(lift))
        start, corner = cx + rim + flare, x + (line - y) * slope
        path = [((1 - k) ** 2 * start + 2 * k * (1 - k) * corner + k * k * x, line - k * k * (line - y)) for k in (n / 12 for n in range(13))]
        outer, inner = [], []
        for n, (px, py) in enumerate(path):
            (x1, y1), (x2, y2) = path[max(0, n - 1)], path[min(12, n + 1)]
            k, size = n / 12, math.hypot(x2 - x1, y2 - y1)
            half = (2 + (width - 2) * k * k * (3 - 2 * k)) / 2
            dx, dy = -(y2 - y1) / size * half, (x2 - x1) / size * half
            outer.append((cx + side * (px - dx - cx), py - dy))
            inner.append((cx + side * (px + dx - cx), py + dy))
        return f'<polygon points="{P([(round(a, 2), round(b, 2)) for a, b in outer + inner[::-1]])}" fill="url(#o)"/>'

    peaks = [(cx + (x - cx) * 1.16, line + (y - line) * 1.16) for x, y in ((40, 101), (58, 82), (68, 88), (97, 50), (114, 70), (126, 61), (170, 101))]
    ridge = P([(round(x, 1), round(y, 1)) for x, y in peaks])
    light, lit = hot(*on(-46), 9, 15.5, 3.2, 33)
    (a1, b1), (a2, b2) = on(17), on(54)
    left, right = cx - rim - flare, cx + rim + flare
    defs = (light + lin("o", 0, 13, 0, 101, (0, "#A9D0FF", 1), (.5, BLUE, 1), (1, "#4A8AE0", 1))
            + lin("t", right, 0, 294, 0, (0, "#4A8AE0", 1), (1, "#4A8AE0", 0)) + lin("s", left, 0, -47, 0, (0, "#4A8AE0", 1), (1, "#4A8AE0", 0))
            + lin("d", 0, 13, 0, 101, (0, "#182B57", .95), (.55, "#14244A", .7), (1, "#14244A", 0))
            + rad("c", cx, line, rim, (.3, "#9CC9FF", .72), (1, BLUE, .34))
            + lin("m", 0, 42, 0, 101, (0, "#3A74D2", 1), (.55, "#2350A0", 1), (1, "#152A55", 1))
            + lin("r", 0, 42, 0, 101, (0, "#DCEAFF", 1), (.45, "#8FC0FF", 1), (1, BLUE, 1))
            + f'<clipPath id="i"><path d="M{cx - rim} 102A{rim} {rim} 0 0 1 {cx + rim} 102Z"/></clipPath>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-47 0 341 102"><defs>{defs}</defs>'
            f'<path d="M{cx - rim} {line}A{rim} {rim} 0 0 1 {cx + rim} {line}Z" fill="url(#d)"/><g clip-path="url(#i)">'
            f'<path d="M{cx} {line}L{a1:.1f} {b1:.1f}A{rim} {rim} 0 0 1 {a2:.1f} {b2:.1f}Z" fill="url(#c)"/>'
            f'<polygon points="{ridge}" fill="url(#m)"/><polyline points="{ridge}" fill="none" stroke="url(#r)" stroke-width="4.4" stroke-linejoin="round"/></g>'
            f'<path d="{rim_arc(-26, 90 - lift + .6)}" fill="none" stroke="url(#o)" stroke-width="{width}"/>'
            f'<path d="{rim_arc(lift - 90.6, -66)}" fill="none" stroke="url(#o)" stroke-width="{width}"/>{foot(1)}{foot(-1)}'
            + "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{width / 2}" fill="url(#o)"/>' for x, y in (on(-26), on(-66)))
            + f'<path d="M{left - .2} 100H-47V102H{left - .2}Z" fill="url(#s)"/><path d="M{right - .2} 100H294V102H{right - .2}Z" fill="url(#t)"/>{lit}</svg>\n')


def main() -> None:
    import cairosvg
    for name, drawing in (("favicon.svg", small()), ("logo.svg", horizon()), ("mark.svg", large(back=False))):
        (SITE / name).write_text(drawing, encoding="utf-8")
    for name, size, drawing in (("icon-32.png", 32, small()), ("icon-48.png", 48, small()), ("icon-64.png", 64, small()),
                                ("icon-192.png", 192, large()), ("icon-512.png", 512, large()),
                                ("icon-maskable-512.png", 512, large(scale=.82)), ("apple-touch-icon.png", 180, large(scale=.92))):
        cairosvg.svg2png(bytestring=drawing.encode(), write_to=str(SITE / name), output_width=size, output_height=size)
        print("wrote", name)


if __name__ == "__main__":
    main()
