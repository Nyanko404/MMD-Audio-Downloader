"""
Editorial Empty State Widget for MMD Audio Downloader.
Displays clean guidance with crisp vector icon when task lists have no items.
"""

from typing import Callable, Optional
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ui.m3.widgets import M3Button
from ui.icons import render_svg_pixmap
from ui.theme import ThemeManager


class EmptyStateWidget(QFrame):
    """Clean editorial card showing an empty state placeholder with optional action button."""

    def __init__(
        self,
        icon_text: str = "tasks",
        title: str = "目前尚無項目",
        description: str = "",
        action_text: Optional[str] = None,
        action_callback: Optional[Callable[[], None]] = None,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.icon_key = icon_text
        self.theme_mgr = ThemeManager()
        self.setProperty("class", "card")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self._setup_ui(icon_text, title, description, action_text, action_callback)
        self.theme_mgr.theme_changed.connect(lambda *_: self._apply_theme())
        self._apply_theme()

    def _setup_ui(
        self,
        icon_text: str,
        title: str,
        description: str,
        action_text: Optional[str],
        action_callback: Optional[Callable[[], None]],
    ):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(36, 34, 36, 34)
        layout.setSpacing(10)
        layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        self.icon_wrap = QLabel()
        self.icon_wrap.setFixedSize(52, 52)
        self.icon_wrap.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_lbl = self.icon_wrap
        layout.addWidget(self.icon_wrap, 0, Qt.AlignmentFlag.AlignHCenter)

        self.title_lbl = QLabel(title)
        self.title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_lbl.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        layout.addWidget(self.title_lbl)

        self.desc_lbl = None
        if description:
            self.desc_lbl = QLabel(description)
            self.desc_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.desc_lbl.setWordWrap(True)
            self.desc_lbl.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            layout.addWidget(self.desc_lbl)

        self.action_btn = None
        if action_text and action_callback:
            layout.addSpacing(6)
            self.action_btn = M3Button(action_text)
            self.action_btn.setProperty("class", "primary")
            self.action_btn.setMinimumHeight(38)
            self.action_btn.setMinimumWidth(156)
            self.action_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.action_btn.clicked.connect(action_callback)
            layout.addWidget(self.action_btn, 0, Qt.AlignmentFlag.AlignHCenter)

    def _apply_theme(self):
        t = self.theme_mgr.tokens()
        svg_name = "tasks" if self.icon_key in ("📋", "tasks") else ("folder" if self.icon_key in ("📂", "📁", "folder") else "info")
        self.icon_wrap.setPixmap(render_svg_pixmap(svg_name, t["accent_title"], 24))
        self.icon_wrap.setStyleSheet(
            f"background-color: {t['accent_soft']}; border: 1px solid {t['accent_border']}; border-radius: 26px;"
        )
        self.title_lbl.setStyleSheet(
            f"font-size: 16px; font-weight: 700; color: {t['text_primary']}; background: transparent;"
        )
        if self.desc_lbl is not None:
            self.desc_lbl.setStyleSheet(
                f"font-size: 14px; color: {t['text_secondary']}; background: transparent;"
            )
