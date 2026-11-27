"""Circular analog dial: sampler, renderer, and image-only decoder.

Decoder independence: `decode()` receives only panel pixels and the instrument's
layout box. It recovers the dial centre/radius, major-tick angles, scale-label
VALUES (via font-template OCR), needle angle and red-band state from pixels.
"""
from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from .. import catalog
from ..fonts import font
from ..ocr import parse_number, read_words
from ..spec import Band, Instrument, Scale
from .base import TAG_H, Decoded, draw_tag, pt, snap, value_grid

KIND = "dial"


# ----------------------------------------------------------------------------- sample
def sample_scale(rng, entry, kind=KIND) -> Scale:
    q, unit, vmin, vmax, major, minors, dec, prefix, factor = entry
    return Scale(vmin=vmin, vmax=vmax, major_step=major, minor_per=int(rng.choice(minors)),
                 unit=unit, factor=factor, decimals=dec)


def densest(sc: Scale, entry) -> Scale:
    """Hard tier: the densest minor-tick option the catalogue allows for this instrument."""
    return sc.model_copy(update={"minor_per": int(max(entry[5]))})


def sample_bands(rng, sc: Scale) -> list[Band]:
    span = sc.vmax - sc.vmin
    bands = []
    hi = snap(sc.vmin + span * rng.uniform(0.65, 0.9), sc.minor)
    bands.append(Band(lo=hi, hi=sc.vmax))
    if rng.random() < 0.35:
        lo = snap(sc.vmin + span * rng.uniform(0.08, 0.25), sc.minor)
        bands.insert(0, Band(lo=sc.vmin, hi=lo))
    return bands


def sample(rng, entry, tag: str, difficulty: int) -> Instrument:
    sc = sample_scale(rng, entry)
    if difficulty >= 5:
        sc = densest(sc, entry)
    sweep = float(rng.choice([180, 240, 270, 300] if difficulty >= 2 else [240, 270]))
    geom = {
        "sweep": sweep,
        "start": 90 + sweep / 2,
        "label_every": (2 if difficulty >= 5 and sc.n_major >= 6 else
                        int(rng.choice([1, 1, 2])) if difficulty >= 3 and sc.n_major >= 6 else 1),
        "needle_w": int(rng.integers(3, 7)),
    }
    style = {
        "face": tuple(catalog.FACES[rng.integers(len(catalog.FACES))]),
        "ink": tuple(catalog.INKS[rng.integers(len(catalog.INKS))]),
        "needle": tuple(catalog.NEEDLES[rng.integers(len(catalog.NEEDLES))]),
        "bezel": tuple(catalog.BEZELS[rng.integers(len(catalog.BEZELS))]),
        "label_scale": float(rng.uniform(0.095, 0.12)),
    }
    return Instrument(kind=KIND, tag=tag, scale=sc, value=value_grid(rng, sc),
                      bands=sample_bands(rng, sc), geom=geom, style=style)


# ----------------------------------------------------------------------------- geometry
def frame(inst: Instrument):
    x0, y0, x1, y1 = inst.box
    w, h = x1 - x0, y1 - y0 - TAG_H - 6
    R = 0.44 * min(w, h)
    return (x0 + x1) / 2, y0 + h / 2 + 2, R


def v2a(inst: Instrument, v: float) -> float:
    g, sc = inst.geom, inst.scale
    return g["start"] - g["sweep"] * (v - sc.vmin) / (sc.vmax - sc.vmin)


def label_px(inst: Instrument) -> int:
    return int(max(9, min(22, round(frame(inst)[2] * inst.style["label_scale"]))))


# ----------------------------------------------------------------------------- render
def render(img: Image.Image, inst: Instrument, overrides: dict | None = None) -> None:
    o = overrides or {}
    d = ImageDraw.Draw(img)
    cx, cy, R = frame(inst)
    st, sc, g = inst.style, inst.scale, inst.geom
    d.ellipse([cx - 1.07 * R, cy - 1.07 * R, cx + 1.07 * R, cy + 1.07 * R], fill=st["bezel"])
    d.ellipse([cx - R, cy - R, cx + R, cy + R], fill=st["face"])
    for b in inst.bands:
        a0, a1 = v2a(inst, b.lo), v2a(inst, b.hi)
        n = max(8, int(abs(a1 - a0) * 2))
        for k in range(n + 1):
            a = a0 + (a1 - a0) * k / n
            d.line([pt(cx, cy, a, 0.885 * R), pt(cx, cy, a, 0.95 * R)], fill=catalog.BAND, width=4)
    n_minor = sc.n_major * sc.minor_per
    for i in range(n_minor + 1):
        a = v2a(inst, sc.vmin + i * sc.minor)
        major = i % sc.minor_per == 0
        d.line([pt(cx, cy, a, (0.79 if major else 0.86) * R), pt(cx, cy, a, 0.95 * R)],
               fill=st["ink"], width=3 if major else 1)
    lp = o.get("label_px", label_px(inst))
    lcol = o.get("label_rgb", st["ink"])
    f = font(lp)
    for j, v in enumerate(sc.major_values()):
        if j % g["label_every"] and j != sc.n_major:
            continue
        d.text(pt(cx, cy, v2a(inst, v), 0.66 * R), sc.fmt(v), fill=lcol, font=f, anchor="mm")
    d.text((cx, cy + 0.36 * R), o.get("unit_text", sc.unit), fill=st["ink"], font=font(max(12, lp)), anchor="mm")
    if not inst.covered:
        v = o.get("render_value", inst.value)
        a = v2a(inst, v)
        d.line([pt(cx, cy, a + 180, 0.12 * R), pt(cx, cy, a, 0.86 * R)], fill=st["needle"], width=g["needle_w"])
    d.ellipse([cx - 0.07 * R, cy - 0.07 * R, cx + 0.07 * R, cy + 0.07 * R], fill=st["needle"] if not inst.covered else st["bezel"])
    if o.get("occlude"):
        a = v2a(inst, o.get("render_value", inst.value))
        mx, my = pt(cx, cy, a, 0.38 * R)
        rr = 0.26 * R
        d.ellipse([mx - rr, my - rr, mx + rr, my + rr], fill=(250, 250, 247))
    draw_tag(d, inst)


def evidence_mask(inst: Instrument, size) -> np.ndarray:
    """Pixels that carry the reading (needle shaft), drawn alone; used by the visibility gate."""
    m = Image.new("L", size, 0)
    d = ImageDraw.Draw(m)
    cx, cy, R = frame(inst)
    a = v2a(inst, inst.value)
    d.line([pt(cx, cy, a, 0.15 * R), pt(cx, cy, a, 0.84 * R)], fill=255, width=max(1, inst.geom["needle_w"] - 2))
    return np.asarray(m) > 0


# ----------------------------------------------------------------------------- decode
def _ray(mask, cx, cy, R, ang, r0, r1, n=60):
    t = math.radians(ang)
    rs = np.linspace(r0 * R, r1 * R, n)
    H, W = mask.shape
    px = np.clip(np.round(cx + rs * math.cos(t)).astype(int), 0, W - 1)
    py = np.clip(np.round(cy - rs * math.sin(t)).astype(int), 0, H - 1)
    return mask[py, px]


def _spacing_cv(t):
    if len(t) < 3:
        return 9.9
    g = sorted(((t[(i + 1) % len(t)] - t[i]) % 360) for i in range(len(t)))[:-1]
    return float(np.std(g) / (np.mean(g) + 1e-9))


def decode(panel: np.ndarray, box) -> Decoded:
    x0, y0, x1, y1 = box
    a = panel[y0:y1, x0:x1].astype(np.int16)
    lum = a.mean(axis=2)
    bright = lum > 170
    lab, n = ndimage.label(bright)
    if n == 0:
        return Decoded(False, reason="no_face")
    sizes = ndimage.sum(bright, lab, range(1, n + 1))
    face_id = int(np.argmax(sizes)) + 1
    sl = ndimage.find_objects(lab)[face_id - 1]
    fy0, fy1, fx0, fx1 = sl[0].start, sl[0].stop, sl[1].start, sl[1].stop
    cx, cy = (fx0 + fx1 - 1) / 2, (fy0 + fy1 - 1) / 2
    R = ((fx1 - fx0) + (fy1 - fy0)) / 4
    face_rgb = np.median(a[lab == face_id], axis=0)
    dist = np.abs(a - face_rgb).sum(axis=2)
    ink = dist > 160
    red = (a[..., 0] > 150) & (a[..., 1] < 90) & (a[..., 2] < 90)
    yy, xx = np.mgrid[0:a.shape[0], 0:a.shape[1]]
    rr = np.hypot(xx - cx, yy - cy)

    # needle: strongest continuous ink ray in the inner annulus
    angs = np.arange(0, 360, 0.25)
    prof = np.array([_ray(ink, cx, cy, R, t, 0.16, 0.56).mean() for t in angs])
    prominence = float(prof.max())
    win = np.nonzero(prof >= prof.max() - 0.05)[0]
    cand = angs[win]
    if cand.max() - cand.min() > 180:
        cand = np.where(cand > 180, cand - 360, cand)
    needle = float(np.mean(cand)) % 360
    if prominence < 0.85:
        return Decoded(False, reason="needle_not_visible", details={"prominence": prominence})

    # major ticks on a thin ring (minor ticks start further out)
    ring = np.array([_ray(ink & ~red, cx, cy, R, t, 0.80, 0.84, n=5).mean() for t in angs])
    hit = ring >= 0.6
    ticks, run = [], []
    for k, h in enumerate(hit):
        if h:
            run.append(angs[k])
        elif run:
            ticks.append(float(np.mean(run))); run = []
    if run:
        ticks.append(float(np.mean(run)))
    if len(ticks) >= 2 and hit[0] and hit[-1]:
        ticks[0] = ((ticks[0] + ticks[-1] + 360) / 2) % 360; ticks.pop()
    ticks = sorted(t % 360 for t in ticks)
    near = [t for t in ticks if min(abs(t - needle), 360 - abs(t - needle)) <= 3.0]
    if near and len(ticks) > 2:
        cand_t = [t for t in ticks if t not in near]
        if _spacing_cv(cand_t) + 0.02 < _spacing_cv(ticks):
            ticks = cand_t
    if len(ticks) < 3:
        return Decoded(False, reason="too_few_ticks", details={"ticks": ticks})
    gaps = [((ticks[(i + 1) % len(ticks)] - ticks[i]) % 360, i) for i in range(len(ticks))]
    _, gi = max(gaps)
    start = ticks[gi]
    pos = sorted(((start - t) % 360) for t in ticks)      # CW position of each major tick
    sweep = pos[-1]

    # scale labels by OCR in the label annulus (needle pixels removed)
    t = math.radians(needle)
    ux, uy = math.cos(t), -math.sin(t)
    perp = np.abs((xx - cx) * uy - (yy - cy) * ux)
    along = (xx - cx) * ux + (yy - cy) * uy
    needle_px = (perp < 5) & (along > 0)
    ann = ink & ~red & (rr > 0.52 * R) & (rr < 0.77 * R) & ~needle_px
    words = read_words(ann, min_h=6, max_h=int(0.2 * R) + 6)
    pairs = []
    for txt, (wy0, wx0, wy1, wx1), s in words:
        v = parse_number(txt)
        if v is None:
            continue
        wa = math.degrees(math.atan2(-((wy0 + wy1) / 2 - cy), (wx0 + wx1) / 2 - cx)) % 360
        p = (start - wa) % 360
        k = int(np.argmin([abs(p - q) for q in pos]))
        if abs(p - pos[k]) <= 0.45 * (sweep / max(1, len(pos) - 1)):
            pairs.append((pos[k], v))
    pairs = sorted(set(pairs))
    if len(pairs) < 2:
        return Decoded(False, reason="too_few_labels", details={"words": [w[0] for w in words]})
    # robust linear fit: labels are evenly spaced, so a misread label (e.g. clipped by
    # the needle) shows up as an outlier; drop worst outliers while >= 3 labels and >= 60% remain
    P = np.array(pairs)
    n0 = len(P)
    while True:
        b, c = np.polyfit(P[:, 0], P[:, 1], 1)
        resid = np.abs(P[:, 1] - (b * P[:, 0] + c))
        step = abs(b) * (sweep / max(1, len(pos) - 1))
        if resid.max() <= 0.2 * max(step, 1e-9) or len(P) <= 3 or len(P) - 1 < 0.6 * n0:
            break
        P = np.delete(P, int(np.argmax(resid)), axis=0)
    if resid.max() > 0.2 * max(step, 1e-9) or b <= 0 or len(P) < 2:
        return Decoded(False, reason="label_fit_inconsistent", details={"pairs": pairs})
    npos = (start - needle) % 360
    if npos > sweep + 2:
        return Decoded(False, reason="needle_outside_scale")
    value = float(b * npos + c)
    # alarm: is the band ring red where the needle points?
    # (sample just beside the needle angle: a minor tick drawn over the band can sit exactly there)
    band_hits = max(_ray(red, cx, cy, R, needle + off, 0.89, 0.945, n=8).mean() for off in (-0.8, 0.8))
    return Decoded(True, value=value, alarm=bool(band_hits > 0.5),
                   details={"needle_deg": round(needle, 2), "prominence": round(prominence, 3),
                            "n_ticks": len(ticks), "labels": pairs, "fit_resid": float(resid.max()),
                            # proof geometry in panel coordinates (for overlays; does not affect the value)
                            "center": [x0 + cx, y0 + cy], "radius": R, "ticks_deg": ticks,
                            "label_boxes": [[x0 + wx0, y0 + wy0, x0 + wx1, y0 + wy1, t] for t, (wy0, wx0, wy1, wx1), _s in words]})
