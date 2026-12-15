"""
Animated Stacked Widget for MMD Audio Downloader.
Implements Material Design 3 Shared-Axis Y + Fade transitions without leaving
stale QGraphicsOpacityEffect or offset artifacts.
"""

from PySide6.QtCore import QEasingCurve, QParallelAnimationGroup, QPoint, QPropertyAnimation
from PySide6.QtWidgets import QGraphicsOpacityEffect, QStackedWidget, QWidget


class AnimatedStackedWidget(QStackedWidget):
    """QStackedWidget subclass featuring Material 3 Shared-Axis Y + Fade view transitions."""

    def __init__(self, parent=None, duration: int = 260):
        super().__init__(parent)
        self.duration = duration
        self._current_anim: QParallelAnimationGroup = None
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
                self._anim_target.move(0, 0)
            except RuntimeError:
                pass
            self._anim_target = None

        for i in range(self.count()):
            w = self.widget(i)
            if w:
                if w.graphicsEffect() is not None:
                    w.setGraphicsEffect(None)
                if w.pos() != QPoint(0, 0):
                    w.move(0, 0)

    def set_current_index_animated(self, index: int):
        if index < 0 or index >= self.count():
            return

        prev_index = self.currentIndex()
        self._clear_all_effects()

        if index == prev_index:
            return

        target_widget = self.widget(index)
        self.setCurrentIndex(index)

        if not target_widget or not self.isVisible() or self.duration <= 0:
            return

        direction = 1 if index > prev_index else -1

        effect = QGraphicsOpacityEffect(target_widget)
        effect.setOpacity(0.0)
        target_widget.setGraphicsEffect(effect)
        target_widget.move(0, 22 * direction)
        self._anim_target = target_widget

        group = QParallelAnimationGroup(self)

        fade_anim = QPropertyAnimation(effect, b"opacity", group)
        fade_anim.setDuration(self.duration)
        fade_anim.setStartValue(0.0)
        fade_anim.setEndValue(1.0)
        fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        spring_curve = QEasingCurve(QEasingCurve.Type.OutBack)
        spring_curve.setOvershoot(0.55)
        slide_anim = QPropertyAnimation(target_widget, b"pos", group)
        slide_anim.setDuration(self.duration)
        slide_anim.setStartValue(QPoint(0, 22 * direction))
        slide_anim.setEndValue(QPoint(0, 0))
        slide_anim.setEasingCurve(spring_curve)

        group.addAnimation(fade_anim)
        group.addAnimation(slide_anim)
        group.finished.connect(lambda w=target_widget: self._on_anim_finished(w))
        self._current_anim = group
        group.start()

    def _on_anim_finished(self, widget: QWidget):
        try:
            if widget:
                if widget.graphicsEffect() is not None:
                    widget.setGraphicsEffect(None)
                widget.move(0, 0)
        except RuntimeError:
            pass
        if self._anim_target is widget:
            self._anim_target = None
        self._current_anim = None
