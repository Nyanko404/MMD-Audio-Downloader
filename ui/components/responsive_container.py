"""
Responsive 16:9 widescreen container for MMD Audio Downloader views.
Centers content with a density-scaled max-width on 1080p, 2K, and 4K displays
while preserving compact margins on smaller windows.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ui.theme import ThemeManager


class CenteredPageContainer(QWidget):
    """Scroll-content wrapper that centers children within scaled max_width."""

    def __init__(
        self,
        max_width: int = 1080,
        h_margin: int = 32,
        v_margin_top: int = 24,
        v_margin_bottom: int = 28,
        spacing: int = 16,
        parent=None,
    ):
        super().__init__(parent)
        self._max_width = max_width
        self._h_margin = h_margin
        self._v_top = v_margin_top
        self._v_bottom = v_margin_bottom

        self.content_layout = QVBoxLayout(self)
        self.content_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.content_layout.setSpacing(spacing)
        self._apply_margins(self.width())
        ThemeManager().theme_changed.connect(self._on_theme_changed)

    def _on_theme_changed(self, *_args):
        try:
            self._apply_margins(self.width())
        except RuntimeError:
            pass

    def _apply_margins(self, width: int):
        s = ThemeManager().ui_scale
        scaled_max = int(round(self._max_width * s))
        side = max(self._h_margin, (width - scaled_max) // 2)
        self.content_layout.setContentsMargins(side, self._v_top, side, self._v_bottom)

    def effective_content_width(self) -> int:
        s = ThemeManager().ui_scale
        scaled_max = int(round(self._max_width * s))
        side = max(self._h_margin, (self.width() - scaled_max) // 2)
        return max(0, self.width() - 2 * side)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._apply_margins(self.width())
