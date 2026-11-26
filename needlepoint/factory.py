"""The task factory: sample → render → question program → gates → twin → package."""
from __future__ import annotations

import hashlib
import json
import time
from collections import Counter
from pathlib import Path

import numpy as np

from . import gates, ops
from . import panel as P
from .instruments.base import snap, value_grid
from .spec import Instrument, Panel

DEFAULT_MIX = {"READ": 3, "THRESH": 3, "COMPARE": 2, "DIFF": 2, "COUNT_ALARM": 2, "SCALE": 1, "BIND": 2, "ABSTAIN": 1}


def _task_id(seed: int, op: str, salt: str = "") -> str:
    return "np-" + hashlib.sha256(f"{seed}:{op}:{salt}".encode()).hexdigest()[:12]


def _set_alarm(inst: Instrument, want: bool, rng) -> bool:
    """Resample the reading so that in_alarm() == want, keeping a decision margin. Returns success."""
    for _ in range(60):
        if inst.kind == "digital":
            step = 10 ** (-inst.scale.decimals)
            v = snap(rng.uniform(inst.scale.vmin, inst.scale.vmax), step)
        else:
            v = value_grid(rng, inst.scale)
        if inst.in_alarm(v) == want and inst.decision_margin_visual(v) >= gates.MARGIN[inst.kind] \
                and inst.decision_margin_units(v) >= inst.resolution():
            inst.value = v
            return True
    return False


def build(seed: int, op: str, profile: str = "industrial", difficulty: int = 2):
    """Return (panel, question) or None if this seed cannot host the op."""
    rng = np.random.default_rng(seed + 7919)
    n_by_d = {1: (1, 2), 2: (2, 3), 3: (3, 4), 4: (4, 6), 5: (5, 6)}
    lo, hi = n_by_d[difficulty]
    n = int(rng.integers(lo, hi + 1))
    if op in ("COMPARE", "DIFF"):
        n = max(n, 2)
    if op in ("COUNT_ALARM",):
        n = max(n, 4)          # >= 5 possible answers keeps the guessing floor low
    if op == "BIND":
        n = max(n, 3)
    same = op in ("COMPARE", "DIFF", "BIND")
    kinds = ["dial"] if op == "SCALE" else (["dial", "digital"] if op == "ABSTAIN" else None)
    panel = P.sample_panel(seed, profile, n, kinds=kinds, same_scale=same, difficulty=difficulty)
    idx = list(range(n))
    rng.shuffle(idx)
    q = None
    if op in ("READ", "BIND"):
        for i in idx:
            q = ops.read(panel, i, op)
            if q:
                break
    elif op == "SCALE":
        for i in idx:
            q = ops.scale(panel, i)
            if q:
                break
    elif op == "THRESH":
        i = idx[0]
        if not _set_alarm(panel.instruments[i], bool(rng.random() < 0.5), rng):
            return None
        q = ops.thresh(panel, i)
    elif op == "COMPARE":
        q = ops.compare(panel, idx[: min(len(idx), int(rng.integers(2, 4)))])
    elif op == "DIFF":
        q = ops.diff(panel, idx[0], idx[1])
    elif op == "COUNT_ALARM":
        k = int(rng.integers(0, n + 1))
        flags = [True] * k + [False] * (n - k)
        rng.shuffle(flags)
        for inst, f in zip(panel.instruments, flags):
            if not _set_alarm(inst, f, rng):
                return None
        q = ops.count_alarm(panel)
    elif op == "ABSTAIN":
        cand = [i for i in idx if panel.instruments[i].kind in ("dial", "digital")]
        if not cand:
            return None
        panel.instruments[cand[0]].covered = True
        q = ops.abstain(panel, cand[0])
    return (panel, q) if q else None


def balance_key(panel: Panel, q: ops.Question):
    """(group, value, universe) used to keep answers flat within each group, or None."""
    if q.op == "COUNT_ALARM":
        n = len(panel.instruments)
        return (f"COUNT_ALARM/n{n}", q.answer, list(range(n + 1)))
    if q.op == "COMPARE":
        tags = [panel.instruments[i].tag for i in q.targets]
        return (f"COMPARE/k{len(tags)}", tags.index(q.answer), list(range(len(tags))))
    if q.op == "THRESH":
        return ("THRESH", q.answer, ["yes", "no"])
    if q.op == "DIFF":
        return ("DIFF/sign", bool(q.answer >= 0), [True, False])
    if q.op in ("READ", "BIND", "SCALE"):
        x = panel.instruments[q.targets[0]]
        return (f"{q.op}/scale_quartile", min(3, int(x.scale.fraction(x.value) * 4)), [0, 1, 2, 3])
    return None


class Balancer:
    """Rejects a candidate if its answer bucket is already ahead of the least-filled bucket in its
    group by more than `slack`. Keeps answer priors flat so text-only guessing stays at chance."""

    def __init__(self, slack: int = 1):
        self.slack, self.counts = slack, {}

    def ok(self, key) -> bool:
        if key is None:
            return True
        group, val, uni = key
        c = self.counts.setdefault(group, {u: 0 for u in uni})
        return c.get(val, 0) <= min(c.values()) + self.slack

    def add(self, key):
        if key is not None:
            group, val, uni = key
            c = self.counts.setdefault(group, {u: 0 for u in uni})
            c[val] = c.get(val, 0) + 1

    def report(self) -> dict:
        return {g: {str(k): v for k, v in c.items()} for g, c in self.counts.items()}


def twin_of(panel: Panel, q: ops.Question, seed: int):
    """Answer-flip counterfactual: minimal edit to the target reading that must change the answer."""
    if q.op != "THRESH":
        return None
    rng = np.random.default_rng(seed + 104729)
    p2 = panel.model_copy(deep=True)
    inst = p2.instruments[q.targets[0]]
    if not _set_alarm(inst, not inst.in_alarm(), rng):
        return None
    q2 = ops.thresh(p2, q.targets[0])
    return p2, q2


def signature(panel: Panel, q: ops.Question, difficulty: int) -> dict:
    t = [panel.instruments[i] for i in q.targets]
    return {
        "op": q.op, "profile": panel.profile, "difficulty": difficulty,
        "n_instruments": len(panel.instruments),
        "target_kinds": sorted({x.kind for x in t}),
        "scale_family": sorted({f"{x.kind}:{x.geom.get('sweep', '')}:{x.scale.minor_per}:{x.geom.get('label_every', 1)}" for x in t}),
        "same_scale_distractors": len({x.scale.unit for x in panel.instruments}) == 1 and len(panel.instruments) > 1,
        "steps": q.steps,
    }


def surface(panel: Panel) -> dict:
    return {"background": panel.background,
            "styles": [{k: v for k, v in x.style.items()} for x in panel.instruments]}


def dhash(img, size: int = 8) -> str:
    g = img.convert("L").resize((size + 1, size))
    a = np.asarray(g, dtype=np.int16)
    bits = (a[:, 1:] > a[:, :-1]).flatten()
    return f"{int(''.join('1' if b else '0' for b in bits), 2):016x}"


def write_task(out: Path, tid: str, panel: Panel, img, q: ops.Question, report: dict, difficulty: int,
               twin_id: str | None = None, twin_of_id: str | None = None):
    d = out / "tasks" / tid
    d.mkdir(parents=True, exist_ok=True)
    img.save(d / "image.png", optimize=False)
    (d / "task.json").write_text(json.dumps({
        "task_id": tid, "image": "image.png", "question": q.text, "answer_type": q.answer_type,
        "unit": q.unit,
    }, indent=2))
    (d / "answer.json").write_text(json.dumps({
        "answer": q.answer, "answer_type": q.answer_type, "tolerance": q.tolerance, "unit": q.unit}, indent=2))
    cert = {
        "task_id": tid, "op": q.op, "trace": q.trace, "steps": q.steps,
        "generator": {"version": panel.generator_version, "seed": panel.seed},
        "spec_hash": panel.spec_hash(), "image_sha256": gates.img_hash(img), "dhash": dhash(img),
        "gates": report["gates"], "decoder_reads": report["decoder_reads"],
        "variation_signature": signature(panel, q, difficulty), "surface": surface(panel),
        "twin": {"twin_id": twin_id, "twin_of": twin_of_id},
        "targets": [panel.instruments[i].tag for i in q.targets],
        "spec": panel.model_dump(mode="json"),
    }
    (d / "certificate.json").write_text(json.dumps(cert, indent=2, default=str))
    return cert


def generate(out: Path, n: int, seed: int = 0, profile: str = "industrial", mix: dict | None = None,
             difficulties=(1, 2, 3, 4), twins: bool = True, balance: bool = True, log=print) -> dict:
    out = Path(out)
    (out / "tasks").mkdir(parents=True, exist_ok=True)
    mix = mix or DEFAULT_MIX
    rng = np.random.default_rng(seed)
    op_list = [op for op, w in mix.items() for _ in range(w)]
    accepted, rejections, candidates = [], [], 0
    seen = set()
    bal = Balancer() if balance else None
    balance_skips = 0
    t0 = time.perf_counter()
    k = 0
    while len(accepted) < n and k < n * 60:
        k += 1
        op = op_list[rng.integers(len(op_list))]
        diff_ = int(rng.choice(difficulties))
        cseed = seed * 1_000_000 + k
        built = build(cseed, op, profile, diff_)
        if built is None:
            continue
        panel, q = built
        bkey = balance_key(panel, q)
        if bal and not bal.ok(bkey):
            balance_skips += 1          # sampling decision, not a validity failure
            continue
        candidates += 1
        img = P.render(panel)
        rep = gates.run_all(panel, img, q)
        if not rep["passed"]:
            rejections.append({"seed": cseed, "op": op, "failed": rep["failed"],
                               "detail": {g: rep["gates"][g]["detail"] for g in rep["failed"]}})
            continue
        sig = json.dumps(signature(panel, q, diff_), sort_keys=True) + dhash(img)
        if sig in seen:
            rejections.append({"seed": cseed, "op": op, "failed": ["G7_duplicate"], "detail": {}})
            continue
        seen.add(sig)
        tid = _task_id(cseed, op)
        twin_id = None
        if twins and q.op == "THRESH":
            tw = twin_of(panel, q, cseed)
            if tw:
                p2, q2 = tw
                img2 = P.render(p2)
                rep2 = gates.run_all(p2, img2, q2)
                if rep2["passed"]:
                    if bal:
                        bal.add(balance_key(p2, q2))
                    twin_id = _task_id(cseed, op, "twin")
                    write_task(out, twin_id, p2, img2, q2, rep2, diff_, twin_of_id=tid)
                    accepted.append({"task_id": twin_id, "op": q2.op, "twin_of": tid})
        write_task(out, tid, panel, img, q, rep, diff_, twin_id=twin_id)
        accepted.append({"task_id": tid, "op": q.op, "twin_id": twin_id})
        if bal:
            bal.add(bkey)
    dt = time.perf_counter() - t0
    fail_counts = Counter(g for r in rejections for g in r["failed"])
    metrics = {
        "seed": seed, "profile": profile, "requested": n, "accepted": len(accepted),
        "candidates": candidates, "acceptance_rate": round(len(accepted) / max(1, candidates + sum(1 for a in accepted if a.get("twin_of"))), 4),
        "rejections": len(rejections), "rejections_by_gate": dict(fail_counts),
        "ops": dict(Counter(a["op"] for a in accepted)), "twins": sum(1 for a in accepted if a.get("twin_of")),
        "seconds": round(dt, 2), "tasks_per_second": round(len(accepted) / dt, 2),
        "balance_skips": balance_skips, "answer_balance": bal.report() if bal else None,
    }
    (out / "manifest.jsonl").write_text("\n".join(json.dumps(a) for a in accepted) + "\n")
    (out / "rejection_log.jsonl").write_text("\n".join(json.dumps(r) for r in rejections) + "\n")
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2))
    log(json.dumps(metrics, indent=2))
    return metrics
