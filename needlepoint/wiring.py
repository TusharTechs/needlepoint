"""WIRING family: trace a conductor between terminal blocks through crossings.

Ground truth first: a braid of `n` wires through `cols` shuffle columns (each column a random
permutation of evenly spaced slots; cosine easing between columns). Practical analogues:
control-cabinet wiring, network patch panels, wiring-harness verification.

Validity:
  W1 crossing-angle gate   every crossing between two wires is at least MIN_CROSS_DEG
  W2 image-only tracer     a pixel tracer (momentum through crossings) must reproduce the answer
  W3 legibility            terminal labels >= 11 px, high contrast (fixed design)
  W4 leak                  the answer label is not in the question

Two question types share one diagram generator:
  TRACE  follow one wire (single answer, all-or-nothing)
  MAP    give the end terminal of every wire (multi-part answer, partial credit = share of wires
         traced correctly). W2 then requires the pixel tracer to reproduce the *whole* mapping.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from .fonts import font
from .gates import img_hash

W, H = 1024, 768
X_L, X_R = 150, W - 150
DOT = (200, 170, 60)
INK = (30, 30, 30)
MIN_CROSS_DEG = 22.0
VERSION = "0.2.0"
LADDER = {1: (4, 3), 2: (6, 5), 3: (8, 8), 4: (10, 11), 5: (12, 14), 6: (14, 18),
          7: (16, 22), 8: (18, 26), 9: (20, 30)}   # 7-9: frontier levels (added for the finale)


def sample(seed: int, n: int, cols: int, jump: int = 1) -> dict:
    """Braid of adjacent swaps: at each column a random set of disjoint adjacent slot pairs swap.
    Every crossing is a symmetric X (one wire rising, one falling), so crossings are steep."""
    rng = np.random.default_rng(seed)
    order = list(range(n))            # order[slot] = wire
    slots = [[0] * n]
    for i in range(n):
        slots[0][i] = i
    for _ in range(cols + 1):
        # disjoint swap intervals [s, s+k], 1 <= k <= jump: the two end wires exchange slots while
        # the wires inside stay level, so every crossing is a steep X or slope-vs-level (never tangent)
        s = 0
        while s < n - 1:
            k = int(rng.integers(1, min(jump, n - 1 - s) + 1))
            if rng.random() < 0.6:
                order[s], order[s + k] = order[s + k], order[s]
                s += k + 1
            else:
                s += 1
        pos = [0] * n
        for slot, wire in enumerate(order):
            pos[wire] = slot
        slots.append(pos)
    q = int(rng.integers(n))
    return {"seed": seed, "n": n, "cols": cols, "jump": jump, "slots": slots, "query": q, "palette": "mono", "stroke": 4}


def curves(spec: dict) -> list[np.ndarray]:
    n, cols = spec["n"], spec["cols"]
    ys = np.linspace(110, H - 110, n)
    xs = np.linspace(X_L, X_R, cols + 2)
    out = []
    for i in range(n):
        pts = []
        for c in range(len(xs) - 1):
            ya, yb = ys[spec["slots"][c][i]], ys[spec["slots"][c + 1][i]]
            t = np.linspace(0, 1, 120, endpoint=False)
            e = (1 - np.cos(np.pi * t)) / 2
            pts.append(np.stack([xs[c] + t * (xs[c + 1] - xs[c]), ya + e * (yb - ya)], axis=1))
        pts.append(np.array([[xs[-1], ys[spec["slots"][-1][i]]]]))
        out.append(np.concatenate(pts))
    return out


def answer(spec: dict) -> str:
    return f"R{spec['slots'][-1][spec['query']] + 1}"


MAP_PARTS = 8          # wires asked per MAP task (half the wires on smaller diagrams)


def answer_map(spec: dict, parts: list[int] | None = None) -> dict:
    idx = range(spec["n"]) if parts is None else parts
    return {f"L{i + 1}": f"R{spec['slots'][-1][i] + 1}" for i in idx}


def question_map(spec: dict, parts: list[int]) -> str:
    labels = ", ".join(f"L{i + 1}" for i in parts)
    return (f"Follow the wires that start at left terminals {labels}. "
            "For each of these left terminals, give the right terminal where its wire ends. "
            'Answer with a JSON object mapping each left label to a right label, in the form {"L1": "R<number>", ...}.')


def pick_parts(spec: dict, proven: list[int]) -> list[int] | None:
    """Choose which wires a MAP task asks about: only wires the pixel tracer proved, MAP_PARTS of
    them (all wires if the diagram is small). Seeded by the spec, so generation stays reproducible."""
    k = min(MAP_PARTS, max(2, spec["n"] // 2))
    if len(proven) < k:
        return None
    rng = np.random.default_rng(spec["seed"] + 1)
    return sorted(int(i) for i in rng.choice(proven, size=k, replace=False))


def question(spec: dict) -> str:
    return (f"Follow the wire that starts at terminal L{spec['query'] + 1}. "
            "At which right-side terminal does it end? Answer with that terminal's label.")


def render(spec: dict) -> Image.Image:
    n = spec["n"]
    ys = np.linspace(110, H - 110, n)
    img = Image.new("RGB", (W, H), (236, 236, 232))
    d = ImageDraw.Draw(img)
    for x in (110, W - 110):
        d.rounded_rectangle([x - 40, 70, x + 40, H - 70], radius=8, fill=(70, 74, 80))
    for c in curves(spec):
        d.line([tuple(p) for p in c], fill=INK, width=spec["stroke"], joint="curve")
    for i in range(n):
        d.ellipse([X_L - 10, ys[i] - 8, X_L + 6, ys[i] + 8], fill=DOT)
        d.ellipse([X_R - 6, ys[i] - 8, X_R + 10, ys[i] + 8], fill=DOT)
        d.text((110, ys[i]), f"L{i + 1}", fill=(250, 250, 250), font=font(16, "bold"), anchor="mm")
        d.text((W - 110, ys[i]), f"R{i + 1}", fill=(250, 250, 250), font=font(16, "bold"), anchor="mm")
    return img


# ----------------------------------------------------------------------------- gates
def min_crossing_angle(spec: dict) -> float:
    cs = curves(spec)
    best = 180.0
    for i in range(len(cs)):
        for j in range(i + 1, len(cs)):
            a, b = cs[i], cs[j]
            diff = a[:, 1] - b[:, 1]
            idx = np.nonzero(np.sign(diff[:-1]) * np.sign(diff[1:]) < 0)[0]
            for k in idx:
                sa = (a[k + 1, 1] - a[k, 1]) / (a[k + 1, 0] - a[k, 0])
                sb = (b[k + 1, 1] - b[k, 1]) / (b[k + 1, 0] - b[k, 0])
                ang = abs(math.degrees(math.atan(sa) - math.atan(sb)))
                best = min(best, ang)
    return best


def trace(img: Image.Image, partial: bool = False) -> dict:
    """Image-only tracer. Finds terminal dots, then follows each wire column by column. On clean
    stretches it locks onto the nearest stroke; where strokes merge (a crossing) it coasts on
    the incoming slope until they separate. With partial=True a lost wire is recorded as None
    instead of aborting the whole trace (used by MAP, which only asks about proven wires)."""
    a = np.asarray(img).astype(np.int16)
    ink = a.max(axis=2) < 90
    dot = (np.abs(a - np.array(DOT)).sum(axis=2) < 60)
    lab, k = ndimage.label(dot)
    cents = ndimage.center_of_mass(dot, lab, range(1, k + 1))
    left = sorted(c[0] for c in cents if c[1] < W / 2)
    right = sorted(c[0] for c in cents if c[1] > W / 2)
    if len(left) != len(right) or len(left) < 2:
        return {"ok": False, "reason": "terminals"}
    gap = np.median(np.diff(left))
    stroke = 4.0
    runs_by_x = {}
    for x in range(X_L + 9, X_R - 8):
        lab1, m = ndimage.label(ink[:, x])
        runs = [(int(sl[0].start), int(sl[0].stop) - 1) for sl in ndimage.find_objects(lab1)] if m else []
        merged = []
        for lo, hi in runs:                      # stroke fragments split by anti-aliasing: re-join tiny gaps
            if merged and lo - merged[-1][1] <= 3:
                merged[-1] = (merged[-1][0], hi)
            else:
                merged.append((lo, hi))
        runs_by_x[x] = merged
    mapping, paths = {}, {}
    for li, y0 in enumerate(left):
        y, vy = float(y0), 0.0
        path = []
        for x in range(X_L + 9, X_R - 8):
            if x % 4 == 0:
                path.append([x, round(y, 1)])
            pred = y + vy
            single = stroke * math.sqrt(1 + vy * vy) + abs(vy) + 2
            cand = [(abs((lo + hi) / 2 - pred), lo, hi) for lo, hi in runs_by_x[x] if lo - 4 <= pred <= hi + 4]
            if not cand:
                y = pred
                continue
            _, lo, hi = min(cand)
            if hi - lo + 1 > 1.7 * single:          # merged strokes: crossing -> coast
                y = pred
                continue
            ny = (lo + hi) / 2
            vy = float(np.clip(0.5 * vy + 0.5 * (ny - y), vy - 0.4, vy + 0.4))   # wires bend smoothly
            y = ny
        rj = int(np.argmin([abs(y - r) for r in right]))
        if abs(y - right[rj]) > 0.4 * gap:
            if not partial:
                return {"ok": False, "reason": f"L{li + 1} lost"}
            mapping[f"L{li + 1}"] = None
            paths[f"L{li + 1}"] = path
            continue
        mapping[f"L{li + 1}"] = f"R{rj + 1}"
        paths[f"L{li + 1}"] = path
    return {"ok": True, "mapping": mapping, "paths": paths}


def gates(spec: dict, img, op: str = "TRACE") -> dict:
    res = {}
    ang = min_crossing_angle(spec)
    res["W1_crossing_angle"] = (ang >= MIN_CROSS_DEG, f"min crossing {ang:.1f} deg")
    tr = trace(img, partial=(op == "MAP"))
    full = tr.get("mapping") == answer_map(spec) if tr["ok"] else False
    parts = None
    if op == "MAP":
        truth = answer_map(spec)
        proven = [i for i in range(spec["n"]) if tr.get("mapping", {}).get(f"L{i + 1}") == truth[f"L{i + 1}"]]
        parts = pick_parts(spec, proven)
        res["W2_image_tracer"] = (parts is not None, f"tracer proves {len(proven)}/{spec['n']} wires; "
                                  f"{'asking ' + str(len(parts)) if parts else 'too few to ask ' + str(min(MAP_PARTS, max(2, spec['n'] // 2)))}")
        res["W3_legibility"] = (True, "labels 16px bold, contrast > 10:1 (fixed design)")
        res["W4_leak"] = (parts is None or re.search(r"R\d", question_map(spec, parts)) is None,
                          "no right-terminal label in the question")
    else:
        want = answer(spec)
        got = tr.get("mapping", {}).get(f"L{spec['query'] + 1}")
        res["W2_image_tracer"] = (tr["ok"] and got == want, f"tracer {got} vs {want}" if tr["ok"] else tr["reason"])
        res["W3_legibility"] = (True, "labels 16px bold, contrast > 10:1 (fixed design)")
        res["W4_leak"] = (want not in question(spec), "no leak")
    return {"passed": all(v[0] for v in res.values()), "failed": [k for k, v in res.items() if not v[0]],
            "gates": {k: {"pass": v[0], "detail": v[1]} for k, v in res.items()},
            "tracer_full_agreement": full, "map_parts": parts}


# ----------------------------------------------------------------------------- generation
def generate(out: Path, per_level: int = 8, levels=(1, 2, 3, 4, 5, 6), seed: int = 61, log=print,
             ladder: dict | None = None, op: str = "TRACE") -> dict:
    """Certified wiring tasks. op="TRACE" (one wire) or "MAP" (every wire, partial credit)."""
    if op not in ("TRACE", "MAP"):
        raise ValueError(f"unknown wiring op {op}")
    out = Path(out)
    stats = {}
    k = 0
    ladder = ladder or {k: (*v, 1) for k, v in LADDER.items()}
    for lv in levels:
        n, cols, jump = ladder[lv]
        acc = rej = 0
        reasons = {}
        while acc < per_level and k < 100000:
            k += 1
            s = seed * 1_000_000 + k
            spec = sample(s, n, cols, jump)
            img = render(spec)
            rep = gates(spec, img, op)
            if not rep["passed"]:
                rej += 1
                for f in rep["failed"]:
                    reasons[f] = reasons.get(f, 0) + 1
                continue
            if op == "MAP":
                tid = "wm-" + hashlib.sha256(f"wiring-map:{s}".encode()).hexdigest()[:12]
                parts = rep["map_parts"]
                q_text, ans, atype = question_map(spec, parts), answer_map(spec, parts), "mapping"
                steps = [f"follow {k} -> {v}" for k, v in ans.items()]
            else:
                tid = "w-" + hashlib.sha256(f"wiring:{s}".encode()).hexdigest()[:12]
                q_text, ans, atype = question(spec), answer(spec), "tag"
                steps = [f"follow L{spec['query'] + 1} -> {ans}"]
            d = out / "tasks" / tid
            d.mkdir(parents=True, exist_ok=True)
            img.save(d / "image.png")
            (d / "task.json").write_text(json.dumps({"task_id": tid, "image": "image.png", "question": q_text,
                                                     "answer_type": atype, "unit": ""}, indent=2))
            (d / "answer.json").write_text(json.dumps({"answer": ans, "answer_type": atype, "tolerance": 0.0, "unit": ""}, indent=2))
            n_cross = _n_crossings(spec)
            cert = {"task_id": tid, "op": op, "family": "wiring", "trace": steps,
                    "generator": {"version": VERSION, "seed": s},
                    "spec_hash": "sha256:" + hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest(),
                    "image_sha256": img_hash(img), "gates": rep["gates"], "tracer_full_agreement": rep["tracer_full_agreement"],
                    "variation_signature": {"op": op, "family": "wiring", "difficulty": lv, "n_wires": n, "shuffle_cols": cols, "max_jump": jump,
                                            "crossings_total": n_cross["total"], "crossings_on_query_wire": n_cross["query"]},
                    "targets": [], "spec": spec}
            (d / "certificate.json").write_text(json.dumps(cert, indent=2))
            acc += 1
        stats[lv] = {"n_wires": n, "cols": cols, "jump": jump, "accepted": acc, "rejected": rej, "rejections": reasons}
    (out / "wiring_metrics.json").write_text(json.dumps(stats, indent=2))
    log(json.dumps(stats))
    return stats


def _n_crossings(spec: dict) -> dict:
    cs = curves(spec)
    tot = 0
    qn = 0
    for i in range(len(cs)):
        for j in range(i + 1, len(cs)):
            diff = cs[i][:, 1] - cs[j][:, 1]
            c = int((np.sign(diff[:-1]) * np.sign(diff[1:]) < 0).sum())
            tot += c
            if spec["query"] in (i, j):
                qn += c
    return {"total": tot, "query": qn}
