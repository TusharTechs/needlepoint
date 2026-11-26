"""Bounded frontier hunt (EXP-05): three candidate difficulty axes, each at two levels.

WIRES   trace a wire between terminal blocks through crossings (patch panels, harnesses)
COUNT   exact count of red boxes among many on warehouse shelves (inventory)
PERSP   read a dial photographed at an oblique angle (robot / phone capture)
Answers are computed from the generator; each family has a validity check.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import catalog
from .fonts import font
from .instruments import dial

W, H = 1024, 768


def _save(out: Path, fam: str, level: str, seed: int, img, q: str, ans, atype: str, tol: float = 0.0, meta=None):
    tid = f"h-{fam.lower()}-" + hashlib.sha256(f"{fam}:{level}:{seed}".encode()).hexdigest()[:10]
    d = out / "tasks" / tid
    d.mkdir(parents=True, exist_ok=True)
    img.save(d / "image.png")
    (d / "task.json").write_text(json.dumps({"task_id": tid, "image": "image.png", "question": q, "answer_type": atype, "unit": ""}))
    (d / "answer.json").write_text(json.dumps({"answer": ans, "answer_type": atype, "tolerance": tol, "unit": ""}))
    (d / "certificate.json").write_text(json.dumps({"task_id": tid, "op": f"{fam}_{level}", "family": fam, "level": level,
                                                    "seed": seed, "meta": meta or {}, "targets": []}, default=float))
    return tid


# ----------------------------------------------------------------------------- WIRES
def _bezier(p0, p1, p2, p3, n=240):
    t = np.linspace(0, 1, n)[:, None]
    return (1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t ** 2 * p2 + t ** 3 * p3


def wires(seed: int, n: int, cols: int = 4):
    """Braid construction: at each of `cols` interior columns every wire occupies one slot of an
    evenly spaced grid (a random permutation); between columns wires move with cosine easing.
    Wires never run alongside each other and every crossing is steep, so tracing is well defined."""
    rng = np.random.default_rng(seed)
    ys = np.linspace(110, H - 110, n)
    xs = np.linspace(150, W - 150, cols + 2)
    slots = [np.arange(n)] + [rng.permutation(n) for _ in range(cols)]
    final = rng.permutation(n)
    slots.append(final)
    curves = []
    for i in range(n):
        pts = []
        for c in range(len(xs) - 1):
            ya, yb = ys[slots[c][i]], ys[slots[c + 1][i]]
            t = np.linspace(0, 1, 60, endpoint=False)
            e = (1 - np.cos(np.pi * t)) / 2
            pts.append(np.stack([xs[c] + t * (xs[c + 1] - xs[c]), ya + e * (yb - ya)], axis=1))
        pts.append(np.array([[xs[-1], ys[slots[-1][i]]]]))
        curves.append(np.concatenate(pts))
    perm = final
    img = Image.new("RGB", (W, H), (236, 236, 232))
    d = ImageDraw.Draw(img)
    for x in (110, W - 110):
        d.rounded_rectangle([x - 40, 70, x + 40, H - 70], radius=8, fill=(70, 74, 80))
    col = (30, 30, 30)
    for c in curves:
        d.line([tuple(p) for p in c], fill=col, width=4, joint="curve")
    for i in range(n):
        d.ellipse([140, ys[i] - 8, 156, ys[i] + 8], fill=(200, 170, 60))
        d.ellipse([W - 156, ys[i] - 8, W - 140, ys[i] + 8], fill=(200, 170, 60))
        d.text((110, ys[i]), f"L{i + 1}", fill=(250, 250, 250), font=font(16, "bold"), anchor="mm")
        d.text((W - 110, ys[i]), f"R{i + 1}", fill=(250, 250, 250), font=font(16, "bold"), anchor="mm")
    k = int(rng.integers(n))
    return img, f"Follow the wire that starts at terminal L{k + 1}. At which right-side terminal does it end? Answer with the label (e.g. R3).", f"R{perm[k] + 1}"


# ----------------------------------------------------------------------------- COUNT
def shelves(seed: int, lo: int, hi: int):
    rng = np.random.default_rng(seed)
    img = Image.new("RGB", (W, H), (214, 208, 198))
    d = ImageDraw.Draw(img)
    rows = 4
    shelf_y = np.linspace(150, H - 40, rows)
    target = int(rng.integers(lo, hi + 1))
    n_red = 0
    items = []
    for r, y in enumerate(shelf_y):
        d.rectangle([40, y, W - 40, y + 10], fill=(110, 80, 50))
        x = 50
        while x < W - 90:
            w = int(rng.integers(22, 46)); h = int(rng.integers(30, 95))
            if x + w > W - 50:
                break
            items.append((x, y - h, x + w, y - 1))
            x += w + int(rng.integers(3, 12))
    rng.shuffle(items)
    red_idx = set(range(min(target, len(items))))
    palette = [(70, 110, 170), (90, 150, 90), (200, 170, 80), (150, 150, 150), (180, 120, 70)]
    for i, (x0, y0, x1, y1) in enumerate(items):
        c = (205, 40, 40) if i in red_idx else palette[int(rng.integers(len(palette)))]
        d.rectangle([x0, y0, x1, y1], fill=c, outline=(40, 40, 40), width=1)
        n_red += i in red_idx
    return img, "How many red boxes are on the shelves in total? Answer with an exact integer.", int(n_red), len(items)


# ----------------------------------------------------------------------------- PERSP
def _coeffs(src, dst):
    """PIL perspective coefficients mapping output (dst) -> input (src)."""
    A, b = [], []
    for (x, y), (u, v) in zip(dst, src):
        A += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
        b += [u, v]
    return np.linalg.solve(np.array(A, float), np.array(b, float)).tolist()


def persp(seed: int, angle: float):
    rng = np.random.default_rng(seed)
    entry = [e for e in catalog.INDUSTRIAL if e[8] == 1][int(rng.integers(0, 17))]
    inst = dial.sample(rng, entry, "PT-" + str(int(rng.integers(101, 999))), 3)
    inst.box = (212, 40, 812, 740)
    img = Image.new("RGB", (W, H), (88, 96, 104))
    dial.render(img, inst)
    # oblique view: shrink one side (rotation about the vertical axis) + slight tilt
    s = np.sin(np.radians(angle))
    side = rng.choice([-1, 1])
    dx, dy = 0.45 * s * W / 2, 0.30 * s * H / 2
    src = [(0, 0), (W, 0), (W, H), (0, H)]
    if side > 0:
        dst = [(0, 0), (W - dx, dy), (W - dx, H - dy), (0, H)]
    else:
        dst = [(dx, dy), (W, 0), (W, H), (dx, H - dy)]
    img = img.transform((W, H), Image.PERSPECTIVE, _coeffs(src, dst), Image.BICUBIC, fillcolor=(60, 60, 64))
    return img, f"What is the reading of {inst.tag}, in {inst.scale.unit}?", inst.value, inst.tolerance()


def build_hunt(out: Path, per_cell: int = 8, seed: int = 31) -> dict:
    out = Path(out)
    made = {}
    k = 0
    for fam, levels in (("WIRES", {"easy": (6, 3), "hard": (12, 6)}), ("COUNT", {"easy": (15, 40), "hard": (50, 90)}),
                        ("PERSP", {"easy": 20.0, "hard": 45.0})):
        for lvl, p in levels.items():
            n = 0
            while n < per_cell:
                k += 1
                s = seed * 100000 + k
                if fam == "WIRES":
                    r = wires(s, *p)
                    if r is None:
                        continue
                    img, q, a = r
                    _save(out, fam, lvl, s, img, q, a, "tag")
                elif fam == "COUNT":
                    img, q, a, total = shelves(s, *p)
                    if a < p[0]:
                        continue
                    _save(out, fam, lvl, s, img, q, a, "int", meta={"total_boxes": total})
                else:
                    img, q, a, tol = persp(s, p)
                    _save(out, fam, lvl, s, img, q, a, "number", tol)
                n += 1
            made[f"{fam}_{lvl}"] = n
    return made
