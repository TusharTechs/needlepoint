"""NEEDLEPOINT command-line interface.

  needlepoint generate --out runs/demo --n 200 --seed 42
  needlepoint faults --out runs/demo                       # gate fault injection + checker mutation tests
  needlepoint harbor --out runs/demo [--limit 20]          # export Harbor 0.25 task packages
  needlepoint eval --out runs/demo --model claude-haiku-5-5 [--blind]
  needlepoint pilot --out runs/exp02_pilot                 # build the EXP-02 pilot set
  needlepoint report --out runs/exp02_pilot                # pilot metrics + error attribution
  needlepoint humancheck --out runs/exp02_pilot            # build / score the blind human hand-check
  needlepoint budget                                       # show API spend vs caps
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import List, Optional

import typer

app = typer.Typer(add_completion=False, help="Proof-carrying instrument-reading task factory.")


@app.command()
def generate(out: Path = typer.Option(..., help="Run directory"), n: int = 100, seed: int = 0,
             family: str = typer.Option("instruments", help="instruments | wiring"),
             profile: str = "industrial", no_twins: bool = False,
             levels: str = typer.Option("1,2,3,4,5,6", help="wiring difficulty levels (1-9; 7-9 are the frontier levels)"),
             wiring_op: str = typer.Option("TRACE", "--wiring-op", help="wiring question: TRACE (one wire) | MAP (every wire, partial credit)"),
             difficulties: str = typer.Option("1,2,3,4", help="instrument difficulty levels to sample (1-5)")):
    """Generate certified tasks (all gates must pass). For wiring, N is tasks per level."""
    if family == "wiring":
        from .wiring import generate as wgen
        wgen(out, per_level=n, levels=tuple(int(x) for x in levels.split(",")), seed=seed, op=wiring_op.upper())
    else:
        from .factory import generate as gen
        gen(out, n, seed=seed, profile=profile, twins=not no_twins,
            difficulties=tuple(int(x) for x in difficulties.split(",")))


@app.command()
def faults(out: Path = typer.Option(...), per_class: int = 60, clean: int = 200, seed: int = 7):
    """Measure gate recall on planted defects and run checker mutation tests."""
    from .faults import checker_mutation_suite, gate_fault_suite
    out.mkdir(parents=True, exist_ok=True)
    g = gate_fault_suite(per_class, clean, seed)
    c = checker_mutation_suite(out) if (out / "tasks").exists() else {"skipped": "no tasks in run dir"}
    (out / "faults_report.json").write_text(json.dumps({"gate_fault_injection": g, "checker_mutation": c}, indent=2))
    typer.echo(json.dumps({k: (v["recall_any_gate"], v["recall_intended_gate"]) for k, v in g["classes"].items()}, indent=1))
    typer.echo(f"clean false-rejection: {g['clean']['false_rejection_rate']}; checker all_ok: {c.get('all_ok')}")


@app.command()
def harbor(out: Path = typer.Option(...), limit: Optional[int] = None, dest: Optional[Path] = None):
    """Export tasks as Harbor 0.25 packages (validate with: harbor run -p <task> -a nop|oracle)."""
    from .harbor_export import export_all
    ps = export_all(out, dest, limit)
    typer.echo(f"exported {len(ps)} Harbor tasks to {(dest or out / 'harbor')}")


@app.command("eval")
def eval_(out: Path = typer.Option(...), model: List[str] = typer.Option(...), blind: bool = False,
          task: Optional[List[str]] = None, workers: int = 4):
    """Evaluate models (budget-capped, cached). Requires API keys in .env."""
    from .evaluate import run
    run(out, list(model), task_ids=task, blind=blind, workers=workers)


@app.command()
def pilot(out: Path = typer.Option(...), seed: int = 2026):
    from .pilot import build_pilot
    m = build_pilot(out, seed)
    typer.echo(json.dumps({k: len(v) for k, v in m["groups"].items()}))


@app.command()
def report(run: List[Path] = typer.Option(..., help="run directory (repeatable)"),
           dest: Path = typer.Option(Path("runs/report"), help="where report.md/.html are written"),
           title: str = "NEEDLEPOINT evidence report"):
    """Build the evidence report (Markdown + self-contained HTML) from one or more runs."""
    from .report import build_report
    typer.echo(str(build_report(list(run), dest, title)))


@app.command("pilot-report")
def pilot_report_cmd(out: Path = typer.Option(...)):
    from .analysis import pilot_report
    typer.echo(json.dumps(pilot_report(out), indent=1))


@app.command()
def ledger(out: Path = typer.Option(...)):
    """Variation ledger: coverage, structural entropy, duplicates, answer balance."""
    from .ledger import build_ledger
    typer.echo(json.dumps(build_ledger(out), indent=1, default=str))


@app.command()
def ablation(out: Path = typer.Option(...), n: int = 40, seed: int = 404, report_only: bool = False):
    """Surface-vs-structure ablation set (evaluate it with `eval`, then re-run with --report-only)."""
    from .ablation import ablation_report, build_ablation
    typer.echo(json.dumps(ablation_report(out) if report_only else build_ablation(out, n, seed), indent=1))


@app.command()
def humancheck(out: Path = typer.Option(...), n: int = 30, score: bool = False):
    from .humancheck import build_page, score_human
    typer.echo(json.dumps(score_human(out), indent=1) if score else str(build_page(out, n)))


@app.command()
def budget():
    from .evaluate import CAPS, Ledger
    led = Ledger()
    for p, cap in CAPS.items():
        typer.echo(f"{p:10s} spent ${led.spent(p):8.4f} / cap ${cap:.2f}")


@app.command()
def recipe(path: Path = typer.Argument(..., help="recipe JSON (see recipes/)"),
           out: Path = typer.Option(Path("runs/recipes"), help="parent directory for the dataset")):
    """Build a whole dataset from a versioned recipe (same recipe + version = byte-identical tasks)."""
    from .factory import generate as gen
    from .ledger import build_ledger
    from .wiring import generate as wgen
    r = json.loads(path.read_text())
    root = out / r["name"]
    for s in r["sets"]:
        d = root / s["name"]
        if s["family"] == "wiring":
            wgen(d, per_level=s["per_level"], levels=tuple(s["levels"]), seed=s["seed"], log=lambda *_: None)
        else:
            gen(d, s["n"], seed=s["seed"], profile=s.get("profile", "industrial"),
                difficulties=tuple(s.get("difficulties", [1, 2, 3, 4])), log=lambda *_: None)
        L = build_ledger(d)
        typer.echo(f"{s['name']:12s} {L['n_tasks']:4d} tasks  {L['structural']['unique_signatures']} structural signatures  "
                   f"true duplicates {L['duplicates']['true_duplicates']}  -> {d}")
    (root / "recipe.json").write_text(json.dumps(r, indent=2))


@app.command()
def clean(keep: int = typer.Option(0, help="Studio runs to keep (newest first)")):
    """Remove generated Studio runs (runs/studio). Evidence and your own run folders are never touched."""
    from .server import RUNS, prune_runs
    n = prune_runs(keep)
    typer.echo(f"removed {n} Studio run(s) from {RUNS}; kept {keep}")


@app.command()
def serve(host: str = "127.0.0.1", port: int = 8000):
    """Start NEEDLEPOINT Studio (web app + REST API; API docs at /docs)."""
    import uvicorn
    typer.echo(f"NEEDLEPOINT Studio -> http://{host}:{port}   (API docs: http://{host}:{port}/docs)")
    uvicorn.run("needlepoint.server:app", host=host, port=port, log_level="warning")


if __name__ == "__main__":
    app()
