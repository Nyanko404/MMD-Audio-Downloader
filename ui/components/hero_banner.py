"""
Editorial Page Header Component for MMD Audio Downloader.
Styled directly after https://frosty-sky-53a4.nekoeagame.workers.dev/:
- Rose indicator dot + tracked Barlow Condensed uppercase eyebrow (e.g. "01 / MMD WAV STUDIO")
- Crisp editorial Chinese title + clear subtitle
- Optional right-aligned control widget
- Crisp 1px stone hairline divider at the bottom
"""

from typing import List, Optional, Union
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)
from ui.theme import ThemeManager, get_display_font_family


EYEBROW_MAP = {
    "wav": "01 / MMD WAV STUDIO",
    "download": "02 / MEDIA DOWNLOADER",
    "converter": "03 / BATCH CONVERTER",
    "compressor": "04 / MEDIA COMPRESSOR",
    "tasks": "05 / TASK QUEUE",
    "settings": "06 / PREFERENCES",
}


class HeroBannerWidget(QWidget):
    """Editorial section header with eyebrow indicator, title, subtitle, and bottom hairline."""

    def __init__(
        self,
        title: str,
        desc: Union[str, List[str]],
        badge_type: str = "wav",
        right_widget: Optional[QWidget] = None,
        eyebrow: Optional[str] = None,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.title_text = title
        self.desc_text = desc if isinstance(desc, list) else [desc]
        self.badge_type = badge_type
        self.eyebrow_text = eyebrow or EYEBROW_MAP.get(badge_type, "STUDIO")
        self.right_widget = right_widget
        self.theme_mgr = ThemeManager()

        self.setObjectName("page_header")
        self._setup_ui()
        self.theme_mgr.theme_changed.connect(self._on_theme_changed)
        self._apply_theme_styles()

    def _setup_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(12)

        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(16)

        # Left column: Eyebrow + Title + Subtitle
        text_v = QVBoxLayout()
        text_v.setContentsMargins(0, 0, 0, 0)
        text_v.setSpacing(4)
        self.text_col = text_v

        # Eyebrow row: rose dot + uppercase display label
        eyebrow_row = QHBoxLayout()
        eyebrow_row.setContentsMargins(0, 0, 0, 0)
        eyebrow_row.setSpacing(8)

        self.dot_label = QLabel()
        self.dot_label.setFixedSize(7, 7)
        eyebrow_row.addWidget(self.dot_label, 0, Qt.AlignmentFlag.AlignVCenter)

        self.eyebrow_label = QLabel(self.eyebrow_text)
        eyebrow_row.addWidget(self.eyebrow_label, 0, Qt.AlignmentFlag.AlignVCenter)
        eyebrow_row.addStretch(1)
        text_v.addLayout(eyebrow_row)

        # Main Title
        self.title_label = QLabel(self.title_text)
        text_v.addWidget(self.title_label)

        # Subtitle lines
        self.desc_labels: List[QLabel] = []
        for line in self.desc_text:
            lbl = QLabel(line)
            lbl.setWordWrap(True)
            text_v.addWidget(lbl)
            self.desc_labels.append(lbl)

        top_row.addLayout(text_v, 1)

        if self.right_widget:
            top_row.addWidget(
                self.right_widget,
                0,
                Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight,
            )

        outer.addLayout(top_row)

        # Crisp 1px bottom editorial hairline divider
        self.divider = QFrame()
        self.divider.setFrameShape(QFrame.Shape.HLine)
        self.divider.setFixedHeight(1)
        outer.addWidget(self.divider)

    def set_eyebrow(self, text: str):
        self.eyebrow_text = text
        self.eyebrow_label.setText(text)

    def set_title(self, text: str):
        self.title_text = text
        self.title_label.setText(text)

    def set_desc(self, desc: Union[str, List[str]]):
        new_lines = desc if isinstance(desc, list) else [desc]
        self.desc_text = new_lines
        if len(new_lines) == len(self.desc_labels):
            for lbl, line in zip(self.desc_labels, new_lines):
                lbl.setText(line)
            return
        for lbl in self.desc_labels:
            self.text_col.removeWidget(lbl)
            lbl.hide()
            lbl.setParent(None)
            lbl.deleteLater()
        self.desc_labels.clear()
        for line in self.desc_text:
            lbl = QLabel(line)
            lbl.setWordWrap(True)
            self.text_col.addWidget(lbl)
            self.desc_labels.append(lbl)
        self._apply_theme_styles()

    def _apply_theme_styles(self):
        t = self.theme_mgr.tokens()
        disp = get_display_font_family()
        s = self.theme_mgr.ui_scale

        self.dot_label.setStyleSheet(
            f"background-color: {t['accent']}; border-radius: 3px;"
        )
        self.eyebrow_label.setStyleSheet(
            f'font-family: "{disp}", "Arial Narrow", sans-serif; '
            f"font-size: {max(10, int(round(12 * s)))}px; font-weight: 600; letter-spacing: 2px; "
            f"color: {t['accent_title']}; background: transparent;"
        )
        self.title_label.setStyleSheet(
            f"font-size: {max(20, int(round(28 * s)))}px; font-weight: 700; color: {t['text_primary']}; "
            f"background: transparent; padding: 0px;"
        )
        for lbl in self.desc_labels:
            lbl.setStyleSheet(
                f"font-size: {max(11, int(round(13 * s)))}px; color: {t['text_secondary']}; "
                f"background: transparent; padding: 0px;"
            )
        self.divider.setStyleSheet(
            f"background-color: {t['border']}; border: none;"
        )

    def _on_theme_changed(self, mode: str, accent: str):
        self._apply_theme_styles()


# Alias for backwards compatibility
PageHeaderWidget = HeroBannerWidget
