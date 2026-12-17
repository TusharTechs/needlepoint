"""Partial-credit scoring for multi-part answers (wiring MAP tasks).

Standard library only: the Harbor verifier inlines this file's source into its checker, so the
evaluation harness and the Harbor checker always apply exactly the same rules.

Score = share of left terminals whose right terminal is correct (0.0 to 1.0).
Accepted answer forms (valid alternatives are never penalised):
  {"L1": "R3", ...}        a JSON object (or the same object as a string)
  {"l1": "r3"}, {"L 1": "R-3"}, {"1": "3"}, {"L1": 3}   case, spacing, hyphens, bare numbers
  ["R3", "R1", ...]        a list in the order the question asked the terminals
  "L1->R3, L2->R1"         pairs written as text
Missing terminals count as wrong; extra keys are ignored.
"""
import json
import re


def _num(x, prefix):
    m = re.search(prefix + r"\s*-?\s*(\d+)", str(x), flags=re.I) or re.fullmatch(r"\s*(\d+)\s*", str(x))
    return int(m.group(1)) if m else None


def normalise_mapping(got, keys=None):
    if isinstance(got, str):
        try:
            got = json.loads(got)
        except ValueError:
            pairs = re.findall(r"L\s*-?\s*(\d+)[^LR\d]{0,12}R\s*-?\s*(\d+)", got, flags=re.I)
            return {int(a): int(b) for a, b in pairs}
    if isinstance(got, list):
        order = [_num(k, "L") for k in keys] if keys else list(range(1, len(got) + 1))
        return {k: _num(v, "R") for k, v in zip(order, got)}
    if isinstance(got, dict):
        out = {}
        for k, v in got.items():
            kn, vn = _num(k, "L"), _num(v, "R")
            if kn is not None:
                out[kn] = vn
        return out
    return {}


def map_score(expected, got):
    if got is None or not expected:
        return 0.0
    g = normalise_mapping(got, list(expected))
    hits = sum(1 for k, v in expected.items() if g.get(_num(k, "L")) == _num(v, "R"))
    return round(hits / len(expected), 6)
