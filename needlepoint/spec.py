"""Ground-truth-first specification of a panel of instruments.

Everything the renderer draws and every answer the question programs compute
comes from these models. Models under test never see them.
"""
from __future__ import annotations

import hashlib
import json
import math
from typing import Literal, Optional

from pydantic import BaseModel, Field

Kind = Literal["dial", "linear", "digital"]


class Scale(BaseModel):
    vmin: float
    vmax: float
    major_step: float
    minor_per: int = 1          # minor divisions per major interval (1 = no minor ticks)
    unit: str
    factor: float = 1.0         # printed multiplier, e.g. "×100" -> 100
    decimals: int = 0           # label / display decimals

    @property
    def minor(self) -> float:
        return self.major_step / self.minor_per

    @property
    def n_major(self) -> int:
        return int(round((self.vmax - self.vmin) / self.major_step))

    def fraction(self, v: float) -> float:
        return (v - self.vmin) / (self.vmax - self.vmin)

    def major_values(self) -> list[float]:
        return [round(self.vmin + i * self.major_step, 9) for i in range(self.n_major + 1)]

    def fmt(self, v: float) -> str:
        s = f"{v:.{self.decimals}f}"
        return "0" if s in ("-0", "-0.0", "-0.00") else s


class Band(BaseModel):
    """Alarm band: the instrument is 'in alarm' when lo <= value <= hi."""
    lo: float
    hi: float

    def contains(self, v: float) -> bool:
        return self.lo <= v <= self.hi


class Instrument(BaseModel):
    kind: Kind
    tag: str
    scale: Scale
    value: float
    bands: list[Band] = Field(default_factory=list)
    geom: dict = Field(default_factory=dict)     # kind-specific geometry (structural variation)
    style: dict = Field(default_factory=dict)    # colours / fonts (surface variation)
    box: tuple[int, int, int, int] = (0, 0, 0, 0)  # x0, y0, x1, y1 in panel pixels
    covered: bool = False                        # indicator hidden by a maintenance tag (ABSTAIN)

    def in_alarm(self, v: Optional[float] = None) -> bool:
        v = self.value if v is None else v
        return any(b.contains(v) for b in self.bands)

    def actual(self, v: Optional[float] = None) -> float:
        """Physical quantity after applying a printed multiplier (e.g. ×100)."""
        return (self.value if v is None else v) * self.scale.factor

    def resolution(self) -> float:
        """Smallest value step a careful reader can resolve on this instrument."""
        if self.kind == "digital":
            return 10 ** (-self.scale.decimals)
        return self.scale.minor

    def tolerance(self) -> float:
        """Answer tolerance: half the readable resolution for analog, exact for digital."""
        if self.kind == "digital":
            return 0.5 * 10 ** (-self.scale.decimals) * 0.999
        return 0.5 * self.scale.minor

    def decision_margin_units(self, v: Optional[float] = None) -> float:
        """Distance (value units) from v to the nearest alarm-band edge."""
        v = self.value if v is None else v
        edges = [e for b in self.bands for e in (b.lo, b.hi)
                 if self.scale.vmin < e < self.scale.vmax]
        return min((abs(v - e) for e in edges), default=math.inf)

    def decision_margin_visual(self, v: Optional[float] = None) -> float:
        """Distance to the nearest band edge in *visual* units: degrees for dials,
        percent of scale length for linear gauges, display steps for digital."""
        du = self.decision_margin_units(v)
        if math.isinf(du):
            return du
        span = self.scale.vmax - self.scale.vmin
        if self.kind == "dial":
            return du / span * self.geom["sweep"]
        if self.kind == "linear":
            return du / span * 100.0
        return du / self.resolution()


class Panel(BaseModel):
    panel_id: str
    seed: int
    profile: str
    width: int
    height: int
    background: tuple[int, int, int]
    instruments: list[Instrument]
    degrade: dict = Field(default_factory=dict)   # camera-style degradation (blur, noise, jpeg, light)
    generator_version: str = "0.1.0"

    def spec_hash(self) -> str:
        blob = json.dumps(self.model_dump(mode="json"), sort_keys=True).encode()
        return "sha256:" + hashlib.sha256(blob).hexdigest()

    def by_tag(self, tag: str) -> Instrument:
        return next(i for i in self.instruments if i.tag == tag)
