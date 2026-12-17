"""Verifier-of-verifiers.

1. Gate fault injection: plant known defects in otherwise-valid candidates and measure,
   per defect class, how often the gate chain rejects them (recall) — and how often it
   rejects clean candidates (false rejection).
2. Checker mutation tests: run the *actual* Harbor answer checker against correct,
   near-correct and deliberately wrong answers.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

import numpy as np

from . import gates, ops
from . import panel as P
from .factory import build
from .fonts import cmap
from .harbor_export import TEST_PY

INTENDED = {
    "occluded": "G3_visibility", "illegible": "G2_legibility", "near_threshold": "G5_margin",
    "wrong_key": "G4_decoder", "leak": "G6_leak", "missing_glyph": "G1_glyphs",
}


def _missing_char() -> str:
    cm = cmap()
    for cp in (0x2BD1, 0x1F6A7, 0x2B8C, 0x2E3B, 0xA9DF):
        if cp not in cm:
            return chr(cp)
    raise RuntimeError("no uncovered glyph found")


def inject(kind: str, seed: int, rng):
    """Return (panel, img, question, overrides) carrying exactly one planted defect, or None."""
    op = "THRESH" if kind == "near_threshold" else str(rng.choice(["READ", "THRESH", "BIND"]))
    built = build(seed, op, "industrial", int(rng.integers(1, 4)))
    if not built:
        return None
    panel, q = built
    i = q.targets[0]
    inst = panel.instruments[i]
    ov = {}
    if kind == "occluded":
        ov = {i: {"occlude": True}}
    elif kind == "illegible":
        face = inst.style.get("face", inst.style.get("plate", (238, 238, 230)))
        ov = {i: {"label_px": int(rng.integers(6, 9)), "label_rgb": tuple(max(0, c - 40) for c in face)}}
        if inst.kind == "digital":
            ov = {i: {"label_px": 7, "label_rgb": (70, 72, 78)}}
    elif kind == "near_threshold":
        edges = [e for b in inst.bands for e in (b.lo, b.hi) if inst.scale.vmin < e < inst.scale.vmax]
        if not edges:
            return None
        e = edges[0]
        inst.value = round(e + rng.choice([-1, 1]) * 0.25 * inst.resolution(), 9)
        q = ops.thresh(panel, i)
    elif kind == "wrong_key":
        delta = 3 * inst.resolution() * rng.choice([-1, 1])
        rv = min(max(inst.value + delta, inst.scale.vmin), inst.scale.vmax)
        if abs(rv - inst.value) < 2 * inst.resolution():
            rv = inst.value - delta
        ov = {i: {"render_value": rv}}
    elif kind == "leak":
        if q.answer_type == "number":
            q.text = q.text.replace("?", f" (it is about {q.answer:g})?")
        else:
            q.text = q.text + f" (Hint: the answer is {q.answer}.)"
    elif kind == "missing_glyph":
        ov = {i: {"unit_text": inst.scale.unit + " " + _missing_char()}}
    img = P.render(panel, ov)
    return panel, img, q, ov


def gate_fault_suite(n_per_class: int = 60, n_clean: int = 200, seed: int = 7) -> dict:
    rng = np.random.default_rng(seed)
    res = {"classes": {}, "clean": {}}
    k = 0
    for kind in INTENDED:
        caught = intended = total = 0
        reasons = Counter()
        while total < n_per_class:
            k += 1
            got = inject(kind, 50_000_000 + k, rng)
            if not got:
                continue
            panel, img, q, ov = got
            rep = gates.run_all(panel, img, q, ov)
            total += 1
            caught += not rep["passed"]
            intended += INTENDED[kind] in rep["failed"]
            reasons.update(rep["failed"])
        res["classes"][kind] = {"n": total, "recall_any_gate": round(caught / total, 4),
                                "recall_intended_gate": round(intended / total, 4),
                                "intended_gate": INTENDED[kind], "rejections_by_gate": dict(reasons)}
    rej = 0
    reasons = Counter()
    total = 0
    while total < n_clean:
        k += 1
        op = str(rng.choice(["READ", "THRESH", "BIND", "COMPARE", "DIFF", "COUNT_ALARM"]))
        built = build(60_000_000 + k, op, "industrial", int(rng.integers(1, 5)))
        if not built:
            continue
        panel, q = built
        rep = gates.run_all(panel, P.render(panel), q)
        total += 1
        rej += not rep["passed"]
        reasons.update(rep["failed"])
    res["clean"] = {"n": total, "false_rejection_rate": round(rej / total, 4), "rejections_by_gate": dict(reasons)}
    return res


def _run_checker(expected: dict, answer) -> float:
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / "expected.json").write_text(json.dumps(expected))
        (td / "art").mkdir()
        if answer is not None:
            (td / "art" / "answer.json").write_text(json.dumps({"answer": answer}))
        (td / "check.py").write_text(TEST_PY)
        env = {**os.environ, "NP_EXPECTED": str(td / "expected.json"), "NP_ARTIFACTS": str(td / "art"),
               "NP_APP_ANSWER": str(td / "none.json"), "NP_REWARD": str(td / "reward.txt")}
        subprocess.run([sys.executable, "-I", str(td / "check.py")], env=env, capture_output=True, check=True)
        return float((td / "reward.txt").read_text())


def checker_mutation_suite(run_dir: Path, limit: int = 60) -> dict:
    """For each task: correct -> 1, within-tolerance -> 1, off-by-wrong -> 0, missing -> 0."""
    rows = []
    for d in sorted((Path(run_dir) / "tasks").iterdir())[:limit]:
        exp = json.loads((d / "answer.json").read_text())
        a, t, tol = exp["answer"], exp["answer_type"], exp["tolerance"]
        cases = [("correct", a if t != "abstain" else "cannot determine", 1.0), ("missing", None, 0.0)]
        if t == "number":
            res = tol * 2 if tol > 0 else 1
            cases += [("within_tol", a + 0.9 * tol, 1.0), ("one_step_off", a + 2.2 * tol + 1e-6, 0.0),
                      ("sign_or_scale_slip", a * 10 + res, 0.0), ("as_text", f"{a} units", 1.0)]
        elif t == "int":
            cases += [("plus_one", a + 1, 0.0), ("minus_one", a - 1, 0.0) if a > 0 else ("plus_two", a + 2, 0.0)]
        elif t == "yesno":
            cases += [("flipped", "no" if a == "yes" else "yes", 0.0), ("capitalised", str(a).upper(), 1.0)]
        elif t == "tag":
            cases += [("other_tag", "XX-000", 0.0), ("lowercase", str(a).lower(), 1.0)]
        elif t == "abstain":
            cases += [("hallucinated_number", 42.0, 0.0), ("phrased", "It cannot be determined", 1.0)]
        elif t == "mapping":
            ks = list(a)
            n = len(ks)
            one_wrong = {**a, ks[0]: a[ks[1]]}                         # one wire sent to a wrong terminal
            swapped = {**a, ks[0]: a[ks[1]], ks[1]: a[ks[0]]}          # two wires exchanged
            shifted = {k: a[ks[(i + 1) % n]] for i, k in enumerate(ks)}  # every wire off by one terminal
            cases += [("one_wire_wrong", one_wrong, round((n - 1) / n, 6)), ("two_swapped", swapped, round((n - 2) / n, 6)),
                      ("all_shifted", shifted, 0.0), ("half_missing", {k: a[k] for k in ks[: n // 2]}, round((n // 2) / n, 6)),
                      ("empty_object", {}, 0.0), ("as_json_string", json.dumps(a), 1.0),
                      ("lowercase", {k.lower(): v.lower() for k, v in a.items()}, 1.0),
                      ("list_in_order", [a[k] for k in ks], 1.0),
                      ("pairs_as_text", ", ".join(f"{k} -> {v}" for k, v in a.items()), 1.0)]
        for name, ans, want in cases:
            got = _run_checker(exp, ans)
            rows.append({"task": d.name, "type": t, "case": name, "expected_reward": want, "reward": got, "ok": got == want})
    by = Counter((r["case"], r["ok"]) for r in rows)
    return {"n_checks": len(rows), "all_ok": all(r["ok"] for r in rows),
            "failures": [r for r in rows if not r["ok"]][:20],
            "by_case": {f"{c}:{'ok' if ok else 'FAIL'}": v for (c, ok), v in sorted(by.items())}}
