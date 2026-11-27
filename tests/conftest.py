"""
Pytest configuration and shared fixtures for MMD Audio Downloader.
Isolates APPDATA so running the test suite never mutates the user's real
%APPDATA%/MMD_Audio_Downloader/config.json or task_history.json.
"""

import os
import sys
from pathlib import Path
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


@pytest.fixture(scope="session", autouse=True)
def isolate_user_appdata(tmp_path_factory):
    """Redirect APPDATA to a temporary directory for the entire pytest session."""
    from core.config import ConfigManager
    from core.i18n import I18nManager
    from core.task_manager import TaskManager
    from ui.theme import ThemeManager

    isolated_appdata = tmp_path_factory.mktemp("mmd_test_appdata")
    orig_appdata = os.environ.get("APPDATA")
    os.environ["APPDATA"] = str(isolated_appdata)

    # Reset singletons so all managers bind to the isolated temporary directory
    ConfigManager._instance = None
    I18nManager._instance = None
    ThemeManager._instance = None
    if TaskManager._instance is not None:
        try:
            TaskManager._instance.executor.shutdown(wait=False, cancel_futures=True)
        except Exception:
            pass
    TaskManager._instance = None

    try:
        yield isolated_appdata
    finally:
        try:
            from PySide6.QtWidgets import QApplication
            from ui.components.thumbnail_widget import ThumbnailWidget
            from ui.components.toast import ToastManager
            from ui.icons import clear_icon_cache

            ToastManager.clear_all()
            ThumbnailWidget._cache.clear()
            app = QApplication.instance()
            if app is not None:
                for w in list(app.topLevelWidgets()):
                    try:
                        w.close()
                        w.deleteLater()
                    except RuntimeError:
                        pass
                app.processEvents()
            clear_icon_cache()
            import gc
            gc.collect()
            if app is not None:
                app.processEvents()
        except Exception:
            pass

        if TaskManager._instance is not None:
            try:
                TaskManager._instance.executor.shutdown(wait=True, cancel_futures=True)
            except Exception:
                pass
        ConfigManager._instance = None
        I18nManager._instance = None
        ThemeManager._instance = None
        TaskManager._instance = None

        if orig_appdata is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = orig_appdata
