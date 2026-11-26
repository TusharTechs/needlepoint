"""Variation ledger: measures *meaningful* (structural) variation of a run, separately from
surface variation (colours/fonts), plus answer balance and near-duplicates."""
from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.stats import chisquare

from .factory import balance_key
from .spec import Panel
from .ops import Question

STRUCT_KEYS_EXCLUDE = {"profile"}


def _entropy(counter: Counter) -> tuple[float, float, float]:
    n = sum(counter.values())
    if n == 0 or len(counter) < 2:
        return 0.0, 0.0, float(len(counter))
    h = -sum(c / n * math.log(c / n) for c in counter.values())
    return h, h / math.log(len(counter)), math.exp(h)


def _hamming(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def dhash256(path: Path) -> str:
    """16x16 difference hash (256 bits): fine enough to separate panels that differ in readings."""
    g = np.asarray(Image.open(path).convert("L").resize((17, 16)), dtype=np.int16)
    bits = (g[:, 1:] > g[:, :-1]).flatten()
    return f"{int(''.join('1' if b else '0' for b in bits), 2):064x}"


def build_ledger(run_dir: Path, write: bool = True) -> dict:
    run_dir = Path(run_dir)
    certs = [json.loads((d / "certificate.json").read_text()) for d in sorted((run_dir / "tasks").iterdir()) if d.is_dir()]
    answers = {c["task_id"]: json.loads((run_dir / "tasks" / c["task_id"] / "answer.json").read_text()) for c in certs}
    n = len(certs)
    sigs = Counter()
    coverage = Counter()
    steps = Counter()
    ops = Counter()
    fams = Counter()
    surface = defaultdict(Counter)
    dh = []
    groups = defaultdict(Counter)
    for c in certs:
        vs = {k: v for k, v in c["variation_signature"].items() if k not in STRUCT_KEYS_EXCLUDE}
        fam = c.get("family", "instruments")
        fams[fam] += 1
        ops[vs["op"]] += 1
        sigs[json.dumps(vs, sort_keys=True)] += 1
        coverage[(fam, vs["op"], vs.get("difficulty"))] += 1
        steps[c.get("steps", len(c.get("trace", [])))] += 1
        dh.append((c["task_id"], dhash256(run_dir / "tasks" / c["task_id"] / "image.png")))
        if "surface" in c:
            surface["background"][str(c["surface"]["background"])] += 1
            for st in c["surface"]["styles"]:
                for k in ("face", "plate", "ink", "needle", "fill", "seg", "bezel"):
                    if k in st:
                        surface[k][str(st[k])] += 1
        if fam == "instruments" and "spec" in c:
            panel = Panel(**c["spec"])
            a = answers[c["task_id"]]
            q = Question(c["op"], "", a["answer"], a["answer_type"], targets=[i for i, x in enumerate(panel.instruments) if x.tag in c["targets"]])
            key = balance_key(panel, q)
            if key:
                groups[key[0]][str(key[1])] += 0  # ensure group exists
                for u in key[2]:
                    groups[key[0]].setdefault(str(u), 0)
                groups[key[0]][str(key[1])] += 1
        elif fam == "wiring":
            groups[f"TRACE/n{c['variation_signature']['n_wires']}"][answers[c["task_id"]]["answer"]] += 1
    h, hn, eff = _entropy(sigs)
    twin_pairs = {frozenset((c["task_id"], c["twin"]["twin_id"])) for c in certs if c.get("twin", {}).get("twin_id")}
    by_id = {c["task_id"]: c for c in certs}
    qa = {c["task_id"]: (json.loads((run_dir / "tasks" / c["task_id"] / "task.json").read_text())["question"],
                         json.dumps(answers[c["task_id"]]["answer"])) for c in certs}
    same_spec = sum(v - 1 for v in Counter((c["spec_hash"], qa[c["task_id"]][0]) for c in certs).values() if v > 1)
    similar = true_dup = 0
    if len(dh) <= 3000:
        for (ta, a), (tb, b) in combinations(dh, 2):
            if _hamming(a, b) <= 8 and frozenset((ta, tb)) not in twin_pairs:
                similar += 1
                true_dup += qa[ta] == qa[tb]
    exact_dup, near = true_dup + same_spec, similar
    balance = {}
    for g, cnt in groups.items():
        obs = [v for v in cnt.values()]
        if sum(obs) >= 8 and len(obs) >= 2:
            p = float(chisquare(obs).pvalue)
        else:
            p = None
        balance[g] = {"counts": dict(cnt), "chi2_p_uniform": None if p is None else round(p, 4)}
    feas_ops = sorted({k[1] for k in coverage})
    feas_diff = sorted({k[2] for k in coverage if k[2] is not None})
    led = {
        "n_tasks": n, "families": dict(fams), "ops": dict(ops),
        "structural": {"unique_signatures": len(sigs), "entropy_nats": round(h, 3), "normalized_entropy": round(hn, 3),
                       "effective_number_of_signatures": round(eff, 1), "share_unique": round(len(sigs) / max(1, n), 3)},
        "coverage": {"cells_filled": len(coverage), "cells": {f"{f}|{o}|d{d}": v for (f, o, d), v in sorted(coverage.items(), key=str)},
                     "ops": feas_ops, "difficulties": feas_diff},
        "reasoning_steps": {str(k): v for k, v in sorted(steps.items())},
        "duplicates": {"true_duplicates": exact_dup,
                       "definition": "same spec and same question, or visually near-identical (dHash-256 Hamming <= 8) with the same question and answer",
                       "similar_looking_pairs_with_different_answers": near, "designed_twin_pairs": len(twin_pairs)},
        "surface_variation_not_counted": {k: len(v) for k, v in surface.items()},
        "answer_balance": balance,
    }
    if write:
        (run_dir / "ledger.json").write_text(json.dumps(led, indent=2, default=str))
    return led
