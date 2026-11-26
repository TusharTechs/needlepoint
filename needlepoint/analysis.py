"""Metrics, twin consistency, reading/decision disagreement and automatic error attribution."""
from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from .evaluate import _num, is_abstention


def wilson(k: int, n: int, z: float = 1.96):
    if n == 0:
        return (0.0, 0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(p, 4), round(max(0, c - h), 4), round(min(1, c + h), 4))


def load_results(run_dir: Path, mode: str = "image") -> dict:
    """Latest record per (model, task) from cache (authoritative)."""
    out = {}
    for f in (Path(run_dir) / "eval" / "cache").glob(f"*/*__{mode}.json"):
        r = json.loads(f.read_text())
        out[(r["model"], r["task_id"])] = r
    return out


def attribute(cert: dict, expected: dict, got) -> str:
    """Classify a wrong answer using the full (known) panel state."""
    t = expected["answer_type"]
    spec = cert["spec"]
    insts = spec["instruments"]
    tags = cert["targets"]
    if got is None or (isinstance(got, str) and not got.strip()):
        return "no_answer"
    if t == "abstain":
        return "hallucinated_reading" if _num(got) is not None else "other"
    if t in ("yesno", "tag", "int"):
        if t == "tag":
            return "picked_other_instrument" if any(str(got).upper() == i["tag"].upper() for i in insts) else "invalid_tag"
        if t == "int":
            g = _num(got)
            return "count_off_by_one" if g is not None and abs(g - expected["answer"]) == 1 else "count_off_by_more"
        return "wrong_decision"
    g = _num(got)
    if g is None:
        return "unparseable"
    if is_abstention(got):
        return "false_abstention"
    tgt = next(i for i in insts if i["tag"] == tags[0])
    sc = tgt["scale"]
    minor = sc["major_step"] / sc["minor_per"] if tgt["kind"] != "digital" else 10 ** (-sc["decimals"])
    true = expected["answer"]
    if cert["op"] == "SCALE":
        if abs(g - tgt["value"]) <= expected["tolerance"] / sc["factor"] + 1e-9:
            return "multiplier_ignored"
        return "other_large"
    for o in insts:
        if o["tag"] != tgt["tag"] and abs(g - o["value"]) <= 0.5 * minor + 1e-9 and abs(g - true) > 1.5 * minor:
            return "binding_error_read_other_instrument"
    if cert["op"] == "DIFF":
        return "arithmetic_or_read_error"
    if tgt["kind"] != "digital":
        majors = [sc["vmin"] + k * sc["major_step"] for k in range(int(round((sc["vmax"] - sc["vmin"]) / sc["major_step"])) + 1)]
        nm = min(majors, key=lambda m: abs(m - g))
        if abs(g - nm) < 1e-9 and abs(true - nm) > expected["tolerance"]:
            return "snapped_to_major_tick"
    err = abs(g - true)
    if err <= 1.5 * minor:
        return "off_by_one_minor_tick"
    if err <= 3.5 * minor:
        return "interpolation_error_2_3_ticks"
    for f in (10, 0.1, 2, 0.5):
        if abs(g - true * f) <= expected["tolerance"] * max(1, f):
            return "scale_slip"
    if g < sc["vmin"] - 1e-9 or g > sc["vmax"] + 1e-9:
        return "outside_scale_range"
    return "other_large"


def pilot_report(run_dir: Path) -> dict:
    run_dir = Path(run_dir)
    man = json.loads((run_dir / "pilot_manifest.json").read_text())
    res = load_results(run_dir, "image")
    blind = load_results(run_dir, "blind")
    models = sorted({m for m, _ in res})
    group_of = {t: g for g, ids in man["groups"].items() for t in ids}
    report = {"models": {}, "n_tasks": man["n_tasks"]}
    for m in models:
        rows = {t: r for (mm, t), r in res.items() if mm == m}
        by = defaultdict(list)
        attrib = Counter()
        for t, r in rows.items():
            d = run_dir / "tasks" / t
            exp = json.loads((d / "answer.json").read_text())
            cert = json.loads((d / "certificate.json").read_text())
            from .evaluate import score
            c = score(exp, r["answer"])
            r["correct"] = c
            by[group_of.get(t, cert["op"])].append(c)
            by["ALL"].append(c)
            if c < 1:
                attrib[f"{cert['op']}:{attribute(cert, exp, r['answer'])}"] += 1
        pairs = both = 0
        decision_disagree = []
        for L in man["thresh_links"]:
            a, b, rd = rows.get(L["thresh"]), rows.get(L["twin"]), rows.get(L["read_same_gauge"])
            if a and b:
                pairs += 1
                both += int(a["correct"] == 1 and b["correct"] == 1)
            if a and rd:
                decision_disagree.append(int(a["correct"] != rd["correct"]))
        mrep = {g: {"n": len(v), "acc_ci95": wilson(int(sum(v)), len(v))} for g, v in by.items()}
        mrep["THRESH_twin_pair_both_correct"] = wilson(both, pairs)
        mrep["THRESH_single_item_acc"] = mrep.get("THRESH_PAIR", {}).get("acc_ci95")
        mrep["reading_vs_decision_disagreement"] = wilson(sum(decision_disagree), len(decision_disagree))
        mrep["error_attribution"] = dict(attrib.most_common())
        mrep["cost_usd"] = round(sum(r.get("cost_usd", 0) for r in rows.values()), 4)
        mrep["mean_output_tokens"] = round(sum(r.get("output_tokens", 0) for r in rows.values()) / max(1, len(rows)), 1)
        mrep["parse_failures"] = sum(1 for r in rows.values() if not r.get("parsed"))
        brow = {t: r for (mm, t), r in blind.items() if mm == m}
        if brow:
            bc = []
            for t, r in brow.items():
                exp = json.loads((run_dir / "tasks" / t / "answer.json").read_text())
                from .evaluate import score
                bc.append(score(exp, r["answer"]))
            mrep["blind_text_only_acc"] = wilson(int(sum(bc)), len(bc))
        report["models"][m] = mrep
    (run_dir / "pilot_report.json").write_text(json.dumps(report, indent=2))
    return report
