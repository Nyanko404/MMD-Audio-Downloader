"""
Editorial Card-based Format Selector Component for MMD Audio Downloader.
Uses a spacious 3x2 grid layout so format titles, Chinese tags, and quality specs
are never truncated or cramped, styled after the Nyanko-Sama editorial palette.
"""

from typing import Dict, List, Optional
from PySide6.QtCore import QPointF, Qt, Signal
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

from ui.icons import render_svg_pixmap
from ui.theme import ThemeManager, get_display_font_family, hex_to_rgb


FORMAT_DEFINITIONS = [
    {
        "key": "WAV",
        "icon_name": "waveform",
        "title": "WAV",
        "tag": "MMD 專用音訊",
        "meta": "PCM 16-bit · 44.1 kHz",
        "is_video": False,
        "is_mmd": True,
    },
    {
        "key": "MP3",
        "icon_name": "music",
        "title": "MP3",
        "tag": "一般音樂格式",
        "meta": "最高 320 kbps",
        "is_video": False,
        "is_mmd": False,
    },
    {
        "key": "MP4",
        "icon_name": "film",
        "title": "MP4",
        "tag": "完整影片下載",
        "meta": "H.264 / HEVC + AAC",
        "is_video": True,
        "is_mmd": False,
    },
    {
        "key": "FLAC",
        "icon_name": "disc",
        "title": "FLAC",
        "tag": "無損高解析音訊",
        "meta": "原音保留 · 體積精簡",
        "is_video": False,
        "is_mmd": False,
    },
    {
        "key": "M4A",
        "icon_name": "music",
        "title": "M4A",
        "tag": "蘋果裝置相容",
        "meta": "AAC 高音質 · 省空間",
        "is_video": False,
        "is_mmd": False,
    },
    {
        "key": "MKV",
        "icon_name": "film",
        "title": "MKV",
        "tag": "多軌高畫質影片",
        "meta": "無損封裝 · 支援多音軌",
        "is_video": True,
        "is_mmd": False,
    },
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

        self.setMinimumHeight(88)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)

        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAutoFillBackground(False)

        self._setup_ui()

    def _setup_ui(self):
        v_layout = QVBoxLayout(self)
        v_layout.setContentsMargins(14, 11, 34, 11)
        v_layout.setSpacing(3)

        # Row 1: Vector Icon + Large Display Format Code
        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(8)

        self.icon_label = QLabel()
        self.icon_label.setFixedSize(20, 20)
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

        # Row 2: Traditional Chinese Tag
        self.tag_label = QLabel(self.info["tag"])
        v_layout.addWidget(self.tag_label)

        # Row 3: Concise Spec Meta
        self.meta_label = QLabel(self.info["meta"])
        v_layout.addWidget(self.meta_label)

        self.update_style()

    def set_selected(self, selected: bool):
        if self.is_selected != selected:
            self.is_selected = selected
            self.update_style()
            self.update()

    def enterEvent(self, event):
        self._is_hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._is_hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.key)
        super().mousePressEvent(event)

    def update_style(self):
        try:
            if not hasattr(self, "icon_label") or not hasattr(self, "title_label"):
                return
            tm = ThemeManager()
            dark = tm.is_dark()
            t = tm.tokens()
            disp = get_display_font_family()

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

            self.icon_label.setPixmap(render_svg_pixmap(self.info.get("icon_name", "music"), icon_col, 18))
            self.icon_label.setStyleSheet("background: transparent;")
            self.title_label.setStyleSheet(
                f'font-family: "{disp}", "Arial Narrow", sans-serif; '
                f"font-size: 20px; font-weight: 700; letter-spacing: 1px; "
                f"color: {title_col}; background: transparent; padding: 0px;"
            )
            self.tag_label.setStyleSheet(
                f"font-size: 12.5px; font-weight: 600; color: {tag_col}; background: transparent; padding: 0px;"
            )
            self.meta_label.setStyleSheet(
                f"font-size: 11.5px; color: {meta_col}; background: transparent; padding: 0px;"
            )
            if self.mmd_pill is not None:
                self.mmd_pill.setStyleSheet(
                    f'font-family: "{disp}", sans-serif; font-size: 10.5px; font-weight: 700; '
                    f"letter-spacing: 1px; padding: 1px 6px; border-radius: 3px; "
                    f"background-color: {t['accent']}; color: {t['accent_text']};"
                )
            self.update()
        except (RuntimeError, AttributeError):
            pass

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()
        radius = 6

        tm = ThemeManager()
        t = tm.tokens()
        r, g, b = hex_to_rgb(t["accent"])

        path = QPainterPath()
        path.addRoundedRect(1, 1, w - 2, h - 2, radius, radius)

        if self.is_selected:
            bg_color = QColor(t["accent_soft"])
            border_pen = QPen(QColor(r, g, b), 1.8)
        elif self._is_hovered:
            bg_color = QColor(t["bg_hover"])
            border_pen = QPen(QColor(t["border_strong"]), 1.2)
        else:
            bg_color = QColor(t["bg_card"])
            border_pen = QPen(QColor(t["border"]), 1.0)

        painter.fillPath(path, bg_color)
        painter.setPen(border_pen)
        painter.drawPath(path)

        # Top-right radio / check indicator
        circle_x = w - 18
        circle_y = 18
        circle_r = 7.5

        if self.is_selected:
            painter.setBrush(QBrush(QColor(r, g, b)))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QPointF(circle_x, circle_y), circle_r, circle_r)

            check_col = QColor(t["accent_text"])
            painter.setPen(
                QPen(
                    check_col,
                    1.8,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                    Qt.PenJoinStyle.RoundJoin,
                )
            )
            painter.drawLine(int(circle_x - 3.2), int(circle_y + 0.2), int(circle_x - 0.8), int(circle_y + 2.6))
            painter.drawLine(int(circle_x - 0.8), int(circle_y + 2.6), int(circle_x + 3.4), int(circle_y - 2.4))
        else:
            ring_color = QColor(t["border_strong"])
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(ring_color, 1.4))
            painter.drawEllipse(QPointF(circle_x, circle_y), circle_r, circle_r)

        painter.end()


class FormatCardSelector(QWidget):
    """Container grouping format cards in a clean, non-cramped 3-column grid."""

    format_changed = Signal(str)

    def __init__(
        self,
        default_format: str = "WAV",
        formats: Optional[List[str]] = None,
        parent=None,
    ):
        super().__init__(parent)
        self.selected_format = default_format
        self.allowed_formats = formats or ["WAV", "MP3", "MP4", "FLAC", "M4A", "MKV"]
        self.cards: Dict[str, FormatCard] = {}

        self._setup_ui()
        ThemeManager().theme_changed.connect(self._on_theme_changed)

    def _setup_ui(self):
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)

        items = [item for item in FORMAT_DEFINITIONS if item["key"] in self.allowed_formats]
        cols = 3 if len(items) > 3 else max(1, len(items))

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
        return self.selected_format in ("MP4", "MKV")

    def _on_theme_changed(self, mode: str, accent: str):
        for card in self.cards.values():
            card.update_style()
