"""Surface-vs-structure ablation (the organizer's "marquee" example, measured).

For each base READ task (single dial) we create two variants with the *same reading and answer*:
  surface   : only colours change (face, ink, needle, bezel, background)
  structure : only geometry changes (sweep angle, minor-tick density, label spacing)
If variation that the factory counts as "meaningful" really is meaningful, structural edits
should change model correctness far more often than surface edits.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from . import catalog, gates, ops
from . import panel as P
from .factory import _task_id, write_task


def _restyle(panel, rng):
    p = panel.model_copy(deep=True)
    x = p.instruments[0]
    old = dict(x.style)
    for key, pal in (("face", catalog.FACES), ("ink", catalog.INKS), ("needle", catalog.NEEDLES), ("bezel", catalog.BEZELS)):
        choices = [c for c in pal if tuple(c) != tuple(old[key])]
        x.style[key] = tuple(choices[rng.integers(len(choices))])
    bgs = [c for c in catalog.PANEL_BG if tuple(c) != tuple(p.background)]
    p.background = tuple(bgs[rng.integers(len(bgs))])
    return p


def _regeom(panel, rng, entry_minors):
    p = panel.model_copy(deep=True)
    x = p.instruments[0]
    g = dict(x.geom)
    sweeps = [s for s in (180, 240, 270, 300) if s != g["sweep"]]
    g["sweep"] = float(sweeps[rng.integers(len(sweeps))])
    g["start"] = 90 + g["sweep"] / 2
    if x.scale.n_major >= 6:
        g["label_every"] = 2 if g["label_every"] == 1 else 1
    x.geom = g
    minors = [m for m in entry_minors if m != x.scale.minor_per]
    if minors:
        new_minor = int(minors[rng.integers(len(minors))])
        step = x.scale.major_step / new_minor / 2
        if abs(round(x.value / step) * step - x.value) < 1e-9:   # reading must stay on the new readable grid
            x.scale = x.scale.model_copy(update={"minor_per": new_minor})
    return p


def build_ablation(out: Path, n: int = 30, seed: int = 404) -> dict:
    out = Path(out)
    rng = np.random.default_rng(seed)
    triples = []
    k = 0
    while len(triples) < n and k < n * 40:
        k += 1
        s = seed * 1_000_000 + k
        base = P.sample_panel(s, "industrial", 1, kinds=["dial"], difficulty=3)
        x = base.instruments[0]
        if x.scale.factor != 1:
            continue
        entry = next((e for e in catalog.INDUSTRIAL if e[1] == x.scale.unit and e[2] == x.scale.vmin
                      and e[3] == x.scale.vmax), None)
        if entry is None:
            continue
        arms = {"base": base, "surface": _restyle(base, rng), "structure": _regeom(base, rng, entry[5])}
        built = {}
        for arm, p in arms.items():
            q = ops.read(p, 0)
            img = P.render(p)
            rep = gates.run_all(p, img, q)
            if not rep["passed"]:
                break
            built[arm] = (p, q, img, rep)
        if len(built) < 3:
            continue
        ids = {}
        for arm, (p, q, img, rep) in built.items():
            tid = _task_id(s, "READ", arm)
            write_task(out, tid, p, img, q, rep, 3)
            ids[arm] = tid
        triples.append(ids)
    man = {"seed": seed, "triples": triples, "n": len(triples), "candidates": k}
    (out / "ablation_manifest.json").write_text(json.dumps(man, indent=2))
    return man


def ablation_report(run_dir: Path) -> dict:
    from .analysis import load_results, wilson
    from .evaluate import score
    run_dir = Path(run_dir)
    man = json.loads((run_dir / "ablation_manifest.json").read_text())
    res = load_results(run_dir, "image")
    models = sorted({m for m, _ in res})
    out = {}
    for m in models:
        acc = {"base": [], "surface": [], "structure": []}
        flips = {"surface": 0, "structure": 0}
        n = 0
        for t in man["triples"]:
            if not all((m, t[a]) in res for a in acc):
                continue
            n += 1
            c = {a: score(json.loads((run_dir / "tasks" / t[a] / "answer.json").read_text()), res[(m, t[a])]["answer"]) for a in acc}
            for a in acc:
                acc[a].append(c[a])
            for a in flips:
                flips[a] += c[a] != c["base"]
        out[m] = {"n_triples": n, **{f"acc_{a}": wilson(int(sum(v)), len(v)) for a, v in acc.items()},
                  "correctness_flip_rate_surface": wilson(flips["surface"], n),
                  "correctness_flip_rate_structure": wilson(flips["structure"], n)}
    (run_dir / "ablation_report.json").write_text(json.dumps(out, indent=2))
    return out
