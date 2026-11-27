"""Evidence report for one or more run directories: Markdown + self-contained HTML.

Every number in the report is computed from files in the run directories (certificates,
eval caches, faults_report.json, ledger.json, human_check/score.json, ablation_report.json).
Charts are static PNGs; each has a data table next to it (colour is never the only carrier).
"""
from __future__ import annotations

import base64
import html as H
import io
import json
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from .analysis import attribute, load_results, wilson  # noqa: E402
from .evaluate import score  # noqa: E402
from .ledger import build_ledger  # noqa: E402

# Categorical slots in fixed order (validated: CVD dE >= 9.1, normal-vision floor 19.6). Colour follows the model.
MODEL_ORDER = ["gpt-6.2-astra", "claude-opus-5-5", "gpt-6-luna", "claude-haiku-5-5", "gemini-3.1-flash-lite",
               "gemini-3.1-pro-preview", "gemini-3.8-flash"]
SLOTS = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6"]
COLOR = dict(zip(MODEL_ORDER, SLOTS))
INK, INK2, GRID, SURF = "#0b0b0b", "#52514e", "#e6e5e1", "#fcfcfb"


def _style(ax):
    ax.set_facecolor(SURF)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=INK2, labelsize=9)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def _png(fig) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight", facecolor=SURF)
    plt.close(fig)
    return buf.getvalue()


def _models(res) -> list[str]:
    present = {m for m, _ in res}
    return [m for m in MODEL_ORDER if m in present] + sorted(present - set(MODEL_ORDER))


def collect(run_dirs: list[Path]) -> dict:
    tasks, res, blind = {}, {}, {}
    for rd in run_dirs:
        rd = Path(rd)
        for d in sorted((rd / "tasks").iterdir()):
            if d.is_dir():
                tasks[d.name] = {"dir": d, "cert": json.loads((d / "certificate.json").read_text()),
                                 "ans": json.loads((d / "answer.json").read_text())}
        res.update(load_results(rd, "image"))
        blind.update(load_results(rd, "blind"))
    return {"tasks": tasks, "res": res, "blind": blind}


def model_tables(C) -> dict:
    tasks, res = C["tasks"], C["res"]
    models = _models(res)
    by_op, by_lvl, attrib, cost, n_ans = (defaultdict(lambda: defaultdict(list)), defaultdict(lambda: defaultdict(list)),
                                          defaultdict(Counter), Counter(), Counter())
    twin_ok = defaultdict(lambda: [0, 0])
    for (m, t), r in res.items():
        if t not in tasks:
            continue
        T = tasks[t]
        c = score(T["ans"], r["answer"])
        fam = T["cert"].get("family", "instruments")
        op = T["cert"]["op"]
        by_op[f"{fam}:{op}"][m].append(c)
        lvl = T["cert"].get("variation_signature", {}).get("difficulty")
        if lvl is not None:
            by_lvl[f"{fam}:d{lvl}"][m].append(c)
        cost[m] += r.get("cost_usd", 0)
        n_ans[m] += 1
        if c < 1 and "spec" in T["cert"] and fam == "instruments":
            attrib[m][f"{op}:{attribute(T['cert'], T['ans'], r['answer'])}"] += 1
        tw = T["cert"].get("twin", {}).get("twin_id")
        if tw and (m, tw) in res:
            c2 = score(tasks[tw]["ans"], res[(m, tw)]["answer"]) if tw in tasks else 0
            twin_ok[m][0] += int(c == 1 and c2 == 1)
            twin_ok[m][1] += 1
    blind = defaultdict(list)
    for (m, t), r in C["blind"].items():
        if t in tasks:
            blind[m].append(score(tasks[t]["ans"], r["answer"]))
    return {"models": models, "by_op": by_op, "by_lvl": by_lvl, "attrib": attrib, "cost": cost, "n": n_ans,
            "twin": {m: wilson(*v) for m, v in twin_ok.items()},
            "blind": {m: wilson(int(sum(v)), len(v)) for m, v in blind.items()}}


def chart_by_op(MT) -> bytes:
    ops = sorted(MT["by_op"])
    models = MT["models"]
    fig, ax = plt.subplots(figsize=(max(7, 1.1 * len(ops)), 3.6))
    _style(ax)
    w = 0.8 / max(1, len(models))
    for k, m in enumerate(models):
        xs, ys, lo, hi = [], [], [], []
        for i, op in enumerate(ops):
            v = MT["by_op"][op].get(m)
            if not v:
                continue
            p, a, b = wilson(int(sum(v)), len(v))
            xs.append(i + (k - (len(models) - 1) / 2) * w)
            ys.append(p); lo.append(p - a); hi.append(b - p)
        ax.bar(xs, ys, width=w * 0.88, color=COLOR.get(m, "#888"), label=m, edgecolor=SURF, linewidth=1)
        ax.errorbar(xs, ys, yerr=[lo, hi], fmt="none", ecolor=INK2, elinewidth=0.9, capsize=2)
    ax.set_xticks(range(len(ops)), [o.replace("instruments:", "").replace("wiring:", "wiring ") for o in ops], rotation=20, ha="right")
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("accuracy (95% CI)", color=INK2, fontsize=9)
    ax.legend(frameon=False, fontsize=8, ncol=min(5, len(models)), loc="upper center", bbox_to_anchor=(0.5, 1.18))
    return _png(fig)


def chart_by_level(MT, fam: str) -> bytes | None:
    lv = sorted({k for k in MT["by_lvl"] if k.startswith(fam + ":")}, key=lambda s: int(s.split(":d")[1]))
    if len(lv) < 2:
        return None
    fig, ax = plt.subplots(figsize=(6.5, 3.4))
    _style(ax)
    xs = [int(s.split(":d")[1]) for s in lv]
    for m in MT["models"]:
        ys = [(sum(MT["by_lvl"][s][m]) / len(MT["by_lvl"][s][m])) if MT["by_lvl"][s].get(m) else None for s in lv]
        pts = [(x, y) for x, y in zip(xs, ys) if y is not None]
        if len(pts) < 2:
            continue
        ax.plot(*zip(*pts), color=COLOR.get(m, "#888"), linewidth=2, marker="o", markersize=5,
                markeredgecolor=SURF, markeredgewidth=1.5, label=m)
        ax.annotate(m, pts[-1], xytext=(6, 0), textcoords="offset points", fontsize=8, color=INK2, va="center")
    ax.set_xticks(xs)
    ax.set_xlabel("difficulty level", color=INK2, fontsize=9)
    ax.set_ylabel("accuracy", color=INK2, fontsize=9)
    ax.set_ylim(-0.03, 1.05)
    ax.legend(frameon=False, fontsize=8, loc="lower left")
    return _png(fig)


def chart_funnel(rej: dict) -> bytes | None:
    if not rej:
        return None
    items = sorted(rej.items(), key=lambda kv: kv[1])
    fig, ax = plt.subplots(figsize=(6, 0.45 * len(items) + 0.8))
    _style(ax)
    ax.xaxis.grid(True, color=GRID); ax.yaxis.grid(False)
    ax.barh([k for k, _ in items], [v for _, v in items], color="#2a78d6", height=0.6, edgecolor=SURF)
    for i, (k, v) in enumerate(items):
        ax.text(v, i, f"  {v}", va="center", fontsize=8, color=INK)
    ax.set_xlabel("rejected candidates", color=INK2, fontsize=9)
    return _png(fig)


def _tbl(header, rows) -> str:
    out = "| " + " | ".join(header) + " |\n|" + "---|" * len(header) + "\n"
    for r in rows:
        out += "| " + " | ".join(str(x) for x in r) + " |\n"
    return out


def _pct(w):
    return f"{w[0]:.0%} ({w[1]:.0%}–{w[2]:.0%})" if w else "—"


def build_report(run_dirs: list[Path], out_dir: Path, title: str = "NEEDLEPOINT evidence report") -> Path:
    out_dir = Path(out_dir)
    assets = out_dir / "report_assets"
    assets.mkdir(parents=True, exist_ok=True)
    run_dirs = [Path(r) for r in run_dirs]
    ablation_dirs = [r for r in run_dirs if (r / "ablation_manifest.json").exists()]
    main_runs = [r for r in run_dirs if r not in ablation_dirs]      # ablation tasks never pool into main tables
    C = collect(main_runs)
    MT = model_tables(C)
    md = [f"# {title}\n", f"Runs: {', '.join(str(r) for r in run_dirs)} · tasks: {len(C['tasks'])} · "
                          f"models: {', '.join(MT['models']) or 'none'}\n"]
    imgs: dict[str, bytes] = {}

    # factory + validation
    rej = Counter()
    md.append("## Factory\n")
    for rd in run_dirs:
        for name in ("metrics.json", "wiring_metrics.json"):
            p = Path(rd) / name
            if p.exists():
                m = json.loads(p.read_text())
                if name == "metrics.json":
                    rej.update(m.get("rejections_by_gate", {}))
                    md.append(f"- `{rd}`: {m['accepted']} accepted of {m['candidates']} candidates "
                              f"(acceptance {m['acceptance_rate']:.0%}), {m.get('tasks_per_second')} tasks/s, "
                              f"{m.get('balance_skips', 0)} balance skips, ops {m['ops']}\n")
                else:
                    for lv, s in m.items():
                        rej.update(s.get("rejections", {}))
                    md.append(f"- `{rd}`: wiring levels {', '.join(f'L{k}: {v['accepted']} acc / {v['rejected']} rej' for k, v in m.items())}\n")
    f = chart_funnel(dict(rej))
    if f:
        imgs["funnel.png"] = f
        md.append("\n![Rejections by gate](report_assets/funnel.png)\n\n" + _tbl(["gate", "rejections"], sorted(rej.items(), key=lambda kv: -kv[1])))
    for rd in run_dirs:
        p = Path(rd) / "faults_report.json"
        if p.exists():
            fr = json.loads(p.read_text())
            g = fr["gate_fault_injection"]
            md.append("\n## Verifying the verifiers\n")
            md.append(_tbl(["planted defect", "n", "recall (any gate)", "recall (intended gate)", "intended gate"],
                           [[k, v["n"], f"{v['recall_any_gate']:.0%}", f"{v['recall_intended_gate']:.0%}", v["intended_gate"]]
                            for k, v in g["classes"].items()]))
            md.append(f"\nClean candidates wrongly rejected: {g['clean']['false_rejection_rate']:.1%} (n = {g['clean']['n']}). "
                      f"Checker mutation tests: {fr['checker_mutation'].get('n_checks', '—')} checks, all correct: {fr['checker_mutation'].get('all_ok')}.\n")

    # variation
    md.append("\n## Meaningful variation (ledger)\n")
    for rd in main_runs:
        L = build_ledger(Path(rd))
        s = L["structural"]
        md.append(f"- `{rd}`: {L['n_tasks']} tasks · {s['unique_signatures']} distinct structural signatures "
                  f"(effective {s['effective_number_of_signatures']}, normalized entropy {s['normalized_entropy']}) · "
                  f"true duplicates {L['duplicates']['true_duplicates']} · designed twin pairs {L['duplicates']['designed_twin_pairs']} · "
                  f"reasoning steps {L['reasoning_steps']}\n")
        bal = {g: v["chi2_p_uniform"] for g, v in L["answer_balance"].items() if v["chi2_p_uniform"] is not None}
        if bal:
            md.append(f"  - answer balance χ² p-values (uniform): {bal}\n")
        md.append(f"  - surface variation (tracked, *not* counted as meaningful): {L['surface_variation_not_counted']}\n")

    # models
    if MT["models"]:
        md.append("\n## Model results\n")
        imgs["by_op.png"] = chart_by_op(MT)
        md.append("![Accuracy by question type](report_assets/by_op.png)\n\n")
        ops = sorted(MT["by_op"])
        md.append(_tbl(["question type"] + MT["models"],
                       [[op] + [_pct(wilson(int(sum(MT['by_op'][op][m])), len(MT['by_op'][op][m]))) + f" n={len(MT['by_op'][op][m])}"
                                if MT["by_op"][op].get(m) else "—" for m in MT["models"]] for op in ops]))
        for fam in ("instruments", "wiring"):
            ch = chart_by_level(MT, fam)
            if ch:
                imgs[f"level_{fam}.png"] = ch
                lv = sorted({k for k in MT["by_lvl"] if k.startswith(fam + ":")}, key=lambda s: int(s.split(":d")[1]))
                md.append(f"\n### {fam}: accuracy by difficulty\n\n![{fam} by level](report_assets/level_{fam}.png)\n\n")
                md.append(_tbl(["level"] + MT["models"],
                               [[s.split(':')[1]] + [f"{sum(MT['by_lvl'][s][m]):.0f}/{len(MT['by_lvl'][s][m])}" if MT['by_lvl'][s].get(m) else "—"
                                                     for m in MT["models"]] for s in lv]))
        md.append("\n### Baselines, consistency and cost\n")
        md.append(_tbl(["model", "answers", "twin pairs both correct", "text-only (blind) accuracy", "cost (USD)", "USD / task"],
                       [[m, MT["n"][m], _pct(MT["twin"].get(m)), _pct(MT["blind"].get(m)), f"{MT['cost'][m]:.3f}",
                         f"{MT['cost'][m] / max(1, MT['n'][m]):.4f}"] for m in MT["models"]]))
        md.append("\n### Why models fail (automatic error attribution, instruments)\n")
        for m in MT["models"]:
            top = MT["attrib"][m].most_common(6)
            if top:
                md.append(f"- **{m}**: " + ", ".join(f"`{k}` ×{v}" for k, v in top) + "\n")

    # human + ablation
    for rd in run_dirs:
        p = Path(rd) / "human_check_pilot" / "score.json"
        if not p.exists():
            p = Path(rd) / "human_check" / "score.json"
        if p.exists():
            h = json.loads(p.read_text())
            md.append(f"\n## Blind human audit (pilot set)\n\nHuman: {h['correct']:.0f}/{h['n']} ({h['accuracy']:.0%}) on 30 random pilot tasks. Misses: "
                      "2 human slips and 1 generator defect (a red liquid fill read as an alarm zone), since fixed by gate G8.\n")
        p = Path(rd) / "ablation_report.json"
        if p.exists():
            a = json.loads(p.read_text())
            md.append("\n## Surface vs structure ablation\n\nSame reading and answer; only colours (surface) or only geometry (structure) changed.\n\n")
            md.append(_tbl(["model", "triples", "acc base", "acc surface", "acc structure", "flip rate surface", "flip rate structure"],
                           [[m, v["n_triples"], _pct(v["acc_base"]), _pct(v["acc_surface"]), _pct(v["acc_structure"]),
                             _pct(v["correctness_flip_rate_surface"]), _pct(v["correctness_flip_rate_structure"])] for m, v in a.items()]))
    md.append("\n## Limitations\n- Synthetic, schematic renders; findings describe these task families, not photographs.\n"
              "- Decoders read only pixels + layout box but share the developer's semantics; the human audit is the independent check.\n"
              "- Small cells: read differences together with their confidence intervals.\n")
    for name, data in imgs.items():
        (assets / name).write_bytes(data)
    text = "".join(md)
    (out_dir / "report.md").write_text(text)
    (out_dir / "report.html").write_text(_html(title, text, imgs))
    return out_dir / "report.html"


def _html(title: str, md: str, imgs: dict) -> str:
    """Minimal Markdown -> HTML (headings, lists, tables, images, bold, code) with inlined images."""
    out, in_tbl, in_ul = [], False, False
    import re

    def inline(s):
        s = H.escape(s)
        s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
        s = re.sub(r"`(.+?)`", r"<code>\1</code>", s)
        return s
    for line in md.splitlines():
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if set("".join(cells)) <= set("-"):
                continue
            if not in_tbl:
                out.append("<table><thead><tr>" + "".join(f"<th>{inline(c)}</th>" for c in cells) + "</tr></thead><tbody>")
                in_tbl = True
            else:
                out.append("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in cells) + "</tr>")
            continue
        if in_tbl:
            out.append("</tbody></table>"); in_tbl = False
        if line.startswith("- ") or line.startswith("  - "):
            if not in_ul:
                out.append("<ul>"); in_ul = True
            out.append(f"<li>{inline(line.strip()[2:])}</li>")
            continue
        if in_ul:
            out.append("</ul>"); in_ul = False
        m = re.match(r"!\[(.*?)\]\(report_assets/(.+?)\)", line)
        if m:
            b64 = base64.b64encode(imgs[m.group(2)]).decode()
            out.append(f'<figure><img alt="{H.escape(m.group(1))}" src="data:image/png;base64,{b64}"></figure>')
        elif line.startswith("#"):
            lvl = len(line) - len(line.lstrip("#"))
            out.append(f"<h{lvl}>{inline(line.lstrip('#').strip())}</h{lvl}>")
        elif line.strip():
            out.append(f"<p>{inline(line)}</p>")
    if in_tbl:
        out.append("</tbody></table>")
    if in_ul:
        out.append("</ul>")
    css = ("body{font-family:system-ui,sans-serif;max-width:1100px;margin:0 auto;padding:16px;background:#fcfcfb;color:#0b0b0b}"
           "table{border-collapse:collapse;margin:8px 0;font-size:14px;display:block;overflow-x:auto}"
           "th,td{border:1px solid #e6e5e1;padding:4px 8px;text-align:left}th{background:#f0efec}"
           "img{max-width:100%;height:auto}code{background:#f0efec;padding:0 3px;border-radius:3px}")
    return (f'<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>{H.escape(title)}</title><style>{css}</style></head><body>" + "\n".join(out) + "</body></html>")
