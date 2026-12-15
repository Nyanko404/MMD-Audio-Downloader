"""
Material 3 adaptive page scaffolding for MMD Audio Downloader views.

- CenteredPageContainer: scroll-content root.  Margins follow the M3 window size class
  (compact 16 / medium 24 / expanded 24 / large+ 32 dp).  There is no fixed 1050 px cap any more;
  content only stops growing at 1520 dp (large) / 1760 dp (extra-large), and the surplus is
  split evenly onto both sides.
- SplitBody: two-pane canonical layout (list-detail / supporting-pane).  Below `min_wide` dp it
  collapses to a single column, above it shows `left | right` filling the available height.
- MasonryContainer: N-column card grid (columns follow the available width).
"""

from typing import List, Optional, Tuple

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from ui.m3.tokens import max_content_width, page_margin, pane_gutter, window_size_class


class CenteredPageContainer(QWidget):
    """Scroll-content wrapper with M3 size-class driven margins and unlimited-width content."""

    sizeClassChanged = Signal(str)

    def __init__(
        self,
        max_width: Optional[int] = None,
        h_margin: Optional[int] = None,
        v_margin_top: int = 24,
        v_margin_bottom: int = 32,
        spacing: int = 16,
        parent=None,
    ):
        super().__init__(parent)
        # max_width / h_margin are accepted for backward compatibility; M3 tokens decide instead
        self._v_top = v_margin_top
        self._v_bottom = v_margin_bottom
        self.size_class = window_size_class(self.width() or 1280)

        self.content_layout = QVBoxLayout(self)
        self.content_layout.setSpacing(spacing)
        self.content_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._apply_margins(self.width())

    def side_margin(self, width: int) -> int:
        sc = window_size_class(width)
        side = page_margin(sc)
        cap = max_content_width(sc)
        if cap and width - 2 * side > cap:
            side = (width - cap) // 2
        return side

    def _apply_margins(self, width: int):
        sc = window_size_class(width)
        side = self.side_margin(width)
        self.content_layout.setContentsMargins(side, self._v_top, side, self._v_bottom)
        if sc != self.size_class:
            self.size_class = sc
            self.sizeClassChanged.emit(sc)

    def effective_content_width(self) -> int:
        side = self.side_margin(self.width())
        return max(0, self.width() - 2 * side)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._apply_margins(self.width())


class SplitBody(QWidget):
    """Two-pane body.  Wide: left | right (stretch ratio).  Narrow: stacked, left first."""

    def __init__(self, ratio: Tuple[int, int] = (1, 1), min_wide: int = 840, parent=None):
        super().__init__(parent)
        self._ratio = ratio
        self._min_wide = min_wide
        self._wide: Optional[bool] = None

        self.left = QWidget(self)
        self.right = QWidget(self)
        self.left_layout = QVBoxLayout(self.left)
        self.right_layout = QVBoxLayout(self.right)
        for lay in (self.left_layout, self.right_layout):
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(16)
            lay.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.left.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.right.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._relayout(False)

    def set_ratio(self, left: int, right: int):
        self._ratio = (left, right)
        self._relayout(bool(self._wide), force=True)

    def is_wide(self) -> bool:
        return bool(self._wide)

    def _relayout(self, wide: bool, force: bool = False):
        if self._wide == wide and not force:
            return
        self._wide = wide
        while self._grid.count():
            self._grid.takeAt(0)
        for c in range(2):
            self._grid.setColumnStretch(c, 0)
        for r in range(2):
            self._grid.setRowStretch(r, 0)
        self._grid.setSpacing(pane_gutter("large" if wide else "compact") + (8 if wide else 0))
        if wide:
            self._grid.addWidget(self.left, 0, 0)
            self._grid.addWidget(self.right, 0, 1)
            self._grid.setColumnStretch(0, self._ratio[0])
            self._grid.setColumnStretch(1, self._ratio[1])
            self._grid.setRowStretch(0, 1)
            self.right_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        else:
            self._grid.addWidget(self.left, 0, 0)
            self._grid.addWidget(self.right, 1, 0)
            self._grid.setColumnStretch(0, 1)
        self.left.setVisible(True)
        self.right.setVisible(True)
        self.updateGeometry()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._relayout(self.width() >= self._min_wide)


class MasonryContainer(QWidget):
    """Distributes cards over N columns (greedy, shortest column first)."""

    def __init__(self, min_col_width: int = 460, max_cols: int = 3, spacing: int = 16, parent=None):
        super().__init__(parent)
        self._min_col = min_col_width
        self._max_cols = max_cols
        self._spacing = spacing
        self._items: List[QWidget] = []
        self._cols = 0
        self._hbox = QHBoxLayout(self)
        self._hbox.setContentsMargins(0, 0, 0, 0)
        self._hbox.setSpacing(spacing)
        self._col_layouts: List[QVBoxLayout] = []
        self._rebuild(1)

    def add_widget(self, w: QWidget):
        self._items.append(w)
        self._rebuild(max(1, self._cols), force=True)

    def columns(self) -> int:
        return self._cols

    def _rebuild(self, cols: int, force: bool = False):
        if cols == self._cols and not force:
            return
        self._cols = cols
        for lay in self._col_layouts:
            while lay.count():
                lay.takeAt(0)
        while self._hbox.count():
            self._hbox.takeAt(0)
        for lay in self._col_layouts:
            lay.setParent(None)
            lay.deleteLater()
        self._col_layouts = []
        for _ in range(cols):
            lay = QVBoxLayout()
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(self._spacing)
            self._col_layouts.append(lay)
            self._hbox.addLayout(lay, 1)
        heights = [0] * cols
        for w in self._items:
            i = heights.index(min(heights))
            self._col_layouts[i].addWidget(w)
            heights[i] += max(w.sizeHint().height(), 1) + self._spacing
        for lay in self._col_layouts:
            lay.addStretch(1)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        w = self.width()
        cols = max(1, min(self._max_cols, (w + self._spacing) // (self._min_col + self._spacing)))
        if cols != self._cols:
            self._rebuild(cols)
