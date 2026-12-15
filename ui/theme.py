"""
Material 3 Expressive theme system for MMD Audio Downloader.

- Colors: full M3 color-role scheme generated from the user's accent (seed) color
  (see ui/m3/color.py).  `ThemeManager.tokens()` returns the M3 roles (primary, onPrimary,
  surfaceContainer*, outline, ...) *and* the legacy semantic keys (bg_card, text_primary,
  accent, ...) that existing views use, now mapped onto M3 roles.
- Shape / type / state / motion tokens live in ui/m3/tokens.py and ui/m3/spring.py.
- Typography: M3 type scale, Segoe UI Variable / Segoe UI for Latin, Microsoft JhengHei UI
  as the Traditional-Chinese fallback.
- Density: Qt itself scales every logical pixel (QT_SCALE_FACTOR, set in core/dpi_utils.py
  before QApplication exists), so all values in QSS / layouts are dp.
Supports Dark, Light, and Windows System theme detection plus customizable accent colors.
"""

import sys
from pathlib import Path
from typing import Dict, Tuple
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QColor, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication, QDialog, QMainWindow, QWidget

from core.config import ConfigManager
from core.dpi_utils import resolve_ui_scale
from core.utils import get_app_dir
from ui.m3.color import blend as _m3_blend
from ui.m3.color import build_scheme, with_alpha
from ui.m3.tokens import TYPE_SCALE, TYPE_SCALE_EMPHASIZED


PRESET_ACCENTS: Dict[str, str] = {
    "緋紅玫瑰 (預設)": "#AF485B",
    "櫻霧粉紅": "#C96B7D",
    "青綠 (初音綠)": "#00B89C",
    "典雅靛藍": "#3B6EA5",
    "暮光紫藤": "#7B5EA7",
}

_FONTS_LOADED = False
_DISPLAY_FONT = "Segoe UI"
_BODY_FONT = "Segoe UI"
_CJK_FONT = "Microsoft JhengHei UI"


def _resolve_asset_dir() -> Path:
    candidates = [
        get_app_dir() / "assets",
        Path(__file__).resolve().parent.parent / "assets",
        Path(sys.executable).parent / "assets",
        Path(sys.executable).parent / "_internal" / "assets",
    ]
    for cand in candidates:
        if cand.exists():
            return cand
    return Path(__file__).resolve().parent.parent / "assets"


def ensure_fonts_loaded() -> Tuple[str, str]:
    """Resolve the M3 font stack: Segoe UI Variable (Latin) + JhengHei UI (Traditional Chinese)."""
    global _FONTS_LOADED, _DISPLAY_FONT, _BODY_FONT, _CJK_FONT
    if _FONTS_LOADED:
        return _DISPLAY_FONT, _BODY_FONT

    app = QApplication.instance()
    if app is None:
        return _DISPLAY_FONT, _BODY_FONT

    families = set(QFontDatabase.families())
    if not families:  # e.g. offscreen platform without a font database
        _FONTS_LOADED = True
        return _DISPLAY_FONT, _BODY_FONT

    def first(*names, default):
        for n in names:
            if n in families:
                return n
        return default

    _DISPLAY_FONT = first("Segoe UI Variable Display", "Segoe UI", "Noto Sans TC", default="Segoe UI")
    _BODY_FONT = first("Segoe UI Variable Text", "Segoe UI", "Noto Sans TC", default="Segoe UI")
    _CJK_FONT = first("Microsoft JhengHei UI", "Noto Sans TC", "Microsoft JhengHei", default="Microsoft JhengHei UI")
    _FONTS_LOADED = True
    return _DISPLAY_FONT, _BODY_FONT


def get_font_stack() -> str:
    """CSS font-family list: Latin face first, CJK fallback, generic last."""
    d, b = ensure_fonts_loaded()
    return f'"{b}", "{_CJK_FONT}", "Microsoft JhengHei UI", "Noto Sans TC", "Segoe UI", sans-serif'


def get_display_font_family() -> str:
    return ensure_fonts_loaded()[0]


def get_body_font_family() -> str:
    return ensure_fonts_loaded()[1]


def get_windows_system_theme() -> str:
    """Read Windows 10/11 system personalization registry for Dark/Light mode."""
    if sys.platform != "win32":
        return "dark"
    try:
        import winreg
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        )
        val, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
        winreg.CloseKey(key)
        return "light" if val == 1 else "dark"
    except Exception:
        return "dark"


def hex_to_rgb(hex_str: str) -> Tuple[int, int, int]:
    """Convert hex string (#RRGGBB) to (r, g, b) tuple."""
    hex_clean = hex_str.lstrip("#")
    if len(hex_clean) == 3:
        hex_clean = "".join([c * 2 for c in hex_clean])
    if len(hex_clean) != 6:
        return (175, 72, 91)
    try:
        return tuple(int(hex_clean[i:i+2], 16) for i in (0, 2, 4))
    except ValueError:
        return (175, 72, 91)


def blend_colors(hex_a: str, hex_b: str, ratio_b: float) -> str:
    """Linearly blend hex_a toward hex_b by ratio_b (0.0 to 1.0)."""
    ra, ga, ba = hex_to_rgb(hex_a)
    rb, gb, bb = hex_to_rgb(hex_b)
    t = max(0.0, min(1.0, ratio_b))
    r = int(ra * (1.0 - t) + rb * t)
    g = int(ga * (1.0 - t) + gb * t)
    b = int(ba * (1.0 - t) + bb * t)
    return f"#{r:02X}{g:02X}{b:02X}"


def adjust_color(hex_str: str, factor: float) -> str:
    """Lighten (factor > 1.0) or darken (factor < 1.0) a hex color."""
    r, g, b = hex_to_rgb(hex_str)
    if factor > 1.0:
        t = min(1.0, factor - 1.0)
        r = int(r + (255 - r) * t * 0.65)
        g = int(g + (255 - g) * t * 0.65)
        b = int(b + (255 - b) * t * 0.65)
    else:
        r = min(255, max(0, int(r * factor)))
        g = min(255, max(0, int(g * factor)))
        b = min(255, max(0, int(b * factor)))
    return f"#{r:02X}{g:02X}{b:02X}"


def get_contrast_text_color(hex_str: str) -> str:
    """Return #F5F1EC or #181716 depending on background luminance."""
    r, g, b = hex_to_rgb(hex_str)
    luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
    return "#181716" if luminance > 0.58 else "#F5F1EC"




def _ts(name: str, emphasized: bool = False) -> str:
    st = (TYPE_SCALE_EMPHASIZED if emphasized else TYPE_SCALE)[name]
    return f"font-size: {st.size:g}px; font-weight: {st.weight};"


class ThemeManager(QObject):
    """Centralized theme and accent color state manager with hot reload signals."""

    theme_changed = Signal(str, str)  # mode ("dark"/"light"), accent_hex

    _instance = None

    def __new__(cls, *args, **kwargs):
        if not cls._instance:
            cls._instance = super(ThemeManager, cls).__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if getattr(self, "_initialized", False):
            return
        super().__init__()
        self.config_mgr = ConfigManager()
        cfg = self.config_mgr.get()

        self._theme_mode = getattr(cfg, "theme_mode", "light") or "light"
        self._accent_color = (getattr(cfg, "accent_color", "#AF485B") or "#AF485B").upper()
        self._ui_scale_pref = getattr(cfg, "ui_scale", "auto") or "auto"
        self._ui_scale = resolve_ui_scale(self._ui_scale_pref)
        self._token_cache: Dict[Tuple[bool, str], Dict[str, str]] = {}
        self._initialized = True

    @property
    def theme_mode(self) -> str:
        return self._theme_mode

    @property
    def accent_color(self) -> str:
        return self._accent_color

    @property
    def ui_scale_pref(self) -> str:
        return self._ui_scale_pref

    @property
    def ui_scale(self) -> float:
        """Density factor chosen by the user / auto detection.  It is applied by Qt itself
        (QT_SCALE_FACTOR, set before QApplication starts), so layout code uses plain dp."""
        return self._ui_scale

    def set_ui_scale(self, scale_pref: str):
        """Persist the density preference.  Qt's global scale factor can only change at
        process start, so the new value takes effect after restarting the app."""
        pref = (scale_pref or "auto").strip().lower()
        self._ui_scale_pref = pref
        self._ui_scale = resolve_ui_scale(pref)

        cfg = self.config_mgr.get()
        cfg.ui_scale = pref
        self.config_mgr.save(cfg)

        self.apply_theme()

    def is_dark(self) -> bool:
        if self._theme_mode == "system":
            return get_windows_system_theme() == "dark"
        return self._theme_mode == "dark"

    def tokens(self) -> Dict[str, str]:
        """Return M3 color roles + legacy semantic keys for the active theme & accent."""
        dark = self.is_dark()
        accent = self._accent_color.upper()
        key = (dark, accent)
        cached = self._token_cache.get(key)
        if cached is not None:
            return cached

        m = build_scheme(accent, dark)
        pr, pg, pb = hex_to_rgb(m["primary"])
        surface = m["surface"]
        t: Dict[str, str] = dict(m)
        t.update({
            "mode": "dark" if dark else "light",
            # surfaces
            "bg_main": surface,
            "bg_header": surface,
            "bg_sidebar": surface,
            "bg_sidebar_hover": m["surfaceContainerHighest"],
            "bg_card": m["surfaceContainer"],
            "bg_card_alt": m["surfaceContainerHigh"],
            "bg_hover": m["surfaceContainerHighest"],
            "bg_input": m["surfaceContainerLowest"],
            # content
            "text_primary": m["onSurface"],
            "text_secondary": m["onSurfaceVariant"],
            "text_muted": _m3_blend(m["onSurfaceVariant"], surface, 0.28),
            # outlines
            "border": m["outlineVariant"],
            "border_strong": m["outline"],
            "border_light": _m3_blend(m["outlineVariant"], surface, 0.5),
            # accent = primary role
            "accent": m["primary"],
            "accent_title": m["primary"],
            "accent_soft": m["primaryContainer"],
            "accent_border": f"rgba({pr}, {pg}, {pb}, 0.55)",
            "accent_alpha_15": f"rgba({pr}, {pg}, {pb}, 0.14)",
            "accent_alpha_25": f"rgba({pr}, {pg}, {pb}, 0.24)",
            "accent_hover": _m3_blend(m["primary"], m["onPrimary"], 0.08),
            "accent_pressed": _m3_blend(m["primary"], m["onPrimary"], 0.12),
            "accent_text": m["onPrimary"],
            "cta_bg": m["primary"],
            "cta_hover": _m3_blend(m["primary"], m["onPrimary"], 0.08),
            "cta_pressed": _m3_blend(m["primary"], m["onPrimary"], 0.12),
            "cta_text": m["onPrimary"],
            # status
            "success_soft": with_alpha(m["success"], 0.16),
            "warning_soft": with_alpha(m["warning"], 0.16),
            "danger": m["error"],
            "danger_soft": m["errorContainer"],
        })
        self._token_cache[key] = t
        return t

    def set_theme_mode(self, mode: str):
        if mode not in ("dark", "light", "system"):
            mode = "light"
        self._theme_mode = mode

        cfg = self.config_mgr.get()
        cfg.theme_mode = mode
        cfg.theme = "dark" if self.is_dark() else "light"
        self.config_mgr.save(cfg)

        self.apply_theme()

    def set_accent_color(self, hex_color: str):
        if not hex_color.startswith("#"):
            hex_color = f"#{hex_color}"
        if len(hex_color) != 7:
            return
        self._accent_color = hex_color.upper()

        cfg = self.config_mgr.get()
        cfg.accent_color = self._accent_color
        cfg.theme_palette_version = 2
        self.config_mgr.save(cfg)

        self.apply_theme()

    def apply_theme(self, target_widget: QWidget = None):
        """Re-render global application QSS and broadcast change."""
        ensure_fonts_loaded()
        qss = self.generate_stylesheet()
        t = self.tokens()

        app = QApplication.instance()
        if app:
            palette = QPalette()
            palette.setColor(QPalette.ColorRole.Window, QColor(t["surface"]))
            palette.setColor(QPalette.ColorRole.WindowText, QColor(t["onSurface"]))
            palette.setColor(QPalette.ColorRole.Base, QColor(t["surfaceContainerLowest"]))
            palette.setColor(QPalette.ColorRole.AlternateBase, QColor(t["surfaceContainerLow"]))
            palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(t["inverseSurface"]))
            palette.setColor(QPalette.ColorRole.ToolTipText, QColor(t["inverseOnSurface"]))
            palette.setColor(QPalette.ColorRole.Text, QColor(t["onSurface"]))
            palette.setColor(QPalette.ColorRole.Button, QColor(t["surfaceContainerHigh"]))
            palette.setColor(QPalette.ColorRole.ButtonText, QColor(t["onSurface"]))
            palette.setColor(QPalette.ColorRole.Highlight, QColor(t["primary"]))
            palette.setColor(QPalette.ColorRole.HighlightedText, QColor(t["onPrimary"]))
            palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(t["text_muted"]))
            app.setPalette(palette)
            # Apply QSS directly to top-level windows (avoids Qt's O(N) double-cascade penalty
            # when both QApplication and QMainWindow hold stylesheets simultaneously).
            if app.styleSheet():
                app.setStyleSheet("")
            styled = set()
            for top_w in app.topLevelWidgets():
                if isinstance(top_w, (QMainWindow, QDialog)) and not getattr(top_w, "_is_closed", False):
                    top_w.setStyleSheet(qss)
                    styled.add(top_w)
            if target_widget and target_widget not in styled:
                target_widget.setStyleSheet(qss)
        elif target_widget:
            target_widget.setStyleSheet(qss)

        effective_mode = "dark" if self.is_dark() else "light"
        self.theme_changed.emit(effective_mode, self._accent_color)

    def generate_stylesheet(self) -> str:
        dark = self.is_dark()
        t = self.tokens()
        font_stack = get_font_stack()

        icons_dir = _resolve_asset_dir() / "icons"
        chev_down = (icons_dir / ("chevron_down_dark.svg" if dark else "chevron_down_light.svg")).as_posix()
        chev_up = (icons_dir / ("chevron_up_dark.svg" if dark else "chevron_up_light.svg")).as_posix()
        check_svg = (icons_dir / ("check_dark.svg" if dark else "check_white.svg")).as_posix()

        return f"""
        /* Material 3 Expressive | seed {self._accent_color} | {'dark' if dark else 'light'} */
        QWidget {{
            font-family: {font_stack};
            {_ts('bodyMedium')}
            color: {t['onSurface']};
        }}

        QMainWindow, QDialog, #central_widget, QStackedWidget {{
            background-color: {t['surface']};
            color: {t['onSurface']};
        }}

        QLabel {{
            background-color: transparent;
            color: {t['onSurface']};
        }}
        QLabel[class="muted"] {{
            {_ts('bodyMedium')}
            color: {t['onSurfaceVariant']};
            background-color: transparent;
        }}
        QLabel[class="section_title"] {{
            {_ts('titleMedium', True)}
            color: {t['onSurface']};
            background-color: transparent;
        }}
        QLabel[class="field_label"] {{
            {_ts('labelLarge')}
            color: {t['onSurfaceVariant']};
            background-color: transparent;
        }}

        QToolTip {{
            background-color: {t['inverseSurface']};
            color: {t['inverseOnSurface']};
            border: none;
            border-radius: 4px;
            padding: 6px 12px;
            {_ts('bodySmall')}
        }}

        /* Top app bar */
        #top_header {{
            background-color: {t['surface']};
            border: none;
            min-height: 64px;
        }}

        /* Navigation rail / expanded rail */
        #sidebar {{
            background-color: {t['surface']};
            border: none;
        }}
        QPushButton[class="nav_button"] {{
            background-color: transparent;
            border: none;
            color: {t['onSurfaceVariant']};
        }}

        /* Scroll */
        QScrollArea {{
            border: none;
            background-color: transparent;
        }}
        QScrollArea > QWidget#qt_scrollarea_viewport {{
            background-color: transparent;
        }}
        QScrollArea > QWidget > QWidget {{
            background-color: transparent;
        }}
        QScrollBar:vertical {{
            border: none;
            background: transparent;
            width: 10px;
            margin: 4px 2px;
        }}
        QScrollBar::handle:vertical {{
            background: {t['outline']};
            min-height: 40px;
            border-radius: 3px;
        }}
        QScrollBar::handle:vertical:hover {{
            background: {t['onSurfaceVariant']};
        }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
            border: none; background: none; height: 0px;
        }}
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
        QScrollBar:horizontal {{
            border: none;
            background: transparent;
            height: 10px;
            margin: 2px 4px;
        }}
        QScrollBar::handle:horizontal {{
            background: {t['outline']};
            min-width: 40px;
            border-radius: 3px;
        }}
        QScrollBar::handle:horizontal:hover {{
            background: {t['onSurfaceVariant']};
        }}
        QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
            border: none; background: none; width: 0px;
        }}
        QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: transparent; }}

        /* Cards: tonal surface-container layering (no outline, no shadow) */
        QFrame[class="card"] {{
            background-color: {t['surfaceContainer']};
            border: none;
            border-radius: 16px;
        }}
        QFrame[class="hero_card"] {{
            background-color: {t['secondaryContainer']};
            border: none;
            border-radius: 20px;
        }}
        QFrame[class="inspector_pane"] {{
            background-color: {t['surfaceContainerLow']};
            border: none;
            border-radius: 16px;
        }}

        /* Buttons are painted by ui.m3.widgets.M3Button; QSS only neutralises the native look. */
        QPushButton {{
            background-color: transparent;
            border: none;
            color: {t['onSurface']};
            padding: 0px;
        }}

        /* Outlined text fields */
        QLineEdit, QTextEdit, QPlainTextEdit {{
            background-color: transparent;
            color: {t['onSurface']};
            border: 1px solid {t['outline']};
            border-radius: 8px;
            padding: 0px 16px;
            selection-background-color: {t['primaryContainer']};
            selection-color: {t['onPrimaryContainer']};
            min-height: 24px;
            {_ts('bodyLarge')}
        }}
        QTextEdit, QPlainTextEdit {{
            padding: 12px 16px;
        }}
        QLineEdit:hover, QTextEdit:hover, QPlainTextEdit:hover {{
            border-color: {t['onSurface']};
        }}
        QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus {{
            border: 2px solid {t['primary']};
            padding: 0px 15px;
        }}
        QTextEdit:focus, QPlainTextEdit:focus {{
            padding: 11px 15px;
        }}
        QLineEdit:read-only {{
            background-color: {t['surfaceContainerHigh']};
            border-color: transparent;
            color: {t['onSurfaceVariant']};
        }}
        QLineEdit:disabled {{
            color: {with_alpha(t['onSurface'], 0.38)};
            border-color: {with_alpha(t['onSurface'], 0.12)};
        }}

        /* Dropdown (outlined select) */
        QComboBox {{
            background-color: transparent;
            color: {t['onSurface']};
            border: 1px solid {t['outline']};
            border-radius: 8px;
            padding: 0px 4px 0px 12px;
            min-height: 24px;
            {_ts('bodyLarge')}
        }}
        QComboBox:hover {{ border-color: {t['onSurface']}; }}
        QComboBox:focus, QComboBox:on {{
            border: 2px solid {t['primary']};
            padding: 0px 3px 0px 11px;
        }}
        QComboBox:disabled {{
            color: {with_alpha(t['onSurface'], 0.38)};
            border-color: {with_alpha(t['onSurface'], 0.12)};
        }}
        QComboBox::drop-down {{
            subcontrol-origin: border;
            subcontrol-position: center right;
            width: 28px;
            border: none;
            background-color: transparent;
        }}
        QComboBox::down-arrow {{
            image: url("{chev_down}");
            width: 14px;
            height: 14px;
        }}
        QComboBox QAbstractItemView {{
            background-color: {t['surfaceContainer']};
            color: {t['onSurface']};
            border: none;
            border-radius: 12px;
            selection-background-color: {t['secondaryContainer']};
            selection-color: {t['onSecondaryContainer']};
            padding: 8px 4px;
            outline: none;
        }}
        QComboBox QAbstractItemView::item {{
            min-height: 40px;
            padding: 0px 12px;
            border-radius: 8px;
        }}
        QComboBox QAbstractItemView::item:hover {{
            background-color: {with_alpha(t['onSurface'], 0.08)};
        }}

        /* Spin box = outlined field with trailing steppers */
        QSpinBox, QDoubleSpinBox {{
            background-color: transparent;
            color: {t['onSurface']};
            border: 1px solid {t['outline']};
            border-radius: 8px;
            padding: 0px 36px 0px 16px;
            min-height: 24px;
            {_ts('bodyLarge')}
        }}
        QSpinBox:hover, QDoubleSpinBox:hover {{ border-color: {t['onSurface']}; }}
        QSpinBox:focus, QDoubleSpinBox:focus {{
            border: 2px solid {t['primary']};
            padding: 0px 35px 0px 15px;
        }}
        QSpinBox::up-button, QDoubleSpinBox::up-button {{
            subcontrol-origin: border;
            subcontrol-position: top right;
            width: 28px;
            border: none;
            border-top-right-radius: 7px;
            background-color: transparent;
        }}
        QSpinBox::down-button, QDoubleSpinBox::down-button {{
            subcontrol-origin: border;
            subcontrol-position: bottom right;
            width: 28px;
            border: none;
            border-bottom-right-radius: 7px;
            background-color: transparent;
        }}
        QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
        QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {{
            background-color: {with_alpha(t['onSurface'], 0.08)};
        }}
        QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{
            image: url("{chev_up}");
            width: 10px; height: 10px;
        }}
        QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
            image: url("{chev_down}");
            width: 10px; height: 10px;
        }}

        /* Checkbox (18dp, 2dp radius, 2dp outline) */
        QCheckBox {{
            spacing: 12px;
            color: {t['onSurface']};
            background-color: transparent;
            {_ts('bodyLarge')}
            min-height: 32px;
        }}
        QCheckBox::indicator {{
            width: 18px;
            height: 18px;
            border-radius: 2px;
            border: 2px solid {t['onSurfaceVariant']};
            background-color: transparent;
        }}
        QCheckBox::indicator:hover {{
            border-color: {t['onSurface']};
            background-color: {with_alpha(t['onSurface'], 0.08)};
        }}
        QCheckBox::indicator:checked {{
            background-color: {t['primary']};
            border-color: {t['primary']};
            image: url("{check_svg}");
        }}
        QCheckBox::indicator:checked:hover {{
            background-color: {t['accent_hover']};
            border-color: {t['accent_hover']};
        }}

        /* Radio */
        QRadioButton {{
            spacing: 12px;
            color: {t['onSurface']};
            background-color: transparent;
            {_ts('bodyLarge')}
            min-height: 32px;
        }}
        QRadioButton::indicator {{
            width: 16px;
            height: 16px;
            border-radius: 10px;
            border: 2px solid {t['onSurfaceVariant']};
            background-color: transparent;
        }}
        QRadioButton::indicator:checked {{
            border-color: {t['primary']};
            background-color: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
                stop:0 {t['primary']}, stop:0.5 {t['primary']}, stop:0.56 transparent, stop:1 transparent);
        }}

        /* Progress (fallback; widgets use ui.m3.widgets.M3ProgressBar) */
        QProgressBar {{
            background-color: {t['secondaryContainer']};
            border: none;
            border-radius: 4px;
            text-align: center;
            min-height: 8px;
            max-height: 8px;
            color: transparent;
        }}
        QProgressBar::chunk {{
            background-color: {t['primary']};
            border-radius: 4px;
        }}

        /* Slider (M3E: thick rounded track, tall bar handle) */
        QSlider::groove:horizontal {{
            border: none;
            height: 16px;
            background: {t['secondaryContainer']};
            border-radius: 8px;
        }}
        QSlider::sub-page:horizontal {{
            background: {t['primary']};
            border-radius: 8px;
        }}
        QSlider::handle:horizontal {{
            background: {t['primary']};
            width: 4px;
            margin: -14px 6px;
            border-radius: 2px;
        }}
        QSlider::handle:horizontal:hover {{
            background: {t['accent_hover']};
        }}

        /* List table (converter) */
        QTableWidget {{
            background-color: {t['surfaceContainerLow']};
            alternate-background-color: {t['surfaceContainer']};
            color: {t['onSurface']};
            border: none;
            border-radius: 12px;
            gridline-color: transparent;
            selection-background-color: {t['secondaryContainer']};
            selection-color: {t['onSecondaryContainer']};
            outline: none;
        }}
        QTableWidget::item {{
            padding: 8px 12px;
        }}
        QHeaderView::section {{
            background-color: {t['surfaceContainerLow']};
            color: {t['onSurfaceVariant']};
            {_ts('labelLarge')}
            padding: 12px 12px;
            border: none;
            border-bottom: 1px solid {t['outlineVariant']};
        }}

        QGroupBox {{
            {_ts('titleSmall')}
            border: none;
            border-radius: 16px;
            margin-top: 14px;
            padding-top: 18px;
            background-color: {t['surfaceContainer']};
            color: {t['onSurface']};
        }}
        QGroupBox::title {{
            subcontrol-origin: margin;
            subcontrol-position: top left;
            left: 16px;
            padding: 0 6px;
            color: {t['primary']};
        }}

        #thumbnail_frame {{
            background-color: {t['surfaceContainerHigh']};
            border: none;
            border-radius: 12px;
        }}

        QLabel[class="badge_success"] {{
            background-color: {t['successContainer']};
            color: {t['onSuccessContainer']};
            border: none;
            border-radius: 8px;
            padding: 3px 10px;
            {_ts('labelMedium')}
        }}
        QLabel[class="badge_warning"] {{
            background-color: {t['warningContainer']};
            color: {t['onWarningContainer']};
            border: none;
            border-radius: 8px;
            padding: 3px 10px;
            {_ts('labelMedium')}
        }}

        QComboBox[class="lang_combo"] {{
            background-color: {t['surfaceContainerHigh']};
            color: {t['onSurface']};
            border: none;
            border-radius: 20px;
            padding: 0px 8px 0px 16px;
            min-width: 140px;
            min-height: 24px;
            {_ts('labelLarge')}
        }}
        QComboBox[class="lang_combo"]:hover {{
            background-color: {t['surfaceContainerHighest']};
        }}

        /* Segmented / connected button group look for tabs */
        QTabWidget::pane {{
            border: none;
            background-color: transparent;
            top: 12px;
        }}
        QTabWidget::tab-bar {{
            alignment: left;
        }}
        QTabBar {{
            qproperty-drawBase: 0;
            background: transparent;
        }}
        QTabBar::tab {{
            background-color: {t['surfaceContainerHigh']};
            color: {t['onSurfaceVariant']};
            border: none;
            border-radius: 8px;
            padding: 0px 24px;
            min-height: 40px;
            margin-right: 2px;
            {_ts('labelLarge')}
        }}
        QTabBar::tab:first {{
            border-top-left-radius: 20px;
            border-bottom-left-radius: 20px;
        }}
        QTabBar::tab:last {{
            border-top-right-radius: 20px;
            border-bottom-right-radius: 20px;
            margin-right: 0px;
        }}
        QTabBar::tab:hover {{
            background-color: {t['surfaceContainerHighest']};
            color: {t['onSurface']};
        }}
        QTabBar::tab:selected {{
            background-color: {t['secondaryContainer']};
            color: {t['onSecondaryContainer']};
            border-radius: 20px;
        }}
        """
