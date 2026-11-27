"""Copy a slimmed, committable evidence set from runs/final to evidence/final.

Kept: report; every task's task/answer/certificate JSON; every cached model response; run
metrics, ledgers, fault and ablation reports; 20 sample images per set; the Harbor packages that
were validated (nop/oracle) plus their results; the blind human hand-check from the pilot.
Dropped (regenerable byte-for-byte from seeds, see scripts/verify_evidence.py): remaining images
and Harbor copies.
"""
import random
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC, DST = ROOT / "runs" / "final", ROOT / "evidence" / "final"
SETS = ["instruments", "healthcare", "wiring", "ablation"]
FILES = ["metrics.json", "wiring_metrics.json", "ablation_manifest.json", "ablation_report.json", "ledger.json",
         "faults_report.json", "manifest.jsonl", "rejection_log.jsonl"]

readme = (DST / "README.md").read_text() if (DST / "README.md").exists() else None   # hand-written; keep it
logs = {p.name: p.read_bytes() for p in (DST / "logs").glob("*")} if (DST / "logs").exists() else {}   # test logs; keep them
if DST.exists():
    shutil.rmtree(DST)
DST.mkdir(parents=True)
if logs:
    (DST / "logs").mkdir()
    for name, data in logs.items():
        (DST / "logs" / name).write_bytes(data)
shutil.copytree(SRC / "report", DST / "report")
for s in SETS:
    src, dst = SRC / s, DST / s
    dst.mkdir()
    for f in FILES:
        if (src / f).exists():
            shutil.copy(src / f, dst / f)
    tasks = sorted(p for p in (src / "tasks").iterdir() if p.is_dir())
    sample = set(p.name for p in random.Random(20261212).sample(tasks, min(20, len(tasks))))
    for t in tasks:
        (dst / "tasks" / t.name).mkdir(parents=True)
        for f in ("task.json", "answer.json", "certificate.json"):
            shutil.copy(t / f, dst / "tasks" / t.name / f)
        if t.name in sample:
            shutil.copy(t / "image.png", dst / "tasks" / t.name / "image.png")
    if (src / "eval").exists():
        shutil.copytree(src / "eval", dst / "eval")
validated = SRC / "harbor_validation"
if validated.exists():
    (DST / "harbor_validation").mkdir()
    shutil.copy(validated / "results.tsv", DST / "harbor_validation" / "results.tsv")
    for line in (validated / "results.tsv").read_text().splitlines():
        s, tid, *_ = line.split("\t")
        pkg = SRC / s / "harbor" / tid
        if pkg.exists() and not (DST / "harbor_validation" / "packages" / tid).exists():
            shutil.copytree(pkg, DST / "harbor_validation" / "packages" / tid)
hc = ROOT / "runs" / "exp02_pilot" / "human_check"
if hc.exists():
    (DST / "human_check_pilot").mkdir()
    for f in ("answers.json", "score.json", "task_ids.json"):
        if (hc / f).exists():
            shutil.copy(hc / f, DST / "human_check_pilot" / f)
if readme:
    (DST / "README.md").write_text(readme)
print("evidence written to", DST)
