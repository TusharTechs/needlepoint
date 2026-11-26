"""Panel sampling (ground truth first), layout and rendering."""
from __future__ import annotations

import io

import numpy as np
from PIL import Image, ImageFilter

from . import catalog
from .instruments import dial, digital, linear
from .spec import Instrument, Panel

KINDS = {"dial": dial, "linear": linear, "digital": digital}
W, H = 1024, 768
GRID = {1: (1, 1), 2: (2, 1), 3: (3, 1), 4: (2, 2), 5: (3, 2), 6: (3, 2)}
DIGITAL_ONLY = {"infusion"}
VERSION = "0.1.0"


def _boxes(n: int) -> list[tuple[int, int, int, int]]:
    cols, rows = GRID[n]
    pad = 14
    cw, rh = (W - pad) / cols, (H - pad) / rows
    out = []
    for i in range(n):
        r, c = divmod(i, cols)
        out.append((int(pad + c * cw), int(pad + r * rh), int((c + 1) * cw), int((r + 1) * rh)))
    return out


def _tag(prefix: str, rng, used: set) -> str:
    while True:
        t = f"{prefix} {'ABCDEFGH'[rng.integers(8)]}" if " " in prefix else f"{prefix}-{int(rng.integers(101, 999))}"
        if t not in used:
            used.add(t)
            return t


def sample_panel(seed: int, profile: str = "industrial", n_instruments: int = 1, kinds=None,
                 same_scale: bool = False, difficulty: int = 2) -> Panel:
    """Sample a panel spec. `same_scale` makes all instruments share kind, unit and scale
    (label-binding distractors)."""
    rng = np.random.default_rng(seed)
    cat = catalog.PROFILES[profile]
    kinds = kinds or ["dial", "dial", "linear", "digital"]
    used: set = set()
    insts: list[Instrument] = []
    shared = None
    for box in _boxes(n_instruments):
        if same_scale and shared is not None:
            entry, kind = shared
        else:
            kind = str(rng.choice(kinds))
            if kind == "digital":   # digital readouts: any plain-unit entry (no printed multiplier)
                pool = [e for e in cat if e[8] == 1]
            else:                   # analog: everything except digital-only devices
                pool = [e for e in cat if e[0] not in DIGITAL_ONLY]
            entry = pool[rng.integers(len(pool))]
            shared = (entry, kind)
        mod = KINDS[kind]
        inst = mod.sample(rng, entry, _tag(entry[7], rng, used), difficulty)
        if same_scale and insts:
            inst = inst.model_copy(update={"scale": insts[0].scale, "bands": insts[0].bands, "geom": insts[0].geom,
                                            "value": inst.value if kind == "digital" else inst.value})
            inst.value = min(max(inst.value, inst.scale.vmin), inst.scale.vmax)
        inst.box = box
        insts.append(inst)
    bg = catalog.PANEL_BG[rng.integers(len(catalog.PANEL_BG))]
    degrade = {}
    if difficulty >= 4:     # camera-style capture: still decodable from the final pixels or rejected
        degrade = {"blur": round(float(rng.uniform(0.4, 1.0)), 2), "noise": round(float(rng.uniform(3, 7)), 1),
                   "jpeg": int(rng.integers(55, 80)), "light": round(float(rng.uniform(0.0, 0.25)), 2),
                   "light_dir": round(float(rng.uniform(0, 360)), 1), "noise_seed": int(rng.integers(1 << 30))}
    return Panel(panel_id=f"np-{seed:09d}", seed=seed, profile=profile, width=W, height=H,
                 background=tuple(bg), instruments=insts, degrade=degrade, generator_version=VERSION)


def apply_degrade(img: Image.Image, dg: dict) -> Image.Image:
    if not dg:
        return img
    img = img.filter(ImageFilter.GaussianBlur(dg["blur"]))
    a = np.asarray(img).astype(np.float32)
    h, w = a.shape[:2]
    t = np.radians(dg["light_dir"])
    yy, xx = np.mgrid[0:h, 0:w]
    grad = ((xx / w - 0.5) * np.cos(t) + (yy / h - 0.5) * np.sin(t))
    a *= (1.0 + dg["light"] * grad)[..., None]
    a += np.random.default_rng(dg["noise_seed"]).normal(0, dg["noise"], a.shape)
    img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=dg["jpeg"])
    return Image.open(io.BytesIO(buf.getvalue())).convert("RGB")


def render(panel: Panel, overrides: dict[int, dict] | None = None, only: int | None = None) -> Image.Image:
    img = Image.new("RGB", (panel.width, panel.height), panel.background)
    for i, inst in enumerate(panel.instruments):
        if only is not None and i != only:
            continue
        KINDS[inst.kind].render(img, inst, (overrides or {}).get(i))
    return apply_degrade(img, panel.degrade)


def decode(img: Image.Image | np.ndarray, inst: Instrument):
    arr = np.asarray(img) if isinstance(img, Image.Image) else img
    return KINDS[inst.kind].decode(arr, inst.box)
