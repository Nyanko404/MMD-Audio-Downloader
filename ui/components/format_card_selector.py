"""
Editorial Card-based Format Selector Component for MMD Audio Downloader.
Supports all 12 audio, video, and animation formats in a crisp 4x3 grid layout,
with MMD crimson badges on WAV and AVI, live i18n retranslation, and Light/Dark theme support.
"""

from typing import Dict, List, Optional
from PySide6.QtCore import QEasingCurve, QPointF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from core.i18n import I18nManager, tr
from ui.icons import render_svg_pixmap
from ui.theme import ThemeManager, get_display_font_family, hex_to_rgb


ALL_FORMAT_KEYS: List[str] = [
    "WAV", "MP3", "MP4", "FLAC",
    "M4A", "MKV", "AVI", "MOV",
    "WEBM", "GIF", "OGG", "AAC",
]

VIDEO_FORMAT_KEYS = {"MP4", "MKV", "AVI", "MOV", "WEBM", "GIF"}

FORMAT_DEFINITIONS = [
    {"key": "WAV",  "icon_name": "waveform", "title": "WAV",  "is_video": False, "is_mmd": True,  "red_badge": False},
    {"key": "MP3",  "icon_name": "music",    "title": "MP3",  "is_video": False, "is_mmd": False, "red_badge": False},
    {"key": "MP4",  "icon_name": "film",     "title": "MP4",  "is_video": True,  "is_mmd": False, "red_badge": False},
    {"key": "FLAC", "icon_name": "disc",     "title": "FLAC", "is_video": False, "is_mmd": False, "red_badge": False},
    {"key": "M4A",  "icon_name": "music",    "title": "M4A",  "is_video": False, "is_mmd": False, "red_badge": False},
    {"key": "MKV",  "icon_name": "film",     "title": "MKV",  "is_video": True,  "is_mmd": False, "red_badge": False},
    {"key": "AVI",  "icon_name": "film",     "title": "AVI",  "is_video": True,  "is_mmd": True,  "red_badge": True},
    {"key": "MOV",  "icon_name": "film",     "title": "MOV",  "is_video": True,  "is_mmd": False, "red_badge": False},
    {"key": "WEBM", "icon_name": "film",     "title": "WEBM", "is_video": True,  "is_mmd": False, "red_badge": False},
    {"key": "GIF",  "icon_name": "image",    "title": "GIF",  "is_video": True,  "is_mmd": False, "red_badge": False},
    {"key": "OGG",  "icon_name": "music",    "title": "OGG",  "is_video": False, "is_mmd": False, "red_badge": False},
    {"key": "AAC",  "icon_name": "music",    "title": "AAC",  "is_video": False, "is_mmd": False, "red_badge": False},
]


class FormatCard(QFrame):
    """Individual clickable editorial format card with crisp vector icon and checkmark."""

    clicked = Signal(str)

    def __init__(self, info: dict, parent=None):
        super().__init__(parent)
        self.info = info
        self.key = info["key"]
        self.is_selected = False
        self._is_hovered = False
        self._hover_progress = 0.0
        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(140)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim.valueChanged.connect(self._on_hover_anim_value)
        self._select_progress = 0.0
        self._select_anim = QVariantAnimation(self)
        self._select_anim.setDuration(180)
        sel_curve = QEasingCurve(QEasingCurve.Type.OutBack)
        sel_curve.setOvershoot(0.55)
        self._select_anim.setEasingCurve(sel_curve)
        self._select_anim.valueChanged.connect(self._on_select_anim_value)

        self.setMinimumHeight(76)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)

        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAutoFillBackground(False)

        self._setup_ui()

    def _setup_ui(self):
        v_layout = QVBoxLayout(self)
        v_layout.setContentsMargins(11, 8, 28, 8)
        v_layout.setSpacing(2)

        # Row 1: Vector Icon + Format Code + Optional MMD Badge
        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(6)

        self.icon_label = QLabel()
        self.icon_label.setFixedSize(17, 17)
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        top_row.addWidget(self.icon_label, 0, Qt.AlignmentFlag.AlignVCenter)

        self.title_label = QLabel(self.info["title"])
        top_row.addWidget(self.title_label, 0, Qt.AlignmentFlag.AlignVCenter)

        if self.info.get("is_mmd"):
            self.mmd_pill = QLabel("MMD")
            top_row.addWidget(self.mmd_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        else:
            self.mmd_pill = None

        top_row.addStretch(1)
        v_layout.addLayout(top_row)

        # Row 2: Localized Tag
        self.tag_label = QLabel(tr(f"fmt.{self.key}.tag"))
        v_layout.addWidget(self.tag_label)

        # Row 3: Concise Spec Meta
        self.meta_label = QLabel(tr(f"fmt.{self.key}.meta"))
        v_layout.addWidget(self.meta_label)

        self.update_style()

    def retranslate(self):
        self.tag_label.setText(tr(f"fmt.{self.key}.tag"))
        self.meta_label.setText(tr(f"fmt.{self.key}.meta"))

    def set_selected(self, selected: bool):
        if self.is_selected != selected:
            self.is_selected = selected
            self._select_anim.stop()
            self._select_anim.setStartValue(self._select_progress)
            self._select_anim.setEndValue(1.0 if selected else 0.0)
            self._select_anim.start()
            self.update_style()
            self.update()

    def _on_select_anim_value(self, val):
        self._select_progress = float(val)
        self.update()

    def _on_hover_anim_value(self, val):
        self._hover_progress = float(val)
        self.update()

    def _animate_hover(self, target: float):
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_progress)
        self._hover_anim.setEndValue(target)
        self._hover_anim.start()

    def enterEvent(self, event):
        self._is_hovered = True
        self._animate_hover(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._is_hovered = False
        self._animate_hover(0.0)
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.key)
        super().mousePressEvent(event)

    def update_style(self):
        try:
            if not hasattr(self, "icon_label") or not hasattr(self, "title_label"):
                return
            win = self.window()
            if win is not None and getattr(win, "_is_closed", False):
                return
            tm = ThemeManager()
            dark = tm.is_dark()
            t = tm.tokens()
            disp = get_display_font_family()
            s = tm.ui_scale
            self.setMinimumHeight(int(round(76 * s)))

            if dark:
                if self.is_selected:
                    title_col = "#FFFFFF"
                    tag_col = t["text_primary"]
                    meta_col = t["text_secondary"]
                    icon_col = t["accent_title"]
                else:
                    title_col = t["text_primary"]
                    tag_col = t["text_secondary"]
                    meta_col = t["text_muted"]
                    icon_col = t["text_muted"]
            else:
                if self.is_selected:
                    title_col = t["accent_title"]
                    tag_col = "#262524"
                    meta_col = "#514347"
                    icon_col = t["accent"]
                else:
                    title_col = "#181A20"
                    tag_col = "#46423E"
                    meta_col = t["text_secondary"]
                    icon_col = t["text_muted"]

            self.icon_label.setPixmap(render_svg_pixmap(self.info.get("icon_name", "music"), icon_col, 16))
            self.icon_label.setStyleSheet("background: transparent;")
            self.title_label.setStyleSheet(
                f'font-family: "{disp}", "Arial Narrow", sans-serif; '
                f"font-size: {max(14, int(round(18 * s)))}px; font-weight: 700; letter-spacing: 0.8px; "
                f"color: {title_col}; background: transparent; padding: 0px;"
            )
            self.tag_label.setStyleSheet(
                f"font-size: {max(10, int(round(11.5 * s)))}px; font-weight: 600; color: {tag_col}; background: transparent; padding: 0px;"
            )
            self.meta_label.setStyleSheet(
                f"font-size: {max(9, int(round(10.5 * s)))}px; color: {meta_col}; background: transparent; padding: 0px;"
            )
            if self.mmd_pill is not None:
                badge_bg = "#C8374A" if self.info.get("red_badge") else t["accent"]
                badge_fg = "#FFFFFF" if self.info.get("red_badge") else t["accent_text"]
                self.mmd_pill.setStyleSheet(
                    f'font-family: "{disp}", sans-serif; font-size: 9.5px; font-weight: 700; '
                    f"letter-spacing: 0.8px; padding: 1px 5px; border-radius: 3px; "
                    f"background-color: {badge_bg}; color: {badge_fg};"
                )
            self.update()
        except (RuntimeError, AttributeError):
            pass

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()
        sp = max(0.0, min(1.2, self._select_progress))
        radius = 14.0 + 8.0 * sp

        tm = ThemeManager()
        t = tm.tokens()
        r, g, b = hex_to_rgb(t["accent"])

        path = QPainterPath()
        path.addRoundedRect(1, 1, w - 2, h - 2, radius, radius)

        if self.is_selected:
            bg_color = QColor(t["accent_soft"])
            border_pen = QPen(QColor(r, g, b), 1.8)
        elif self._hover_progress > 0.01:
            base = QColor(t["bg_card"])
            hov = QColor(t["bg_hover"])
            p = self._hover_progress
            bg_color = QColor(
                int(base.red() + (hov.red() - base.red()) * p),
                int(base.green() + (hov.green() - base.green()) * p),
                int(base.blue() + (hov.blue() - base.blue()) * p),
            )
            b_base = QColor(t["border"])
            b_hov = QColor(t["border_strong"])
            border_col = QColor(
                int(b_base.red() + (b_hov.red() - b_base.red()) * p),
                int(b_base.green() + (b_hov.green() - b_base.green()) * p),
                int(b_base.blue() + (b_hov.blue() - b_base.blue()) * p),
            )
            border_pen = QPen(border_col, 1.0 + 0.3 * p)
        else:
            bg_color = QColor(t["bg_card"])
            border_pen = QPen(QColor(t["border"]), 1.0)

        painter.fillPath(path, bg_color)
        painter.setPen(border_pen)
        painter.drawPath(path)

        # Top-right radio / check indicator
        circle_x = w - 15
        circle_y = 15
        circle_r = 6.5

        if self.is_selected:
            painter.setBrush(QBrush(QColor(r, g, b)))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QPointF(circle_x, circle_y), circle_r, circle_r)

            check_col = QColor(t["accent_text"])
            painter.setPen(
                QPen(
                    check_col,
                    1.7,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                    Qt.PenJoinStyle.RoundJoin,
                )
            )
            painter.drawLine(int(circle_x - 2.8), int(circle_y + 0.2), int(circle_x - 0.7), int(circle_y + 2.3))
            painter.drawLine(int(circle_x - 0.7), int(circle_y + 2.3), int(circle_x + 3.0), int(circle_y - 2.0))
        else:
            ring_color = QColor(t["border_strong"])
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(ring_color, 1.3))
            painter.drawEllipse(QPointF(circle_x, circle_y), circle_r, circle_r)

        painter.end()


class FormatCardSelector(QWidget):
    """Container grouping 12 format cards in an aligned 4x3 editorial grid."""

    format_changed = Signal(str)

    def __init__(
        self,
        default_format: str = "WAV",
        formats: Optional[List[str]] = None,
        parent=None,
    ):
        super().__init__(parent)
        self.selected_format = default_format
        self.allowed_formats = formats or list(ALL_FORMAT_KEYS)
        self.cards: Dict[str, FormatCard] = {}

        self._setup_ui()
        ThemeManager().theme_changed.connect(self._on_theme_changed)
        I18nManager().language_changed.connect(self._on_language_changed)

    def _setup_ui(self):
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)

        items = [item for item in FORMAT_DEFINITIONS if item["key"] in self.allowed_formats]
        cols = 4 if len(items) >= 8 else (3 if len(items) > 3 else max(1, len(items)))

        for idx, item in enumerate(items):
            card = FormatCard(item, self)
            card.clicked.connect(self._on_card_clicked)
            self.cards[item["key"]] = card
            row = idx // cols
            col = idx % cols
            grid.addWidget(card, row, col)
            grid.setColumnStretch(col, 1)

        self.set_format(self.selected_format)

    def _on_card_clicked(self, key: str):
        self.set_format(key)

    def set_format(self, key: str):
        key = key.upper()
        if key not in self.cards:
            key = list(self.cards.keys())[0] if self.cards else "WAV"

        self.selected_format = key
        for k, card in self.cards.items():
            card.set_selected(k == key)
        self.format_changed.emit(key)

    def get_selected_format(self) -> str:
        return self.selected_format

    def is_selected_video(self) -> bool:
        return self.selected_format in VIDEO_FORMAT_KEYS

    def _on_theme_changed(self, mode: str, accent: str):
        for card in self.cards.values():
            card.update_style()

    def _on_language_changed(self, _lang: str):
        for card in self.cards.values():
            card.retranslate()
