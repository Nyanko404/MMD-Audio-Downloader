"""
Nyanko-Sama Editorial Theme & Color Palette System for MMD Audio Downloader.
Inspired by https://frosty-sky-53a4.nekoeagame.workers.dev/:
- Light Mode: Warm Washi Paper (#F5F1EC), Deep Charcoal Ink (#262524), Rose Crimson (#AF485B), Sakura Pink (#EAD4D8), Warm Stone Hairlines (#D4CDC5).
- Dark Mode: Deep Studio Obsidian (#181716), Warm Charcoal Surfaces (#232120), Ivory Paper Ink (#F5F1EC), Blush Rose Highlights (#E1A8B4).
- Typography: Barlow Condensed (Display/Eyebrows/Labels) + Noto Sans TC (Traditional Chinese Body).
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


PRESET_ACCENTS: Dict[str, str] = {
    "緋紅玫瑰 (預設)": "#AF485B",
    "櫻霧粉紅": "#C96B7D",
    "青綠 (初音綠)": "#00B89C",
    "典雅靛藍": "#3B6EA5",
    "暮光紫藤": "#7B5EA7",
}

_FONTS_LOADED = False
_DISPLAY_FONT = "Bahnschrift SemiBold Condensed"
_BODY_FONT = "Microsoft JhengHei UI"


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
    """Load bundled Barlow Condensed display fonts and detect best Traditional Chinese body font."""
    global _FONTS_LOADED, _DISPLAY_FONT, _BODY_FONT
    if _FONTS_LOADED:
        return _DISPLAY_FONT, _BODY_FONT

    app = QApplication.instance()
    if app is None:
        return _DISPLAY_FONT, _BODY_FONT

    fonts_dir = _resolve_asset_dir() / "fonts"
    loaded_barlow = False
    if fonts_dir.exists():
        for ttf in sorted(fonts_dir.glob("BarlowCondensed-*.ttf")):
            fid = QFontDatabase.addApplicationFont(str(ttf))
            if fid >= 0:
                loaded_barlow = True

    if loaded_barlow and sys.platform == "win32":
        _DISPLAY_FONT = "Barlow Condensed"
        _BODY_FONT = "Microsoft JhengHei UI"
        _FONTS_LOADED = True
        return _DISPLAY_FONT, _BODY_FONT

    families = set(QFontDatabase.families())
    if loaded_barlow or "Barlow Condensed" in families:
        _DISPLAY_FONT = "Barlow Condensed"
    elif "Bahnschrift SemiBold Condensed" in families:
        _DISPLAY_FONT = "Bahnschrift SemiBold Condensed"
    elif "Arial Narrow" in families:
        _DISPLAY_FONT = "Arial Narrow"
    else:
        _DISPLAY_FONT = "Segoe UI"

    if "Microsoft JhengHei UI" in families:
        _BODY_FONT = "Microsoft JhengHei UI"
    elif "Noto Sans TC" in families:
        _BODY_FONT = "Noto Sans TC"
    else:
        _BODY_FONT = "Segoe UI"

    _FONTS_LOADED = True
    return _DISPLAY_FONT, _BODY_FONT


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
        return self._ui_scale

    def set_ui_scale(self, scale_pref: str):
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
        """Return semantic color tokens for the active theme & accent."""
        dark = self.is_dark()
        accent = self._accent_color.upper()
        r, g, b = hex_to_rgb(accent)
        is_default_rose = (accent == "#AF485B")

        if dark:
            # Matches the website's .movies dark section (#262524 / #181716 / #e1a8b4)
            accent_highlight = "#E1A8B4" if is_default_rose else blend_colors(accent, "#F5F1EC", 0.35)
            accent_soft = "#362227" if is_default_rose else blend_colors("#232120", accent, 0.20)
            accent_hover = "#C4596D" if is_default_rose else adjust_color(accent, 1.15)
            accent_pressed = "#943A4B" if is_default_rose else adjust_color(accent, 0.85)
            return {
                "mode": "dark",
                "bg_main": "#181716",
                "bg_header": "#1D1B1A",
                "bg_sidebar": "#1E1C1B",
                "bg_sidebar_hover": "#2B2826",
                "bg_card": "#232120",
                "bg_card_alt": "#2C2927",
                "bg_hover": "#35312F",
                "bg_input": "#161514",
                "text_primary": "#F5F1EC",
                "text_secondary": "#C4BCB4",
                "text_muted": "#8E867F",
                "border": "#3A3633",
                "border_strong": "#4E4844",
                "border_light": "#2C2927",
                "accent": accent,
                "accent_title": accent_highlight,
                "accent_soft": accent_soft,
                "accent_border": f"rgba({r}, {g}, {b}, 0.55)",
                "accent_alpha_15": f"rgba({r}, {g}, {b}, 0.18)",
                "accent_alpha_25": f"rgba({r}, {g}, {b}, 0.28)",
                "accent_hover": accent_hover,
                "accent_pressed": accent_pressed,
                "accent_text": get_contrast_text_color(accent),
                "cta_bg": accent,
                "cta_hover": accent_hover,
                "cta_pressed": accent_pressed,
                "cta_text": get_contrast_text_color(accent),
                "success": "#52C788",
                "success_soft": "rgba(82, 199, 136, 0.14)",
                "warning": "#E8A849",
                "warning_soft": "rgba(232, 168, 73, 0.15)",
                "danger": "#F06A78",
                "danger_soft": "rgba(240, 106, 120, 0.15)",
            }
        else:
            # Matches the website's Warm Washi Editorial Light Theme
            accent_soft = "#EAD4D8" if is_default_rose else blend_colors("#F5F1EC", accent, 0.14)
            accent_title = accent if is_default_rose else adjust_color(accent, 0.80)
            accent_hover = "#963A4B" if is_default_rose else adjust_color(accent, 0.88)
            accent_pressed = "#7F303F" if is_default_rose else adjust_color(accent, 0.78)
            cta_bg = "#262524" if is_default_rose else accent
            cta_hover = "#AF485B" if is_default_rose else adjust_color(accent, 0.88)
            cta_pressed = "#943A4B" if is_default_rose else adjust_color(accent, 0.78)
            cta_text = "#F5F1EC" if is_default_rose else get_contrast_text_color(accent)
            return {
                "mode": "light",
                "bg_main": "#F5F1EC",
                "bg_header": "#F5F1EC",
                "bg_sidebar": "#EAE5DE",
                "bg_sidebar_hover": "#E2DBD2",
                "bg_card": "#FAF8F5",
                "bg_card_alt": "#EFEAE3",
                "bg_hover": "#EADFD9",
                "bg_input": "#FFFFFF",
                "text_primary": "#262524",
                "text_secondary": "#655F59",
                "text_muted": "#8C857D",
                "border": "#D4CDC5",
                "border_strong": "#C6BDB2",
                "border_light": "#E6E0D8",
                "accent": accent,
                "accent_title": accent_title,
                "accent_soft": accent_soft,
                "accent_border": f"rgba({r}, {g}, {b}, 0.50)",
                "accent_alpha_15": f"rgba({r}, {g}, {b}, 0.13)",
                "accent_alpha_25": f"rgba({r}, {g}, {b}, 0.22)",
                "accent_hover": accent_hover,
                "accent_pressed": accent_pressed,
                "accent_text": get_contrast_text_color(accent),
                "cta_bg": cta_bg,
                "cta_hover": cta_hover,
                "cta_pressed": cta_pressed,
                "cta_text": cta_text,
                "success": "#2D7A54",
                "success_soft": "rgba(45, 122, 84, 0.12)",
                "warning": "#B56A00",
                "warning_soft": "rgba(181, 106, 0, 0.12)",
                "danger": "#B93848",
                "danger_soft": "rgba(185, 56, 72, 0.11)",
            }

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
        r, g, b = hex_to_rgb(self._accent_color)

        app = QApplication.instance()
        if app:
            palette = QPalette()
            palette.setColor(QPalette.ColorRole.Window, QColor(t["bg_main"]))
            palette.setColor(QPalette.ColorRole.WindowText, QColor(t["text_primary"]))
            palette.setColor(QPalette.ColorRole.Base, QColor(t["bg_input"]))
            palette.setColor(QPalette.ColorRole.AlternateBase, QColor(t["bg_card_alt"]))
            palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(t["bg_card"]))
            palette.setColor(QPalette.ColorRole.ToolTipText, QColor(t["text_primary"]))
            palette.setColor(QPalette.ColorRole.Text, QColor(t["text_primary"]))
            palette.setColor(QPalette.ColorRole.Button, QColor(t["bg_card_alt"]))
            palette.setColor(QPalette.ColorRole.ButtonText, QColor(t["text_primary"]))
            palette.setColor(QPalette.ColorRole.Highlight, QColor(r, g, b))
            palette.setColor(QPalette.ColorRole.HighlightedText, QColor(t["accent_text"]))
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
        body_font = get_body_font_family()
        s = self._ui_scale

        def px(val: float) -> int:
            return max(1, int(round(val * s)))

        icons_dir = _resolve_asset_dir() / "icons"
        chev_down = (icons_dir / ("chevron_down_dark.svg" if dark else "chevron_down_light.svg")).as_posix()
        chev_up = (icons_dir / ("chevron_up_dark.svg" if dark else "chevron_up_light.svg")).as_posix()
        check_svg = (icons_dir / ("check_dark.svg" if t["accent_text"] == "#181716" else "check_white.svg")).as_posix()

        return f"""
        /* Global Reset - Base Theme: {'#141519' if dark else '#F5F6F9'} | Accent: {t['accent']} | Scale: {s:.2f} */
        QWidget {{
            font-family: "{body_font}", "Microsoft JhengHei UI", "Microsoft YaHei UI", "Yu Gothic UI", "Segoe UI", sans-serif;
            font-size: {px(13.5)}px;
            color: {t['text_primary']};
        }}

        QMainWindow, QDialog, #central_widget, QStackedWidget {{
            background-color: {t['bg_main']};
            color: {t['text_primary']};
        }}

        QLabel {{
            background-color: transparent;
            color: {t['text_primary']};
        }}

        QLabel[class="muted"] {{
            color: {t['text_secondary']};
            background-color: transparent;
        }}

        QLabel[class="section_title"] {{
            font-size: {px(15)}px;
            font-weight: 700;
            color: {t['text_primary']};
            background-color: transparent;
        }}

        QLabel[class="field_label"] {{
            font-size: {px(13)}px;
            font-weight: 500;
            color: {t['text_secondary']};
            background-color: transparent;
        }}

        /* Tooltips */
        QToolTip {{
            background-color: {t['bg_card']};
            color: {t['text_primary']};
            border: 1px solid {t['border_strong']};
            border-radius: 8px;
            padding: 6px 12px;
            font-size: {px(12)}px;
        }}

        /* Top Header Bar */
        #top_header {{
            background-color: {t['bg_header']};
            border-bottom: 1px solid {t['border']};
            min-height: {px(54)}px;
        }}

        /* Sidebar Container */
        #sidebar {{
            background-color: {t['bg_sidebar']};
            border-right: 1px solid {t['border']};
        }}

        /* Sidebar Navigation Buttons (M3 Expressive Full Pill Indicator) */
        QPushButton[class="nav_button"] {{
            text-align: left;
            padding: {px(10)}px {px(16)}px;
            font-weight: 500;
            font-size: {px(13.5)}px;
            color: {t['text_secondary']};
            background-color: transparent;
            border: none;
            border-radius: 20px;
            min-height: 24px;
        }}
        QPushButton[class="nav_button"]:hover {{
            background-color: {t['bg_sidebar_hover']};
            color: {t['text_primary']};
        }}
        QPushButton[class="nav_button"]:checked {{
            background-color: {t['accent_soft']};
            color: {t['accent_title']};
            font-weight: 700;
        }}
        QPushButton[class="nav_button"][collapsed="true"] {{
            text-align: center;
            padding: 10px 0px;
        }}

        /* Header / Utility Ghost Buttons (M3E Outlined Pill + Press Morph) */
        QPushButton[class="header_btn"] {{
            background-color: {t['bg_card']};
            color: {t['text_primary']};
            border: 1px solid {t['border']};
            border-radius: 18px;
            padding: 6px 16px;
            font-size: 12.5px;
            font-weight: 500;
            min-height: 22px;
        }}
        QPushButton[class="header_btn"]:hover {{
            background-color: {t['bg_hover']};
            border-color: {t['border_strong']};
            color: {t['accent_title']};
        }}
        QPushButton[class="header_btn"]:pressed {{
            border-radius: 10px;
        }}

        /* Sidebar Collapse Button */
        QPushButton[class="sidebar_toggle"] {{
            background-color: transparent;
            color: {t['text_secondary']};
            border: 1px solid {t['border']};
            border-radius: 18px;
            padding: 6px 12px;
            font-size: 12.5px;
            font-weight: 500;
            text-align: left;
            min-height: 22px;
        }}
        QPushButton[class="sidebar_toggle"]:hover {{
            background-color: {t['bg_sidebar_hover']};
            border-color: {t['border_strong']};
            color: {t['text_primary']};
        }}
        QPushButton[class="sidebar_toggle"]:pressed {{
            border-radius: 10px;
        }}
        QPushButton[class="sidebar_toggle"][collapsed="true"] {{
            text-align: center;
            padding: 6px 0px;
        }}

        /* Scroll Area */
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
            width: 7px;
            margin: 2px 1px;
        }}
        QScrollBar::handle:vertical {{
            background: {t['border_strong']};
            min-height: 32px;
            border-radius: 3px;
        }}
        QScrollBar::handle:vertical:hover {{
            background: {t['accent']};
        }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
            border: none;
            background: none;
            height: 0px;
        }}
        QScrollBar:horizontal {{
            border: none;
            background: transparent;
            height: 7px;
            margin: 1px 2px;
        }}
        QScrollBar::handle:horizontal {{
            background: {t['border_strong']};
            min-width: 32px;
            border-radius: 3px;
        }}
        QScrollBar::handle:horizontal:hover {{
            background: {t['accent']};
        }}
        QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
            border: none;
            background: none;
            width: 0px;
        }}

        /* Card Containers - Material 3 Expressive Outlined Surfaces (outlineVariant) */
        QFrame[class="card"] {{
            background-color: {t['bg_card']};
            border: 1px solid {t['border']};
            border-radius: 20px;
        }}

        QFrame[class="hero_card"] {{
            background-color: {t['accent_soft']};
            border: 1px solid {t['accent_border']};
            border-radius: 20px;
        }}

        QFrame[class="inspector_pane"] {{
            background-color: {t['bg_card_alt']};
            border: 1px solid {t['border']};
            border-radius: 20px;
        }}

        /* Standard Buttons (M3E Outlined/Tonal Pill + Press/Toggle Shape Morph) */
        QPushButton {{
            background-color: {t['bg_card_alt']};
            color: {t['text_primary']};
            border: 1px solid {t['border']};
            border-radius: 20px;
            padding: 7px 18px;
            font-weight: 500;
            font-size: 13px;
            min-height: 22px;
        }}
        QPushButton:hover {{
            background-color: {t['bg_hover']};
            border-color: {t['border_strong']};
            color: {t['text_primary']};
        }}
        QPushButton:pressed {{
            background-color: {t['border']};
            border-radius: 10px;
        }}
        QPushButton[class="toggle_btn"]:checked {{
            background-color: {t['accent_soft']};
            color: {t['accent_title']};
            border: 1.5px solid {t['accent']};
            border-radius: 12px;
            font-weight: 600;
        }}
        QPushButton:disabled {{
            background-color: {t['border_light']};
            color: {t['text_muted']};
            border-color: {t['border_light']};
        }}

        /* Primary Expressive Pill CTA Button + Press Morph */
        QPushButton[class="primary"] {{
            background-color: {t['cta_bg']};
            color: {t['cta_text']};
            border: 1px solid {t['cta_bg']};
            font-weight: 700;
            font-size: 14px;
            padding: 10px 28px;
            border-radius: 22px;
            min-height: 24px;
        }}
        QPushButton[class="primary"]:hover {{
            background-color: {t['cta_hover']};
            border-color: {t['cta_hover']};
            color: #F5F1EC;
        }}
        QPushButton[class="primary"]:pressed {{
            background-color: {t['cta_pressed']};
            border-color: {t['cta_pressed']};
            border-radius: 12px;
        }}
        QPushButton[class="primary"]:disabled {{
            background-color: {t['border']};
            border-color: {t['border']};
            color: {t['text_muted']};
        }}

        /* Accent Action Pill Button + Press Morph */
        QPushButton[class="accent"] {{
            background-color: {t['accent']};
            color: {t['accent_text']};
            border: 1px solid {t['accent']};
            font-weight: 600;
            padding: 7px 20px;
            border-radius: 18px;
            min-height: 22px;
        }}
        QPushButton[class="accent"]:hover {{
            background-color: {t['accent_hover']};
            border-color: {t['accent_hover']};
        }}
        QPushButton[class="accent"]:pressed {{
            border-radius: 10px;
        }}
        QPushButton[class="accent"]:disabled {{
            background-color: {t['border']};
            border-color: {t['border']};
            color: {t['text_muted']};
        }}

        /* Danger Tonal Pill Button + Press Morph */
        QPushButton[class="danger"] {{
            background-color: {t['danger_soft']};
            color: {t['danger']};
            border: 1px solid {t['danger']};
            border-radius: 18px;
            padding: 7px 16px;
            font-weight: 600;
        }}
        QPushButton[class="danger"]:hover {{
            background-color: {t['danger']};
            color: #F5F1EC;
        }}
        QPushButton[class="danger"]:pressed {{
            border-radius: 10px;
        }}

        /* Filter Pill Buttons */
        QPushButton[class="filter_tab"] {{
            background-color: {t['bg_card']};
            color: {t['text_secondary']};
            border: 1px solid {t['border']};
            border-radius: 16px;
            padding: 5px 16px;
            font-size: 12.5px;
            font-weight: 500;
        }}
        QPushButton[class="filter_tab"]:hover {{
            background-color: {t['bg_hover']};
            color: {t['text_primary']};
            border-color: {t['border_strong']};
        }}
        QPushButton[class="filter_tab"]:checked {{
            background-color: {t['accent']};
            color: {t['accent_text']};
            border: 1px solid {t['accent']};
            font-weight: 700;
        }}

        /* Inputs (M3 Outlined Fields) */
        QLineEdit, QTextEdit, QPlainTextEdit {{
            background-color: {t['bg_input']};
            color: {t['text_primary']};
            border: 1px solid {t['border_strong']};
            border-radius: 12px;
            padding: 6px 14px;
            selection-background-color: {t['accent']};
            selection-color: {t['accent_text']};
            min-height: 20px;
            font-size: 13px;
        }}
        QLineEdit:hover, QTextEdit:hover, QPlainTextEdit:hover {{
            border-color: {t['text_secondary']};
        }}
        QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus {{
            border: 2px solid {t['accent']};
        }}
        QLineEdit:read-only {{
            background-color: {t['bg_card_alt']};
            color: {t['text_secondary']};
        }}

        /* ComboBox */
        QComboBox {{
            background-color: {t['bg_input']};
            color: {t['text_primary']};
            border: 1px solid {t['border_strong']};
            border-radius: 12px;
            padding: 5px 8px 5px 14px;
            min-height: 22px;
            font-size: 13px;
        }}
        QComboBox:hover {{
            border-color: {t['text_secondary']};
        }}
        QComboBox:focus {{
            border: 2px solid {t['accent']};
        }}
        QComboBox:disabled {{
            background-color: {t['border_light']};
            color: {t['text_muted']};
            border-color: {t['border_light']};
        }}
        QComboBox::drop-down {{
            subcontrol-origin: border;
            subcontrol-position: top right;
            width: 26px;
            border-left: 1px solid {t['border_light']};
            border-top-right-radius: 5px;
            border-bottom-right-radius: 5px;
            background-color: transparent;
        }}
        QComboBox::down-arrow {{
            image: url("{chev_down}");
            width: 12px;
            height: 12px;
        }}
        QComboBox QAbstractItemView {{
            background-color: {t['bg_card']};
            color: {t['text_primary']};
            border: 1px solid {t['border_strong']};
            border-radius: 10px;
            selection-background-color: {t['accent_soft']};
            selection-color: {t['accent_title']};
            padding: 4px;
            outline: none;
        }}
        QComboBox QAbstractItemView::item {{
            min-height: 28px;
            padding: 4px 10px;
            border-radius: 6px;
        }}

        /* SpinBox */
        QSpinBox, QDoubleSpinBox {{
            background-color: {t['bg_input']};
            color: {t['text_primary']};
            border: 1px solid {t['border_strong']};
            border-radius: 12px;
            padding: 5px 28px 5px 14px;
            min-height: 22px;
            font-size: 13px;
        }}
        QSpinBox:hover, QDoubleSpinBox:hover {{
            border-color: {t['text_secondary']};
        }}
        QSpinBox:focus, QDoubleSpinBox:focus {{
            border: 2px solid {t['accent']};
        }}
        QSpinBox::up-button, QDoubleSpinBox::up-button {{
            subcontrol-origin: border;
            subcontrol-position: top right;
            width: 24px;
            border-left: 1px solid {t['border_light']};
            border-bottom: 1px solid {t['border_light']};
            border-top-right-radius: 4px;
            background-color: {t['bg_card_alt']};
        }}
        QSpinBox::down-button, QDoubleSpinBox::down-button {{
            subcontrol-origin: border;
            subcontrol-position: bottom right;
            width: 24px;
            border-left: 1px solid {t['border_light']};
            border-bottom-right-radius: 4px;
            background-color: {t['bg_card_alt']};
        }}
        QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
        QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {{
            background-color: {t['bg_hover']};
        }}
        QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{
            image: url("{chev_up}");
            width: 10px;
            height: 10px;
        }}
        QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
            image: url("{chev_down}");
            width: 10px;
            height: 10px;
        }}

        /* CheckBox */
        QCheckBox {{
            spacing: 8px;
            color: {t['text_primary']};
            background-color: transparent;
            font-size: 13px;
        }}
        QCheckBox::indicator {{
            width: 17px;
            height: 17px;
            border-radius: 4px;
            border: 1.5px solid {t['border_strong']};
            background-color: {t['bg_input']};
        }}
        QCheckBox::indicator:hover {{
            border-color: {t['accent']};
        }}
        QCheckBox::indicator:checked {{
            background-color: {t['accent']};
            border-color: {t['accent']};
            image: url("{check_svg}");
        }}

        /* RadioButton */
        QRadioButton {{
            spacing: 8px;
            color: {t['text_primary']};
            background-color: transparent;
        }}
        QRadioButton::indicator {{
            width: 16px;
            height: 16px;
            border-radius: 8px;
            border: 1.5px solid {t['border_strong']};
            background-color: {t['bg_input']};
        }}
        QRadioButton::indicator:checked {{
            background-color: {t['accent']};
            border-color: {t['accent']};
        }}

        /* ProgressBar */
        QProgressBar {{
            background-color: {t['accent_soft']};
            border: none;
            border-radius: 4px;
            text-align: center;
            min-height: 8px;
            max-height: 8px;
            color: transparent;
        }}
        QProgressBar::chunk {{
            background-color: {t['accent']};
            border-radius: 4px;
        }}

        /* Sliders */
        QSlider::groove:horizontal {{
            border: none;
            height: 4px;
            background: {t['border']};
            border-radius: 2px;
        }}
        QSlider::sub-page:horizontal {{
            background: {t['accent']};
            border-radius: 2px;
        }}
        QSlider::handle:horizontal {{
            background: {t['accent']};
            border: 2px solid {t['bg_card']};
            width: 14px;
            margin-top: -5px;
            margin-bottom: -5px;
            border-radius: 7px;
        }}
        QSlider::handle:horizontal:hover {{
            background: {t['accent_hover']};
        }}

        /* TableWidget */
        QTableWidget {{
            background-color: {t['bg_card']};
            alternate-background-color: {t['bg_card_alt']};
            color: {t['text_primary']};
            border: 1px solid {t['border']};
            border-radius: 6px;
            gridline-color: {t['border_light']};
            selection-background-color: {t['accent_soft']};
            selection-color: {t['text_primary']};
        }}
        QTableWidget::item {{
            padding: 6px 10px;
        }}
        QHeaderView::section {{
            background-color: {t['bg_card_alt']};
            color: {t['text_secondary']};
            font-weight: 600;
            font-size: 12.5px;
            padding: 8px 10px;
            border: none;
            border-bottom: 1px solid {t['border']};
        }}

        /* GroupBox */
        QGroupBox {{
            font-weight: 600;
            font-size: 13px;
            border: 1px solid {t['border']};
            border-radius: 6px;
            margin-top: 12px;
            padding-top: 14px;
            background-color: {t['bg_card']};
            color: {t['text_primary']};
        }}
        QGroupBox::title {{
            subcontrol-origin: margin;
            subcontrol-position: top left;
            left: 14px;
            padding: 0 6px;
            color: {t['accent_title']};
        }}

        /* Thumbnail Container */
        #thumbnail_frame {{
            background-color: {t['bg_card_alt']};
            border: 1px solid {t['border']};
            border-radius: 6px;
        }}

        /* Badges */
        QLabel[class="badge_success"] {{
            background-color: {t['success_soft']};
            color: {t['success']};
            border: 1px solid {t['success']};
            border-radius: 4px;
            padding: 2px 8px;
            font-weight: 600;
            font-size: 11.5px;
        }}
        QLabel[class="badge_warning"] {{
            background-color: {t['warning_soft']};
            color: {t['warning']};
            border: 1px solid {t['warning']};
            border-radius: 4px;
            padding: 2px 8px;
            font-weight: 600;
            font-size: 11.5px;
        }}

        /* Header Language Selector */
        QComboBox[class="lang_combo"] {{
            background-color: {t['bg_card']};
            color: {t['text_primary']};
            border: 1px solid {t['border']};
            border-radius: 5px;
            padding: 4px 6px 4px 10px;
            min-width: 96px;
            min-height: 22px;
            font-size: 12.5px;
            font-weight: 500;
        }}
        QComboBox[class="lang_combo"]:hover {{
            background-color: {t['bg_hover']};
            border-color: {t['accent']};
        }}

        /* TabWidget (Compressor Dual-Mode) */
        QTabWidget::pane {{
            border: 1px solid {t['border']};
            border-radius: 6px;
            background-color: {t['bg_card']};
            top: -1px;
        }}
        QTabBar::tab {{
            background-color: {t['bg_card_alt']};
            color: {t['text_secondary']};
            border: 1px solid {t['border']};
            border-bottom: none;
            border-top-left-radius: 5px;
            border-top-right-radius: 5px;
            padding: 8px 18px;
            margin-right: 4px;
            font-size: 13px;
            font-weight: 600;
        }}
        QTabBar::tab:hover {{
            background-color: {t['bg_hover']};
            color: {t['text_primary']};
        }}
        QTabBar::tab:selected {{
            background-color: {t['bg_card']};
            color: {t['accent_title']};
            border-color: {t['border']};
            border-top: 2px solid {t['accent']};
        }}
        """
