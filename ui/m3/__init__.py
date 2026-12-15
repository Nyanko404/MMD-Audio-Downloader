"""Material 3 Expressive foundation: color, tokens, spring motion (widgets/layout import lazily)."""

from ui.m3.color import blend, build_scheme, with_alpha
from ui.m3.spring import Motion, SpringSpec, SpringValue, spring_easing
from ui.m3.tokens import (
    BUTTON_SIZES,
    COMPACT,
    EXPANDED,
    EXTRA_LARGE,
    LARGE,
    MEDIUM,
    Shape,
    State,
    max_content_width,
    page_margin,
    type_style,
    window_size_class,
)

__all__ = [
    "BUTTON_SIZES", "COMPACT", "EXPANDED", "EXTRA_LARGE", "LARGE", "MEDIUM", "Motion", "Shape",
    "SpringSpec", "SpringValue", "State", "blend", "build_scheme", "max_content_width", "page_margin",
    "spring_easing", "type_style", "window_size_class", "with_alpha",
]
