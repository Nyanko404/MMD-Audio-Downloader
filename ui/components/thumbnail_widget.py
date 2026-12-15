"""
Thread-safe, Cached Video Thumbnail Widget for MMD Audio Downloader.
Displays media thumbnails with crisp corners, aspect-ratio preservation,
duration overlay badge, loading state, and theme-aware vector icons.
"""

from typing import Dict, Optional
from PySide6.QtCore import QRectF, Qt, QThread, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from core.i18n import I18nManager, tr
from ui.m3.widgets import M3Button
from ui.icons import render_svg_pixmap
from ui.theme import ThemeManager, get_display_font_family


class ThumbnailFetchWorker(QThread):
    """Background worker to download thumbnail image bytes safely without blocking GUI."""

    success = Signal(QImage, str)
    failed = Signal(str, str)

    def __init__(self, url: str):
        super().__init__()
        self.url = url
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def run(self):
        if not self.url or self._is_cancelled:
            return

        try:
            import requests

            headers = {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0.0.0 Safari/537.36"
                ),
                "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
                "Referer": "https://www.youtube.com/",
            }

            resp = requests.get(self.url, headers=headers, timeout=10)
            if self._is_cancelled:
                return

            if resp.status_code == 200 and resp.content:
                img = QImage()
                if img.loadFromData(resp.content):
                    self.success.emit(img, self.url)
                    return
                self.failed.emit("無法解碼圖片資料", self.url)
            else:
                self.failed.emit(f"HTTP 回應碼: {resp.status_code}", self.url)

        except Exception as e:
            if not self._is_cancelled:
                self.failed.emit(str(e), self.url)


class ThumbnailWidget(QFrame):
    """Visual widget displaying video thumbnail with clean corners and loading states."""

    _cache: Dict[str, QPixmap] = {}

    def __init__(self, width: int = 192, height: int = 108, parent=None):
        super().__init__(parent)
        self.setFixedSize(width, height)
        self.target_w = width
        self.target_h = height
        self._current_url: str = ""
        self._worker: Optional[ThumbnailFetchWorker] = None
        self._pixmap: Optional[QPixmap] = None
        self.duration_text: str = ""
        self._state = "placeholder"

        self._setup_ui()
        ThemeManager().theme_changed.connect(self._on_theme_changed)
        I18nManager().language_changed.connect(self._on_language_changed)
        self.show_placeholder()

    def _setup_ui(self):
        self.setObjectName("thumbnail_frame")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.status_icon = QLabel()
        self.status_icon.setFixedSize(28, 28)
        self.status_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.status_text = QLabel(tr("dl.thumb_wait"))
        self.status_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_text.setWordWrap(True)

        self.retry_btn = M3Button(tr("common.retry"))
        self.retry_btn.setMaximumWidth(84)
        self.retry_btn.setFixedHeight(26)
        self.retry_btn.setVisible(False)
        self.retry_btn.clicked.connect(self._retry_load)

        layout.addWidget(self.status_icon, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.status_text)
        layout.addWidget(self.retry_btn, 0, Qt.AlignmentFlag.AlignCenter)

    def _on_theme_changed(self, _mode: str, _accent: str):
        self._apply_theme()

    def _apply_theme(self):
        t = ThemeManager().tokens()
        icon_name = "refresh" if self._state == "loading" else "film"
        self.status_icon.setPixmap(render_svg_pixmap(icon_name, t["text_muted"], 24))
        self.status_icon.setStyleSheet("background: transparent;")
        self.status_text.setStyleSheet(f"color: {t['text_muted']}; font-size: 12px; background: transparent;")

    def load_url(self, url: str):
        if not url:
            self.show_placeholder()
            return

        self._current_url = url
        if url in self._cache:
            self._pixmap = self._cache[url]
            self._apply_pixmap()
            return

        self._pixmap = None
        self._state = "loading"
        self.status_icon.setVisible(True)
        self.status_text.setVisible(True)
        self.status_text.setText(tr("dl.thumb_loading"))
        self.retry_btn.setVisible(False)
        self._apply_theme()
        self.update()

        if self._worker and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(100)

        self._worker = ThumbnailFetchWorker(url)
        self._worker.success.connect(self._on_fetch_success)
        self._worker.failed.connect(self._on_fetch_failed)
        self._worker.start()

    def show_placeholder(self):
        self._current_url = ""
        self._pixmap = None
        self._state = "placeholder"
        if self._worker and self._worker.isRunning():
            self._worker.cancel()
        self.status_icon.setVisible(True)
        self.status_text.setVisible(True)
        self.status_text.setText(tr("dl.thumb_wait"))
        self.retry_btn.setVisible(False)
        self._apply_theme()
        self.update()

    def set_duration(self, duration_str: str):
        self.duration_text = duration_str or ""
        self.update()

    def set_pixmap(self, pixmap: QPixmap):
        scaled_pix = pixmap.scaled(
            self.target_w,
            self.target_h,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        crop_x = max(0, (scaled_pix.width() - self.target_w) // 2)
        crop_y = max(0, (scaled_pix.height() - self.target_h) // 2)
        cropped_pix = scaled_pix.copy(crop_x, crop_y, self.target_w, self.target_h)
        self._pixmap = self._create_rounded_pixmap(cropped_pix, radius=5)
        self._apply_pixmap()

    def clear(self):
        self.duration_text = ""
        self.show_placeholder()

    def _on_fetch_success(self, img: QImage, req_url: str):
        if req_url != self._current_url:
            return

        raw_pix = QPixmap.fromImage(img)
        scaled_pix = raw_pix.scaled(
            self.target_w,
            self.target_h,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        crop_x = max(0, (scaled_pix.width() - self.target_w) // 2)
        crop_y = max(0, (scaled_pix.height() - self.target_h) // 2)
        cropped_pix = scaled_pix.copy(crop_x, crop_y, self.target_w, self.target_h)

        rounded_pix = self._create_rounded_pixmap(cropped_pix, radius=5)
        self._cache[req_url] = rounded_pix
        self._pixmap = rounded_pix
        self._apply_pixmap()

    def _create_rounded_pixmap(self, src: QPixmap, radius: int = 5) -> QPixmap:
        dest = QPixmap(src.size())
        dest.fill(Qt.GlobalColor.transparent)

        painter = QPainter(dest)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(0, 0, src.width(), src.height(), radius, radius)
        painter.setClipPath(path)
        painter.drawPixmap(0, 0, src)
        painter.end()
        return dest

    def _apply_pixmap(self):
        self.status_icon.setVisible(False)
        self.status_text.setVisible(False)
        self.retry_btn.setVisible(False)
        self.update()

    def _on_fetch_failed(self, err: str, req_url: str):
        if req_url != self._current_url:
            return
        self._pixmap = None
        self._state = "failed"
        self.status_icon.setVisible(True)
        self.status_text.setVisible(True)
        self.status_text.setText(tr("dl.thumb_failed"))
        self.retry_btn.setVisible(True)
        self._apply_theme()
        self.update()

    def _on_language_changed(self, _lang: str):
        self.retry_btn.setText(tr("common.retry"))
        if self._state == "placeholder":
            self.status_text.setText(tr("dl.thumb_wait"))
        elif self._state == "loading":
            self.status_text.setText(tr("dl.thumb_loading"))
        elif self._state == "failed":
            self.status_text.setText(tr("dl.thumb_failed"))

    def _retry_load(self):
        if self._current_url:
            self.load_url(self._current_url)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._pixmap:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.drawPixmap(0, 0, self._pixmap)

            if self.duration_text:
                font = painter.font()
                font.setFamily(get_display_font_family())
                font.setPointSize(10)
                font.setBold(True)
                painter.setFont(font)

                metrics = painter.fontMetrics()
                text_w = metrics.horizontalAdvance(self.duration_text)
                text_h = metrics.height()

                badge_w = text_w + 14
                badge_h = text_h + 4
                badge_x = self.width() - badge_w - 6
                badge_y = self.height() - badge_h - 6

                badge_rect = QRectF(badge_x, badge_y, badge_w, badge_h)
                badge_path = QPainterPath()
                badge_path.addRoundedRect(badge_rect, 3, 3)
                painter.fillPath(badge_path, QColor(24, 23, 22, 215))

                painter.setPen(QColor("#F5F1EC"))
                painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, self.duration_text)
            painter.end()
