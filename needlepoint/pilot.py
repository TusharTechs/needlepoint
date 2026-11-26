"""EXP-02 pilot set (red-team specification, strategy/05 + 06):
 - 30 READ/BIND items
 - THRESH answer-flip pairs (original + twin), each original also asked as a READ of the same gauge
   (measures reading/decision disagreement)
 - 30 multi-instrument items: COMPARE + COUNT_ALARM
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from . import gates, ops
from . import panel as P
from .factory import _task_id, build, twin_of, write_task


def _accept(panel, q):
    img = P.render(panel)
    rep = gates.run_all(panel, img, q)
    return (img, rep) if rep["passed"] else (None, rep)


def build_pilot(out: Path, seed: int = 2026, n_read: int = 30, n_thresh_pairs: int = 15,
                n_compare: int = 15, n_count: int = 15, diffs: tuple = (1, 2, 3)) -> dict:
    out = Path(out)
    rng = np.random.default_rng(seed)
    groups: dict[str, list[str]] = {"READ": [], "THRESH_PAIR": [], "READ_OF_THRESH": [], "COMPARE": [], "COUNT_ALARM": []}
    links = []
    k = 0

    def next_seed():
        nonlocal k
        k += 1
        return seed * 1_000_000 + k

    while len(groups["READ"]) < n_read:
        s = next_seed()
        op = "BIND" if rng.random() < 0.3 else "READ"
        b = build(s, op, "industrial", int(rng.choice(diffs)))
        if b:
            img, rep = _accept(*b)
            if img is not None:
                tid = _task_id(s, op)
                write_task(out, tid, b[0], img, b[1], rep, 2)
                groups["READ"].append(tid)
    while len(groups["THRESH_PAIR"]) < 2 * n_thresh_pairs:
        s = next_seed()
        b = build(s, "THRESH", "industrial", int(rng.choice(diffs)))
        if not b:
            continue
        panel, q = b
        img, rep = _accept(panel, q)
        tw = twin_of(panel, q, s) if img is not None else None
        rq = ops.read(panel, q.targets[0]) if tw else None
        if not (tw and rq):
            continue
        img2, rep2 = _accept(*tw)
        img3, rep3 = _accept(panel, rq)
        if img2 is None or img3 is None:
            continue
        t1, t2, t3 = _task_id(s, "THRESH"), _task_id(s, "THRESH", "twin"), _task_id(s, "READ", "of-thresh")
        write_task(out, t1, panel, img, q, rep, 2, twin_id=t2)
        write_task(out, t2, tw[0], img2, tw[1], rep2, 2, twin_of_id=t1)
        write_task(out, t3, panel, img3, rq, rep3, 2)
        groups["THRESH_PAIR"] += [t1, t2]
        groups["READ_OF_THRESH"].append(t3)
        links.append({"thresh": t1, "twin": t2, "read_same_gauge": t3})
    for op, n in (("COMPARE", n_compare), ("COUNT_ALARM", n_count)):
        while len(groups[op]) < n:
            s = next_seed()
            b = build(s, op, "industrial", int(rng.choice([max(2, d) for d in diffs])))
            if b:
                img, rep = _accept(*b)
                if img is not None:
                    tid = _task_id(s, op)
                    write_task(out, tid, b[0], img, b[1], rep, 3)
                    groups[op].append(tid)
    manifest = {"seed": seed, "groups": groups, "thresh_links": links,
                "n_tasks": sum(len(v) for v in groups.values()), "candidates_seen": k}
    (out / "pilot_manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest
