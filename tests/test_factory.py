import json
from pathlib import Path

import numpy as np
import pytest

from needlepoint import catalog, gates
from needlepoint import panel as P
from needlepoint.evaluate import score
from needlepoint.factory import build, generate
from needlepoint.faults import _run_checker
from needlepoint.instruments import dial, digital, linear
from needlepoint.ocr import read_words
from PIL import Image, ImageDraw
from needlepoint.fonts import font


def test_render_is_deterministic():
    p = P.sample_panel(123, n_instruments=4)
    assert gates.img_hash(P.render(p)) == gates.img_hash(P.render(P.sample_panel(123, n_instruments=4)))


@pytest.mark.parametrize("mod", [dial, linear, digital])
def test_decoder_within_tolerance(mod):
    rng = np.random.default_rng(0)
    ok = 0
    for i in range(40):
        entry = catalog.INDUSTRIAL[rng.integers(len(catalog.INDUSTRIAL))]
        inst = mod.sample(rng, entry, "XT-101", 2)
        inst.box = (0, 0, 420, 400)
        img = Image.new("RGB", (420, 400), (88, 96, 104))
        mod.render(img, inst)
        d = mod.decode(np.asarray(img), inst.box)
        if d.ok and d.value is not None:
            assert abs(d.value - inst.value) <= inst.tolerance()
            ok += 1
    assert ok >= 36  # decode yield >= 90%; every decoded value must be within tolerance


def test_ocr_reads_numbers():
    for w in ["0", "-20", "1.6", "250", "999.9"]:
        im = Image.new("RGB", (160, 60), (238, 238, 230))
        ImageDraw.Draw(im).text((20, 15), w, fill=(22, 22, 22), font=font(14))
        m = np.abs(np.asarray(im).astype(int) - np.array([238, 238, 230])).sum(2) > 150
        assert float(read_words(m)[0][0]) == float(w)


def test_gates_reject_occlusion():
    for s in range(1, 60):
        b = build(s, "READ", "industrial", 1)
        if b:
            panel, q = b
            ov = {q.targets[0]: {"occlude": True}}
            rep = gates.run_all(panel, P.render(panel, ov), q, ov)
            assert not rep["passed"] and "G3_visibility" in rep["failed"]
            return
    pytest.skip("no READ candidate")


def test_generate_and_checker_agree(tmp_path: Path):
    generate(tmp_path, 12, seed=3, log=lambda *_: None)
    for d in (tmp_path / "tasks").iterdir():
        exp = json.loads((d / "answer.json").read_text())
        good = exp["answer"] if exp["answer_type"] != "abstain" else "cannot determine"
        assert score(exp, good) == 1.0 == _run_checker(exp, good)
        assert score(exp, None) == 0.0 == _run_checker(exp, None)
        cert = json.loads((d / "certificate.json").read_text())
        assert all(g["pass"] for g in cert["gates"].values())   # includes the G6 answer-leak gate


def test_balancer_keeps_answers_flat():
    from needlepoint.factory import Balancer
    b = Balancer(slack=1)
    key = lambda v: ("G", v, [0, 1, 2])
    assert b.ok(key(0)); b.add(key(0))
    assert b.ok(key(0)); b.add(key(0))          # 2 vs min 0 -> next 0 must wait
    assert not b.ok(key(0)) and b.ok(key(1))


def test_ledger_and_report(tmp_path: Path):
    from needlepoint.ledger import build_ledger
    from needlepoint.report import build_report
    generate(tmp_path / "run", 30, seed=4, log=lambda *_: None)
    L = build_ledger(tmp_path / "run")
    assert L["n_tasks"] == 30 and L["duplicates"]["true_duplicates"] == 0
    assert L["structural"]["unique_signatures"] >= 10
    html = build_report([tmp_path / "run"], tmp_path / "rep")
    assert html.exists() and "Meaningful variation" in html.read_text()
