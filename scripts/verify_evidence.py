"""Regenerate the frozen final datasets from their seeds and compare every image hash with the
committed certificates in evidence/final. Usage: python scripts/verify_evidence.py [--quick]"""
import json
import shutil
import sys
import tempfile
from pathlib import Path

from needlepoint import wiring
from needlepoint.ablation import build_ablation
from needlepoint.factory import generate

EV = Path(__file__).resolve().parent.parent / "evidence" / "final"
SETS = {
    "instruments": lambda o: generate(o, 300, seed=20261206, profile="industrial", difficulties=(1, 2, 3, 4, 5), log=lambda *_: None),
    "healthcare": lambda o: generate(o, 60, seed=20261207, profile="healthcare", difficulties=(1, 2, 3), log=lambda *_: None),
    "wiring": lambda o: wiring.generate(o, per_level=16, seed=20261208, log=lambda *_: None),
    "ablation": lambda o: build_ablation(o, n=80, seed=20261209),
}


def main():
    quick = "--quick" in sys.argv
    ok_all = True
    for name, gen in SETS.items():
        if quick and name in ("instruments", "ablation"):
            continue
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / name
            gen(out)
            want = {d.name: json.loads((d / "certificate.json").read_text())["image_sha256"]
                    for d in (EV / name / "tasks").iterdir()}
            got = {d.name: json.loads((d / "certificate.json").read_text())["image_sha256"]
                   for d in (out / "tasks").iterdir()}
            same = sum(want[k] == got.get(k) for k in want)
            ok = same == len(want) == len(got)
            ok_all &= ok
            print(f"{name:12s} tasks {len(want):3d}  regenerated {len(got):3d}  identical image hashes {same}/{len(want)}  {'OK' if ok else 'MISMATCH'}")
    sys.exit(0 if ok_all else 1)


if __name__ == "__main__":
    main()
