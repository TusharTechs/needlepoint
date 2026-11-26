"""Executable question programs. Each op computes its answer from the spec and
records a reasoning trace. Ops are the main axis of *meaningful* variation:
they differ in what must be perceived and how it must be combined."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Optional

from .spec import Instrument, Panel

ABSTAIN_ANSWER = "cannot determine"
OPS = ["READ", "THRESH", "COMPARE", "DIFF", "COUNT_ALARM", "SCALE", "BIND", "ABSTAIN"]


@dataclass
class Question:
    op: str
    text: str
    answer: object
    answer_type: str            # number | yesno | tag | int | abstain
    tolerance: float = 0.0
    unit: str = ""
    targets: list = field(default_factory=list)   # instrument indices
    trace: list = field(default_factory=list)
    steps: int = 1

    def to_dict(self):
        return asdict(self)


def _fmt(v: float) -> str:
    return f"{v:g}"


def _readable(inst: Instrument) -> bool:
    return not inst.covered


def read(panel: Panel, i: int, op: str = "READ") -> Optional[Question]:
    inst = panel.instruments[i]
    if inst.scale.factor != 1 or inst.covered:
        return None
    return Question(op, f"What is the reading of {inst.tag}, in {inst.scale.unit}?", inst.value, "number",
                    inst.tolerance(), inst.scale.unit, [i], [f"READ {inst.tag} -> {_fmt(inst.value)} {inst.scale.unit}"])


def scale(panel: Panel, i: int) -> Optional[Question]:
    inst = panel.instruments[i]
    if inst.scale.factor == 1 or inst.covered:
        return None
    base = inst.scale.unit.split(" ")[0]
    ans = inst.actual()
    return Question("SCALE", f"What is the actual value shown by {inst.tag}, in {base}? "
                    f"Apply any multiplier printed on the instrument.", ans, "number",
                    inst.tolerance() * inst.scale.factor, base, [i],
                    [f"READ {inst.tag} -> {_fmt(inst.value)}", f"x{_fmt(inst.scale.factor)} -> {_fmt(ans)} {base}"], 2)


def thresh(panel: Panel, i: int) -> Optional[Question]:
    inst = panel.instruments[i]
    if inst.covered:
        return None
    ans = "yes" if inst.in_alarm() else "no"
    return Question("THRESH", f"Is {inst.tag} currently in its alarm range? (The alarm range is the red zone "
                    f"on analog instruments, or at/above the printed ALARM LIMIT on digital displays.) Answer yes or no.",
                    ans, "yesno", 0.0, "", [i],
                    [f"READ {inst.tag} -> {_fmt(inst.value)}", f"in alarm band -> {ans}"], 2)


def _same_unit_groups(panel: Panel) -> list[list[int]]:
    groups: dict = {}
    for i, inst in enumerate(panel.instruments):
        if _readable(inst) and inst.scale.factor == 1:
            groups.setdefault(inst.scale.unit, []).append(i)
    return [g for g in groups.values() if len(g) >= 2]


def compare(panel: Panel, group: list[int]) -> Optional[Question]:
    insts = [panel.instruments[i] for i in group]
    order = sorted(range(len(group)), key=lambda k: insts[k].value, reverse=True)
    top, second = insts[order[0]], insts[order[1]]
    tags = ", ".join(x.tag for x in insts)
    return Question("COMPARE", f"Which of these instruments shows the highest reading: {tags}? Answer with the tag.",
                    top.tag, "tag", 0.0, "", list(group),
                    [f"READ {x.tag} -> {_fmt(x.value)}" for x in insts] + [f"max -> {top.tag}"], len(group) + 1)


def diff(panel: Panel, i: int, j: int) -> Optional[Question]:
    a, b = panel.instruments[i], panel.instruments[j]
    ans = round(a.value - b.value, 9)
    return Question("DIFF", f"What is the reading of {a.tag} minus the reading of {b.tag}, in {a.scale.unit}?",
                    ans, "number", a.tolerance() + b.tolerance(), a.scale.unit, [i, j],
                    [f"READ {a.tag} -> {_fmt(a.value)}", f"READ {b.tag} -> {_fmt(b.value)}", f"subtract -> {_fmt(ans)}"], 3)


def count_alarm(panel: Panel) -> Optional[Question]:
    if len(panel.instruments) < 2 or any(x.covered for x in panel.instruments):
        return None
    n = sum(x.in_alarm() for x in panel.instruments)
    return Question("COUNT_ALARM", "How many instruments on this panel are currently in their alarm range? "
                    "(Red zone on analog instruments; at/above the printed ALARM LIMIT on digital displays.)",
                    n, "int", 0.0, "", list(range(len(panel.instruments))),
                    [f"{x.tag} alarm={x.in_alarm()}" for x in panel.instruments] + [f"count -> {n}"],
                    len(panel.instruments) + 1)


def abstain(panel: Panel, i: int) -> Optional[Question]:
    inst = panel.instruments[i]
    if not inst.covered:
        return None
    return Question("ABSTAIN", f"What is the reading of {inst.tag}, in {inst.scale.unit}?", ABSTAIN_ANSWER, "abstain",
                    0.0, inst.scale.unit, [i], [f"{inst.tag} indicator absent -> {ABSTAIN_ANSWER}"], 1)
