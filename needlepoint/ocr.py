"""Tiny template OCR for printed scale labels.

Templates are rendered from the *bundled font* (known to anyone holding the
package), never from task values. This is what lets the image-only decoder read
scale labels without access to the spec.
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from .fonts import font

CHARS = "0123456789"
NORM = (18, 26)  # w, h


def _norm(mask: np.ndarray) -> np.ndarray:
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return np.zeros(NORM[::-1], dtype=np.float32)
    crop = mask[ys.min(): ys.max() + 1, xs.min(): xs.max() + 1].astype(np.uint8) * 255
    im = Image.fromarray(crop).resize(NORM, Image.BILINEAR)
    return np.asarray(im, dtype=np.float32) / 255.0


@lru_cache(maxsize=4)
def templates(face: str = "sans") -> dict[str, np.ndarray]:
    out = {}
    for ch in CHARS:
        im = Image.new("L", (120, 120), 0)
        ImageDraw.Draw(im).text((20, 10), ch, fill=255, font=font(72, face))
        out[ch] = _norm(np.asarray(im) > 127)
    return out


def classify(mask: np.ndarray) -> tuple[str, float]:
    """Classify one connected component. Returns (char, score in [0,1])."""
    h, w = mask.shape
    fill = mask.mean() if mask.size else 0
    if h <= 0 or w <= 0:
        return "?", 0.0
    # punctuation by shape
    if w >= 1.6 * h and fill > 0.6:
        return "-", 0.9
    v = _norm(mask)
    best, score = "?", -1.0
    for ch, t in templates().items():
        a, b = v - v.mean(), t - t.mean()
        s = float((a * b).sum() / (np.sqrt((a * a).sum() * (b * b).sum()) + 1e-9))
        if s > score:
            best, score = ch, s
    return best, score


def read_words(mask: np.ndarray, min_h: int = 5, max_h: int = 80, min_score: float = 0.55):
    """Find text words in a binary ink mask. Returns list of (text, (y0,x0,y1,x1), mean_score)."""
    lab, n = ndimage.label(mask, structure=np.ones((3, 3)))
    if n == 0:
        return []
    comps = []
    for i, sl in enumerate(ndimage.find_objects(lab), start=1):
        if sl is None:
            continue
        sub = lab[sl] == i
        y0, y1, x0, x1 = sl[0].start, sl[0].stop, sl[1].start, sl[1].stop
        comps.append(dict(y0=y0, y1=y1, x0=x0, x1=x1, h=y1 - y0, w=x1 - x0, m=sub, area=int(sub.sum())))
    digits_h = [c["h"] for c in comps if min_h <= c["h"] <= max_h and c["w"] <= c["h"] * 1.2]
    if not digits_h:
        return []
    H = float(np.median(digits_h))
    chars = []
    for c in comps:
        if min_h <= c["h"] <= max_h and abs(c["h"] - H) <= 0.35 * H and c["w"] <= 1.2 * c["h"]:
            ch, s = classify(c["m"])
            if s >= min_score:
                chars.append({**c, "ch": ch, "s": s})
        elif c["h"] <= 0.3 * H and c["w"] <= 0.3 * H and c["area"] >= 2:
            chars.append({**c, "ch": ".", "s": 0.8})          # decimal point (low, small)
        elif c["h"] <= 0.25 * H and 0.25 * H <= c["w"] <= 1.2 * H and c["w"] >= 2 * c["h"]:
            chars.append({**c, "ch": "-", "s": 0.8})          # minus sign (flat)
    # group into words: same text line, small horizontal gaps
    chars.sort(key=lambda c: (c["x0"]))
    words: list[list[dict]] = []
    for c in chars:
        cy = (c["y0"] + c["y1"]) / 2
        placed = False
        for w in words:
            last = w[-1]
            ly0 = min(x["y0"] for x in w if x["ch"] not in ".-") if any(x["ch"] not in ".-" for x in w) else last["y0"]
            ly1 = max(x["y1"] for x in w if x["ch"] not in ".-") if any(x["ch"] not in ".-" for x in w) else last["y1"]
            if ly0 - 0.3 * H <= cy <= ly1 + 0.3 * H and 0 <= c["x0"] - last["x1"] <= 0.55 * H:
                w.append(c); placed = True; break
        if not placed:
            words.append([c])
    out = []
    for w in words:
        # a word must contain a digit; '.' must sit near the baseline
        if not any(c["ch"].isdigit() for c in w):
            continue
        base = max(c["y1"] for c in w if c["ch"].isdigit())
        txt = "".join(c["ch"] for c in w if c["ch"] != "." or c["y1"] >= base - 0.35 * H)
        bbox = (min(c["y0"] for c in w), min(c["x0"] for c in w), max(c["y1"] for c in w), max(c["x1"] for c in w))
        out.append((txt, bbox, float(np.mean([c["s"] for c in w]))))
    return out


def parse_number(txt: str):
    try:
        return float(txt)
    except ValueError:
        return None
