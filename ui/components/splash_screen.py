"""
Material Design 3 animated startup splash screen and native splash ready-event signaling.
"""

import math
import os
import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QWidget

from core.utils import get_app_dir
from ui.theme import ThemeManager, get_body_font_family


def signal_native_splash_ready() -> bool:
    """Signal the native .NET launcher splash that MainWindow is ready and painted."""
    event_name = os.environ.get("MMD_SPLASH_READY_EVENT", "").strip()
    if not event_name or sys.platform != "win32":
        return False
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        EVENT_MODIFY_STATE = 0x0002
        handle = kernel32.OpenEventW(EVENT_MODIFY_STATE, False, event_name)
        if not handle:
            return False
        try:
            kernel32.SetEvent(handle)
        finally:
            kernel32.CloseHandle(handle)
        return True
    except Exception:
        return False


def _find_app_icon() -> Optional[Path]:
    candidates = [
        get_app_dir() / "assets" / "app_icon.ico",
        Path(__file__).resolve().parent.parent.parent / "assets" / "app_icon.ico",
        Path(sys.executable).parent / "assets" / "app_icon.ico",
        Path(sys.executable).parent / "_internal" / "assets" / "app_icon.ico",
    ]
    for c in candidates:
        if c.exists():
            return c
    return None


class StartupSplashScreen(QWidget):
    """Frameless Material 3 animated splash card shown until all MainWindow components load."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.SplashScreen
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(440, 230)

        self._phase = 0.0
        self._progress = 10
        self._status_text = "正在載入應用程式元件..."
        self._fade_anim: Optional[QPropertyAnimation] = None

        tokens = ThemeManager().tokens()
        self._bg_color = QColor(tokens["bg_card"])
        self._border_color = QColor(tokens["border"])
        self._text_color = QColor(tokens["text_primary"])
        self._muted_color = QColor(tokens["text_secondary"])
        self._track_color = QColor(tokens["accent_soft"])
        self._accent_color = QColor(tokens["accent_title"] if tokens["mode"] == "dark" else tokens["accent"])
        self._fill_color = QColor(tokens["accent"])

        icon_path = _find_app_icon()
        self._icon_pixmap = QIcon(str(icon_path)).pixmap(44, 44) if icon_path else None

        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._on_tick)
        self._timer.start()

        self._center_on_screen()

    def _center_on_screen(self):
        app = QApplication.instance()
        if not app:
            return
        screen = app.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            self.move(
                geo.x() + (geo.width() - self.width()) // 2,
                geo.y() + (geo.height() - self.height()) // 2,
            )

    def _on_tick(self):
        self._phase = (self._phase + 0.06) % (math.pi * 200.0)
        self.update()

    def set_progress(self, percent: int, status_text: str = ""):
        self._progress = max(-1, min(100, int(percent)))
        if status_text:
            self._status_text = status_text
        self.update()
        app = QApplication.instance()
        if app:
            app.processEvents()

    def finish_with_fade(self, target_window: Optional[QWidget] = None):
        self.set_progress(100, "載入完成")
        if self._fade_anim is not None:
            return

        anim = QPropertyAnimation(self, b"windowOpacity", self)
        anim.setDuration(220)
        anim.setStartValue(1.0)
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        def _done():
            self._timer.stop()
            self.close()
            self.deleteLater()

        anim.finished.connect(_done)
        self._fade_anim = anim
        anim.start()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        rect = QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0)
        card_path = QPainterPath()
        card_path.addRoundedRect(rect, 24.0, 24.0)

        painter.fillPath(card_path, self._bg_color)
        painter.setPen(QPen(self._border_color, 1.2))
        painter.drawPath(card_path)

        cx = self.width() / 2.0
        cy = 70.0

        # Breathing tonal halo
        pulse = 0.5 + 0.5 * math.sin(self._phase * 1.3)
        halo_r = 34.0 + pulse * 5.0
        halo_color = QColor(self._accent_color)
        halo_color.setAlpha(34 + int(pulse * 18))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(halo_color)
        painter.drawEllipse(QRectF(cx - halo_r, cy - halo_r, halo_r * 2.0, halo_r * 2.0))

        # Rotating M3 progress arc
        arc_r = 33.0
        start_deg = (self._phase * 95.0) % 360.0
        sweep_deg = 85.0 + 45.0 * (0.5 + 0.5 * math.sin(self._phase * 1.1))
        arc_pen = QPen(self._accent_color, 3.0)
        arc_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(arc_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawArc(
            QRectF(cx - arc_r, cy - arc_r, arc_r * 2.0, arc_r * 2.0),
            int(-start_deg * 16),
            int(-sweep_deg * 16),
        )

        # App icon
        if self._icon_pixmap and not self._icon_pixmap.isNull():
            painter.drawPixmap(int(cx - 22), int(cy - 22), 44, 44, self._icon_pixmap)

        # Title
        body_font = get_body_font_family()
        painter.setPen(self._text_color)
        painter.setFont(QFont(body_font, 13, QFont.Weight.Bold))
        painter.drawText(
            QRectF(24, 118, self.width() - 48, 28),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            "MMD Audio Downloader",
        )

        # Status text
        painter.setPen(self._muted_color)
        painter.setFont(QFont(body_font, 9, QFont.Weight.Normal))
        painter.drawText(
            QRectF(24, 148, self.width() - 48, 22),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            self._status_text,
        )

        # M3 pill progress track
        track_rect = QRectF(52.0, 184.0, self.width() - 104.0, 7.0)
        track_path = QPainterPath()
        track_path.addRoundedRect(track_rect, 3.5, 3.5)
        painter.fillPath(track_path, self._track_color)

        if self._progress >= 0:
            ratio = max(0.0, min(1.0, self._progress / 100.0))
            fill_w = max(7.0, track_rect.width() * ratio)
            fill_rect = QRectF(track_rect.x(), track_rect.y(), fill_w, track_rect.height())
            fill_path = QPainterPath()
            fill_path.addRoundedRect(fill_rect, 3.5, 3.5)
            painter.fillPath(fill_path, self._fill_color)
        else:
            seg_w = track_rect.width() * 0.34
            cycle = (self._phase * 0.42) % 1.0
            x = track_rect.x() + (track_rect.width() + seg_w) * cycle - seg_w
            left = max(track_rect.x(), x)
            right = min(track_rect.right(), x + seg_w)
            if right > left:
                fill_rect = QRectF(left, track_rect.y(), right - left, track_rect.height())
                fill_path = QPainterPath()
                fill_path.addRoundedRect(fill_rect, 3.5, 3.5)
                painter.fillPath(fill_path, self._fill_color)
