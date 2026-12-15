"""
High-DPI & 1080p / 2K / 4K Display Scaling Utilities.

Density is applied by Qt itself (QT_SCALE_FACTOR exported by configure_high_dpi_environment()
before QApplication exists) so that all logical pixels scale uniformly and stay vector-crisp.
Previously the computed factor was discarded and only a handful of QSS rules were multiplied,
which left fixed sizes, inline styles, margins and icons at 1.0x on 2K/4K screens.
"""

import ctypes
import os
import sys
from typing import Tuple


def compute_auto_ui_scale(phys_w: int, phys_h: int, os_scale: float) -> float:
    """
    Compute the ideal UI density scale factor for 1080p, 2K (2560x1440), and 4K (3840x2160):
    - 1080p @ 100%, 2K @ 125%, 4K @ 200% -> 1.0
    - 2K (2560x1440) @ 100%, 4K @ 150% -> 1.25
    - 4K (3840x2160) @ 100% -> 1.75
    """
    os_s = max(1.0, float(os_scale))
    logical_w = phys_w / os_s
    logical_h = phys_h / os_s

    if logical_w <= 2050 and logical_h <= 1160:
        return 1.0
    if logical_w <= 2880 and logical_h <= 1620:
        return 1.25

    ratio = min(logical_w / 2200.0, logical_h / 1240.0)
    return round(min(2.0, max(1.4, ratio)), 2)


def detect_windows_primary_display() -> Tuple[int, int, float]:
    """Return (physical_width, physical_height, os_scale) for the primary display."""
    if sys.platform != "win32":
        return (1920, 1080, 1.0)
    try:
        user32 = ctypes.windll.user32
        try:
            # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
            user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except Exception:
            try:
                user32.SetProcessDPIAware()
            except Exception:
                pass

        phys_w = int(user32.GetSystemMetrics(0))
        phys_h = int(user32.GetSystemMetrics(1))
        try:
            dpi = int(user32.GetDpiForSystem())
        except Exception:
            dpi = 96
        if phys_w <= 0 or phys_h <= 0:
            return (1920, 1080, 1.0)
        return (phys_w, phys_h, max(1.0, dpi / 96.0))
    except Exception:
        return (1920, 1080, 1.0)


def resolve_ui_scale(ui_scale_pref: str = "auto") -> float:
    """Resolve user preference ('auto' or explicit float) to a clamped density factor."""
    pref = (ui_scale_pref or "auto").strip().lower()
    if pref != "auto":
        try:
            return round(min(2.0, max(0.85, float(pref))), 2)
        except ValueError:
            pass
    phys_w, phys_h, os_scale = detect_windows_primary_display()
    return compute_auto_ui_scale(phys_w, phys_h, os_scale)


def configure_high_dpi_environment(ui_scale_pref: str = "auto") -> float:
    """
    Prepare Qt high-DPI behaviour *before* QApplication is created and return the density factor.

    - Per-monitor DPI awareness with PassThrough rounding (fractional OS scales such as 125%/150%
      are used as-is; nothing is rounded to an integer, so there is no blur and no oversizing).
    - The density factor (auto: 1080p ~1.0 / 2K ~1.25 / 4K ~1.75, already discounting the Windows
      scale; or the user's manual choice) is applied through QT_SCALE_FACTOR.  Qt multiplies it with
      the OS scale, so *every* logical pixel (fonts, fixed sizes, margins, QSS, SVG icons) scales
      together and is rasterised at native resolution.  A user-defined QT_SCALE_FACTOR wins.
    """
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
    os.environ.setdefault("QT_SCALE_FACTOR_ROUNDING_POLICY", "PassThrough")
    scale = resolve_ui_scale(ui_scale_pref)
    if "QT_SCALE_FACTOR" not in os.environ and abs(scale - 1.0) > 0.01:
        os.environ["QT_SCALE_FACTOR"] = f"{scale:g}"
    return scale
