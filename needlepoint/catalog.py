"""Instrument catalogue: physical quantities, units, realistic ranges, tag prefixes.

All names, tags and devices are fictional and generic (no PII, no real products).
Each entry: (quantity, unit, vmin, vmax, major_step, minor_per options, decimals, tag prefix, factor)
"""
from __future__ import annotations

INDUSTRIAL = [
    ("pressure", "bar", 0, 10, 1, (2, 5, 10), 0, "PT", 1),
    ("pressure", "bar", 0, 16, 2, (2, 4), 0, "PT", 1),
    ("pressure", "bar", -1, 3, 0.5, (5,), 1, "PT", 1),
    ("pressure", "psi", 0, 160, 20, (2, 4), 0, "PT", 1),
    ("pressure", "kPa", 0, 600, 100, (2, 5), 0, "PT", 1),
    ("pressure", "MPa", 0, 1.6, 0.2, (2, 4), 1, "PT", 1),
    ("temperature", "°C", 0, 120, 20, (2, 4), 0, "TT", 1),
    ("temperature", "°C", -20, 60, 10, (2, 5), 0, "TT", 1),
    ("temperature", "°C", 0, 400, 50, (5,), 0, "TT", 1),
    ("temperature", "°F", 30, 230, 20, (2, 4), 0, "TT", 1),
    ("flow", "L/min", 0, 50, 5, (5,), 0, "FT", 1),
    ("flow", "m³/h", 0, 100, 10, (2, 5), 0, "FT", 1),
    ("level", "%", 0, 100, 10, (2, 5), 0, "LT", 1),
    ("level", "m", 0, 5, 0.5, (5,), 1, "LT", 1),
    ("speed", "rpm ×100", 0, 40, 5, (5,), 0, "ST", 100),
    ("speed", "rpm ×1000", 0, 8, 1, (2, 5), 0, "ST", 1000),
    ("current", "A", 0, 50, 10, (2, 5), 0, "IT", 1),
    ("voltage", "V", 0, 300, 50, (5,), 0, "ET", 1),
    ("power", "kW", 0, 30, 5, (5,), 0, "JT", 1),
]

HEALTHCARE = [
    # Perceptual reading only. Generic, fictional equipment; no clinical questions are generated.
    ("gas-cylinder", "bar", 0, 250, 50, (5,), 0, "O2 CYL", 1),
    ("gas-cylinder", "kgf/cm²", 0, 200, 25, (5,), 0, "O2 CYL", 1),
    ("bp-dial", "mmHg", 0, 300, 20, (2, 10), 0, "BP", 1),
    ("flowmeter", "L/min", 0, 15, 1, (2, 4), 0, "O2 FLOW", 1),
    ("vacuum", "kPa", -100, 0, 20, (2, 4), 0, "SUCTION", 1),
    ("infusion", "mL/h", 0, 999.9, 100, (1,), 1, "PUMP", 1),     # digital only
    ("temperature", "°C", 30, 45, 1, (5,), 0, "TEMP", 1),
]

PROFILES = {"industrial": INDUSTRIAL, "healthcare": HEALTHCARE}

# Surface palettes (surface variation: tracked, never counted as "meaningful" variation)
PANEL_BG = [(62, 66, 72), (88, 96, 104), (110, 118, 112), (74, 84, 98), (96, 90, 82)]
FACES = [(238, 238, 230), (246, 246, 246), (236, 232, 214), (226, 232, 236)]
INKS = [(22, 22, 22), (18, 30, 72), (40, 40, 44)]
NEEDLES = [(22, 22, 22), (20, 40, 110), (30, 80, 40)]          # red is reserved for alarm meaning
BEZELS = [(40, 40, 42), (150, 150, 155), (90, 70, 40), (30, 50, 80)]
SEGMENTS = [(60, 255, 120), (255, 180, 40), (90, 220, 255), (240, 240, 240)]   # no red digits
FILLS = [(40, 110, 210), (60, 160, 80), (30, 150, 160), (120, 90, 180)]         # no red/orange fills (human check found a red fill read as an alarm zone)
BAND = (205, 35, 35)
