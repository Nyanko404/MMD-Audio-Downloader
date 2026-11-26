"""
Animated Stacked Widget for MMD Audio Downloader.
Provides clean view switching without leaving stale QGraphicsOpacityEffect artifacts
or semi-transparent clipped widgets.
"""

from PySide6.QtCore import QEasingCurve, QPropertyAnimation
from PySide6.QtWidgets import QGraphicsOpacityEffect, QStackedWidget, QWidget


class AnimatedStackedWidget(QStackedWidget):
    """QStackedWidget subclass featuring safe, artifact-free view transitions."""

    def __init__(self, parent=None, duration: int = 120):
        super().__init__(parent)
        self.duration = duration
        self._current_anim: QPropertyAnimation = None
        self._anim_target: QWidget = None

    def _clear_all_effects(self):
        if self._current_anim is not None:
            try:
                self._current_anim.stop()
            except RuntimeError:
                pass
            self._current_anim = None

        if self._anim_target is not None:
            try:
                if self._anim_target.graphicsEffect() is not None:
                    self._anim_target.setGraphicsEffect(None)
            except RuntimeError:
                pass
            self._anim_target = None

        for i in range(self.count()):
            w = self.widget(i)
            if w and w.graphicsEffect() is not None:
                w.setGraphicsEffect(None)

    def set_current_index_animated(self, index: int):
        if index < 0 or index >= self.count():
            return

        # Always clear any leftover opacity effects from prior transitions
        self._clear_all_effects()

        if index == self.currentIndex():
            return

        target_widget = self.widget(index)
        self.setCurrentIndex(index)

        # Only animate when visible; avoids stale opacity when switched off-screen/rapidly
        if not target_widget or not self.isVisible() or self.duration <= 0:
            return

        effect = QGraphicsOpacityEffect(target_widget)
        effect.setOpacity(0.82)
        target_widget.setGraphicsEffect(effect)
        self._anim_target = target_widget

        anim = QPropertyAnimation(effect, b"opacity", self)
        anim.setDuration(self.duration)
        anim.setStartValue(0.82)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.finished.connect(lambda w=target_widget: self._on_anim_finished(w))
        self._current_anim = anim
        anim.start()

    def _on_anim_finished(self, widget: QWidget):
        try:
            if widget and widget.graphicsEffect() is not None:
                widget.setGraphicsEffect(None)
        except RuntimeError:
            pass
        if self._anim_target is widget:
            self._anim_target = None
        self._current_anim = None
