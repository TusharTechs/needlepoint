"""Shared helpers for instrument plug-ins."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from PIL import ImageDraw

from ..fonts import font
from ..spec import Instrument

TAG_H = 30  # tag-plate height in px


def snap(v: float, step: float) -> float:
    return round(round(v / step) * step, 9)


def pt(cx: float, cy: float, ang_deg: float, r: float) -> tuple[float, float]:
    a = math.radians(ang_deg)
    return (cx + r * math.cos(a), cy - r * math.sin(a))


def draw_tag(d: ImageDraw.ImageDraw, inst: Instrument) -> tuple[int, int, int, int]:
    """Tag plate under the instrument (white plate, bold dark text)."""
    x0, y0, x1, y1 = inst.box
    f = font(17, "bold")
    tw = d.textlength(inst.tag, font=f)
    w = tw + 18
    cx = (x0 + x1) / 2
    rect = (int(cx - w / 2), y1 - TAG_H, int(cx + w / 2), y1 - 4)
    d.rounded_rectangle(rect, radius=4, fill=(245, 245, 240), outline=(30, 30, 30), width=1)
    d.text((cx, (rect[1] + rect[3]) / 2), inst.tag, fill=(20, 20, 20), font=f, anchor="mm")
    return rect


def value_grid(rng: np.random.Generator, scale, step_div: int = 2) -> float:
    """Sample a reading on a grid of minor/step_div so it is resolvable by a careful reader."""
    step = scale.minor / step_div
    n = int(round((scale.vmax - scale.vmin) / step))
    return snap(scale.vmin + int(rng.integers(0, n + 1)) * step, step)


@dataclass
class Decoded:
    ok: bool
    value: float | None = None
    alarm: bool | None = None
    reason: str = "ok"
    details: dict = field(default_factory=dict)
