"""
MMD Audio Downloader — 多功能影音下載與轉換器
Main Application Entry Point.
"""

import os
import sys
from pathlib import Path

from core.config import ConfigManager
from core.dpi_utils import configure_high_dpi_environment
from core.ytdlp_updater import activate_ytdlp_override

try:
    _ui_scale_pref = getattr(ConfigManager().get(), "ui_scale", "auto")
except Exception:
    _ui_scale_pref = "auto"
configure_high_dpi_environment(_ui_scale_pref)
activate_ytdlp_override()

# Set AppUserModelID for Windows 10/11 taskbar icon grouping
if sys.platform == "win32":
    try:
        import ctypes
        myappid = "MMD.AudioDownloader.App.1.0.0"
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
    except Exception:
        pass

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from core.utils import get_app_dir
from ui.components.splash_screen import StartupSplashScreen, signal_native_splash_ready
from ui.main_window import MainWindow


def main():
    # Configure high DPI scaling
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)
    app.setApplicationName("MMD Audio Downloader")
    app.setApplicationDisplayName("MMD Audio Downloader")
    app.setOrganizationName("MMDStudio")

    # Load bundled Barlow Condensed display fonts and set Noto Sans TC / JhengHei UI body font
    from ui.theme import ensure_fonts_loaded
    _, body_font = ensure_fonts_loaded()
    default_font = app.font()
    default_font.setFamilies([body_font, "Noto Sans TC", "Microsoft JhengHei UI", "Segoe UI", "sans-serif"])
    default_font.setPointSize(10)
    app.setFont(default_font)

    # Set application icon
    icon_path = get_app_dir() / "assets" / "app_icon.ico"
    if not icon_path.exists():
        for candidate in [
            Path(sys.executable).parent / "assets" / "app_icon.ico",
            Path(sys.executable).parent / "_internal" / "assets" / "app_icon.ico",
            Path(__file__).resolve().parent / "assets" / "app_icon.ico",
        ]:
            if candidate.exists():
                icon_path = candidate
                break
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    has_native_splash = bool(os.environ.get("MMD_SPLASH_READY_EVENT"))
    splash = None
    if not has_native_splash:
        splash = StartupSplashScreen()
        splash.show()
        app.processEvents()
        window = MainWindow(progress_callback=splash.set_progress)
        window.show()
        splash.finish_with_fade(window)
    else:
        window = MainWindow()
        window.show()
        QTimer.singleShot(40, signal_native_splash_ready)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
