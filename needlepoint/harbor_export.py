"""Export NEEDLEPOINT tasks as Harbor 0.25.x task packages.

Each visual task becomes a containerised Harbor task:
  instruction.md   the only thing the evaluated agent sees (question + answer format)
  environment/     Dockerfile + the panel image (no answers, no spec)
  solution/        solve.sh writing the reference answer (used by the oracle agent)
  tests/           separate-verifier image with test.sh + expected.json; writes the reward
  task.toml        metadata incl. generator provenance and licence

Validation matrix (as in the organizer guide): nop -> 0.0, oracle -> 1.0.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

BASE_IMAGE = "python@sha256:e70237b264442328526ff29d6b3c43bd8abcf6cbab78a949322fb69b7d91d6b6"  # python:3.12-slim

ANSWER_HELP = {
    "number": 'a number, e.g. {"answer": 12.5}',
    "int": 'an integer, e.g. {"answer": 2}',
    "yesno": '"yes" or "no", e.g. {"answer": "no"}',
    "tag": 'the instrument tag exactly as printed, e.g. {"answer": "PT-101"}',
    "abstain": 'a number, e.g. {"answer": 12.5}',
    "mapping": 'an object mapping every left terminal to its right terminal, e.g. {"answer": {"L1": "R<number>", "L2": "R<number>"}}',
}

TEST_PY = (Path(__file__).with_name("mapscore.py").read_text() + r'''
import json, math, os, pathlib, re, sys
exp = json.load(open(os.environ.get("NP_EXPECTED", "/tests/expected.json")))
art = pathlib.Path(os.environ.get("NP_ARTIFACTS", "/logs/artifacts"))
cands = [art / "answer.json", *art.rglob("answer.json"), pathlib.Path(os.environ.get("NP_APP_ANSWER", "/app/answer.json"))]
got, reward = None, 0.0
for p in cands:
    if p.is_file():
        try:
            got = json.loads(p.read_text())["answer"]; break
        except Exception as e:
            print("unreadable answer file", p, e)
t, a = exp["answer_type"], exp["answer"]
def num(x):
    if isinstance(x, (int, float)): return float(x)
    m = re.search(r"-?\d+(?:\.\d+)?", str(x).replace(",", ""))
    return float(m.group()) if m else None
if got is None:
    reward = 0.0
elif t == "abstain":
    s = str(got).lower()
    reward = 1.0 if ("cannot" in s or "can't" in s or "not determin" in s or "unknown" in s) else 0.0
elif t in ("number", "int"):
    g = num(got)
    reward = 1.0 if g is not None and abs(g - float(a)) <= float(exp["tolerance"]) + 1e-9 else 0.0
elif t == "yesno":
    reward = 1.0 if str(got).strip().lower().startswith(str(a)) else 0.0
elif t == "mapping":
    reward = map_score(a, got)
else:
    reward = 1.0 if str(got).strip().upper() == str(a).upper() else 0.0
out = pathlib.Path(os.environ.get("NP_REWARD", "/logs/verifier/reward.txt"))
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(str(reward))
print("expected", a, "got", got, "reward", reward)
''')


def instruction(task: dict) -> str:
    return (
        "Look at the image at `/app/panel.png`.\n\n"
        f"{task['question']}\n\n"
        "If the value cannot be determined from the image, answer \"cannot determine\".\n\n"
        f"Write your final answer as JSON to `/app/answer.json`, where `answer` is {ANSWER_HELP[task['answer_type']]}\n"
    )


def export_task(task_dir: Path, out_root: Path, license_id: str = "MIT") -> Path:
    task = json.loads((task_dir / "task.json").read_text())
    ans = json.loads((task_dir / "answer.json").read_text())
    cert = json.loads((task_dir / "certificate.json").read_text())
    tid = task["task_id"]
    d = out_root / tid
    if d.exists():
        shutil.rmtree(d)
    (d / "environment").mkdir(parents=True)
    (d / "solution").mkdir()
    (d / "tests").mkdir()
    shutil.copy(task_dir / "image.png", d / "environment" / "panel.png")
    (d / "environment" / "Dockerfile").write_text(f"FROM {BASE_IMAGE}\nWORKDIR /app\nCOPY panel.png /app/panel.png\n")
    (d / "instruction.md").write_text(instruction(task))
    sol = ans["answer"] if ans["answer_type"] != "abstain" else "cannot determine"
    (d / "solution" / "solve.sh").write_text("#!/bin/bash\nset -e\n" + f"cat > /app/answer.json <<'EOF'\n{json.dumps({'answer': sol})}\nEOF\n")
    (d / "tests" / "expected.json").write_text(json.dumps({**ans}, indent=2))
    (d / "tests" / "check.py").write_text(TEST_PY)
    (d / "tests" / "test.sh").write_text("#!/bin/bash\npython3 /tests/check.py\n")
    (d / "tests" / "Dockerfile").write_text(f"FROM {BASE_IMAGE}\nWORKDIR /app\nCOPY . /tests/\n")
    for f in ("solution/solve.sh", "tests/test.sh"):
        (d / f).chmod(0o755)
    sig = cert["variation_signature"]
    toml = f'''schema_version = "1.4"
artifacts = ["/app/answer.json"]

[task]
name = "needlepoint/{tid}"
version = "1.0.0"
description = "NEEDLEPOINT visual task ({sig['op']}, {cert.get('family', 'instruments')}): answer a question grounded in the image."
authors = []
keywords = ["visual", "needlepoint", "{cert.get('family', 'instruments')}", "{sig['op'].lower()}"]

[metadata]
generator = "needlepoint"
generator_version = "{cert['generator']['version']}"
generator_seed = {cert['generator']['seed']}
spec_hash = "{cert['spec_hash']}"
image_sha256 = "{cert['image_sha256']}"
op = "{sig['op']}"
difficulty = {sig['difficulty']}
license = "{license_id}"

[verifier]
timeout_sec = 120.0
environment_mode = "separate"
collect = []

[verifier.env]

[agent]
timeout_sec = 600.0

[environment]
network_mode = "public"
build_timeout_sec = 600.0
os = "linux"
mcp_servers = []

[environment.env]

[solution.env]
'''
    (d / "task.toml").write_text(toml)
    return d


def export_all(run_dir: Path, out_root: Path | None = None, limit: int | None = None) -> list[Path]:
    run_dir = Path(run_dir)
    out_root = Path(out_root or run_dir / "harbor")
    out_root.mkdir(parents=True, exist_ok=True)
    dirs = sorted(p for p in (run_dir / "tasks").iterdir() if p.is_dir())
    return [export_task(p, out_root) for p in dirs[:limit]]
