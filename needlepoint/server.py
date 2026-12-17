"""NEEDLEPOINT Studio: REST API + local web app.

Run:  needlepoint serve            (http://127.0.0.1:8000, interactive API docs at /docs)
Everything is local; no data leaves the machine except optional model-evaluation calls made
from the CLI with the user's own keys (the Studio never calls model APIs).
"""
from __future__ import annotations

import base64
import io
import json
import math
import re
import secrets
import shutil
import tempfile
import time
import zipfile
from collections import Counter
from pathlib import Path
from typing import Literal, Optional

import numpy as np
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__, gates, wiring
from . import panel as P
from .analysis import wilson
from .evaluate import PRICES, PROVIDER
from .faults import INTENDED, inject
from .spec import Panel

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "studio" / "static"
RUNS = ROOT / "runs" / "studio"
EVIDENCE = ROOT / "evidence" / "final"
RUN_ID = re.compile(r"^[a-z0-9-]{4,40}$")
KEEP_RUNS = 25          # Studio retention: generated runs beyond the newest 25 are pruned automatically
TASK_ID = re.compile(r"^[a-z0-9-]{4,40}$")

app = FastAPI(
    title="NEEDLEPOINT Studio API",
    version=__version__,
    description="Generate certified visual evaluation tasks (instrument panels, wiring), inspect their proofs, "
                "stress-test the validators, explore measured model capabilities, and export datasets "
                "(JSONL, Harbor 0.25). Runs fully offline.",
)


# ----------------------------------------------------------------------------- models
class GenerateRequest(BaseModel):
    family: Literal["instruments", "wiring"] = "instruments"
    n: int = Field(8, ge=1, le=48, description="instruments: number of tasks; wiring: tasks per level")
    seed: Optional[int] = Field(None, description="omit for a random seed")
    difficulty: list[int] = Field(default_factory=lambda: [1, 2, 3])
    profile: Literal["industrial", "healthcare"] = "industrial"
    wiring_op: Literal["TRACE", "MAP"] = Field("TRACE", description="wiring: TRACE one wire, or MAP several wires (partial credit)")


class FaultRequest(BaseModel):
    kind: Literal["occluded", "illegible", "near_threshold", "wrong_key", "leak", "missing_glyph"]
    seed: Optional[int] = None


class EstimateRequest(BaseModel):
    n_tasks: int = Field(1000, ge=1, le=10_000_000)
    models: list[str] = Field(default_factory=lambda: ["gpt-6.2-astra", "claude-opus-5-5"])
    reasoning: Literal["low", "high"] = "low"
    batch: bool = False


# ----------------------------------------------------------------------------- helpers
def _run_dir(run_id: str) -> Path:
    if not RUN_ID.match(run_id):
        raise HTTPException(400, "bad run id")
    if run_id == "final-instruments":
        return EVIDENCE / "instruments"
    d = RUNS / run_id
    if not d.exists():
        raise HTTPException(404, "run not found")
    return d


def _task_dir(run_id: str, task_id: str) -> Path:
    if not TASK_ID.match(task_id):
        raise HTTPException(400, "bad task id")
    d = _run_dir(run_id) / "tasks" / task_id
    if not d.exists():
        raise HTTPException(404, "task not found")
    return d


def _summary(run_id: str, d: Path) -> dict:
    t = json.loads((d / "task.json").read_text())
    c = json.loads((d / "certificate.json").read_text())
    sig = c.get("variation_signature", {})
    return {"task_id": d.name, "run_id": run_id, "family": c.get("family", "instruments"), "op": c["op"],
            "difficulty": sig.get("difficulty"), "question": t["question"], "answer_type": t["answer_type"],
            "image_url": f"/api/tasks/{run_id}/{d.name}/image.png", "has_image": (d / "image.png").exists(),
            "twin_id": (c.get("twin") or {}).get("twin_id") or (c.get("twin") or {}).get("twin_of"),
            "alt": _alt_text(c)}


def _alt_text(cert: dict) -> str:
    """Accessible description of the image's layout (never its readings or the answer)."""
    if cert.get("family") == "wiring":
        s = cert["spec"]
        return f"Wiring diagram: {s['n']} wires between terminal blocks L1–L{s['n']} and R1–R{s['n']}, with crossings."
    spec = cert.get("spec") or {}
    insts = spec.get("instruments", [])
    kinds = Counter(i["kind"] for i in insts)
    names = {"dial": "dial gauge", "linear": "linear gauge", "digital": "digital display"}
    parts = [f"{v} {names[k]}{'s' if v > 1 else ''}" for k, v in kinds.items()]
    tags = ", ".join(i["tag"] for i in insts)
    return f"Instrument panel with {', '.join(parts)}. Tags: {tags}."


def _jsonable(obj):
    """Convert NumPy scalars/arrays (from decoders) into plain JSON types."""
    def conv(o):
        if isinstance(o, np.generic):
            return o.item()
        if isinstance(o, np.ndarray):
            return o.tolist()
        raise TypeError(type(o).__name__)
    return json.loads(json.dumps(obj, default=conv))


def _png_b64(img) -> str:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


# ----------------------------------------------------------------------------- endpoints
@app.get("/api/health")
def health():
    return {"status": "ok", "version": __version__}


@app.get("/api/meta")
def meta():
    """Capabilities, vocabularies and headline evidence for the UI."""
    led = {}
    for s in ("instruments", "healthcare", "wiring"):
        p = EVIDENCE / s / "ledger.json"
        if p.exists():
            led[s] = json.loads(p.read_text())["n_tasks"]
    faults = EVIDENCE / "instruments" / "faults_report.json"
    fr = json.loads(faults.read_text())["gate_fault_injection"]["classes"] if faults.exists() else {}
    hv = EVIDENCE / "harbor_validation" / "results.tsv"
    hv_ok = hv_n = 0
    if hv.exists():
        for line in hv.read_text().splitlines():
            _, _, a, r = line.split("\t")
            hv_n += 1
            hv_ok += (a == "nop" and r == "0.0") or (a == "oracle" and r == "1.0")
    return {
        "version": __version__,
        "families": {"instruments": {"difficulties": [1, 2, 3, 4, 5], "profiles": ["industrial", "healthcare"],
                                     "ops": ["READ", "THRESH", "COMPARE", "DIFF", "COUNT_ALARM", "SCALE", "BIND", "ABSTAIN"]},
                     "wiring": {"difficulties": [1, 2, 3, 4, 5, 6, 7, 8, 9], "ops": ["TRACE", "MAP"]}},
        "gates": [{"id": "G0_determinism", "label": "Deterministic re-render"},
                  {"id": "G1_glyphs", "label": "Glyph coverage"},
                  {"id": "G2_legibility", "label": "Legibility"},
                  {"id": "G3_visibility", "label": "Evidence visible"},
                  {"id": "G4_decoder", "label": "Image-only decoder agrees"},
                  {"id": "G5_margin", "label": "Decision margin"},
                  {"id": "G6_leak", "label": "No answer leak"},
                  {"id": "G8_reserved_red", "label": "Red reserved for alarms"},
                  {"id": "W1_crossing_angle", "label": "Crossings ≥ 22°"},
                  {"id": "W2_image_tracer", "label": "Image-only tracer agrees"},
                  {"id": "W3_legibility", "label": "Terminal labels legible"},
                  {"id": "W4_leak", "label": "No answer leak (wiring)"}],
        "fault_kinds": [{"kind": k, "intended_gate": v} for k, v in INTENDED.items()],
        "evidence": {"final_tasks": sum(led.values()), "by_set": led,
                     "fault_recall": {k: v["recall_intended_gate"] for k, v in fr.items()},
                     "harbor_checks": f"{hv_ok}/{hv_n}"},
    }


@app.post("/api/generate")
def generate(req: GenerateRequest):
    """Generate a small certified batch (all gates must pass). Returns tasks, funnel and rejections."""
    from .factory import generate as gen_instruments
    seed = req.seed if req.seed is not None else secrets.randbelow(10 ** 6)
    run_id = f"{req.family[:4]}-{seed}-{secrets.token_hex(3)}"
    out = RUNS / run_id
    t0 = time.perf_counter()
    if req.family == "wiring":
        levels = tuple(sorted({d for d in req.difficulty if 1 <= d <= 9})) or (1, 2, 3)
        m = wiring.generate(out, per_level=max(1, req.n // len(levels)), levels=levels, seed=seed, log=lambda *_: None,
                            op=req.wiring_op)
        rej = Counter()
        for v in m.values():
            rej.update(v["rejections"])
        accepted = sum(v["accepted"] for v in m.values())
        candidates = accepted + sum(v["rejected"] for v in m.values())
        rejections = []
    else:
        diffs = tuple(sorted({d for d in req.difficulty if 1 <= d <= 5})) or (1, 2, 3)
        m = gen_instruments(out, req.n, seed=seed, profile=req.profile, difficulties=diffs, log=lambda *_: None)
        rej = Counter(m["rejections_by_gate"])
        accepted, candidates = m["accepted"], m["candidates"]
        log = out / "rejection_log.jsonl"
        rejections = [json.loads(x) for x in log.read_text().splitlines() if x.strip()][:50] if log.exists() else []
    tasks = [_summary(run_id, d) for d in sorted((out / "tasks").iterdir()) if d.is_dir()]
    prune_runs()
    return {"run_id": run_id, "seed": seed, "family": req.family, "tasks": tasks,
            "metrics": {"accepted": accepted, "candidates": candidates, "seconds": round(time.perf_counter() - t0, 2),
                        "rejections_by_gate": dict(rej)},
            "rejections": rejections}


def prune_runs(keep: int = KEEP_RUNS) -> int:
    """Delete all but the newest `keep` Studio runs. Returns how many were removed."""
    if not RUNS.exists():
        return 0
    runs_ = sorted((d for d in RUNS.iterdir() if d.is_dir() and RUN_ID.match(d.name)),
                   key=lambda p: p.stat().st_mtime, reverse=True)
    for d in runs_[keep:]:
        shutil.rmtree(d, ignore_errors=True)
    return max(0, len(runs_) - keep)


@app.get("/api/runs")
def runs():
    out = []
    if RUNS.exists():
        for d in sorted(RUNS.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)[:50]:
            if (d / "tasks").exists():
                out.append({"run_id": d.name, "n_tasks": sum(1 for _ in (d / "tasks").iterdir())})
    return {"runs": out}


@app.get("/api/runs/{run_id}")
def run_tasks(run_id: str):
    d = _run_dir(run_id)
    return {"run_id": run_id, "tasks": [_summary(run_id, t) for t in sorted((d / "tasks").iterdir()) if t.is_dir()]}


@app.get("/api/tasks/{run_id}/{task_id}")
def task(run_id: str, task_id: str, reveal: bool = Query(False, description="include the answer key")):
    d = _task_dir(run_id, task_id)
    c = json.loads((d / "certificate.json").read_text())
    out = {**_summary(run_id, d),
           "certificate": {k: c.get(k) for k in ("generator", "spec_hash", "image_sha256", "gates", "trace",
                                                 "variation_signature", "decoder_reads", "targets", "twin",
                                                 "tracer_full_agreement")}}
    if reveal:
        out["answer"] = json.loads((d / "answer.json").read_text())
    return out


@app.get("/api/tasks/{run_id}/{task_id}/image.png")
def task_image(run_id: str, task_id: str):
    d = _task_dir(run_id, task_id)
    if not (d / "image.png").exists():
        raise HTTPException(404, "image not stored for this task (regenerate from seed)")
    return FileResponse(d / "image.png", media_type="image/png")


@app.get("/api/tasks/{run_id}/{task_id}/proof")
def task_proof(run_id: str, task_id: str):
    """What the image-only decoder read, as shapes in image pixel coordinates (for an SVG overlay)."""
    from PIL import Image
    d = _task_dir(run_id, task_id)
    c = json.loads((d / "certificate.json").read_text())
    ans = json.loads((d / "answer.json").read_text())
    img = Image.open(d / "image.png").convert("RGB")
    shapes, verdicts = [], []
    if c.get("family") == "wiring" and c.get("op") == "MAP":
        tr = wiring.trace(img, partial=True)
        for q, want in ans["answer"].items():
            got = tr.get("mapping", {}).get(q)
            if got:
                shapes.append({"type": "polyline", "points": tr["paths"][q], "role": "trace"})
            verdicts.append({"target": q, "decoded": got, "expected": want, "agree": got == want,
                             **({} if got else {"note": "wire lost"})})
    elif c.get("family") == "wiring":
        tr = wiring.trace(img)
        q = f"L{c['spec']['query'] + 1}"
        if tr.get("ok"):
            shapes.append({"type": "polyline", "points": tr["paths"][q], "role": "trace"})
            got = tr["mapping"][q]
            verdicts.append({"target": q, "decoded": got, "expected": ans["answer"], "agree": got == ans["answer"]})
        else:
            verdicts.append({"target": q, "decoded": None, "expected": ans["answer"], "agree": False, "note": tr.get("reason")})
    else:
        panel = Panel(**c["spec"])
        for i, inst in enumerate(panel.instruments):
            if inst.tag not in c["targets"]:
                continue
            dec = P.decode(img, inst)
            x0, y0, x1, y1 = inst.box
            shapes.append({"type": "rect", "x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0, "role": "target", "label": inst.tag})
            det = dec.details or {}
            if inst.covered or not dec.ok or dec.value is None:
                verdicts.append({"target": inst.tag, "decoded": None, "expected": "no readable indicator" if inst.covered else inst.value,
                                 "agree": bool(inst.covered and (not dec.ok or dec.value is None)), "note": dec.reason})
                continue
            if inst.kind == "dial":
                (cx, cy), R = det["center"], det["radius"]
                shapes.append({"type": "circle", "cx": cx, "cy": cy, "r": R, "role": "face"})
                for t in det["ticks_deg"]:
                    a = math.radians(t)
                    shapes.append({"type": "dot", "cx": cx + 0.815 * R * math.cos(a), "cy": cy - 0.815 * R * math.sin(a), "role": "tick"})
                a = math.radians(det["needle_deg"])
                shapes.append({"type": "line", "x1": cx, "y1": cy, "x2": cx + 0.92 * R * math.cos(a), "y2": cy - 0.92 * R * math.sin(a), "role": "needle"})
            elif inst.kind == "linear":
                tx0, ty0, tx1, ty1 = det["tube"]
                shapes.append({"type": "rect", "x": tx0, "y": ty0, "w": tx1 - tx0, "h": ty1 - ty0, "role": "face"})
                for r in det["tick_rows"]:
                    shapes.append({"type": "dot", "cx": tx0 - 6, "cy": r, "role": "tick"})
                shapes.append({"type": "line", "x1": tx0 - 14, "y1": det["fill_top_y"], "x2": tx1 + 14, "y2": det["fill_top_y"], "role": "needle"})
            else:
                rx0, ry0, rx1, ry1 = det["display"]
                shapes.append({"type": "rect", "x": rx0, "y": ry0, "w": rx1 - rx0, "h": ry1 - ry0, "role": "face"})
            for bx in det.get("label_boxes", []):
                shapes.append({"type": "rect", "x": bx[0], "y": bx[1], "w": bx[2] - bx[0], "h": bx[3] - bx[1], "role": "ocr", "label": bx[4]})
            tol = inst.tolerance()
            verdicts.append({"target": inst.tag, "decoded": round(dec.value, 4), "expected": inst.value, "tolerance": tol,
                             "unit": inst.scale.unit, "agree": abs(dec.value - inst.value) <= tol,
                             "alarm_decoded": dec.alarm, "alarm_expected": inst.in_alarm()})
    return _jsonable({"width": img.width, "height": img.height, "shapes": shapes, "verdicts": verdicts})


@app.post("/api/faults/inject")
def faults(req: FaultRequest):
    """Plant one known defect into a fresh candidate and show which gates reject it."""
    seed = req.seed if req.seed is not None else secrets.randbelow(10 ** 6)
    rng = np.random.default_rng(seed)
    for k in range(60):
        got = inject(req.kind, 70_000_000 + seed + k, rng)
        if got:
            break
    else:
        raise HTTPException(500, "could not build a candidate")
    panel, img, q, ov = got
    rep = gates.run_all(panel, img, q, ov)
    clean = P.render(panel)
    return _jsonable({"kind": req.kind, "intended_gate": INTENDED[req.kind], "question": q.text,
            "caught": not rep["passed"], "caught_by": rep["failed"], "gates": rep["gates"],
            "image": _png_b64(img), "clean_image": _png_b64(clean)})


@app.get("/api/results")
def results():
    """Measured capability map from the frozen final evaluation (evidence/final)."""
    from .report import collect, model_tables
    from .ablation import ablation_report
    runs_ = [EVIDENCE / s for s in ("instruments", "healthcare", "wiring") if (EVIDENCE / s).exists()]
    if not runs_:
        return {"available": False}
    MT = model_tables(collect(runs_))
    def cell(v):
        return [*wilson(int(sum(v)), len(v)), len(v)] if v else None
    acc = {op: {m: cell(MT["by_op"][op].get(m)) for m in MT["models"]} for op in sorted(MT["by_op"])}
    levels = {}
    for key, per in MT["by_lvl"].items():
        fam, lv = key.split(":d")
        for m, v in per.items():
            levels.setdefault(fam, {}).setdefault(m, {})[int(lv)] = round(sum(v) / len(v), 4)
    totals = {}
    for m in MT["models"]:
        allv = [x for op in MT["by_op"] for x in MT["by_op"][op].get(m, [])]
        totals[m] = cell(allv)
    abl = {}
    if (EVIDENCE / "ablation" / "ablation_report.json").exists():
        abl = json.loads((EVIDENCE / "ablation" / "ablation_report.json").read_text())
    human = EVIDENCE / "human_check_pilot" / "score.json"
    return {"available": True, "models": MT["models"], "accuracy_by_op": acc, "accuracy_by_level": levels,
            "overall": totals, "blind": MT["blind"], "twin_both_correct": MT["twin"],
            "cost_per_task": {m: round(MT["cost"][m] / max(1, MT["n"][m]), 5) for m in MT["models"]},
            "attribution": {m: dict(MT["attrib"][m].most_common(8)) for m in MT["models"]},
            "ablation": abl, "human": json.loads(human.read_text()) if human.exists() else None}


@app.post("/api/estimate")
def estimate(req: EstimateRequest):
    """Cost to evaluate N tasks on chosen models (generation itself has no API cost)."""
    rows, total = [], 0.0
    out_tok = 120 if req.reasoning == "low" else 1500
    measured = _measured_costs()
    for m in req.models:
        if m not in PRICES:
            raise HTTPException(400, f"unknown model {m}")
        pi, po = PRICES[m]
        if m in measured and req.reasoning == "low":
            per, basis = measured[m], "measured (final evaluation, low reasoning)"
        else:
            per, basis = (1650 * pi + out_tok * po) / 1e6, "price-list formula"
        per *= 0.5 if req.batch else 1.0
        rows.append({"model": m, "provider": PROVIDER[m], "usd_per_task": round(per, 5),
                     "usd_total": round(per * req.n_tasks, 2), "basis": basis})
        total += per * req.n_tasks
    cpu_s = req.n_tasks / 9.0
    return {"n_tasks": req.n_tasks, "rows": rows, "usd_total": round(total, 2), "generation_usd": 0.0,
            "generation_cpu_minutes": round(cpu_s / 60, 1),
            "assumptions": "≈1,650 input tokens per task (image + prompt); output 120 tokens at low reasoning, 1,500 at high; "
                           "batch = 50% discount; generation ≈ 9 certified tasks/s/core (measured with balancing)."}


_MEASURED: dict | None = None


def _measured_costs() -> dict:
    """Mean USD per task actually billed in the frozen final evaluation (image mode)."""
    global _MEASURED
    if _MEASURED is None:
        tot, n = Counter(), Counter()
        for f in EVIDENCE.glob("*/eval/cache/*/*__image.json"):
            r = json.loads(f.read_text())
            tot[r["model"]] += r.get("cost_usd", 0.0)
            n[r["model"]] += 1
        _MEASURED = {m: tot[m] / n[m] for m in n if n[m]}
    return _MEASURED


@app.get("/api/models")
def models():
    return {"models": [{"id": m, "provider": PROVIDER[m], "usd_per_mtok_in": PRICES[m][0], "usd_per_mtok_out": PRICES[m][1]} for m in PRICES]}


@app.get("/api/export/{run_id}")
def export(run_id: str, format: Literal["jsonl", "harbor", "bundle"] = "bundle"):
    """Download a run as a zip: `jsonl` (dataset.jsonl + images), `harbor` (Harbor 0.25 packages) or `bundle` (task folders)."""
    from .harbor_export import export_task
    d = _run_dir(run_id)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        tasks = sorted(p for p in (d / "tasks").iterdir() if p.is_dir())
        if format == "jsonl":
            lines = []
            for t in tasks:
                tj = json.loads((t / "task.json").read_text())
                aj = json.loads((t / "answer.json").read_text())
                cj = json.loads((t / "certificate.json").read_text())
                lines.append(json.dumps({"id": t.name, "image": f"images/{t.name}.png", "question": tj["question"],
                                         "answer": aj["answer"], "answer_type": aj["answer_type"], "tolerance": aj["tolerance"],
                                         "op": cj["op"], "family": cj.get("family", "instruments"),
                                         "difficulty": cj.get("variation_signature", {}).get("difficulty"),
                                         "image_sha256": cj["image_sha256"]}))
                if (t / "image.png").exists():
                    z.write(t / "image.png", f"images/{t.name}.png")
            z.writestr("dataset.jsonl", "\n".join(lines) + "\n")
            z.writestr("README.txt", "NEEDLEPOINT dataset export. One JSON object per line; images in images/. "
                                     "Answers are included: keep this file away from models under test.\n")
        elif format == "harbor":
            with tempfile.TemporaryDirectory() as td:
                for t in tasks:
                    if (t / "image.png").exists():
                        p = export_task(t, Path(td))
                        for f in p.rglob("*"):
                            if f.is_file():
                                z.write(f, f"harbor/{p.name}/{f.relative_to(p)}")
        else:
            for t in tasks:
                for f in t.iterdir():
                    z.write(f, f"tasks/{t.name}/{f.name}")
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/zip",
                             headers={"Content-Disposition": f'attachment; filename="needlepoint-{run_id}-{format}.zip"'})


@app.get("/", include_in_schema=False)
def index():
    p = STATIC / "index.html"
    if not p.exists():
        return JSONResponse({"message": "Studio UI not built; API docs at /docs"})
    return FileResponse(p)


if STATIC.exists():
    app.mount("/static", StaticFiles(directory=STATIC), name="static")
