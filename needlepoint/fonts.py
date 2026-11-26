"""Bundled fonts (DejaVu, Bitstream Vera licence) and glyph-coverage checks.

Bundling the font makes rendering deterministic across machines and lets the
image-only decoder build OCR templates from the *font*, never from task values.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from fontTools.ttLib import TTFont
from PIL import ImageFont

FONT_DIR = Path(__file__).resolve().parent / "fonts"
FONTS = {
    "sans": FONT_DIR / "DejaVuSans.ttf",
    "bold": FONT_DIR / "DejaVuSans-Bold.ttf",
    "mono": FONT_DIR / "DejaVuSansMono.ttf",
}


@lru_cache(maxsize=256)
def font(size: int, face: str = "sans") -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS[face]), size=size)


@lru_cache(maxsize=8)
def cmap(face: str = "sans") -> frozenset[int]:
    return frozenset(TTFont(str(FONTS[face])).getBestCmap().keys())


def missing_glyphs(text: str, face: str = "sans") -> list[str]:
    """Characters in `text` that the bundled font cannot draw (would render as tofu)."""
    cm = cmap(face)
    return sorted({ch for ch in text if not ch.isspace() and ord(ch) not in cm})
