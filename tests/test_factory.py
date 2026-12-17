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


# ---------------------------------------------------------------- frontier wiring (levels 7-9, MAP)
def test_mapscore_partial_credit_and_alternative_forms():
    from needlepoint.mapscore import map_score
    exp = {"L1": "R3", "L2": "R1", "L4": "R2", "L5": "R4"}
    assert map_score(exp, exp) == 1.0
    assert map_score(exp, {**exp, "L1": "R1"}) == 0.75                  # one wire wrong
    assert map_score(exp, {"L1": "R3", "L2": "R1"}) == 0.5              # missing wires count as wrong
    assert map_score(exp, {"l1": "r3", "L 2": "R-1", "4": 2, "L5": "R4"}) == 1.0   # case, spaces, hyphens, bare numbers
    assert map_score(exp, "L1 -> R3, L2 -> R1, L4 -> R2, L5 -> R4") == 1.0
    assert map_score(exp, None) == 0.0 and map_score(exp, {}) == 0.0
    assert map_score(exp, {k: "cannot determine" for k in exp}) == 0.0


def test_parser_reads_nested_answers():
    from needlepoint.evaluate import parse
    ans, conf, ok = parse('Tracing...\n{"answer": {"L1": "R2", "L3": "R1"}, "confidence": 0.8}')
    assert ok and ans == {"L1": "R2", "L3": "R1"} and conf == 0.8
    assert parse('{"answer": 12.5, "confidence": 0.9}')[0] == 12.5


def test_map_tasks_are_certified_and_checker_agrees(tmp_path: Path):
    import re
    from needlepoint import wiring
    st = wiring.generate(tmp_path, per_level=2, levels=(5, 7), seed=5, log=lambda *_: None, op="MAP")
    assert all(v["accepted"] == 2 for v in st.values())
    for d in (tmp_path / "tasks").iterdir():
        task = json.loads((d / "task.json").read_text())
        exp = json.loads((d / "answer.json").read_text())
        cert = json.loads((d / "certificate.json").read_text())
        assert task["answer_type"] == "mapping" and cert["op"] == "MAP"
        assert all(g["pass"] for g in cert["gates"].values())
        assert re.search(r"R\d", task["question"]) is None                  # no answer label leaks
        n = cert["spec"]["n"]
        assert set(exp["answer"]) <= {f"L{i + 1}" for i in range(n)}
        assert len(exp["answer"]) == min(wiring.MAP_PARTS, n // 2)
        truth = wiring.answer_map(cert["spec"])
        assert all(truth[k] == v for k, v in exp["answer"].items())       # every asked wire matches ground truth
        assert score(exp, exp["answer"]) == 1.0 == _run_checker(exp, exp["answer"])
        k0 = next(iter(exp["answer"]))
        wrong = {**exp["answer"], k0: "R999"}
        assert score(exp, wrong) == _run_checker(exp, wrong) == round((len(exp["answer"]) - 1) / len(exp["answer"]), 6)


def test_frontier_levels_and_trace_unchanged():
    from needlepoint import wiring
    assert wiring.LADDER[9] == (20, 30)
    spec = wiring.sample(61_000_001, 4, 3)          # level-1 TRACE output must not change (evidence reproducibility)
    rep = wiring.gates(spec, wiring.render(spec))
    assert "map_parts" in rep and rep["map_parts"] is None
