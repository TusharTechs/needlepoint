"""Validation gates. Each gate returns (passed, detail). A task is accepted only if all pass.

G0 determinism     re-render from spec reproduces identical pixels
G1 glyphs          every printed string is covered by the bundled font
G2 legibility      label size and contrast (WCAG ratio of rendered colours) above thresholds
G3 visibility      evidence pixels of target instruments are not altered by anything else drawn
G4 decoder         image-only decoder agrees with the spec answer within tolerance
G5 margin          decision questions keep a visual margin from alarm boundaries / ties
G6 leak            the answer is not recoverable from the question text
"""
from __future__ import annotations

import hashlib
import re

import numpy as np

from . import panel as P
from .fonts import missing_glyphs
from .ops import Question
from .spec import Panel

MIN_LABEL_PX = 11
MIN_CONTRAST = 4.5
MARGIN = {"dial": 6.0, "linear": 3.0, "digital": 2.0}   # degrees / % of length / display steps


def _lum(c):
    ch = [x / 255 for x in c]
    ch = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in ch]
    return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]


def contrast(c1, c2) -> float:
    a, b = sorted([_lum(c1), _lum(c2)], reverse=True)
    return (a + 0.05) / (b + 0.05)


def img_hash(img) -> str:
    return hashlib.sha256(np.asarray(img).tobytes()).hexdigest()


def g0_determinism(panel: Panel, img, overrides) -> tuple[bool, str]:
    return (img_hash(P.render(panel, overrides)) == img_hash(img), "re-render identical")


def g1_glyphs(panel: Panel, overrides) -> tuple[bool, str]:
    texts = []
    for i, x in enumerate(panel.instruments):
        o = (overrides or {}).get(i, {})
        texts += [x.tag, o.get("unit_text", x.scale.unit)] + [x.scale.fmt(v) for v in x.scale.major_values()]
    miss = sorted({m for t in texts for m in missing_glyphs(t)})
    return (not miss, f"missing={miss}" if miss else "all glyphs covered")


def g2_legibility(panel: Panel, q: Question, overrides) -> tuple[bool, str]:
    for i in q.targets:
        x = panel.instruments[i]
        o = (overrides or {}).get(i, {})
        px = o.get("label_px", P.KINDS[x.kind].label_px(x))
        if x.kind == "digital":
            fg, bg = o.get("label_rgb", (235, 235, 235)), P.digital.LABEL_STRIP
        else:
            fg, bg = o.get("label_rgb", x.style["ink"]), x.style.get("face", x.style.get("plate"))
        c = contrast(fg, bg)
        if px < MIN_LABEL_PX or c < MIN_CONTRAST:
            return False, f"{x.tag}: label {px}px contrast {c:.1f}"
    return True, "labels legible"


def g3_visibility(panel: Panel, img, q: Question, overrides) -> tuple[bool, str]:
    arr = np.asarray(img).astype(np.int16)
    for i in q.targets:
        x = panel.instruments[i]
        if x.covered:
            continue
        ref = np.asarray(P.render(panel, None, only=i)).astype(np.int16)
        m = P.KINDS[x.kind].evidence_mask(x, (panel.width, panel.height))
        if m.sum() == 0:
            return False, f"{x.tag}: empty evidence mask"
        same = (np.abs(arr[m] - ref[m]).sum(axis=1) < 30).mean()
        if same < 0.95:
            return False, f"{x.tag}: evidence {same:.0%} unaltered"
    return True, "evidence unoccluded"


def g4_decoder(panel: Panel, img, q: Question) -> tuple[bool, str, dict]:
    reads = {}
    for i in q.targets:
        x = panel.instruments[i]
        d = P.decode(img, x)
        reads[x.tag] = {"ok": d.ok, "value": d.value, "alarm": d.alarm, "reason": d.reason}
        if x.covered:
            if d.ok and d.value is not None:
                return False, f"{x.tag}: covered indicator still decodable", reads
            continue
        if not d.ok or d.value is None:
            return False, f"{x.tag}: decoder failed ({d.reason})", reads
        if abs(d.value - x.value) > x.tolerance():
            return False, f"{x.tag}: decoder {d.value:.4g} vs spec {x.value:.4g}", reads
        if q.op in ("THRESH", "COUNT_ALARM") and d.alarm is not None and d.alarm != x.in_alarm():
            return False, f"{x.tag}: decoder alarm {d.alarm} vs spec {x.in_alarm()}", reads
    return True, "decoder agrees", reads


def g5_margin(panel: Panel, q: Question) -> tuple[bool, str]:
    insts = [panel.instruments[i] for i in q.targets]
    if q.op in ("THRESH", "COUNT_ALARM"):
        for x in insts:
            mv = x.decision_margin_visual()
            if mv < MARGIN[x.kind] or x.decision_margin_units() < x.resolution():
                return False, f"{x.tag}: margin {mv:.1f} below {MARGIN[x.kind]}"
    if q.op == "COMPARE":
        vals = sorted((x.value for x in insts), reverse=True)
        need = 2 * max(x.resolution() for x in insts)
        if vals[0] - vals[1] < need:
            return False, f"top-two gap {vals[0] - vals[1]:.4g} < {need:.4g}"
    return True, "margins ok"


def g6_leak(q: Question) -> tuple[bool, str]:
    t = q.text.lower()
    a = q.answer
    if q.answer_type in ("number", "int"):
        if re.search(rf"(?<![\d.]){re.escape(f'{a:g}')}(?![\d.])", t):
            return False, "numeric answer appears in question"
    elif q.answer_type == "tag":
        pass  # tags are necessarily listed as options; balanced by sampling
    elif str(a).lower() in t.replace("answer yes or no", ""):
        return False, "answer text appears in question"
    return True, "no leak"


def g8_reserved_red(panel: Panel) -> tuple[bool, str]:
    """Red is reserved for alarm meaning: no needle, fill or digit colour may look like the alarm band."""
    from .catalog import BAND
    for x in panel.instruments:
        for key in ("needle", "fill", "seg"):
            c = x.style.get(key)
            if c and sum(abs(a - b) for a, b in zip(c, BAND)) < 150 or (c and c[0] > 170 and c[1] < 110 and c[2] < 110):
                return False, f"{x.tag}: {key} colour {tuple(c)} confusable with alarm red"
    return True, "red reserved for alarm bands"


def run_all(panel: Panel, img, q: Question, overrides=None) -> dict:
    res = {}
    res["G0_determinism"] = g0_determinism(panel, img, overrides)
    res["G1_glyphs"] = g1_glyphs(panel, overrides)
    res["G2_legibility"] = g2_legibility(panel, q, overrides)
    res["G3_visibility"] = g3_visibility(panel, img, q, overrides)
    ok4, msg4, reads = g4_decoder(panel, img, q)
    res["G4_decoder"] = (ok4, msg4)
    res["G5_margin"] = g5_margin(panel, q)
    res["G6_leak"] = g6_leak(q)
    res["G8_reserved_red"] = g8_reserved_red(panel)
    passed = all(v[0] for v in res.values())
    return {"passed": passed, "gates": {k: {"pass": v[0], "detail": v[1]} for k, v in res.items()},
            "decoder_reads": reads, "failed": [k for k, v in res.items() if not v[0]]}
