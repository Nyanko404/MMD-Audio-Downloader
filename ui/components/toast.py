"""
Editorial Floating Toast Notification System for MMD Audio Downloader.
Theme-aware warm washi / deep charcoal floating notifications with crisp vector icons.
"""

from enum import Enum
from typing import Optional
from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QPropertyAnimation,
    Qt,
    QTimer,
)
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ui.m3.widgets import M3Button
from ui.icons import get_icon, render_svg_pixmap
from ui.theme import ThemeManager


class ToastType(Enum):
    SUCCESS = "success"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class ToastWidget(QFrame):
    """Floating toast card with crisp vector icon, title, description, and dismiss button."""

    def __init__(
        self,
        title: str,
        message: str = "",
        toast_type: ToastType = ToastType.INFO,
        duration_ms: int = 3500,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.toast_type = toast_type
        self.duration_ms = duration_ms

        self.setWindowFlags(Qt.WindowType.SubWindow | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)

        self._setup_ui(title, message)
        self._setup_animations()

        if duration_ms > 0:
            self.timer = QTimer(self)
            self.timer.setSingleShot(True)
            self.timer.timeout.connect(self.fade_out_and_close)
            self.timer.start(duration_ms)

    def _setup_ui(self, title: str, message: str):
        t = ThemeManager().tokens()
        self.setMinimumWidth(320)
        self.setMaximumWidth(420)

        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(14, 12, 12, 12)
        main_layout.setSpacing(10)

        type_map = {
            ToastType.SUCCESS: ("check", t["success"]),
            ToastType.INFO: ("info", t["accent"]),
            ToastType.WARNING: ("info", t["warning"]),
            ToastType.ERROR: ("close", t["danger"]),
        }
        icon_name, self.accent_col = type_map.get(self.toast_type, ("info", t["accent"]))

        self.icon_label = QLabel()
        self.icon_label.setFixedSize(26, 26)
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_label.setPixmap(render_svg_pixmap(icon_name, "#F5F1EC", 14))
        self.icon_label.setStyleSheet(
            f"background-color: {self.accent_col}; border-radius: 13px;"
        )
        main_layout.addWidget(self.icon_label, 0, Qt.AlignmentFlag.AlignTop)

        text_layout = QVBoxLayout()
        text_layout.setContentsMargins(0, 0, 0, 0)
        text_layout.setSpacing(2)

        self.title_lbl = QLabel(title)
        self.title_lbl.setStyleSheet(
            f"font-weight: 700; font-size: 14px; color: {t['text_primary']}; background: transparent;"
        )
        self.title_lbl.setWordWrap(True)
        text_layout.addWidget(self.title_lbl)

        self.msg_lbl = None
        if message:
            self.msg_lbl = QLabel(message)
            self.msg_lbl.setStyleSheet(
                f"font-size: 13px; color: {t['text_secondary']}; background: transparent;"
            )
            self.msg_lbl.setWordWrap(True)
            text_layout.addWidget(self.msg_lbl)

        main_layout.addLayout(text_layout, 1)

        self.close_btn = M3Button()
        self.close_btn.setFixedSize(22, 22)
        self.close_btn.setIcon(get_icon("close", t["text_muted"], 12))
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; border: none; border-radius: 4px; padding: 0px; min-height: 0px; }}"
            f"QPushButton:hover {{ background-color: {t['bg_hover']}; }}"
        )
        self.close_btn.clicked.connect(self.fade_out_and_close)
        main_layout.addWidget(self.close_btn, 0, Qt.AlignmentFlag.AlignTop)

    def _setup_animations(self):
        self.opacity_effect = QGraphicsOpacityEffect(self)
        self.opacity_effect.setOpacity(0.0)
        self.setGraphicsEffect(self.opacity_effect)

        self.fade_in_anim = QPropertyAnimation(self.opacity_effect, b"opacity")
        self.fade_in_anim.setDuration(200)
        self.fade_in_anim.setStartValue(0.0)
        self.fade_in_anim.setEndValue(1.0)
        self.fade_in_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        t = ThemeManager().tokens()
        w = self.width()
        h = self.height()

        path = QPainterPath()
        path.addRoundedRect(1, 1, w - 2, h - 2, 6, 6)

        painter.fillPath(path, QColor(t["bg_card"]))
        painter.setPen(QPen(QColor(t["border_strong"]), 1.2))
        painter.drawPath(path)

        # Crisp left rose/status accent bar
        bar_path = QPainterPath()
        bar_path.addRoundedRect(1, 1, 4, h - 2, 2, 2)
        painter.fillPath(bar_path, QColor(self.accent_col))
        painter.end()

    def show_animated(self, target_pos: QPoint):
        self.move(target_pos)
        self.show()
        self.raise_()
        self.fade_in_anim.start()

    def fade_out_and_close(self):
        if getattr(self, "_closing", False):
            return
        self._closing = True
        self.fade_out_anim = QPropertyAnimation(self.opacity_effect, b"opacity")
        self.fade_out_anim.setDuration(160)
        self.fade_out_anim.setStartValue(self.opacity_effect.opacity())
        self.fade_out_anim.setEndValue(0.0)
        self.fade_out_anim.setEasingCurve(QEasingCurve.Type.InCubic)
        self.fade_out_anim.finished.connect(self.close)
        self.fade_out_anim.start()


def _is_toast_visible(toast: ToastWidget) -> bool:
    try:
        from shiboken6 import isValid
        if not isValid(toast):
            return False
    except Exception:
        pass
    try:
        return bool(toast.isVisible())
    except RuntimeError:
        return False


class ToastManager:
    """Singleton manager coordinating floating toast queue in bottom-right corner."""

    _active_toasts: list[ToastWidget] = []

    @classmethod
    def _prune_toasts(cls):
        cls._active_toasts = [t for t in cls._active_toasts if _is_toast_visible(t)]

    @classmethod
    def clear_all(cls):
        for t in list(cls._active_toasts):
            try:
                if _is_toast_visible(t):
                    t.close()
            except RuntimeError:
                pass
        cls._active_toasts.clear()

    @classmethod
    def show_toast(
        cls,
        parent: QWidget,
        title: str,
        message: str = "",
        toast_type: ToastType = ToastType.INFO,
        duration_ms: int = 3500,
    ) -> ToastWidget:
        cls._prune_toasts()

        # Attach to top-level window when available so toasts never clip inside scroll areas
        host = parent.window() if (parent and parent.window()) else parent

        toast = ToastWidget(
            title=title,
            message=message,
            toast_type=toast_type,
            duration_ms=duration_ms,
            parent=host,
        )
        toast.adjustSize()

        margin_x = 24
        margin_y = 24
        spacing = 10

        x = host.width() - toast.width() - margin_x
        y = host.height() - toast.height() - margin_y

        for existing in cls._active_toasts:
            if existing.parentWidget() is host:
                y -= (existing.height() + spacing)

        toast.destroyed.connect(lambda _obj=None: cls._prune_toasts())
        toast.show_animated(QPoint(max(12, x), max(12, y)))
        cls._active_toasts.append(toast)
        return toast
