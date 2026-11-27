"""Final evaluation runner (frozen datasets in runs/final). Re-runnable: answers are cached,
spend is capped per provider by the ledger in needlepoint/evaluate.py.

Usage: python scripts/final_eval.py
"""
import time
from pathlib import Path

from needlepoint import evaluate as E

E.PRICES.setdefault("gemini-3.1-flash-lite", (0.10, 0.40))   # small; price not independently verified
E.PROVIDER.setdefault("gemini-3.1-flash-lite", "gemini")

R = Path("runs/final")
MAIN = [R / "instruments", R / "healthcare", R / "wiring"]
PLAN = [
    ("image", ["claude-haiku-5-5", "gpt-6-luna"], MAIN, 4),
    ("image", ["gemini-3.1-flash-lite"], MAIN, 2),
    ("image", ["claude-opus-5-5", "gpt-6.2-astra"], MAIN, 4),
    ("blind", ["claude-opus-5-5", "gpt-6.2-astra"], MAIN, 4),
    ("image", ["claude-haiku-5-5", "gpt-6-luna"], [R / "ablation"], 4),
]

for mode, models, runs, workers in PLAN:
    for run in runs:
        for m in models:
            t = time.time()
            recs = E.run(run, [m], blind=(mode == "blind"), workers=workers, log=lambda s: None)
            n = len(recs)
            acc = sum(r["correct"] for r in recs) / max(1, n)
            err = sum(1 for r in recs if r.get("error"))
            cost = sum(r["cost_usd"] for r in recs)
            led = E.Ledger().data["spent"]
            print(f"[{mode}] {run.name:11s} {m:22s} n={n:3d} acc={acc:.3f} errors={err} cost=${cost:.3f} "
                  f"({time.time() - t:.0f}s) ledger={ {k: round(v, 2) for k, v in led.items()} }", flush=True)
print("FINAL EVAL DONE", flush=True)
