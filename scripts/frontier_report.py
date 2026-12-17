"""Frontier wiring report: TRACE levels 7-9 and MAP levels 5-9 (partial credit).

Reads evidence/frontier/{trace,map}/eval/results_image.jsonl (cached, budget-capped runs) and writes
evidence/frontier/frontier_metrics.json and evidence/frontier/REPORT.md. Re-run after adding a model.

    python scripts/frontier_report.py
"""
from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FR = ROOT / "evidence" / "frontier"
NAMES = {"gpt-6.2-astra": "GPT-6.2-astra", "claude-opus-5-5": "Claude Opus 5.5", "gpt-6-luna": "GPT-6 Luna",
         "claude-haiku-5-5": "Claude Haiku 5.5", "gemini-3.1-flash-lite": "Gemini 3.1 Flash-Lite",
         "gemini-3.1-pro-preview": "Gemini 3.1 Pro"}


def wilson(k: float, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def load(kind: str) -> list[dict]:
    path = FR / kind / "eval" / "results_image.jsonl"
    rows = [json.loads(x) for x in path.read_text().splitlines() if x.strip()] if path.exists() else []
    last = {}
    for r in rows:                       # latest successful answer per (model, task)
        if not r.get("error"):
            last[(r["model"], r["task_id"])] = r
    for r in last.values():
        cert = json.loads((FR / kind / "tasks" / r["task_id"] / "certificate.json").read_text())
        r["level"] = cert["variation_signature"]["difficulty"]
        if kind == "map":
            r["abstained"] = isinstance(r["answer"], dict) and all("cannot" in str(v).lower() for v in r["answer"].values()) \
                or "cannot" in str(r["answer"]).lower()
    return list(last.values())


def summarise(rows: list[dict]) -> dict:
    by = defaultdict(list)
    for r in rows:
        by[(r["model"], r["level"])].append(r)
        by[(r["model"], "all")].append(r)
    out = defaultdict(dict)
    for (m, lv), rs in sorted(by.items(), key=lambda kv: (kv[0][0], str(kv[0][1]))):
        n = len(rs)
        exact = sum(1 for r in rs if r["correct"] == 1.0)
        partial = sum(r["correct"] for r in rs) / n
        lo, hi = wilson(exact, n)
        out[m][str(lv)] = {"n": n, "exact": exact, "exact_rate": round(exact / n, 4), "exact_ci95": [round(lo, 3), round(hi, 3)],
                           "partial_credit": round(partial, 4),
                           **({"abstained": sum(1 for r in rs if r.get("abstained"))} if "abstained" in rs[0] else {}),
                           "cost_usd": round(sum(r.get("cost_usd") or 0 for r in rs), 4)}
    return out


def main() -> None:
    res = {"trace": summarise(load("trace")), "map": summarise(load("map"))}
    gen = {k: json.loads((FR / k / "wiring_metrics.json").read_text()) for k in ("trace", "map") if (FR / k / "wiring_metrics.json").exists()}
    (FR / "frontier_metrics.json").write_text(json.dumps({"results": res, "generation": gen}, indent=2))
    md = ["# Frontier wiring evidence", "",
          "Harder certified tasks added for the finale: TRACE at levels 7-9 (16-20 wires) and MAP at levels 5-9, "
          "where one task asks for several wires and scores partial credit (share of asked wires traced correctly). "
          "Every asked wire is proven by the image-only tracer (gate W2).", "",
          "## Generation (gate acceptance)", "", "| Task | Level | Wires | Accepted | Rejected | Acceptance |", "|---|---|---|---|---|---|"]
    for k, st in gen.items():
        for lv, v in st.items():
            t = v["accepted"] + v["rejected"]
            md.append(f"| {k.upper()} | {lv} | {v['n_wires']} | {v['accepted']} | {v['rejected']} | {v['accepted'] / t:.0%} |")
    for k, title in (("trace", "TRACE: one wire, all-or-nothing"), ("map", "MAP: several wires, partial credit")):
        md += ["", f"## {title}", "", "| Model | Level | n | All parts correct | 95% CI | Partial credit |"
               + (" Abstained |" if k == "map" else ""), "|---|---|---|---|---|---|" + ("---|" if k == "map" else "")]
        for m, lv in res[k].items():
            for l, v in lv.items():
                row = (f"| {NAMES.get(m, m)} | {l} | {v['n']} | {v['exact']}/{v['n']} ({v['exact_rate']:.0%}) | "
                       f"{v['exact_ci95'][0]:.0%}–{v['exact_ci95'][1]:.0%} | {v['partial_credit']:.0%} |")
                md.append(row + (f" {v['abstained']} |" if k == "map" else ""))
    (FR / "REPORT.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
