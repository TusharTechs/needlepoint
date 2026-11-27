"""Vertical linear gauge (thermometer / tank level): sampler, renderer, image-only decoder."""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from .. import catalog
from ..fonts import font
from ..ocr import parse_number, read_words
from ..spec import Instrument
from .base import TAG_H, Decoded, draw_tag, value_grid
from .dial import sample_bands, sample_scale

KIND = "linear"


def sample(rng, entry, tag: str, difficulty: int) -> Instrument:
    sc = sample_scale(rng, entry, KIND)
    geom = {
        "label_every": int(rng.choice([1, 1, 2])) if difficulty >= 3 and sc.n_major >= 6 else 1,
        "tube_frac": float(rng.uniform(0.11, 0.15)),
        "len_frac": float(rng.uniform(0.70, 0.80)),
    }
    style = {
        "plate": tuple(catalog.FACES[rng.integers(len(catalog.FACES))]),
        "ink": tuple(catalog.INKS[rng.integers(len(catalog.INKS))]),
        "fill": tuple(catalog.FILLS[rng.integers(len(catalog.FILLS))]),
        "label_px": int(rng.integers(13, 18)),
    }
    return Instrument(kind=KIND, tag=tag, scale=sc, value=value_grid(rng, sc),
                      bands=sample_bands(rng, sc), geom=geom, style=style)


def frame(inst: Instrument):
    x0, y0, x1, y1 = inst.box
    w, h = x1 - x0, y1 - y0 - TAG_H - 8
    cx = (x0 + x1) / 2
    tw = max(20, min(42, inst.geom["tube_frac"] * w))
    L = inst.geom["len_frac"] * h
    tx0 = cx + 0.06 * w
    ty0 = y0 + 0.13 * h
    return dict(cx=cx, tw=tw, L=L, tx0=tx0, tx1=tx0 + tw, ty0=ty0, ty1=ty0 + L, w=w, h=h, y0=y0)


def v2row(inst: Instrument, v: float) -> float:
    f = frame(inst)
    return f["ty1"] - inst.scale.fraction(v) * f["L"]


def label_px(inst: Instrument) -> int:
    return inst.style["label_px"]


def render(img: Image.Image, inst: Instrument, overrides: dict | None = None) -> None:
    o = overrides or {}
    d = ImageDraw.Draw(img)
    f = frame(inst)
    st, sc, g = inst.style, inst.scale, inst.geom
    d.rounded_rectangle([f["cx"] - 0.36 * f["w"], f["y0"] + 0.02 * f["h"], f["cx"] + 0.36 * f["w"],
                         f["ty1"] + 0.07 * f["h"]], radius=10, fill=st["plate"])
    d.text((f["tx0"] + f["tw"] / 2, f["ty0"] - 0.06 * f["h"]), o.get("unit_text", sc.unit), fill=st["ink"],
           font=font(max(12, label_px(inst))), anchor="mm")
    for b in inst.bands:
        d.rectangle([f["tx1"] + 4, v2row(inst, b.hi), f["tx1"] + 10, v2row(inst, b.lo)], fill=catalog.BAND)
    d.rectangle([f["tx0"], f["ty0"], f["tx1"], f["ty1"]], fill=(255, 255, 255), outline=st["ink"], width=2)
    if not inst.covered:
        r = v2row(inst, o.get("render_value", inst.value))
        if round(r) <= f["ty1"] - 2:       # nothing to fill when the reading sits at the very bottom
            d.rectangle([f["tx0"] + 2, round(r), f["tx1"] - 2, f["ty1"] - 2], fill=st["fill"])
    n_minor = sc.n_major * sc.minor_per
    for i in range(n_minor + 1):
        r = round(v2row(inst, sc.vmin + i * sc.minor))
        major = i % sc.minor_per == 0
        ln = (0.55 if major else 0.28) * f["tw"]
        d.line([f["tx0"] - 2 - ln, r, f["tx0"] - 2, r], fill=st["ink"], width=2 if major else 1)
    lf = font(o.get("label_px", label_px(inst)))
    lcol = o.get("label_rgb", st["ink"])
    for j, v in enumerate(sc.major_values()):
        if j % g["label_every"] and j != sc.n_major:
            continue
        d.text((f["tx0"] - 0.75 * f["tw"] - 6, v2row(inst, v)), sc.fmt(v), fill=lcol, font=lf, anchor="rm")
    if o.get("occlude"):
        r = v2row(inst, o.get("render_value", inst.value))
        d.rectangle([f["tx0"] - 4, r - 0.12 * f["L"], f["tx1"] + 4, r + 0.12 * f["L"]], fill=(250, 250, 247))
    draw_tag(d, inst)


def evidence_mask(inst: Instrument, size) -> np.ndarray:
    """The fill boundary region (where the reading is read)."""
    m = Image.new("L", size, 0)
    d = ImageDraw.Draw(m)
    f = frame(inst)
    r = v2row(inst, inst.value)
    d.rectangle([f["tx0"] + 3, r - 3, f["tx1"] - 3, r + 3], fill=255)
    return np.asarray(m) > 0


def decode(panel: np.ndarray, box) -> Decoded:
    x0, y0, x1, y1 = box
    a = panel[y0:y1, x0:x1].astype(np.int16)
    H, W = a.shape[:2]
    mx, mn = a.max(axis=2), a.min(axis=2)
    lum = a.mean(axis=2)
    # plate = largest bright component; its median colour is the background for ink detection
    bright = lum > 170
    lab, n = ndimage.label(bright)
    if n == 0:
        return Decoded(False, reason="no_plate")
    pid = int(np.argmax(ndimage.sum(bright, lab, range(1, n + 1)))) + 1
    plate_rgb = np.median(a[lab == pid], axis=0)
    psl = ndimage.find_objects(lab)[pid - 1]
    inplate = np.zeros(bright.shape, bool)
    inplate[psl] = True
    ink = (np.abs(a - plate_rgb).sum(axis=2) > 200) & ((mx - mn) < 70) & inplate   # dark ink on the plate
    white = (mn > 245)
    red = (a[..., 0] > 150) & (a[..., 1] < 90) & (a[..., 2] < 90)
    # tube walls: the two longest vertical ink lines
    col_runs = []
    for x in range(W):
        col = ink[:, x]
        if col.sum() < 0.3 * H:
            continue
        lab1, k = ndimage.label(col)
        if k:
            lens = ndimage.sum(col, lab1, range(1, k + 1))
            j = int(np.argmax(lens))
            if lens[j] >= 0.4 * H:
                ys = np.nonzero(lab1 == j + 1)[0]
                col_runs.append((x, ys.min(), ys.max()))
    if len(col_runs) < 2:
        return Decoded(False, reason="no_tube")
    xs = [c[0] for c in col_runs]
    groups = np.split(np.array(xs), np.nonzero(np.diff(xs) > 2)[0] + 1)
    if len(groups) < 2:
        return Decoded(False, reason="no_tube")
    tx0, tx1 = int(groups[0].max()), int(groups[-1].min())
    ty0 = min(c[1] for c in col_runs); ty1 = max(c[2] for c in col_runs)
    tw = tx1 - tx0
    xc = (tx0 + tx1) // 2
    # fill top: highest row of the contiguous fill run starting at the tube bottom
    col = a[:, xc]
    is_fill = ((col.max(axis=1) - col.min(axis=1)) > 70)
    r = ty1 - 3
    if not is_fill[r]:
        top = float(ty1)            # empty tube
    else:
        while r > ty0 and is_fill[r - 1]:
            r -= 1
        top = float(r)
    # tick rows (majors only reach this far left)
    xm = int(tx0 - 2 - 0.42 * tw)
    if xm < 0:
        return Decoded(False, reason="no_ticks")
    lab2, k = ndimage.label(ink[:, xm])
    ticks = [float(np.mean(np.nonzero(lab2 == i)[0])) for i in range(1, k + 1)]
    ticks = [t for t in ticks if ty0 - 3 <= t <= ty1 + 3]
    if len(ticks) < 3:
        return Decoded(False, reason="too_few_ticks")
    spacing = float(np.median(np.diff(sorted(ticks))))
    words = read_words(ink[:, : max(1, int(tx0 - 0.6 * tw))], min_h=6, max_h=40)
    pairs = []
    for txt, (wy0, wx0, wy1, wx1), s in words:
        v = parse_number(txt)
        if v is None:
            continue
        row = (wy0 + wy1) / 2
        k2 = int(np.argmin([abs(row - t) for t in ticks]))
        if abs(row - ticks[k2]) <= 0.4 * spacing:
            pairs.append((ticks[k2], v))
    pairs = sorted(set(pairs))
    if len(pairs) < 2:
        return Decoded(False, reason="too_few_labels")
    P = np.array(pairs)
    n0 = len(P)
    while True:
        b, c = np.polyfit(P[:, 0], P[:, 1], 1)
        resid = np.abs(P[:, 1] - (b * P[:, 0] + c))
        step = abs(b) * spacing
        if resid.max() <= 0.2 * step or len(P) <= 3 or len(P) - 1 < 0.6 * n0:
            break
        P = np.delete(P, int(np.argmax(resid)), axis=0)
    if resid.max() > 0.2 * step or b >= 0:
        return Decoded(False, reason="label_fit_inconsistent")
    value = float(b * top + c)
    strip = red[max(0, int(top) - 1): int(top) + 2, tx1 + 4: tx1 + 11]
    return Decoded(True, value=value, alarm=bool(strip.size and strip.mean() > 0.5),
                   details={"fill_top_row": top, "n_ticks": len(ticks), "labels": pairs,
                            "tube": [x0 + tx0, y0 + ty0, x0 + tx1, y0 + ty1], "fill_top_y": y0 + top,
                            "tick_rows": [y0 + t for t in ticks],
                            "label_boxes": [[x0 + wx0, y0 + wy0, x0 + wx1, y0 + wy1, t] for t, (wy0, wx0, wy1, wx1), _s in words]})
