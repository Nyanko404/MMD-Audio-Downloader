"""
Material 3 Expressive design tokens: shape scale, type scale, component sizes,
state-layer opacities, spacing and window size classes.  All values are logical
pixels (dp/sp) -- Qt's high-DPI scaling turns them into device pixels.
"""

from __future__ import annotations

from typing import Dict, NamedTuple

# --------------------------------------------------------------------------- shape
class Shape:
    NONE = 0
    EXTRA_SMALL = 4
    SMALL = 8
    MEDIUM = 12
    LARGE = 16
    LARGE_INCREASED = 20
    EXTRA_LARGE = 28
    EXTRA_LARGE_INCREASED = 32
    EXTRA_EXTRA_LARGE = 48
    FULL = 9999  # pill: clamp to height/2 when painting


def corner(radius: float, w: float, h: float) -> float:
    """Resolve a shape token to an actual radius for a w x h box (FULL -> pill)."""
    return min(float(radius), min(w, h) / 2.0)


# --------------------------------------------------------------------------- type
class TypeStyle(NamedTuple):
    size: float      # sp
    line: float      # line height sp
    weight: int      # font weight (CSS 100-900)
    tracking: float  # letter-spacing sp


def _t(size, line, weight, tracking=0.0) -> TypeStyle:
    return TypeStyle(size, line, weight, tracking)


TYPE_SCALE: Dict[str, TypeStyle] = {
    "displayLarge": _t(57, 64, 400, -0.25),
    "displayMedium": _t(45, 52, 400),
    "displaySmall": _t(36, 44, 400),
    "headlineLarge": _t(32, 40, 400),
    "headlineMedium": _t(28, 36, 400),
    "headlineSmall": _t(24, 32, 400),
    "titleLarge": _t(22, 28, 400),
    "titleMedium": _t(16, 24, 500, 0.15),
    "titleSmall": _t(14, 20, 500, 0.1),
    "bodyLarge": _t(16, 24, 400, 0.5),
    "bodyMedium": _t(14, 20, 400, 0.25),
    "bodySmall": _t(12, 16, 400, 0.4),
    "labelLarge": _t(14, 20, 500, 0.1),
    "labelMedium": _t(12, 16, 500, 0.5),
    "labelSmall": _t(11, 16, 500, 0.5),
}
# M3 Expressive "emphasized" variants: same size, heavier weight.
TYPE_SCALE_EMPHASIZED: Dict[str, TypeStyle] = {
    k: TypeStyle(v.size, v.line, 700 if v.size >= 22 else 600, v.tracking)
    for k, v in TYPE_SCALE.items()
}


def type_style(name: str, emphasized: bool = False) -> TypeStyle:
    table = TYPE_SCALE_EMPHASIZED if emphasized else TYPE_SCALE
    return table[name]


def type_qss(name: str, emphasized: bool = False, color: str = "", extra: str = "") -> str:
    """Inline-QSS fragment for a type-scale role (Qt QSS has no line-height)."""
    st = type_style(name, emphasized)
    c = f"color: {color}; " if color else ""
    return (
        f"font-size: {st.size:g}px; font-weight: {st.weight}; "
        f"{c}background: transparent; {extra}"
    )


# --------------------------------------------------------------------------- sizes
class ButtonSize(NamedTuple):
    height: int
    h_padding: int
    icon: int
    font: str
    icon_gap: int


BUTTON_SIZES: Dict[str, ButtonSize] = {
    "xs": ButtonSize(32, 12, 20, "labelLarge", 4),
    "s": ButtonSize(40, 16, 20, "labelLarge", 8),
    "m": ButtonSize(56, 24, 24, "titleMedium", 8),
    "l": ButtonSize(96, 48, 32, "headlineSmall", 12),
}

# --------------------------------------------------------------------------- states
class State:
    HOVER = 0.08
    FOCUS = 0.10
    PRESSED = 0.10
    DRAGGED = 0.16
    DISABLED_CONTENT = 0.38
    DISABLED_CONTAINER = 0.12


# --------------------------------------------------------------------------- spacing
SPACING = {"xs": 4, "s": 8, "m": 12, "l": 16, "xl": 24, "xxl": 32}

# --------------------------------------------------------------------------- window size class
COMPACT, MEDIUM, EXPANDED, LARGE, EXTRA_LARGE = "compact", "medium", "expanded", "large", "extra-large"


def window_size_class(width_dp: float) -> str:
    """M3 window size class: compact <600, medium 600-839, expanded 840-1199,
    large 1200-1599, extra-large >=1600 (dp)."""
    if width_dp < 600:
        return COMPACT
    if width_dp < 840:
        return MEDIUM
    if width_dp < 1200:
        return EXPANDED
    if width_dp < 1600:
        return LARGE
    return EXTRA_LARGE


_MARGINS = {COMPACT: 16, MEDIUM: 24, EXPANDED: 24, LARGE: 32, EXTRA_LARGE: 32}
_MAX_CONTENT = {COMPACT: 0, MEDIUM: 0, EXPANDED: 0, LARGE: 1520, EXTRA_LARGE: 1760}


def page_margin(size_class: str) -> int:
    return _MARGINS.get(size_class, 24)


def max_content_width(size_class: str) -> int:
    """0 means unlimited (fills the pane)."""
    return _MAX_CONTENT.get(size_class, 0)


def pane_gutter(size_class: str) -> int:
    return 16 if size_class in (COMPACT, MEDIUM) else 24
