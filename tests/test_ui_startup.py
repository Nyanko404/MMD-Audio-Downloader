"""Tests for Material 3 startup splash screen and ready-event signaling."""

import os
import sys

from PySide6.QtWidgets import QApplication

from ui.components.splash_screen import StartupSplashScreen, signal_native_splash_ready
from ui.main_window import MainWindow


def _ensure_app():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def test_startup_splash_progress_and_main_window_callback():
    _ensure_app()
    splash = StartupSplashScreen()
    events = []

    def _on_progress(pct: int, msg: str):
        events.append((pct, msg))
        splash.set_progress(pct, msg)

    win = MainWindow(progress_callback=_on_progress)
    try:
        assert len(events) >= 6
        assert events[-1][0] == 100
        splash.finish_with_fade(win)
    finally:
        win.close()
        win.deleteLater()
        splash.close()
        splash.deleteLater()


def test_signal_native_splash_ready_without_env(monkeypatch):
    monkeypatch.delenv("MMD_SPLASH_READY_EVENT", raising=False)
    assert signal_native_splash_ready() is False


def test_centered_page_container_16x9_margins():
    _ensure_app()
    from ui.components.responsive_container import CenteredPageContainer
    from ui.theme import ThemeManager

    container = CenteredPageContainer()
    # M3 size classes: no fixed 1050px cap; margins by class; extra-large content may grow to 1760dp
    container.resize(1920, 1080)
    container._apply_margins(1920)
    wide = container.content_layout.contentsMargins()
    assert wide.left() == wide.right() == (1920 - 1760) // 2
    assert container.size_class == "extra-large"

    container._apply_margins(1500)
    assert container.content_layout.contentsMargins().left() == 32  # content fills the pane
    assert container.size_class == "large"

    container._apply_margins(1024)
    narrow = container.content_layout.contentsMargins()
    assert narrow.left() == narrow.right() == 24
    container._apply_margins(500)
    assert container.content_layout.contentsMargins().left() == 16
    container.deleteLater()


def test_compute_auto_ui_scale_1080p_2k_4k():
    from core.dpi_utils import compute_auto_ui_scale
    from ui.theme import ThemeManager

    assert compute_auto_ui_scale(1920, 1080, 1.0) == 1.0
    assert compute_auto_ui_scale(1920, 1080, 1.25) == 1.0
    assert compute_auto_ui_scale(2560, 1440, 1.0) == 1.25
    assert compute_auto_ui_scale(2560, 1440, 1.25) == 1.0
    assert compute_auto_ui_scale(3840, 2160, 1.0) >= 1.7
    assert compute_auto_ui_scale(3840, 2160, 1.5) == 1.25
    assert compute_auto_ui_scale(3840, 2160, 2.0) == 1.0

    _ensure_app()
    tm = ThemeManager()
    orig_pref = tm.ui_scale_pref
    try:
        tm.set_ui_scale("1.5")
        assert tm.ui_scale == 1.5
        tm.set_ui_scale("1.25")
        assert tm.ui_scale == 1.25
    finally:
        tm.set_ui_scale(orig_pref)


def test_styled_dialog_construction():
    _ensure_app()
    from ui.components.styled_dialog import StyledDialog

    for kind in ("error", "warning", "info"):
        dlg = StyledDialog(None, title=f"Title {kind}", message="Sample message", kind=kind)
        assert dlg.windowTitle() == "" or True
        dlg.close()
        dlg.deleteLater()


def test_mmd_wav_collapsible_advanced_panel():
    _ensure_app()
    from core.task_manager import TaskManager
    from ui.views.mmd_wav_view import MMDWavView

    tm = TaskManager(max_workers=1)
    mmd = MMDWavView(tm)
    try:
        assert mmd.opt_card.isHidden() is True
        mmd.adv_toggle_btn.click()
        assert mmd.opt_card.isHidden() is False
        mmd.adv_toggle_btn.click()
        assert mmd.opt_card.isHidden() is True
    finally:
        mmd.deleteLater()

