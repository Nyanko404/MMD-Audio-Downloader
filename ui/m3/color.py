"""
Material 3 dynamic color for MMD Audio Downloader.

Implements a tonal-palette generator (tone 0-100 -> sRGB) and the full Material 3
color-role scheme (light + dark) from a single seed color.  Tone is CIE L*, hue/chroma
come from CIE LCH(ab) (D65) -- a close approximation of Google's HCT that needs no
external dependency.  Chroma is gamut-clipped per tone like HCT does.
"""

from __future__ import annotations

import math
from functools import lru_cache
from typing import Dict, Tuple

_XN, _YN, _ZN = 0.95047, 1.0, 1.08883


def _lin(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _delin(c: float) -> float:
    return 12.92 * c if c <= 0.0031308 else 1.055 * (c ** (1 / 2.4)) - 0.055


def _f(t: float) -> float:
    return t ** (1 / 3) if t > 216 / 24389 else (841 / 108) * t + 4 / 29


def _finv(t: float) -> float:
    return t ** 3 if t > 6 / 29 else (108 / 841) * (t - 4 / 29)


def hex_to_rgb255(hex_str: str) -> Tuple[int, int, int]:
    h = hex_str.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except (ValueError, IndexError):
        return 175, 72, 91


def rgb255_to_hex(r: float, g: float, b: float) -> str:
    r, g, b = (max(0, min(255, int(round(v)))) for v in (r, g, b))
    return f"#{r:02X}{g:02X}{b:02X}"


def hex_to_lch(hex_str: str) -> Tuple[float, float, float]:
    r, g, b = (_lin(v / 255.0) for v in hex_to_rgb255(hex_str))
    x = 0.4124564 * r + 0.3575761 * g + 0.1804375 * b
    y = 0.2126729 * r + 0.7151522 * g + 0.0721750 * b
    z = 0.0193339 * r + 0.1191920 * g + 0.9503041 * b
    fx, fy, fz = _f(x / _XN), _f(y / _YN), _f(z / _ZN)
    L = 116 * fy - 16
    a = 500 * (fx - fy)
    bb = 200 * (fy - fz)
    return L, math.hypot(a, bb), math.degrees(math.atan2(bb, a)) % 360.0


def _lch_to_rgb_lin(L: float, C: float, H: float) -> Tuple[float, float, float]:
    a = C * math.cos(math.radians(H))
    b = C * math.sin(math.radians(H))
    fy = (L + 16) / 116
    fx = fy + a / 500
    fz = fy - b / 200
    x, y, z = _XN * _finv(fx), _YN * _finv(fy), _ZN * _finv(fz)
    r = 3.2404542 * x - 1.5371385 * y - 0.4985314 * z
    g = -0.9692660 * x + 1.8760108 * y + 0.0415560 * z
    bl = 0.0556434 * x - 0.2040259 * y + 1.0572252 * z
    return r, g, bl


def _in_gamut(rgb: Tuple[float, float, float]) -> bool:
    return all(-0.0005 <= v <= 1.0005 for v in rgb)


@lru_cache(maxsize=4096)
def tone_hex(hue: float, chroma: float, tone: float) -> str:
    """sRGB hex for (hue, chroma, tone); chroma is reduced until the color is in gamut."""
    tone = max(0.0, min(100.0, float(tone)))
    if tone >= 99.99:
        return "#FFFFFF"
    if tone <= 0.01:
        return "#000000"
    lo, hi = 0.0, max(0.0, float(chroma))
    rgb = _lch_to_rgb_lin(tone, hi, hue)
    if not _in_gamut(rgb):
        for _ in range(22):
            mid = (lo + hi) / 2
            if _in_gamut(_lch_to_rgb_lin(tone, mid, hue)):
                lo = mid
            else:
                hi = mid
        rgb = _lch_to_rgb_lin(tone, lo, hue)
    r, g, b = (_delin(max(0.0, min(1.0, v))) * 255 for v in rgb)
    return rgb255_to_hex(r, g, b)


class TonalPalette:
    """0-100 tone ladder for a single hue/chroma pair."""

    def __init__(self, hue: float, chroma: float):
        self.hue = hue % 360.0
        self.chroma = chroma

    def tone(self, t: float) -> str:
        return tone_hex(round(self.hue, 2), round(self.chroma, 2), float(t))


def make_palettes(seed_hex: str) -> Dict[str, TonalPalette]:
    _, seed_c, seed_h = hex_to_lch(seed_hex)
    return {
        "primary": TonalPalette(seed_h, max(48.0, seed_c)),
        "secondary": TonalPalette(seed_h, 16.0),
        "tertiary": TonalPalette(seed_h + 60.0, 24.0),
        "neutral": TonalPalette(seed_h, 4.0),
        "neutral_variant": TonalPalette(seed_h, 8.0),
        "error": TonalPalette(25.0, 84.0),
        "success": TonalPalette(150.0, 40.0),
        "warning": TonalPalette(75.0, 46.0),
    }


# role -> (palette, light_tone, dark_tone)
_ROLES = {
    "primary": ("primary", 40, 80),
    "onPrimary": ("primary", 100, 20),
    "primaryContainer": ("primary", 90, 30),
    "onPrimaryContainer": ("primary", 10, 90),
    "primaryFixed": ("primary", 90, 90),
    "inversePrimary": ("primary", 80, 40),
    "secondary": ("secondary", 40, 80),
    "onSecondary": ("secondary", 100, 20),
    "secondaryContainer": ("secondary", 90, 30),
    "onSecondaryContainer": ("secondary", 10, 90),
    "tertiary": ("tertiary", 40, 80),
    "onTertiary": ("tertiary", 100, 20),
    "tertiaryContainer": ("tertiary", 90, 30),
    "onTertiaryContainer": ("tertiary", 10, 90),
    "error": ("error", 40, 80),
    "onError": ("error", 100, 20),
    "errorContainer": ("error", 90, 30),
    "onErrorContainer": ("error", 10, 90),
    "success": ("success", 35, 80),
    "onSuccess": ("success", 100, 20),
    "successContainer": ("success", 90, 25),
    "onSuccessContainer": ("success", 10, 90),
    "warning": ("warning", 38, 80),
    "onWarning": ("warning", 100, 20),
    "warningContainer": ("warning", 90, 28),
    "onWarningContainer": ("warning", 10, 90),
    "background": ("neutral", 98, 6),
    "onBackground": ("neutral", 10, 90),
    "surface": ("neutral", 98, 6),
    "surfaceDim": ("neutral", 87, 6),
    "surfaceBright": ("neutral", 98, 24),
    "surfaceContainerLowest": ("neutral", 100, 4),
    "surfaceContainerLow": ("neutral", 96, 10),
    "surfaceContainer": ("neutral", 94, 12),
    "surfaceContainerHigh": ("neutral", 92, 17),
    "surfaceContainerHighest": ("neutral", 90, 22),
    "onSurface": ("neutral", 10, 90),
    "surfaceVariant": ("neutral_variant", 90, 30),
    "onSurfaceVariant": ("neutral_variant", 30, 80),
    "outline": ("neutral_variant", 50, 60),
    "outlineVariant": ("neutral_variant", 80, 30),
    "inverseSurface": ("neutral", 20, 90),
    "inverseOnSurface": ("neutral", 95, 20),
    "scrim": ("neutral", 0, 0),
    "shadow": ("neutral", 0, 0),
}


@lru_cache(maxsize=64)
def _scheme_cached(seed_hex: str, dark: bool) -> Tuple[Tuple[str, str], ...]:
    pal = make_palettes(seed_hex)
    idx = 2 if dark else 1
    out = []
    for role, spec in _ROLES.items():
        out.append((role, pal[spec[0]].tone(spec[idx])))
    return tuple(out)


def build_scheme(seed_hex: str, dark: bool) -> Dict[str, str]:
    """Full M3 color-role map (primary/onPrimary/.../surfaceContainer*/outline/inverse*)."""
    return dict(_scheme_cached(seed_hex.upper(), bool(dark)))


def with_alpha(hex_str: str, alpha: float) -> str:
    r, g, b = hex_to_rgb255(hex_str)
    return f"rgba({r}, {g}, {b}, {max(0.0, min(1.0, alpha)):.3f})"


def blend(base_hex: str, over_hex: str, amount: float) -> str:
    """Composite over_hex on base_hex with opacity=amount (state layers)."""
    br, bg, bb = hex_to_rgb255(base_hex)
    orr, og, ob = hex_to_rgb255(over_hex)
    a = max(0.0, min(1.0, amount))
    return rgb255_to_hex(br + (orr - br) * a, bg + (og - bg) * a, bb + (ob - bb) * a)
