"""
Crisp Vector SVG Icon System for MMD Audio Downloader.
Renders HiDPI theme-aware QIcon and QPixmap assets from clean inline SVG templates,
eliminating inconsistent emoji rendering and monochrome boxes on Windows.
"""

import math
from typing import Dict, Tuple
from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer


# Clean 24x24 Lucide-style vector stroke paths (stroke="{color}")
SVG_ICONS: Dict[str, str] = {
    "waveform": (
        '<path d="M2 12h2m3-5v10m4-14v18m4-12v6m4-9v12m2-6h1" '
        'fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "download": (
        '<path d="M12 3v12m0 0l-4.5-4.5M12 15l4.5-4.5M4 19h16" '
        'fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "convert": (
        '<path d="M7 7h12l-3.5-3.5M17 17H5l3.5 3.5" '
        'fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "tasks": (
        '<path d="M9 6h11M9 12h11M9 18h11M4 6h.01M4 12h.01M4 18h.01" '
        'fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "settings": (
        '<circle cx="12" cy="12" r="3" fill="none" stroke="{color}" stroke-width="1.9"/>'
        '<path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06'
        'a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09'
        'A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06'
        'a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09'
        'A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06'
        'a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09'
        'a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06'
        'a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09'
        'a1.65 1.65 0 0 0-1.51 1z" fill="none" stroke="{color}" stroke-width="1.7" '
        'stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "menu": (
        '<path d="M4 7h16M4 12h16M4 17h16" '
        'fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"/>'
    ),
    "sidebar_left": (
        '<rect x="3" y="4" width="18" height="16" rx="2" fill="none" stroke="{color}" stroke-width="1.8"/>'
        '<path d="M9 4v16" stroke="{color}" stroke-width="1.8"/>'
    ),
    "sun": (
        '<circle cx="12" cy="12" r="4" fill="none" stroke="{color}" stroke-width="1.9"/>'
        '<path d="M12 2v2m0 16v2M4.93 4.93l1.41 1.41m11.32 11.32l1.41 1.41M2 12h2m16 0h2'
        'M4.93 19.07l1.41-1.41m11.32-11.32l1.41-1.41" '
        'fill="none" stroke="{color}" stroke-width="1.9" stroke-linecap="round"/>'
    ),
    "moon": (
        '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" '
        'fill="none" stroke="{color}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "monitor": (
        '<rect x="3" y="4" width="18" height="12" rx="2" fill="none" stroke="{color}" stroke-width="1.9"/>'
        '<path d="M8 20h8M12 16v4" fill="none" stroke="{color}" stroke-width="1.9" stroke-linecap="round"/>'
    ),
    "link": (
        '<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71'
        'M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71" '
        'fill="none" stroke="{color}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "clipboard": (
        '<rect x="8" y="2" width="8" height="4" rx="1" fill="none" stroke="{color}" stroke-width="1.8"/>'
        '<path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2" '
        'fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "search": (
        '<circle cx="11" cy="11" r="7" fill="none" stroke="{color}" stroke-width="2"/>'
        '<path d="M20 20l-4.2-4.2" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"/>'
    ),
    "folder": (
        '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z" '
        'fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "folder_open": (
        '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v1M3 10h18l-2 9H5l-2-9z" '
        'fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "upload": (
        '<path d="M12 16V4m0 0L7.5 8.5M12 4l4.5 4.5M4 19h16" '
        'fill="none" stroke="{color}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "music": (
        '<path d="M9 18V5l12-2v13" fill="none" stroke="{color}" stroke-width="1.9" '
        'stroke-linecap="round" stroke-linejoin="round"/>'
        '<circle cx="6" cy="18" r="3" fill="none" stroke="{color}" stroke-width="1.9"/>'
        '<circle cx="18" cy="16" r="3" fill="none" stroke="{color}" stroke-width="1.9"/>'
    ),
    "film": (
        '<rect x="3" y="5" width="18" height="14" rx="2" fill="none" stroke="{color}" stroke-width="1.8"/>'
        '<path d="M7 5v14M17 5v14M3 10h4M3 14h4M17 10h4M17 14h4" '
        'fill="none" stroke="{color}" stroke-width="1.6"/>'
    ),
    "disc": (
        '<circle cx="12" cy="12" r="9" fill="none" stroke="{color}" stroke-width="1.8"/>'
        '<circle cx="12" cy="12" r="3" fill="none" stroke="{color}" stroke-width="1.8"/>'
    ),
    "sliders": (
        '<path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M2 14h4M10 8h4M18 16h4" '
        'fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round"/>'
    ),
    "play": (
        '<polygon points="6,4 20,12 6,20" fill="{color}" stroke="{color}" '
        'stroke-width="1.5" stroke-linejoin="round"/>'
    ),
    "pause": (
        '<rect x="6" y="4" width="4" height="16" rx="1" fill="{color}"/>'
        '<rect x="14" y="4" width="4" height="16" rx="1" fill="{color}"/>'
    ),
    "stop": (
        '<rect x="5" y="5" width="14" height="14" rx="2" fill="{color}"/>'
    ),
    "volume": (
        '<polygon points="11,5 6,9 2,9 2,15 6,15 11,19" fill="none" stroke="{color}" '
        'stroke-width="1.8" stroke-linejoin="round"/>'
        '<path d="M15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13" '
        'fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round"/>'
    ),
    "trash": (
        '<path d="M3 6h18M8 6V4h8v2M6 6l1 14h10l1-14M10 11v6M14 11v6" '
        'fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "refresh": (
        '<path d="M21 12a9 9 0 1 1-2.64-6.36L21 8M21 3v5h-5" '
        'fill="none" stroke="{color}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "check": (
        '<path d="M4 12.5l5.5 5.5L20 6.5" '
        'fill="none" stroke="{color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "close": (
        '<path d="M6 6l12 12M18 6L6 18" '
        'fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"/>'
    ),
    "info": (
        '<circle cx="12" cy="12" r="9" fill="none" stroke="{color}" stroke-width="1.8"/>'
        '<path d="M12 16v-4M12 8h.01" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"/>'
    ),
    "palette": (
        '<path d="M12 3a9 9 0 1 0 0 18h1.5a2.5 2.5 0 0 0 0-5H12a2 2 0 0 1 0-4h4a5 5 0 0 0 0-9h-4z" '
        'fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
        '<circle cx="7.5" cy="10.5" r="1" fill="{color}"/>'
        '<circle cx="10.5" cy="7.5" r="1" fill="{color}"/>'
        '<circle cx="15" cy="8.5" r="1" fill="{color}"/>'
    ),
    "cpu": (
        '<rect x="6" y="6" width="12" height="12" rx="2" fill="none" stroke="{color}" stroke-width="1.8"/>'
        '<path d="M9 1v3M15 1v3M9 20v3M15 20v3M1 9h3M1 15h3M20 9h3M20 15h3" '
        'fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round"/>'
    ),
    "zap": (
        '<polygon points="13,2 4,14 11,14 10,22 20,10 13,10" '
        'fill="none" stroke="{color}" stroke-width="1.8" stroke-linejoin="round"/>'
    ),
    "save": (
        '<path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z" '
        'fill="none" stroke="{color}" stroke-width="1.8" stroke-linejoin="round"/>'
        '<path d="M17 21v-7H7v7M7 3v5h8" fill="none" stroke="{color}" stroke-width="1.8" stroke-linejoin="round"/>'
    ),
    "export": (
        '<path d="M14 3h7v7M10 14L21 3M21 14v5a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5" '
        'fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "layers": (
        '<polygon points="12,3 2,8 12,13 22,8" fill="none" stroke="{color}" stroke-width="1.8" stroke-linejoin="round"/>'
        '<path d="M2 13l10 5 10-5M2 17l10 5 10-5" fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "compress": (
        '<path d="M4 14h6v6M20 10h-6V4M14 10l7-7M3 21l7-7" '
        'fill="none" stroke="{color}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "globe": (
        '<circle cx="12" cy="12" r="9" fill="none" stroke="{color}" stroke-width="1.8"/>'
        '<path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18" '
        'fill="none" stroke="{color}" stroke-width="1.7" stroke-linecap="round"/>'
    ),
    "image": (
        '<rect x="3" y="4" width="18" height="16" rx="2" fill="none" stroke="{color}" stroke-width="1.8"/>'
        '<circle cx="8.5" cy="9.5" r="1.5" fill="{color}"/>'
        '<path d="M21 16l-5-5L5 20" fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "alert": (
        '<path d="M10.3 3.9L1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z" '
        'fill="none" stroke="{color}" stroke-width="1.8" stroke-linejoin="round"/>'
        '<path d="M12 9v4M12 17h.01" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"/>'
    ),
    "gauge": (
        '<path d="M12 14l4-4M3.3 17a10 10 0 1 1 17.4 0" '
        'fill="none" stroke="{color}" stroke-width="1.9" stroke-linecap="round"/>'
        '<circle cx="12" cy="14" r="1.5" fill="{color}"/>'
    ),
    "cat_mark": (
        '<g transform="scale(0.24)">'
        '<rect width="100" height="100" rx="50" fill="{color}"/>'
        '<path d="M23 62V29l20 15h14l20-15v33C77 87 23 87 23 62Z" '
        'fill="none" stroke="#F5F1EC" stroke-width="4.5" stroke-linejoin="round"/>'
        '<path d="M35 58h5m20 0h5M47 66l3 3 3-3" '
        'stroke="#F5F1EC" stroke-width="4.5" stroke-linecap="round" stroke-linejoin="round" fill="none"/>'
        '</g>'
    ),
}

_PIXMAP_CACHE: Dict[Tuple[str, str, int, int], QPixmap] = {}
_QUIT_HOOKED = False


def clear_icon_cache() -> None:
    """Release cached QPixmap instances safely before QApplication shutdown."""
    _PIXMAP_CACHE.clear()


def _hook_app_quit() -> None:
    global _QUIT_HOOKED
    if _QUIT_HOOKED:
        return
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is not None:
        app.aboutToQuit.connect(clear_icon_cache)
        _QUIT_HOOKED = True


def render_svg_pixmap(name: str, color: str = "#262524", size: int = 18) -> QPixmap:
    """Render a crisp 2x-4x HiDPI QPixmap for the named vector icon."""
    _hook_app_quit()
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    screen = app.primaryScreen() if app is not None else None
    screen_dpr = screen.devicePixelRatio() if screen is not None else 2.0
    # Rasterise at the *exact* device pixel ratio (fractional scales such as 1.25 / 1.75 included)
    # so the SVG is never resampled from an integer-DPR bitmap.
    dpr = max(2.0, min(4.0, round(screen_dpr * 8) / 8.0))

    cache_key = (name, color.upper(), size, dpr)
    cached = _PIXMAP_CACHE.get(cache_key)
    if cached is not None:
        return cached

    body = SVG_ICONS.get(name, SVG_ICONS["info"]).format(color=color)
    svg_str = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{body}</svg>'

    px = max(1, int(math.ceil(size * dpr)))
    pixmap = QPixmap(px, px)
    pixmap.fill(Qt.GlobalColor.transparent)

    renderer = QSvgRenderer(QByteArray(svg_str.encode("utf-8")))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, px, px))
    painter.end()

    pixmap.setDevicePixelRatio(px / float(size))
    _PIXMAP_CACHE[cache_key] = pixmap
    return pixmap


def get_icon(name: str, color: str = "#262524", size: int = 18) -> QIcon:
    """Return a crisp theme-colored QIcon."""
    icon = QIcon()
    # Always keep at least a 24dp master so M3 buttons (20 / 24 dp glyphs) downscale instead of
    # upscaling a small bitmap; callers that setIconSize() smaller still get a crisp downscale.
    icon.addPixmap(render_svg_pixmap(name, color, max(size, 24)))
    return icon
