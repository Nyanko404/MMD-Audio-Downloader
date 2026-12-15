"""
Material 3 Expressive motion physics.

Real damped-spring simulation (mass = 1, damping *ratio* and stiffness exactly as in
the M3E motion tokens).  A single shared 60 Hz QTimer steps every active spring with
sub-stepping, so animations never block the UI thread, can be retargeted mid-flight
with velocity preserved, and stop the clock when everything has settled.

Also provides `spring_easing()` -- the closed-form step response wrapped as a custom
QEasingCurve -- for use with QPropertyAnimation / QVariantAnimation.
"""

from __future__ import annotations

import math
from typing import Callable, List, NamedTuple, Optional

from PySide6.QtCore import QElapsedTimer, QEasingCurve, QObject, Qt, QTimer, Signal


class SpringSpec(NamedTuple):
    damping: float    # damping ratio (zeta)
    stiffness: float  # k (mass = 1)


class Motion:
    """M3 Expressive spring motion tokens."""

    # spatial (position / size / shape) -- standard
    SPATIAL_FAST = SpringSpec(0.9, 1400.0)
    SPATIAL_DEFAULT = SpringSpec(0.9, 700.0)
    SPATIAL_SLOW = SpringSpec(0.9, 300.0)
    # spatial -- expressive
    SPATIAL_EXPRESSIVE_FAST = SpringSpec(0.6, 800.0)
    SPATIAL_EXPRESSIVE_DEFAULT = SpringSpec(0.8, 380.0)
    SPATIAL_EXPRESSIVE_SLOW = SpringSpec(0.8, 200.0)
    # effects (color / opacity) -- never overshoot
    EFFECTS_FAST = SpringSpec(1.0, 3800.0)
    EFFECTS_DEFAULT = SpringSpec(1.0, 1600.0)
    EFFECTS_SLOW = SpringSpec(1.0, 800.0)


def spring_response(spec: SpringSpec, t: float) -> float:
    """Closed-form unit-step response x(t) of a spring from 0 toward 1 (v0 = 0)."""
    z, k = spec.damping, spec.stiffness
    w0 = math.sqrt(k)
    if t <= 0:
        return 0.0
    if z < 1.0:
        wd = w0 * math.sqrt(1.0 - z * z)
        e = math.exp(-z * w0 * t)
        return 1.0 - e * (math.cos(wd * t) + (z * w0 / wd) * math.sin(wd * t))
    if z == 1.0:
        return 1.0 - math.exp(-w0 * t) * (1.0 + w0 * t)
    s = w0 * math.sqrt(z * z - 1.0)
    a, b = z * w0 - s, z * w0 + s
    return 1.0 - (b * math.exp(-a * t) - a * math.exp(-b * t)) / (b - a)


def settle_time(spec: SpringSpec, eps: float = 0.002, limit: float = 2.5) -> float:
    """Seconds until the response stays within eps of the target."""
    t, dt, last_out = 0.0, 0.004, 0.0
    while t < limit:
        if abs(spring_response(spec, t) - 1.0) > eps:
            last_out = t
        t += dt
    return min(limit, last_out + dt)


_EASING_CACHE: dict = {}


def spring_easing(spec: SpringSpec) -> QEasingCurve:
    """QEasingCurve following the spring step response (duration: settle_time(spec))."""
    dur = settle_time(spec)

    def fn(p: float, _spec=spec, _dur=dur) -> float:
        if p >= 1.0:
            return 1.0
        return spring_response(_spec, p * _dur)

    curve = QEasingCurve(QEasingCurve.Type.Custom)
    curve.setCustomType(fn)
    _EASING_CACHE[spec] = fn  # keep python callable alive
    return curve


def spring_duration_ms(spec: SpringSpec) -> int:
    return int(round(settle_time(spec) * 1000))


class _SpringClock(QObject):
    """Shared frame clock; only runs while at least one spring is active."""

    _inst: Optional["_SpringClock"] = None

    @classmethod
    def instance(cls) -> "_SpringClock":
        if cls._inst is None:
            cls._inst = _SpringClock()
        return cls._inst

    def __init__(self):
        super().__init__()
        self._springs: List["SpringValue"] = []
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(15)
        self._timer.timeout.connect(self._tick)
        self._clock = QElapsedTimer()

    def add(self, sv: "SpringValue"):
        if sv not in self._springs:
            self._springs.append(sv)
        if not self._timer.isActive():
            self._clock.start()
            self._timer.start()

    def remove(self, sv: "SpringValue"):
        if sv in self._springs:
            self._springs.remove(sv)
        if not self._springs:
            self._timer.stop()

    def _tick(self):
        dt = self._clock.restart() / 1000.0
        dt = max(0.0, min(dt, 0.05))
        for sv in list(self._springs):
            sv._advance(dt)
        if not self._springs:
            self._timer.stop()


class SpringValue(QObject):
    """An animated float driven by a damped spring toward `target`."""

    valueChanged = Signal(float)
    settled = Signal()

    def __init__(self, value: float = 0.0, spec: SpringSpec = Motion.SPATIAL_DEFAULT, parent=None):
        super().__init__(parent)
        self._x = float(value)
        self._v = 0.0
        self._target = float(value)
        self.spec = spec
        self._active = False

    # -- api
    def value(self) -> float:
        return self._x

    def target(self) -> float:
        return self._target

    def is_active(self) -> bool:
        return self._active

    def set_spec(self, spec: SpringSpec):
        self.spec = spec

    def set_target(self, target: float, spec: Optional[SpringSpec] = None):
        if spec is not None:
            self.spec = spec
        self._target = float(target)
        if abs(self._target - self._x) < 1e-4 and abs(self._v) < 1e-3:
            self.snap(self._target)
            return
        if not self._active:
            self._active = True
            _SpringClock.instance().add(self)

    def snap(self, value: float):
        self._x = self._target = float(value)
        self._v = 0.0
        if self._active:
            self._active = False
            _SpringClock.instance().remove(self)
        self.valueChanged.emit(self._x)

    # -- physics (semi-implicit Euler with sub-stepping; stable for k up to ~4000)
    def _advance(self, dt: float):
        z, k = self.spec.damping, self.spec.stiffness
        c = 2.0 * z * math.sqrt(k)
        n = max(1, int(math.ceil(dt / 0.004)))
        h = dt / n
        for _ in range(n):
            a = -k * (self._x - self._target) - c * self._v
            self._v += a * h
            self._x += self._v * h
        scale = max(1.0, abs(self._target))
        if abs(self._x - self._target) < 0.0015 * scale and abs(self._v) < 0.01 * scale:
            self._x, self._v = self._target, 0.0
            self._active = False
            _SpringClock.instance().remove(self)
            self.valueChanged.emit(self._x)
            self.settled.emit()
            return
        self.valueChanged.emit(self._x)


def animate_spring(
    start: float,
    end: float,
    spec: SpringSpec,
    on_value: Callable[[float], None],
    on_done: Optional[Callable[[], None]] = None,
    parent: Optional[QObject] = None,
) -> SpringValue:
    """One-shot helper: animate start -> end, calling on_value each frame."""
    sv = SpringValue(start, spec, parent)
    sv.valueChanged.connect(on_value)
    if on_done is not None:
        sv.settled.connect(on_done)
    sv.set_target(end)
    return sv
