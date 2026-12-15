"""
Material Design 3 / Nyanko Editorial Modal Dialog for MMD Audio Downloader.
Replaces plain OS QMessageBox dialogs with a cohesive, theme-aware rounded card
featuring tonal icon badges, copy-error action, and smooth enter animations.
"""

from typing import Optional

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QSize, Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ui.m3.widgets import M3Button
from ui.icons import get_icon, render_svg_pixmap
from ui.theme import ThemeManager, get_display_font_family


class StyledDialog(QDialog):
    """Frameless Material 3 / Nyanko Editorial dialog for error, warning, and info alerts."""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        title: str = "",
        message: str = "",
        kind: str = "info",
    ):
        super().__init__(parent)
        self._kind = kind if kind in ("error", "warning", "info") else "info"
        self._title_text = title
        self._message_text = message
        self._drag_offset: Optional[QPoint] = None
        self._enter_anim: Optional[QPropertyAnimation] = None
        self._animated_once = False

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Dialog
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setMinimumWidth(440)
        self.setMaximumWidth(560)

        self._setup_ui()

    def _setup_ui(self):
        t = ThemeManager().tokens()
        disp = get_display_font_family()

        if self._kind == "error":
            badge_bg = t["danger_soft"]
            badge_fg = t["danger"]
            icon_name = "close"
            eyebrow_text = "ERROR"
            btn_bg = t["danger"]
            btn_fg = "#F5F1EC"
        elif self._kind == "warning":
            badge_bg = t["warning_soft"]
            badge_fg = t["warning"]
            icon_name = "alert"
            eyebrow_text = "WARNING"
            btn_bg = t["cta_bg"]
            btn_fg = t["cta_text"]
        else:
            badge_bg = t["accent_soft"]
            badge_fg = t["accent_title"]
            icon_name = "info"
            eyebrow_text = "INFO"
            btn_bg = t["cta_bg"]
            btn_fg = t["cta_text"]

        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 14, 14, 14)

        self._card = QFrame(self)
        self._card.setObjectName("styled_dialog_card")
        self._card.setStyleSheet(
            f"#styled_dialog_card {{"
            f"  background-color: {t['bg_card']};"
            f"  border: 1.5px solid {t['border_strong']};"
            f"  border-radius: 22px;"
            f"}}"
        )

        shadow = QGraphicsDropShadowEffect(self._card)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(0, 0, 0, 95 if t["mode"] == "dark" else 48))
        self._card.setGraphicsEffect(shadow)

        card_layout = QVBoxLayout(self._card)
        card_layout.setContentsMargins(22, 20, 22, 20)
        card_layout.setSpacing(14)

        # Header
        header_row = QHBoxLayout()
        header_row.setSpacing(12)

        badge = QLabel()
        badge.setFixedSize(44, 44)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setStyleSheet(
            f"background-color: {badge_bg};"
            f"border-radius: 22px;"
            f"border: 1px solid {badge_fg};"
        )
        badge.setPixmap(render_svg_pixmap(icon_name, badge_fg, 20))
        header_row.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        eyebrow = QLabel(eyebrow_text)
        eyebrow.setStyleSheet(
            f'font-family: "{disp}", sans-serif;'
            f"font-size: 12px; font-weight: 700; letter-spacing: 1.6px;"
            f"color: {badge_fg}; background: transparent;"
        )
        title_lbl = QLabel(self._title_text)
        title_lbl.setWordWrap(True)
        title_lbl.setStyleSheet(
            f"font-size: 16px; font-weight: 700; color: {t['text_primary']}; background: transparent;"
        )
        title_col.addWidget(eyebrow)
        title_col.addWidget(title_lbl)
        header_row.addLayout(title_col, 1)

        close_btn = M3Button()
        close_btn.setFixedSize(32, 32)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setIcon(get_icon("close", t["text_secondary"], 14))
        close_btn.setIconSize(QSize(14, 14))
        close_btn.setStyleSheet(
            f"QPushButton {{"
            f"  background-color: transparent; border: none; border-radius: 16px; padding: 0px;"
            f"}}"
            f"QPushButton:hover {{"
            f"  background-color: {t['bg_hover']};"
            f"}}"
        )
        close_btn.clicked.connect(self.reject)
        header_row.addWidget(close_btn, 0, Qt.AlignmentFlag.AlignTop)

        card_layout.addLayout(header_row)

        # Body
        msg_lbl = QLabel(self._message_text)
        msg_lbl.setWordWrap(True)
        msg_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        msg_lbl.setStyleSheet(
            f"font-size: 14px; line-height: 1.45; color: {t['text_secondary']};"
            f"background: transparent; padding: 2px 2px;"
        )

        is_long = self._message_text.count("\n") >= 6 or len(self._message_text) > 280
        if is_long:
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setMaximumHeight(260)
            scroll.setWidget(msg_lbl)
            card_layout.addWidget(scroll)
        else:
            card_layout.addWidget(msg_lbl)

        # Footer buttons
        footer_row = QHBoxLayout()
        footer_row.setSpacing(10)
        footer_row.addStretch(1)

        if self._kind == "error":
            copy_btn = M3Button("複製錯誤")
            copy_btn.setFixedHeight(36)
            copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            copy_btn.setStyleSheet(
                f"QPushButton {{"
                f"  background-color: {t['bg_card_alt']}; color: {t['text_primary']};"
                f"  border: 1px solid {t['border']}; border-radius: 18px;"
                f"  padding: 0px 16px; font-size: 14px; font-weight: 500;"
                f"}}"
                f"QPushButton:hover {{"
                f"  background-color: {t['bg_hover']}; border-color: {t['border_strong']};"
                f"}}"
            )

            def _copy_err():
                cb = QApplication.clipboard()
                if cb is not None:
                    cb.setText(self._message_text)
                copy_btn.setText("已複製")
                QTimer.singleShot(1400, lambda: copy_btn.setText("複製錯誤"))

            copy_btn.clicked.connect(_copy_err)
            footer_row.addWidget(copy_btn)

        ok_btn = M3Button("確定")
        ok_btn.setDefault(True)
        ok_btn.setAutoDefault(True)
        ok_btn.setFixedHeight(36)
        ok_btn.setMinimumWidth(108)
        ok_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        ok_btn.setStyleSheet(
            f"QPushButton {{"
            f"  background-color: {btn_bg}; color: {btn_fg};"
            f"  border: none; border-radius: 18px;"
            f"  padding: 0px 22px; font-size: 14px; font-weight: 700;"
            f"}}"
            f"QPushButton:hover {{ opacity: 0.92; }}"
        )
        ok_btn.clicked.connect(self.accept)
        footer_row.addWidget(ok_btn)

        card_layout.addLayout(footer_row)
        outer.addWidget(self._card)

    def showEvent(self, event):
        super().showEvent(event)
        if not self._animated_once:
            self._animated_once = True
            self.setWindowOpacity(0.0)
            anim = QPropertyAnimation(self, b"windowOpacity", self)
            anim.setDuration(180)
            anim.setStartValue(0.0)
            anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._enter_anim = anim
            anim.start()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    @classmethod
    def error(cls, parent: Optional[QWidget], title: str, message: str) -> int:
        dlg = cls(parent=parent, title=title, message=message, kind="error")
        return dlg.exec()

    @classmethod
    def critical(cls, parent: Optional[QWidget], title: str, message: str) -> int:
        return cls.error(parent, title, message)

    @classmethod
    def warning(cls, parent: Optional[QWidget], title: str, message: str) -> int:
        dlg = cls(parent=parent, title=title, message=message, kind="warning")
        return dlg.exec()

    @classmethod
    def info(cls, parent: Optional[QWidget], title: str, message: str) -> int:
        dlg = cls(parent=parent, title=title, message=message, kind="info")
        return dlg.exec()

    @classmethod
    def information(cls, parent: Optional[QWidget], title: str, message: str) -> int:
        return cls.info(parent, title, message)
