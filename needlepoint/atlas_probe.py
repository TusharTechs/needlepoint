"""ATLAS probe: procedural floor plans with doors, blocked doors and exits.

Minimal falsification probe (EXP-04): do frontier VLMs fail route/egress questions whose
answers are computed exactly by graph search? Ground truth = room-adjacency graph with door
edges (blocked doors removed). Not yet gated by an image-only decoder (probe only).
"""
from __future__ import annotations

import hashlib
import json
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .fonts import font

W, H = 1024, 768
WALL = (30, 30, 34)
FLOOR = (246, 244, 238)
BLOCK = (210, 30, 30)
EXITC = (20, 140, 60)


def _split(rng, rect, min_w, min_h, depth=0):
    x0, y0, x1, y1 = rect
    w, h = x1 - x0, y1 - y0
    can_v, can_h = w >= 2 * min_w, h >= 2 * min_h
    if depth > 6 or not (can_v or can_h) or (depth >= 2 and rng.random() < 0.25):
        return [rect]
    if can_v and (not can_h or w >= h):
        c = int(rng.integers(x0 + min_w, x1 - min_w + 1))
        return _split(rng, (x0, y0, c, y1), min_w, min_h, depth + 1) + _split(rng, (c, y0, x1, y1), min_w, min_h, depth + 1)
    c = int(rng.integers(y0 + min_h, y1 - min_h + 1))
    return _split(rng, (x0, y0, x1, c), min_w, min_h, depth + 1) + _split(rng, (x0, c, x1, y1), min_w, min_h, depth + 1)


def _shared(a, b):
    """Shared wall segment between rectangles a and b (or None)."""
    if a[2] == b[0] or b[2] == a[0]:
        x = a[2] if a[2] == b[0] else a[0]
        lo, hi = max(a[1], b[1]), min(a[3], b[3])
        if hi - lo >= 60:
            return ("v", x, lo, hi)
    if a[3] == b[1] or b[3] == a[1]:
        y = a[3] if a[3] == b[1] else a[1]
        lo, hi = max(a[0], b[0]), min(a[2], b[2])
        if hi - lo >= 60:
            return ("h", y, lo, hi)
    return None


def sample(seed: int, n_target: int = 10, min_w: int = 150, min_h: int = 120, max_depth: int = 6):
    rng = np.random.default_rng(seed)
    foot = (40, 40, W - 40, H - 40)
    rooms = _split(rng, foot, min_w, min_h, -(max_depth - 6))
    rng.shuffle(rooms)
    edges = []
    for i in range(len(rooms)):
        for j in range(i + 1, len(rooms)):
            s = _shared(rooms[i], rooms[j])
            if s:
                edges.append((i, j, s))
    # spanning tree + some loops
    parent = list(range(len(rooms)))

    def f(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    order = rng.permutation(len(edges))
    doors = []
    for k in order:
        i, j, s = edges[k]
        if f(i) != f(j) or rng.random() < 0.3:
            parent[f(i)] = f(j)
            kind, c, lo, hi = s
            pos = int(rng.integers(lo + 25, hi - 25))
            doors.append({"a": i, "b": j, "orient": kind, "c": c, "pos": pos, "blocked": bool(rng.random() < 0.22)})
    # exits on outer walls
    exits = []
    cand = [i for i, r in enumerate(rooms) if r[0] == foot[0] or r[2] == foot[2] or r[1] == foot[1] or r[3] == foot[3]]
    rng.shuffle(cand)
    for k, i in enumerate(cand[: int(rng.integers(2, 4))]):
        r = rooms[i]
        if r[0] == foot[0]:
            e = ("v", r[0], int(rng.integers(r[1] + 30, r[3] - 30)))
        elif r[2] == foot[2]:
            e = ("v", r[2], int(rng.integers(r[1] + 30, r[3] - 30)))
        elif r[1] == foot[1]:
            e = ("h", r[1], int(rng.integers(r[0] + 30, r[2] - 30)))
        else:
            e = ("h", r[3], int(rng.integers(r[0] + 30, r[2] - 30)))
        exits.append({"room": i, "orient": e[0], "c": e[1], "pos": e[2], "name": f"E{k + 1}"})
    names = rng.permutation(np.arange(101, 101 + 3 * len(rooms)))[: len(rooms)]
    return {"seed": seed, "rooms": rooms, "doors": doors, "exits": exits, "names": [f"Room {n}" for n in names]}


def graph(plan):
    adj = {i: [] for i in range(len(plan["rooms"]))}
    for d in plan["doors"]:
        if not d["blocked"]:
            adj[d["a"]].append(d["b"])
            adj[d["b"]].append(d["a"])
    return adj


def doors_to_exits(plan, start):
    """BFS: number of doorways crossed (incl. the exit doorway) to reach each exit."""
    adj = graph(plan)
    dist = {start: 0}
    q = deque([start])
    while q:
        u = q.popleft()
        for v in adj[u]:
            if v not in dist:
                dist[v] = dist[u] + 1
                q.append(v)
    return {e["name"]: dist[e["room"]] + 1 for e in plan["exits"] if e["room"] in dist}


def render(plan) -> Image.Image:
    img = Image.new("RGB", (W, H), (210, 212, 216))
    d = ImageDraw.Draw(img)
    for r in plan["rooms"]:
        d.rectangle(r, fill=FLOOR)
    for r in plan["rooms"]:
        d.rectangle(r, outline=WALL, width=6)
    gap = 30
    for door in plan["doors"]:
        if door["orient"] == "v":
            x, y = door["c"], door["pos"]
            d.rectangle([x - 4, y - gap / 2, x + 4, y + gap / 2], fill=FLOOR)
            if door["blocked"]:
                d.rectangle([x - 3, y - gap / 2, x + 3, y + gap / 2], fill=BLOCK)
                d.line([x - 9, y - 9, x + 9, y + 9], fill=BLOCK, width=3); d.line([x - 9, y + 9, x + 9, y - 9], fill=BLOCK, width=3)
        else:
            x, y = door["pos"], door["c"]
            d.rectangle([x - gap / 2, y - 4, x + gap / 2, y + 4], fill=FLOOR)
            if door["blocked"]:
                d.rectangle([x - gap / 2, y - 3, x + gap / 2, y + 3], fill=BLOCK)
                d.line([x - 9, y - 9, x + 9, y + 9], fill=BLOCK, width=3); d.line([x - 9, y + 9, x + 9, y - 9], fill=BLOCK, width=3)
    for e in plan["exits"]:
        if e["orient"] == "v":
            x, y = e["c"], e["pos"]
            d.rectangle([x - 5, y - gap / 2, x + 5, y + gap / 2], fill=EXITC)
            lx = x - 26 if x > W / 2 else x + 26
            d.text((lx, y), e["name"], fill=EXITC, font=font(16, "bold"), anchor="mm")
        else:
            x, y = e["pos"], e["c"]
            d.rectangle([x - gap / 2, y - 5, x + gap / 2, y + 5], fill=EXITC)
            ly = y - 18 if y > H / 2 else y + 18
            d.text((x, ly), e["name"], fill=EXITC, font=font(16, "bold"), anchor="mm")
    for r, nm in zip(plan["rooms"], plan["names"]):
        d.text(((r[0] + r[2]) / 2, (r[1] + r[3]) / 2), nm, fill=(20, 20, 20), font=font(15), anchor="mm")
    lx, ly = 50, H - 30
    d.rectangle([lx, ly - 6, lx + 24, ly + 6], fill=BLOCK); d.text((lx + 32, ly), "blocked door", fill=(20, 20, 20), font=font(13), anchor="lm")
    d.rectangle([lx + 160, ly - 6, lx + 184, ly + 6], fill=EXITC); d.text((lx + 192, ly), "exit", fill=(20, 20, 20), font=font(13), anchor="lm")
    return img


def questions(plan, rng):
    out = []
    n = len(plan["rooms"])
    starts = rng.permutation(n)
    for s in starts:
        res = doors_to_exits(plan, int(s))
        name = plan["names"][s]
        if not res:
            out.append(("REACH", f"Starting in {name}, can you reach any exit without passing through a blocked door? Answer yes or no.", "no", "yesno"))
            continue
        out.append(("REACH", f"Starting in {name}, can you reach any exit without passing through a blocked door? Answer yes or no.", "yes", "yesno"))
        best = min(res.values())
        winners = [k for k, v in res.items() if v == best]
        out.append(("DOORS", f"Starting in {name} and never passing through a blocked door, what is the minimum number of doorways you must pass through to get outside (count the exit doorway too)?", best, "int"))
        if len(winners) == 1 and len(res) >= 2:
            out.append(("WHICH_EXIT", f"Starting in {name} and never passing through a blocked door, which exit can you reach by passing through the fewest doorways? Answer with the exit label.", winners[0], "tag"))
    return out


def build_probe(out: Path, n: int = 30, seed: int = 777, min_w: int = 150, min_h: int = 120,
                min_rooms: int = 6, min_doors: int = 1, max_depth: int = 6) -> dict:
    out = Path(out)
    rng = np.random.default_rng(seed)
    want = {"REACH": n // 3, "DOORS": n // 3, "WHICH_EXIT": n - 2 * (n // 3)}
    got = {k: 0 for k in want}
    yes_no = {"yes": 0, "no": 0}
    k = 0
    while any(got[o] < want[o] for o in want):
        k += 1
        plan = sample(seed * 1000 + k, min_w=min_w, min_h=min_h, max_depth=max_depth)
        if len(plan["rooms"]) < min_rooms or not plan["exits"]:
            continue
        img = render(plan)
        for op, q, a, t in questions(plan, rng):
            if got[op] >= want[op]:
                continue
            if op in ("DOORS",) and a < min_doors:
                continue
            if op == "REACH" and yes_no[a] >= want["REACH"] / 2 + 1:
                continue
            tid = "at-" + hashlib.sha256(f"{seed}:{k}:{q}".encode()).hexdigest()[:12]
            d = out / "tasks" / tid
            d.mkdir(parents=True, exist_ok=True)
            img.save(d / "image.png")
            (d / "task.json").write_text(json.dumps({"task_id": tid, "image": "image.png", "question": q, "answer_type": t, "unit": ""}))
            (d / "answer.json").write_text(json.dumps({"answer": a, "answer_type": t, "tolerance": 0.0, "unit": ""}))
            (d / "certificate.json").write_text(json.dumps({"task_id": tid, "op": op, "plan": plan, "targets": []}, default=int))
            got[op] += 1
            if op == "REACH":
                yes_no[a] += 1
            break
    return {"tasks": got, "reach_balance": yes_no, "plans_used": k}
