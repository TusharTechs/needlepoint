"""Generate the NEEDLEPOINT brand assets (SVG, text outlined to paths so they render identically everywhere).

Concept: a gauge whose needle is also the long stroke of a check mark. A reading, verified.
The last segment of the dial is the alarm band, the only red in the identity (red is reserved
for alarm meaning, the same rule the factory enforces in gate G8).
"""
import math
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "studio" / "static" / "brand"
FONT = ROOT / "needlepoint" / "fonts" / "DejaVuSans-Bold.ttf"

INK = "#0B1220"
INK2 = "#16233F"
TEAL = "#22D3EE"
VIOLET = "#7C5CFF"
ALARM = "#FF4D5E"
WHITE = "#F8FAFC"


def text_path(txt: str, size: float, x: float, y: float, tracking: float = 0.0) -> tuple[str, float]:
    font = TTFont(str(FONT))
    gs, cmap = font.getGlyphSet(), font.getBestCmap()
    upm = font["head"].unitsPerEm
    s = size / upm
    d, cx = [], x
    for ch in txt:
        g = cmap[ord(ch)]
        pen = SVGPathPen(gs)
        gs[g].draw(TransformPen(pen, (s, 0, 0, -s, cx, y)))
        d.append(pen.getCommands())
        cx += gs[g].width * s + tracking
    return " ".join(d), cx - x - tracking


def arc(cx, cy, r, a0, a1):
    """SVG arc from math-angle a0 to a1 (degrees, clockwise when a1 < a0)."""
    p0 = (cx + r * math.cos(math.radians(a0)), cy - r * math.sin(math.radians(a0)))
    p1 = (cx + r * math.cos(math.radians(a1)), cy - r * math.sin(math.radians(a1)))
    large = 1 if abs(a0 - a1) > 180 else 0
    sweep = 1 if a1 < a0 else 0
    return f"M{p0[0]:.2f},{p0[1]:.2f} A{r},{r} 0 {large} {sweep} {p1[0]:.2f},{p1[1]:.2f}"


def mark(bg: bool = True, size: int = 128) -> str:
    cx, cy, r = 64, 70, 40
    ticks = []
    for a in (225, 157.5, 90, 22.5):
        x0, y0 = cx + (r - 13) * math.cos(math.radians(a)), cy - (r - 13) * math.sin(math.radians(a))
        x1, y1 = cx + (r - 6) * math.cos(math.radians(a)), cy - (r - 6) * math.sin(math.radians(a))
        ticks.append(f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}"/>')
    # check mark = short leg (upper-left -> hub) + needle (hub -> upper-right)
    hub = (60, 74)
    tip_a = 52
    tip = (hub[0] + 38 * math.cos(math.radians(tip_a)), hub[1] - 38 * math.sin(math.radians(tip_a)))
    leg0 = (46, 60)
    body = f'''
  <defs>
    <linearGradient id="np-bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{INK2}"/><stop offset="1" stop-color="{INK}"/></linearGradient>
    <linearGradient id="np-dial" x1="0" y1="1" x2="1" y2="0"><stop offset="0" stop-color="{TEAL}"/><stop offset="1" stop-color="{VIOLET}"/></linearGradient>
  </defs>
  {'<rect width="128" height="128" rx="30" fill="url(#np-bg)"/>' if bg else ''}
  <path d="{arc(cx, cy, r, 225, -10)}" fill="none" stroke="url(#np-dial)" stroke-width="9" stroke-linecap="round"/>
  <path d="{arc(cx, cy, r, -18, -45)}" fill="none" stroke="{ALARM}" stroke-width="9" stroke-linecap="round"/>
  <g stroke="{WHITE}" stroke-opacity=".55" stroke-width="3" stroke-linecap="round">{''.join(ticks)}</g>
  <path d="M{leg0[0]},{leg0[1]} L{hub[0]},{hub[1]} L{tip[0]:.1f},{tip[1]:.1f}" fill="none" stroke="{WHITE}" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/>
  <circle cx="{tip[0]:.1f}" cy="{tip[1]:.1f}" r="5.5" fill="{TEAL}"/>'''
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" width="{size}" height="{size}" role="img" aria-label="NEEDLEPOINT logo">{body}\n</svg>\n'


def wordmark(dark_text: bool = True) -> str:
    col = INK if dark_text else WHITE
    d1, w1 = text_path("NEEDLEPOINT", 46, 150, 78, tracking=1.5)
    d2, w2 = text_path("CERTIFIED VISUAL TASKS", 15.5, 152, 106, tracking=3.2)
    W = int(150 + max(w1, w2) + 12)
    m = mark().split(">", 1)[1].rsplit("</svg>", 1)[0]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} 128" height="128" role="img" '
            f'aria-label="NEEDLEPOINT, certified visual tasks">{m}'
            f'<path d="{d1}" fill="{col}"/><path d="{d2}" fill="{TEAL if not dark_text else "#2A7F99"}"/></svg>\n')


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "logo-mark.svg").write_text(mark())
    (OUT / "logo-mark-transparent.svg").write_text(mark(bg=False))
    (OUT / "favicon.svg").write_text(mark(size=32))
    (OUT / "logo-wordmark.svg").write_text(wordmark(True))
    (OUT / "logo-wordmark-dark.svg").write_text(wordmark(False))
    print("brand assets ->", OUT)
