"""Blind human hand-check: a self-contained local HTML page (no answers inside, nothing uploaded).

The reader answers N tasks; the page shows a JSON blob to paste into
`runs/<run>/human_check/answers.json`; `score_human()` grades it with the same checker rules.
"""
from __future__ import annotations

import base64
import html
import json
import random
from pathlib import Path

from .evaluate import score

PAGE = """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>NEEDLEPOINT hand-check</title>
<style>body{{font-family:system-ui,sans-serif;max-width:1080px;margin:0 auto;padding:16px;background:#f6f6f4;color:#111}}
.t{{background:#fff;border:1px solid #ddd;border-radius:8px;padding:12px;margin:16px 0}} img{{width:100%;height:auto;border-radius:4px}}
input{{font-size:16px;padding:6px;width:260px}} textarea{{width:100%;height:120px}} .q{{font-size:17px;margin:8px 0}}</style></head><body>
<h1>NEEDLEPOINT blind hand-check ({n} tasks)</h1>
<p>Answer from the image only. Numbers without units. Type <b>cannot determine</b> if the value is not readable.
Answers are kept only in this browser tab. When done, press <b>Show results</b>, then copy the JSON into
<code>answers.json</code> next to this file.</p>
{items}
<button onclick="show()">Show results</button><textarea id="out" readonly></textarea>
<script>
function show(){{const a={{}};document.querySelectorAll('input[data-id]').forEach(e=>a[e.dataset.id]=e.value);
document.getElementById('out').value=JSON.stringify(a,null,1);}}
</script></body></html>"""


def build_page(run_dir: Path, n: int = 30, seed: int = 5) -> Path:
    run_dir = Path(run_dir)
    dirs = sorted(p for p in (run_dir / "tasks").iterdir() if p.is_dir())
    random.Random(seed).shuffle(dirs)
    pick = dirs[:n]
    items = []
    for k, d in enumerate(pick, 1):
        t = json.loads((d / "task.json").read_text())
        b64 = base64.b64encode((d / "image.png").read_bytes()).decode()
        items.append(f'<div class="t"><b>{k}.</b><div class="q">{html.escape(t["question"])}</div>'
                     f'<img alt="instrument panel {k}" src="data:image/png;base64,{b64}">'
                     f'<p><input data-id="{t["task_id"]}" placeholder="your answer"></p></div>')
    out = run_dir / "human_check"
    out.mkdir(exist_ok=True)
    (out / "index.html").write_text(PAGE.format(n=len(pick), items="\n".join(items)))
    (out / "task_ids.json").write_text(json.dumps([d.name for d in pick]))
    return out / "index.html"


def score_human(run_dir: Path) -> dict:
    run_dir = Path(run_dir)
    ans = json.loads((run_dir / "human_check" / "answers.json").read_text())
    rows = []
    for tid, got in ans.items():
        exp = json.loads((run_dir / "tasks" / tid / "answer.json").read_text())
        rows.append({"task_id": tid, "expected": exp["answer"], "got": got, "correct": score(exp, got if got != "" else None)})
    k = sum(r["correct"] for r in rows)
    res = {"n": len(rows), "correct": k, "accuracy": round(k / max(1, len(rows)), 4),
           "misses": [r for r in rows if r["correct"] < 1]}
    (run_dir / "human_check" / "score.json").write_text(json.dumps(res, indent=2))
    return res
