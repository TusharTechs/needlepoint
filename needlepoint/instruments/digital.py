"""Seven-segment digital readout with a printed high-alarm limit: sampler, renderer, decoder.

THRESH on a digital readout needs a numeric comparison against a printed limit
(different reasoning from locating a needle in a red band).
"""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from .. import catalog
from ..fonts import font
from ..ocr import parse_number, read_words
from ..spec import Band, Instrument, Scale
from .base import TAG_H, Decoded, draw_tag, snap

KIND = "digital"
SEGS = {  # a b c d e f g
    "0": "1111110", "1": "0110000", "2": "1101101", "3": "1111001", "4": "0110011",
    "5": "1011011", "6": "1011111", "7": "1110000", "8": "1111111", "9": "1111011",
    "-": "0000001", " ": "0000000",
}
PAT2CH = {v: k for k, v in SEGS.items()}
LABEL_STRIP = (48, 50, 56)   # behind limit/unit text; lighter than the display so the decoder can tell them apart


def sample(rng, entry, tag: str, difficulty: int) -> Instrument:
    q, unit, vmin, vmax, major, minors, dec, prefix, factor = entry
    dec = int(rng.choice([0, 1, 1, 2])) if dec == 0 and vmax <= 100 else max(dec, int(rng.choice([0, 1])))
    sc = Scale(vmin=vmin, vmax=vmax, major_step=major, minor_per=1, unit=unit, factor=factor, decimals=dec)
    step = 10 ** (-dec)
    value = snap(rng.uniform(vmin, vmax), step)
    hi = snap(vmin + (vmax - vmin) * rng.uniform(0.6, 0.9), step)
    style = {"seg": tuple(catalog.SEGMENTS[rng.integers(len(catalog.SEGMENTS))]),
             "digit_frac": float(rng.uniform(0.55, 0.75))}
    return Instrument(kind=KIND, tag=tag, scale=sc, value=value, bands=[Band(lo=hi, hi=vmax)],
                      geom={"n_digits": len(sc.fmt(vmax).replace(".", "").replace("-", "")) + (1 if vmin < 0 else 0)},
                      style=style)


def text_of(inst: Instrument, v: float | None = None) -> str:
    if inst.covered:
        return "-" * inst.geom["n_digits"]
    s = inst.scale.fmt(inst.value if v is None else v)
    return s.rjust(inst.geom["n_digits"] + (1 if "." in s else 0))


def frame(inst: Instrument):
    x0, y0, x1, y1 = inst.box
    w, h = x1 - x0, y1 - y0 - TAG_H - 8
    n = inst.geom["n_digits"]
    dw = min(0.78 * w / (n + 0.6), 0.32 * h / 1.8) * inst.style["digit_frac"] / 0.65
    dw = min(dw, 0.8 * w / (n + 0.6))
    dh = 1.8 * dw
    W = dw * (n + 0.6) + 0.5 * dw
    cx = (x0 + x1) / 2
    top = y0 + 0.16 * h
    return dict(dw=dw, dh=dh, rx0=cx - W / 2, ry0=top, rx1=cx + W / 2, ry1=top + dh + 0.6 * dw, cx=cx, h=h, y0=y0)


def _seg_rects(x, y, dw, dh):
    t = 0.17 * dw
    hh = dh / 2
    return {
        "a": (x + t, y, x + dw - t, y + t),
        "b": (x + dw - t, y + t, x + dw, y + hh - t / 2),
        "c": (x + dw - t, y + hh + t / 2, x + dw, y + dh - t),
        "d": (x + t, y + dh - t, x + dw - t, y + dh),
        "e": (x, y + hh + t / 2, x + t, y + dh - t),
        "f": (x, y + t, x + t, y + hh - t / 2),
        "g": (x + t, y + hh - t / 2, x + dw - t, y + hh + t / 2),
    }


def render(img: Image.Image, inst: Instrument, overrides: dict | None = None) -> None:
    o = overrides or {}
    d = ImageDraw.Draw(img)
    fr = frame(inst)
    seg = inst.style["seg"]
    bg = (14, 14, 16)
    ghost = tuple(int(0.16 * c + 0.84 * b) for c, b in zip(seg, bg))
    d.rounded_rectangle([fr["rx0"], fr["ry0"], fr["rx1"], fr["ry1"]], radius=6, fill=bg, outline=(150, 150, 150), width=2)
    txt = text_of(inst, o.get("render_value"))
    dw, dh = fr["dw"], fr["dh"]
    x = fr["rx0"] + 0.35 * dw
    y = fr["ry0"] + 0.3 * dw
    chars = [c for c in txt if c != "."]
    dots = set()
    k = -1
    for c in txt:
        if c == ".":
            dots.add(k)
        else:
            k += 1
    for i, ch in enumerate(chars):
        on = SEGS.get(ch, "0000000")
        for (name, rect), bit in zip(_seg_rects(x, y, dw * 0.82, dh).items(), on):
            d.rectangle(rect, fill=seg if bit == "1" else ghost)
        dp = (x + dw * 0.90, y + dh - 0.15 * dw, x + dw * 0.90 + 0.15 * dw, y + dh)
        d.rectangle(dp, fill=seg if i in dots else ghost)
        x += dw
    lim = inst.bands[0].lo
    lp = o.get("label_px", 13)
    lcol = o.get("label_rgb", (235, 235, 235))
    ly = fr["ry1"] + 0.09 * fr["h"]
    # unit sits directly under the digits; the alarm limit is a compact, clearly labelled secondary line
    d.text((fr["cx"], fr["ry1"] + 0.04 * fr["h"]), o.get("unit_text", inst.scale.unit), fill=(235, 235, 235),
           font=font(max(13, lp + 2), "bold"), anchor="mm")
    ly = fr["ry1"] + 0.13 * fr["h"]
    d.rounded_rectangle([fr["rx0"] - 6, ly - 0.035 * fr["h"], fr["rx1"] + 6, ly + 0.035 * fr["h"]],
                        radius=4, fill=LABEL_STRIP)
    d.text((fr["rx0"], ly), "ALARM LIMIT", fill=lcol, font=font(max(11, lp - 2), "bold"), anchor="lm")
    d.text((fr["rx1"], ly), inst.scale.fmt(lim), fill=lcol, font=font(lp), anchor="rm")
    if o.get("occlude"):
        d.rectangle([fr["rx0"] + 0.3 * (fr["rx1"] - fr["rx0"]), fr["ry0"] - 4, fr["rx1"] + 4, fr["ry1"] + 4], fill=(240, 240, 236))
    draw_tag(d, inst)


def label_px(inst: Instrument) -> int:
    return 15


def evidence_mask(inst: Instrument, size) -> np.ndarray:
    m = Image.new("L", size, 0)
    fr = frame(inst)
    ImageDraw.Draw(m).rectangle([fr["rx0"] + 4, fr["ry0"] + 4, fr["rx1"] - 4, fr["ry1"] - 4], fill=255)
    return np.asarray(m) > 0


def decode(panel: np.ndarray, box) -> Decoded:
    x0, y0, x1, y1 = box
    a = panel[y0:y1, x0:x1].astype(np.int16)
    mx = a.max(axis=2)
    dark = mx < 40
    lab, n = ndimage.label(dark)
    if n == 0:
        return Decoded(False, reason="no_display")
    did = int(np.argmax(ndimage.sum(dark, lab, range(1, n + 1)))) + 1
    sl = ndimage.find_objects(lab)[did - 1]
    ry0, ry1, rx0, rx1 = sl[0].start, sl[0].stop, sl[1].start, sl[1].stop
    disp = a[ry0:ry1, rx0:rx1]
    dmx = disp.max(axis=2)
    lit = dmx > 150
    anyseg = dmx > 30
    cols = anyseg.sum(axis=0) > 0.12 * anyseg.shape[0]
    lab1, k = ndimage.label(cols)
    cells = [np.nonzero(lab1 == i)[0] for i in range(1, k + 1)]
    if not cells:
        return Decoded(False, reason="no_digits")
    wmed = np.median([len(c) for c in cells])
    cells = [c for c in cells if len(c) >= 0.5 * wmed]
    chars = []
    for c in cells:
        cx0, cx1 = c.min(), c.max()
        rows = np.nonzero(anyseg[:, cx0:cx1 + 1].any(axis=1))[0]
        cy0, cy1 = rows.min(), rows.max()
        dw = cx1 - cx0 + 1
        dh = cy1 - cy0 + 1
        rects = _seg_rects(cx0, cy0, dw, dh)
        bits = ""
        for name in "abcdefg":
            q0, p0, q1, p1 = rects[name]
            mxx, myy = int((q0 + q1) / 2), int((p0 + p1) / 2)
            win = lit[max(0, myy - 1): myy + 2, max(0, mxx - 1): mxx + 2]
            bits += "1" if win.mean() > 0.5 else "0"
        ch = PAT2CH.get(bits, "?")
        # decimal point: lit pixels just right of the cell, near the bottom
        dp = lit[max(0, cy1 - int(0.12 * dw)): cy1 + 1, cx1 + 1: cx1 + int(0.35 * dw) + 1]
        chars.append(ch + ("." if dp.size and dp.mean() > 0.3 else ""))
    txt = "".join(chars).strip()
    if "?" in txt:
        return Decoded(False, reason="segment_pattern_unknown", details={"text": txt})
    if txt.replace("-", "") == "":
        return Decoded(True, value=None, alarm=None, reason="no_reading", details={"text": txt})
    value = parse_number(txt)
    if value is None:
        return Decoded(False, reason="unparseable", details={"text": txt})
    # printed limit: rightmost numeric word below the display (light text on panel)
    below = a[ry1 + 2:, :]
    light = (below.min(axis=2) > 165) & ((below.max(axis=2) - below.min(axis=2)) < 40)
    strip = (np.abs(below - np.array(LABEL_STRIP)).sum(axis=2) < 30)
    srows = np.nonzero(strip.sum(axis=1) > 0.3 * strip.shape[1])[0]
    if len(srows):                                   # the limit lives inside the label strip
        light = light[srows.min(): srows.max() + 1]
    words = read_words(light, min_h=6, max_h=40)
    nums = [(bx[1], parse_number(t)) for t, bx, s in words if parse_number(t) is not None]
    limit = max(nums)[1] if nums else None
    return Decoded(True, value=value, alarm=None if limit is None else value >= limit,
                   details={"text": txt, "limit": limit, "display": [x0 + rx0, y0 + ry0, x0 + rx1, y0 + ry1]})
