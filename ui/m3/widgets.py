"""
Material 3 Expressive widgets: button (filled / tonal / outlined / text / toggle / segment) with
spring shape-morph + state layers, navigation-rail item + active indicator, linear progress
indicator (track gap + stop indicator) and a spring height-reveal helper.
"""

from __future__ import annotations

from typing import Dict, Optional, Tuple

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QProgressBar, QPushButton, QSizePolicy, QWidget

from ui.m3.color import hex_to_rgb255
from ui.m3.spring import Motion, SpringValue
from ui.m3.tokens import BUTTON_SIZES, TYPE_SCALE, TYPE_SCALE_EMPHASIZED, State, type_style
from ui.theme import ThemeManager

_WEIGHTS = {
    100: QFont.Weight.Thin, 200: QFont.Weight.ExtraLight, 300: QFont.Weight.Light,
    400: QFont.Weight.Normal, 500: QFont.Weight.Medium, 600: QFont.Weight.DemiBold,
    700: QFont.Weight.Bold, 800: QFont.Weight.ExtraBold, 900: QFont.Weight.Black,
}


def make_font(base: QFont, style_name: str, emphasized: bool = False) -> QFont:
    st = type_style(style_name, emphasized)
    f = QFont(base)
    f.setPixelSize(int(round(st.size)))
    f.setWeight(_WEIGHTS.get(st.weight, QFont.Weight.Normal))
    f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, st.tracking)
    return f


def qcolor(spec: str, alpha: float = 1.0) -> QColor:
    if spec.startswith("rgba"):
        nums = [float(x) for x in spec[spec.index("(") + 1: spec.index(")")].split(",")]
        c = QColor(int(nums[0]), int(nums[1]), int(nums[2]))
        c.setAlphaF(nums[3] * alpha)
        return c
    r, g, b = hex_to_rgb255(spec)
    c = QColor(r, g, b)
    c.setAlphaF(alpha)
    return c


_TINT_CACHE: Dict[Tuple, QPixmap] = {}


def tinted_icon_pixmap(button_icon, size: int, color: QColor, dpr: float) -> QPixmap:
    """Icon pixmap at `size` dp, recoloured to `color` (keeps icons consistent with the
    foreground of whatever container they sit on)."""
    pm = button_icon.pixmap(QSize(size, size), dpr)
    if pm.isNull():
        return pm
    key = (pm.cacheKey(), color.rgba(), size, round(dpr, 2))
    cached = _TINT_CACHE.get(key)
    if cached is not None:
        return cached
    out = QPixmap(pm.size())
    out.setDevicePixelRatio(pm.devicePixelRatio())
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.drawPixmap(0, 0, pm)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    p.fillRect(out.rect(), color)
    p.end()
    if len(_TINT_CACHE) > 600:
        _TINT_CACHE.clear()
    _TINT_CACHE[key] = out
    return out


# --------------------------------------------------------------------------------------
# Buttons
# --------------------------------------------------------------------------------------
_CLASS_MAP = {
    "primary": ("filled", "m"),
    "accent": ("filled", "s"),
    "danger": ("tonal_error", "s"),
    "toggle_btn": ("toggle", "s"),
    "filter_tab": ("segment", "s"),
    "header_btn": ("tonal", "s"),
    "sidebar_toggle": ("text", "s"),
}


class M3Button(QPushButton):
    """M3 Expressive button.

    Variant / size come from the `class` property used throughout the app
    (primary -> filled M, accent -> filled S, danger -> tonal-error, toggle_btn -> toggle,
    filter_tab -> connected segment, default -> tonal S) or explicitly via setVariant/setButtonSize.
    Heights are token-driven (XS 32 / S 40 / M 56 / L 96); setFixedHeight() is intentionally
    mapped onto the token height so legacy call sites cannot create off-spec buttons.
    """

    def __init__(self, text: str = "", parent: Optional[QWidget] = None, variant: Optional[str] = None,
                 size: Optional[str] = None):
        super().__init__(text, parent)
        self._variant_override = variant
        self._size_override = size
        self._variant, self._size = "tonal", "s"
        self._hover = SpringValue(0.0, Motion.EFFECTS_FAST, self)
        self._press = SpringValue(0.0, Motion.EFFECTS_FAST, self)
        self._shape = SpringValue(1.0, Motion.SPATIAL_EXPRESSIVE_FAST, self)  # 1 = full pill
        self._focus_ring = False
        for sv in (self._hover, self._press, self._shape):
            sv.valueChanged.connect(self.update)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._resolve_variant()
        self._apply_height()
        self._shape.snap(self._rest_shape())

    # ---- variant plumbing
    def setProperty(self, name, value):  # noqa: N802 - Qt API
        ok = super().setProperty(name, value)
        if name == "class":
            self._resolve_variant()
            self._apply_height()
            self._shape.snap(self._rest_shape())
            self.updateGeometry()
        return ok

    def setVariant(self, variant: str):  # noqa: N802
        self._variant_override = variant
        self._resolve_variant()
        self.update()

    def setButtonSize(self, size: str):  # noqa: N802
        self._size_override = size
        self._resolve_variant()
        self._apply_height()
        self.updateGeometry()

    def _resolve_variant(self):
        cls = self.property("class")
        v, s = _CLASS_MAP.get(cls, ("tonal", "s"))
        self._variant = self._variant_override or v
        self._size = self._size_override or s

    def _token(self):
        return BUTTON_SIZES[self._size]

    def _apply_height(self):
        h = self._token().height
        QPushButton.setFixedHeight(self, h)

    def setFixedHeight(self, h: int):  # noqa: N802 - token driven
        self._apply_height()

    _min_w = 0

    def setMinimumWidth(self, w: int):  # noqa: N802
        """Requested minimum is honoured, but never below the content size (no clipped labels)."""
        self._min_w = int(w)
        self._sync_min()

    def _sync_min(self):
        QPushButton.setMinimumWidth(self, max(self._min_w, self._content_hint().width()))

    def setText(self, text):  # noqa: N802
        super().setText(text)
        self._sync_min()
        self.updateGeometry()

    def setIcon(self, icon):  # noqa: N802
        super().setIcon(icon)
        self._sync_min()
        self.updateGeometry()

    def setFixedSize(self, *args):  # noqa: N802
        if len(args) == 1:
            w, h = args[0].width(), args[0].height()
        else:
            w, h = args
        hh = self._token().height
        QPushButton.setFixedSize(self, max(int(w), hh) if not self.text() else int(w), hh)

    # ---- geometry
    def _font(self) -> QFont:
        emph = self._variant in ("filled",) and self._size == "m"
        return make_font(self.font(), self._token().font, emph)

    def _icon_px(self) -> int:
        return self._token().icon

    def sizeHint(self):  # noqa: N802
        h = self._content_hint()
        return QSize(max(h.width(), self._min_w), h.height())

    def _content_hint(self):
        tk = self._token()
        fm = QFontMetrics(self._font())
        txt = self.text().strip()
        w = fm.horizontalAdvance(txt) if txt else 0
        has_icon = not self.icon().isNull()
        if has_icon:
            w += tk.icon + (tk.icon_gap if txt else 0)
        pad = tk.h_padding if txt else 0
        if not txt:
            return QSize(tk.height, tk.height)
        return QSize(w + 2 * pad + 2, tk.height)

    def minimumSizeHint(self):  # noqa: N802
        return self.sizeHint()

    # ---- shape / state targets
    def _rest_shape(self) -> float:
        if self._variant == "toggle":
            return 0.0 if self.isChecked() else 1.0
        if self._variant == "segment":
            return 1.0 if self.isChecked() else 0.35
        return 1.0

    def _retarget_shape(self):
        target = 0.0 if self.isDown() else self._rest_shape()
        self._shape.set_target(target)

    def nextCheckState(self):  # noqa: N802
        super().nextCheckState()

    def checkStateSet(self):  # noqa: N802
        super().checkStateSet()
        self._retarget_shape()

    def enterEvent(self, event):  # noqa: N802
        self._hover.set_target(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event):  # noqa: N802
        self._hover.set_target(0.0)
        super().leaveEvent(event)

    def mousePressEvent(self, event):  # noqa: N802
        super().mousePressEvent(event)
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self._press.set_target(1.0)
            self._shape.set_target(0.0, Motion.SPATIAL_EXPRESSIVE_FAST)

    def mouseReleaseEvent(self, event):  # noqa: N802
        super().mouseReleaseEvent(event)
        self._press.set_target(0.0)
        self._shape.set_target(self._rest_shape(), Motion.SPATIAL_EXPRESSIVE_FAST)

    def focusInEvent(self, event):  # noqa: N802
        self._focus_ring = event.reason() in (
            Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason, Qt.FocusReason.ShortcutFocusReason)
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event):  # noqa: N802
        self._focus_ring = False
        super().focusOutEvent(event)
        self.update()

    def changeEvent(self, event):  # noqa: N802
        super().changeEvent(event)
        self.update()

    # ---- painting
    def _palette(self, t: Dict[str, str]):
        """returns (container, content, outline, layer) colors for the active variant/state"""
        v = self._variant
        on = self.isEnabled()
        checked = self.isChecked()
        if v == "filled":
            c, f, o, l = t["primary"], t["onPrimary"], None, t["onPrimary"]
        elif v == "tonal":
            c, f, o, l = t["secondaryContainer"], t["onSecondaryContainer"], None, t["onSecondaryContainer"]
        elif v == "tonal_error":
            c, f, o, l = t["errorContainer"], t["onErrorContainer"], None, t["onErrorContainer"]
        elif v == "outlined":
            c, f, o, l = None, t["onSurfaceVariant"], t["outline"], t["onSurfaceVariant"]
        elif v == "text":
            c, f, o, l = None, t["primary"], None, t["primary"]
        elif v == "toggle":
            if checked:
                c, f, o, l = t["secondaryContainer"], t["onSecondaryContainer"], None, t["onSecondaryContainer"]
            else:
                c, f, o, l = None, t["onSurfaceVariant"], t["outline"], t["onSurfaceVariant"]
        elif v == "segment":
            if checked:
                c, f, o, l = t["secondaryContainer"], t["onSecondaryContainer"], None, t["onSecondaryContainer"]
            else:
                c, f, o, l = t["surfaceContainerHigh"], t["onSurfaceVariant"], None, t["onSurfaceVariant"]
        else:
            c, f, o, l = t["secondaryContainer"], t["onSecondaryContainer"], None, t["onSecondaryContainer"]
        if not on:
            dis_f = qcolor(t["onSurface"], State.DISABLED_CONTENT)
            dis_c = qcolor(t["onSurface"], State.DISABLED_CONTAINER) if c else None
            dis_o = qcolor(t["onSurface"], State.DISABLED_CONTAINER) if o else None
            return dis_c, dis_f, dis_o, None
        return (qcolor(c) if c else None, qcolor(f), qcolor(o) if o else None, qcolor(l))

    def paintEvent(self, event):  # noqa: N802
        t = ThemeManager().tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w, h = self.width(), self.height()
        tk = self._token()
        container, content, outline, layer = self._palette(t)

        # M3E shape morph: radius between "squared" (12/16dp) and full pill
        r_small = 12.0 if self._size in ("xs", "s") else 16.0
        r_pill = h / 2.0
        f = max(0.0, min(1.0, self._shape.value()))
        radius = r_small + (r_pill - r_small) * f
        rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)

        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        if container is not None:
            p.fillPath(path, container)
        if outline is not None:
            pen = QPen(outline, 1.0)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)

        # state layer
        if layer is not None:
            amt = max(State.HOVER * self._hover.value(), State.PRESSED * self._press.value(),
                      State.FOCUS if self.hasFocus() and self._focus_ring else 0.0)
            if amt > 0.002:
                lc = QColor(layer)
                lc.setAlphaF(max(0.0, min(1.0, amt)))
                p.fillPath(path, lc)

        # focus ring (keyboard)
        if self.hasFocus() and self._focus_ring and self.isEnabled():
            ring = QPainterPath()
            ring.addRoundedRect(QRectF(-1.5, -1.5, w + 3.0, h + 3.0), radius + 2, radius + 2)
            p.setPen(QPen(qcolor(t["secondary"]), 2.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(ring)

        # content: [icon][gap][text] centered
        txt = self.text().strip()
        font = self._font()
        fm = QFontMetrics(font)
        has_icon = not self.icon().isNull()
        isz = tk.icon if txt else min(tk.icon, h - 16)
        text_w = fm.horizontalAdvance(txt) if txt else 0
        avail = w - 2 * (tk.h_padding if txt else 0)
        total = text_w + ((isz + (tk.icon_gap if txt else 0)) if has_icon else 0)
        draw_text = txt
        if txt and total > avail > 0:
            text_w = max(0, avail - ((isz + tk.icon_gap) if has_icon else 0))
            draw_text = fm.elidedText(txt, Qt.TextElideMode.ElideRight, text_w)
            total = avail
        x = (w - total) / 2.0
        if has_icon:
            dpr = self.devicePixelRatioF()
            pm = tinted_icon_pixmap(self.icon(), isz, content, dpr)
            if not pm.isNull():
                p.drawPixmap(QPointF(x, (h - isz) / 2.0), pm)
            x += isz + (tk.icon_gap if txt else 0)
        if draw_text:
            p.setFont(font)
            p.setPen(content)
            p.drawText(QRectF(x, 0, text_w + 2, h), int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
                       draw_text)
        p.end()


# --------------------------------------------------------------------------------------
# Navigation rail
# --------------------------------------------------------------------------------------
class NavIndicator(QWidget):
    """Active indicator pill (secondaryContainer) that springs between rail destinations."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._x = SpringValue(0, Motion.SPATIAL_EXPRESSIVE_FAST, self)
        self._y = SpringValue(0, Motion.SPATIAL_EXPRESSIVE_DEFAULT, self)
        self._w = SpringValue(56, Motion.SPATIAL_FAST, self)
        self._h = SpringValue(32, Motion.SPATIAL_FAST, self)
        for sv in (self._x, self._y, self._w, self._h):
            sv.valueChanged.connect(self._apply_geometry)
        self._ready = False

    def _apply_geometry(self, *_):
        self.setGeometry(int(round(self._x.value())), int(round(self._y.value())),
                         max(1, int(round(self._w.value()))), max(1, int(round(self._h.value()))))

    def move_to(self, rect, animate: bool = True):
        if not animate or not self._ready:
            for sv, v in ((self._x, rect.x()), (self._y, rect.y()), (self._w, rect.width()), (self._h, rect.height())):
                sv.snap(v)
            self._ready = True
            self.show()
            self._apply_geometry()
            return
        self._x.set_target(rect.x())
        self._y.set_target(rect.y())
        self._w.set_target(rect.width())
        self._h.set_target(rect.height())

    def paintEvent(self, event):  # noqa: N802
        t = ThemeManager().tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = min(self.width(), self.height()) / 2.0
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, self.width(), self.height()), r, r)
        p.fillPath(path, qcolor(t["secondaryContainer"]))
        p.end()


class M3NavItem(QPushButton):
    """Navigation-rail destination.  Collapsed = icon over label (rail), expanded = icon + label."""

    EXPANDED_H = 56
    COLLAPSED_H = 68

    def __init__(self, text: str = "", parent: Optional[QWidget] = None):
        super().__init__(text, parent)
        self._collapsed = False
        self._hover = SpringValue(0.0, Motion.EFFECTS_FAST, self)
        self._hover.valueChanged.connect(self.update)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setCheckable(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFixedHeight(self.EXPANDED_H)
        self._icon_name = ""
        self.label = text

    def set_label(self, text: str):
        self.label = text
        self.setText(text)

    def set_collapsed(self, collapsed: bool):
        self._collapsed = collapsed
        self.setFixedHeight(self.COLLAPSED_H if collapsed else self.EXPANDED_H)
        self.update()

    def indicator_rect(self):
        """Indicator geometry in the *parent's* coordinates."""
        g = self.geometry()
        if self._collapsed:
            w, h = 56, 32
            return type(g)(g.x() + (g.width() - w) // 2, g.y() + 4, w, h)
        return type(g)(g.x(), g.y(), g.width(), g.height())

    def enterEvent(self, event):  # noqa: N802
        self._hover.set_target(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event):  # noqa: N802
        self._hover.set_target(0.0)
        super().leaveEvent(event)

    def sizeHint(self):  # noqa: N802
        return QSize(80 if self._collapsed else 200, self.height())

    def paintEvent(self, event):  # noqa: N802
        t = ThemeManager().tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w, h = self.width(), self.height()
        checked = self.isChecked()
        fg = qcolor(t["onSecondaryContainer"] if checked else t["onSurfaceVariant"])
        label_fg = qcolor(t["onSurface"] if checked else t["onSurfaceVariant"])

        if self._collapsed:
            ind = QRectF((w - 56) / 2.0, 4, 56, 32)
            icon_rect = QRectF(ind.center().x() - 12, ind.center().y() - 12, 24, 24)
        else:
            ind = QRectF(0, 0, w, h)
            icon_rect = QRectF(16, (h - 24) / 2.0, 24, 24)

        if checked:
            cp = QPainterPath()
            cr = min(ind.width(), ind.height()) / 2.0
            cp.addRoundedRect(ind, cr, cr)
            p.fillPath(cp, qcolor(t["secondaryContainer"]))
        amt = State.HOVER * self._hover.value()
        if amt > 0.002 and not checked:
            path = QPainterPath()
            rr = min(ind.width(), ind.height()) / 2.0
            path.addRoundedRect(ind, rr, rr)
            c = QColor(qcolor(t["onSurface"]))
            c.setAlphaF(amt)
            p.fillPath(path, c)
        elif amt > 0.002 and checked:
            path = QPainterPath()
            rr = min(ind.width(), ind.height()) / 2.0
            path.addRoundedRect(ind, rr, rr)
            c = QColor(qcolor(t["onSecondaryContainer"]))
            c.setAlphaF(amt)
            p.fillPath(path, c)

        if self.hasFocus() and self.isEnabled():
            p.setPen(QPen(qcolor(t["secondary"]), 2.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            rr = min(ind.width(), ind.height()) / 2.0
            p.drawRoundedRect(ind.adjusted(-1, -1, 1, 1), rr, rr)

        if not self.icon().isNull():
            pm = tinted_icon_pixmap(self.icon(), 24, fg, self.devicePixelRatioF())
            if not pm.isNull():
                p.drawPixmap(icon_rect.topLeft(), pm)

        txt = (self.label or self.text()).strip()
        if self._collapsed:
            font = make_font(self.font(), "labelMedium", checked)
            p.setFont(font)
            p.setPen(label_fg)
            fm = QFontMetrics(font)
            el = fm.elidedText(txt, Qt.TextElideMode.ElideRight, w - 4)
            p.drawText(QRectF(2, 40, w - 4, h - 40), int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop), el)
        else:
            font = make_font(self.font(), "labelLarge", checked)
            p.setFont(font)
            p.setPen(fg if checked else label_fg)
            fm = QFontMetrics(font)
            tx = 16 + 24 + 12
            el = fm.elidedText(txt, Qt.TextElideMode.ElideRight, int(w - tx - 16))
            p.drawText(QRectF(tx, 0, w - tx - 8, h), int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), el)
        p.end()


# --------------------------------------------------------------------------------------
# Progress indicator
# --------------------------------------------------------------------------------------
class M3ProgressBar(QProgressBar):
    """M3 Expressive linear progress: rounded active indicator, 4dp track gap, stop indicator.
    The displayed value follows the real value through an effects spring."""

    GAP = 4.0
    STOP = 4.0

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._shown = SpringValue(0.0, Motion.EFFECTS_DEFAULT, self)
        self._shown.valueChanged.connect(self.update)
        self._error = False
        self.setTextVisible(False)
        QProgressBar.setFixedHeight(self, 10)
        self.valueChanged.connect(self._on_value)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def setFixedHeight(self, h: int):  # noqa: N802 - M3 thickness token
        QProgressBar.setFixedHeight(self, 10)

    def set_error(self, error: bool):
        self._error = error
        self.update()

    def _fraction(self) -> float:
        span = self.maximum() - self.minimum()
        if span <= 0:
            return 0.0
        return max(0.0, min(1.0, (self.value() - self.minimum()) / span))

    def _on_value(self, _v):
        self._shown.set_target(self._fraction())

    def reset(self):
        super().reset()
        self._shown.snap(0.0)

    def paintEvent(self, event):  # noqa: N802
        t = ThemeManager().tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        r = h / 2.0
        active = qcolor(t["error"] if self._error else t["primary"])
        track = qcolor(t["errorContainer"] if self._error else t["secondaryContainer"])
        frac = max(0.0, min(1.0, self._shown.value()))
        ax = max(h, frac * w) if frac > 0.001 else 0.0
        if frac >= 0.999:
            ax = w
        # active indicator
        if ax > 0:
            path = QPainterPath()
            path.addRoundedRect(QRectF(0, 0, ax, h), r, r)
            p.fillPath(path, active)
        # track (after the gap)
        tx = ax + (self.GAP if ax > 0 else 0.0)
        if tx < w - 1:
            tp = QPainterPath()
            tp.addRoundedRect(QRectF(tx, 0, w - tx, h), r, r)
            p.fillPath(tp, track)
            # stop indicator
            if frac < 0.999:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(active)
                sx = w - self.STOP - (h - self.STOP) / 2.0
                if sx > tx:
                    p.drawEllipse(QRectF(sx, (h - self.STOP) / 2.0, self.STOP, self.STOP))
        p.end()


# --------------------------------------------------------------------------------------
# Spring reveal (expand / collapse)
# --------------------------------------------------------------------------------------
_QWIDGETSIZE_MAX = 16777215


def spring_reveal(widget: QWidget, show: bool, spec=Motion.SPATIAL_DEFAULT):
    """Expand / collapse `widget` vertically with a spatial spring (no layout thrash at rest)."""
    sv: Optional[SpringValue] = getattr(widget, "_reveal_spring", None)
    if sv is None:
        sv = SpringValue(0.0, spec, widget)
        widget._reveal_spring = sv

        def apply(v):
            widget.setMaximumHeight(max(0, int(round(v))))

        sv.valueChanged.connect(apply)

        def done():
            if getattr(widget, "_reveal_target_visible", True):
                widget.setMaximumHeight(_QWIDGETSIZE_MAX)
            else:
                widget.setVisible(False)
                widget.setMaximumHeight(_QWIDGETSIZE_MAX)

        sv.settled.connect(done)
    widget._reveal_target_visible = show
    if not widget.isVisible() and not widget.parent():
        widget.setVisible(show)
        return
    if show:
        if not widget.isVisible():
            widget.setMaximumHeight(0)
            widget.setVisible(True)
            sv.snap(0.0)
        natural = max(widget.sizeHint().height(), widget.minimumSizeHint().height())
        if widget.layout() is not None:
            natural = max(natural, widget.layout().totalSizeHint().height())
        sv.set_target(float(max(natural, 1)), spec)
    else:
        if not widget.isVisible():
            return
        sv.snap(float(widget.height()))
        sv.set_target(0.0, spec)
