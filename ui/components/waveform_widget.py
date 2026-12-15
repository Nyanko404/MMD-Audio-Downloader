"""
Theme-aware Interactive Waveform Widget for MMD Audio Downloader.
Displays audio peak bars, playback scrubber, and trim regions in warm editorial palette.
"""

from typing import List, Optional
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QMouseEvent, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from ui.theme import ThemeManager, hex_to_rgb


class WaveformWidget(QWidget):
    """Interactive audio waveform viewer and scrubber."""

    seek_requested = Signal(float)
    trim_start_changed = Signal(float)
    trim_end_changed = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.peaks: List[float] = []
        self.playback_pos: float = 0.0
        self.trim_start: Optional[float] = None
        self.trim_end: Optional[float] = None
        self.total_duration: float = 0.0

        self.setMinimumHeight(64)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        ThemeManager().theme_changed.connect(self._on_theme_changed)

    def _on_theme_changed(self, *_):
        self.update()

    def set_peaks(self, peaks: List[float], duration: float = 0.0) -> None:
        self.peaks = peaks
        self.total_duration = duration
        self.playback_pos = 0.0
        self.update()

    def set_playback_pos(self, pos: float) -> None:
        self.playback_pos = max(0.0, min(1.0, pos))
        self.update()

    def set_trim_range(self, start: Optional[float], end: Optional[float]) -> None:
        self.trim_start = start
        self.trim_end = end
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.width() > 0:
            norm_x = max(0.0, min(1.0, event.position().x() / self.width()))
            self.seek_requested.emit(norm_x)
            self.playback_pos = norm_x
            self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if event.buttons() & Qt.MouseButton.LeftButton and self.width() > 0:
            norm_x = max(0.0, min(1.0, event.position().x() / self.width()))
            self.seek_requested.emit(norm_x)
            self.playback_pos = norm_x
            self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        t = ThemeManager().tokens()
        dark = ThemeManager().is_dark()
        r, g, b = hex_to_rgb(t["accent"])

        w = self.width()
        h = self.height()
        mid_y = h / 2.0

        # Rounded container background
        bg_path = QPainterPath()
        bg_path.addRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), 5, 5)
        painter.fillPath(bg_path, QColor(t["bg_card_alt"]))
        painter.setPen(QPen(QColor(t["border"]), 1))
        painter.drawPath(bg_path)

        # Clip content inside rounded rect
        painter.setClipPath(bg_path)

        # Trim shaded regions
        shade = QColor(0, 0, 0, 95) if dark else QColor(38, 37, 36, 40)
        if self.trim_start is not None and self.trim_start > 0:
            painter.fillRect(QRectF(0, 0, self.trim_start * w, h), shade)
        if self.trim_end is not None and self.trim_end < 1.0:
            right_x = self.trim_end * w
            painter.fillRect(QRectF(right_x, 0, w - right_x, h), shade)

        # Empty placeholder
        if not self.peaks:
            painter.setPen(QPen(QColor(t["border_strong"]), 1, Qt.PenStyle.DashLine))
            painter.drawLine(16, int(mid_y), max(16, w - 16), int(mid_y))
            painter.setPen(QColor(t["text_muted"]))
            painter.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, "載入或完成轉檔後將在此顯示波形預覽")
            painter.end()
            return

        num_bars = len(self.peaks)
        bar_w = max(1.6, (w / float(num_bars)) - 1.2)
        played_x = self.playback_pos * w

        played_color = QColor(t["accent_title"] if dark else t["accent"])
        unplayed_color = QColor(t["border_strong"])

        for i, val in enumerate(self.peaks):
            x = (i / float(num_bars)) * w
            bar_h = max(3.0, val * (h - 14))
            top_y = mid_y - (bar_h / 2.0)
            color = played_color if x <= played_x else unplayed_color
            painter.fillRect(QRectF(x, top_y, bar_w, bar_h), color)

        # Scrubber line
        scrubber_col = QColor(t["text_primary"])
        painter.setPen(QPen(scrubber_col, 1.8))
        painter.drawLine(int(played_x), 2, int(played_x), h - 2)

        # Scrubber handle dot
        painter.setBrush(QBrush(QColor(r, g, b)))
        painter.setPen(QPen(QColor(t["bg_card"]), 1.8))
        painter.drawEllipse(QPointF(played_x, mid_y), 5.0, 5.0)
        painter.end()
