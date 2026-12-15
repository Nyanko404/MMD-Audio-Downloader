"""
Main Window for MMD Audio Downloader.
- Clean editorial top header with Barlow Condensed brand lockup, instant 4-language switcher,
  theme mode cycler, and quick settings button
- Collapsible sidebar with 6 modules:
  01 MMD WAV Studio, 02 Media Downloader, 03 Batch Converter,
  04 Media Compressor, 05 Task Queue, 06 Settings
- Instant Light / Dark / System theme & 4-language i18n hot-reloading
"""

import os
import sys
from pathlib import Path
from PySide6.QtCore import QEasingCurve, QParallelAnimationGroup, QPropertyAnimation, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.config import ConfigManager
from core.i18n import I18nManager, SUPPORTED_LANGUAGES, tr
from core.task_manager import TaskManager
from core.utils import get_app_dir
from ui.components.animated_stack import AnimatedStackedWidget
from ui.icons import get_icon, render_svg_pixmap
from ui.theme import ThemeManager, get_display_font_family
from ui.views.compressor_view import CompressorView
from ui.views.converter_view import ConverterView
from ui.views.download_view import DownloadView
from ui.views.mmd_wav_view import MMDWavView
from ui.views.settings_view import SettingsView
from ui.views.task_manager_view import TaskManagerView


NAV_KEYS = [
    ("nav.mmd_wav", "waveform"),
    ("nav.download", "download"),
    ("nav.converter", "convert"),
    ("nav.compressor", "compress"),
    ("nav.tasks", "tasks"),
    ("nav.settings", "settings"),
]


class MainWindow(QMainWindow):
    """Main application window with Nyanko Editorial aesthetic and collapsible sidebar."""

    SIDEBAR_EXPANDED_WIDTH = 216
    SIDEBAR_COLLAPSED_WIDTH = 68

    def __init__(self, progress_callback=None):
        super().__init__()
        self._progress_callback = progress_callback
        self.config_mgr = ConfigManager()
        cfg = self.config_mgr.get()
        self.task_manager = TaskManager(max_workers=cfg.max_concurrent_tasks)
        self.theme_mgr = ThemeManager()
        self.i18n = I18nManager()

        self.setWindowTitle(tr("app.window_title"))
        s = self.theme_mgr.ui_scale
        init_w = int(round(1280 * s))
        init_h = int(round(720 * s))
        screen = QApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            init_w = min(init_w, int(avail.width() * 0.92))
            init_h = min(init_h, int(avail.height() * 0.92))
        self.resize(init_w, init_h)
        self.setMinimumSize(1024, 640)

        self._f11_shortcut = QShortcut(QKeySequence("F11"), self)
        self._f11_shortcut.activated.connect(self._toggle_fullscreen)
        self._esc_shortcut = QShortcut(QKeySequence("Escape"), self)
        self._esc_shortcut.activated.connect(self._exit_fullscreen)

        icon_path = self._find_asset("app_icon.ico")
        if icon_path and icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        self.is_sidebar_collapsed = getattr(cfg, "sidebar_collapsed", False)
        self._sidebar_anim = None

        self._setup_ui()
        self._report_startup_progress(92, "正在套用主題與版面...")
        self._apply_sidebar_state()
        self.theme_mgr.theme_changed.connect(self._on_theme_updated)
        self.i18n.language_changed.connect(self._on_language_changed)
        self.theme_mgr.apply_theme(self)
        self._report_startup_progress(100, "所有元件載入完成")

    def _toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def _exit_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()

    def _report_startup_progress(self, percent: int, status_text: str):
        if callable(self._progress_callback):
            try:
                self._progress_callback(percent, status_text)
            except Exception:
                pass

    @staticmethod
    def _find_asset(filename: str) -> Path:
        candidates = [
            get_app_dir() / "assets" / filename,
            Path(__file__).resolve().parent.parent / "assets" / filename,
            Path(sys.executable).parent / "assets" / filename,
            Path(sys.executable).parent / "_internal" / "assets" / filename,
        ]
        for c in candidates:
            if c.exists():
                return c
        return candidates[0]

    def _setup_ui(self):
        central_widget = QWidget(self)
        central_widget.setObjectName("central_widget")
        self.setCentralWidget(central_widget)

        root_v_layout = QVBoxLayout(central_widget)
        root_v_layout.setContentsMargins(0, 0, 0, 0)
        root_v_layout.setSpacing(0)

        # 1. Editorial Top Header Bar
        self.header_bar = QFrame()
        self.header_bar.setObjectName("top_header")
        header_layout = QHBoxLayout(self.header_bar)
        header_layout.setContentsMargins(20, 8, 20, 8)
        header_layout.setSpacing(10)

        # Brand mark
        self.brand_icon = QLabel()
        self.brand_icon.setFixedSize(30, 30)
        self.brand_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header_layout.addWidget(self.brand_icon)

        # Display brand title lockup
        self.app_title_label = QLabel("MMD AUDIO DOWNLOADER")
        header_layout.addWidget(self.app_title_label)

        self.brand_sep = QLabel("/")
        header_layout.addWidget(self.brand_sep)

        self.brand_sub_label = QLabel(tr("app.brand_sub"))
        header_layout.addWidget(self.brand_sub_label)

        # Hidden reference label for navigation tracking & automated tests
        self.page_title_label = QLabel(tr(NAV_KEYS[0][0]))
        self.page_title_label.setVisible(False)
        header_layout.addWidget(self.page_title_label)

        header_layout.addStretch(1)

        # Language Switcher Dropdown (4 Languages, live switching)
        self.lang_icon = QLabel()
        self.lang_icon.setFixedSize(16, 16)
        self.lang_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header_layout.addWidget(self.lang_icon)

        self.lang_combo = QComboBox()
        self.lang_combo.setProperty("class", "lang_combo")
        self.lang_combo.setFixedHeight(34)
        self.lang_combo.setMinimumWidth(112)
        self.lang_combo.setCursor(Qt.CursorShape.PointingHandCursor)
        self.lang_combo.setToolTip(tr("header.lang_tooltip"))
        for code, display_name in SUPPORTED_LANGUAGES:
            self.lang_combo.addItem(display_name, code)
        cur_lang_idx = self.lang_combo.findData(self.i18n.get_language())
        if cur_lang_idx >= 0:
            self.lang_combo.setCurrentIndex(cur_lang_idx)
        self.lang_combo.currentIndexChanged.connect(self._on_lang_combo_changed)
        header_layout.addWidget(self.lang_combo)

        # Quick Theme Switcher
        self.quick_theme_btn = QPushButton(tr("header.theme_light"))
        self.quick_theme_btn.setProperty("class", "header_btn")
        self.quick_theme_btn.setFixedHeight(34)
        self.quick_theme_btn.setMinimumWidth(112)
        self.quick_theme_btn.setIconSize(QSize(15, 15))
        self.quick_theme_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.quick_theme_btn.setToolTip(tr("header.theme_tooltip"))
        self.quick_theme_btn.clicked.connect(self._cycle_theme_mode)
        header_layout.addWidget(self.quick_theme_btn)

        # Quick Settings Button
        self.quick_settings_btn = QPushButton(tr("header.settings_btn"))
        self.quick_settings_btn.setProperty("class", "header_btn")
        self.quick_settings_btn.setFixedHeight(34)
        self.quick_settings_btn.setMinimumWidth(94)
        self.quick_settings_btn.setIconSize(QSize(15, 15))
        self.quick_settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.quick_settings_btn.clicked.connect(lambda: self._on_nav_clicked(5))
        header_layout.addWidget(self.quick_settings_btn)

        root_v_layout.addWidget(self.header_bar)

        # 2. Main Body: Sidebar + Content Stack
        body_layout = QHBoxLayout()
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)

        self.sidebar = QFrame()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(self.SIDEBAR_EXPANDED_WIDTH)

        self.sidebar_layout = QVBoxLayout(self.sidebar)
        self.sidebar_layout.setContentsMargins(12, 16, 12, 14)
        self.sidebar_layout.setSpacing(6)

        # Sidebar Collapse Toggle
        self.collapse_btn = QPushButton(tr("sidebar.collapse"))
        self.collapse_btn.setProperty("class", "sidebar_toggle")
        self.collapse_btn.setFixedHeight(34)
        self.collapse_btn.setIconSize(QSize(16, 16))
        self.collapse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.collapse_btn.setToolTip(tr("sidebar.collapse_tooltip"))
        self.collapse_btn.clicked.connect(self._toggle_sidebar)
        self.sidebar_layout.addWidget(self.collapse_btn)

        self.sidebar_layout.addSpacing(8)

        # Navigation Buttons (6 modules)
        self.nav_group = QButtonGroup(self)
        self.nav_buttons = []
        self.nav_items_data = list(NAV_KEYS)

        for idx, (nav_key, _icon_name) in enumerate(self.nav_items_data):
            label_text = tr(nav_key)
            btn = QPushButton(f"  {label_text}")
            btn.setCheckable(True)
            btn.setFixedHeight(42)
            btn.setIconSize(QSize(17, 17))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setProperty("class", "nav_button")
            btn.setToolTip(label_text)

            self.nav_group.addButton(btn, idx)
            self.nav_buttons.append(btn)
            self.sidebar_layout.addWidget(btn)

        self.nav_buttons[0].setChecked(True)
        self.sidebar_layout.addStretch(1)

        # Editorial Sidebar Footer
        self.footer_divider = QFrame()
        self.footer_divider.setFrameShape(QFrame.Shape.HLine)
        self.footer_divider.setFixedHeight(1)
        self.sidebar_layout.addWidget(self.footer_divider)

        self.footer_widget = QWidget()
        self.footer_widget.setStyleSheet("background: transparent;")
        footer_layout = QVBoxLayout(self.footer_widget)
        footer_layout.setContentsMargins(6, 8, 6, 4)
        footer_layout.setSpacing(2)

        self.footer_title = QLabel("MMD STUDIO · v2.5.5")
        self.footer_sub = QLabel(tr("sidebar.footer_sub"))

        footer_layout.addWidget(self.footer_title)
        footer_layout.addWidget(self.footer_sub)
        self.sidebar_layout.addWidget(self.footer_widget)

        body_layout.addWidget(self.sidebar)

        # 3. Content View Stack (6 views)
        self.stack = AnimatedStackedWidget()

        self._report_startup_progress(20, "正在載入 MMD WAV 工作區...")
        self.mmd_view = MMDWavView(self.task_manager)
        self._report_startup_progress(35, "正在載入影音下載引擎介面...")
        self.download_view = DownloadView(self.task_manager)
        self._report_startup_progress(50, "正在載入格式轉換介面...")
        self.converter_view = ConverterView(self.task_manager)
        self._report_startup_progress(65, "正在載入智慧壓縮介面...")
        self.compressor_view = CompressorView(self.task_manager)
        self._report_startup_progress(75, "正在載入任務佇列...")
        self.tasks_view = TaskManagerView(self.task_manager)
        self._report_startup_progress(85, "正在載入系統設定...")
        self.settings_view = SettingsView(self.task_manager)

        self.stack.addWidget(self.mmd_view)         # 0: 01 / MMD WAV STUDIO
        self.stack.addWidget(self.download_view)    # 1: 02 / MEDIA DOWNLOADER
        self.stack.addWidget(self.converter_view)   # 2: 03 / BATCH CONVERTER
        self.stack.addWidget(self.compressor_view)  # 3: 04 / MEDIA COMPRESSOR
        self.stack.addWidget(self.tasks_view)       # 4: 05 / TASK QUEUE
        self.stack.addWidget(self.settings_view)    # 5: 06 / PREFERENCES

        body_layout.addWidget(self.stack, 1)
        root_v_layout.addLayout(body_layout, 1)

        # Signal Connections
        self.nav_group.idClicked.connect(self._on_nav_clicked)
        self.tasks_view.play_audio_requested.connect(self._play_in_mmd_view)
        self.download_view.view_tasks_requested.connect(lambda: self._on_nav_clicked(4))

        # Bidirectional output directory sync across all views
        self.settings_view.output_dir_changed.connect(self._sync_all_output_dirs)
        self.download_view.output_dir_changed.connect(self._sync_all_output_dirs)
        self.converter_view.output_dir_changed.connect(self._sync_all_output_dirs)
        self.compressor_view.output_dir_changed.connect(self._sync_all_output_dirs)

        self.task_manager.signals.task_completed.connect(self._on_task_finished)
        self._ytdlp_auto_worker = None
        if getattr(self.config_mgr.get(), "auto_update_ytdlp", True) and "PYTEST_CURRENT_TEST" not in os.environ:
            QTimer.singleShot(3500, self._start_auto_ytdlp_update)

    def _start_auto_ytdlp_update(self):
        if getattr(self, "_is_closed", False):
            return
        from core.ytdlp_updater import check_and_update_ytdlp

        class _AutoYtdlpWorker(QThread):
            done = Signal(bool, bool, str, str)

            def run(self):
                ok, updated, ver, msg = check_and_update_ytdlp(force=False, auto_install=True)
                self.done.emit(ok, updated, ver, msg)

        self._ytdlp_auto_worker = _AutoYtdlpWorker(self)
        self._ytdlp_auto_worker.done.connect(self._on_auto_ytdlp_update_done)
        self._ytdlp_auto_worker.start()

    def _on_auto_ytdlp_update_done(self, ok: bool, updated: bool, ver: str, msg: str):
        if getattr(self, "_is_closed", False):
            return
        if ver:
            self.settings_view.refresh_ytdlp_status(ver)
        if ok and updated:
            from ui.components.toast import ToastManager, ToastType
            ToastManager.show_toast(
                self,
                title="yt-dlp",
                message=msg,
                toast_type=ToastType.SUCCESS,
            )

    def _sync_all_output_dirs(self, folder: str):
        self.download_view.sync_output_dir(folder)
        self.converter_view.sync_output_dir(folder)
        self.compressor_view.sync_output_dir(folder)
        self.settings_view.sync_output_dir(folder)

    def _on_lang_combo_changed(self, _idx: int):
        code = self.lang_combo.currentData()
        if code:
            self.i18n.set_language(code)

    def _on_language_changed(self, lang_code: str):
        idx = self.lang_combo.findData(lang_code)
        if idx >= 0 and self.lang_combo.currentIndex() != idx:
            self.lang_combo.blockSignals(True)
            self.lang_combo.setCurrentIndex(idx)
            self.lang_combo.blockSignals(False)
        self.retranslate()

    def retranslate(self):
        self.setWindowTitle(tr("app.window_title"))
        self.brand_sub_label.setText(tr("app.brand_sub"))
        self.lang_combo.setToolTip(tr("header.lang_tooltip"))
        self.quick_theme_btn.setToolTip(tr("header.theme_tooltip"))
        self.quick_settings_btn.setText(tr("header.settings_btn"))
        self.collapse_btn.setToolTip(tr("sidebar.collapse_tooltip"))
        self.footer_sub.setText(tr("sidebar.footer_sub"))

        cur_idx = self.stack.currentIndex()
        if 0 <= cur_idx < len(self.nav_items_data):
            self.page_title_label.setText(tr(self.nav_items_data[cur_idx][0]))

        self._apply_sidebar_state()
        self._update_theme_btn_label()

    def _update_theme_btn_label(self):
        t = self.theme_mgr.tokens()
        tm_mode = self.theme_mgr.theme_mode
        if tm_mode == "system":
            self.quick_theme_btn.setText(tr("header.theme_system"))
            self.quick_theme_btn.setIcon(get_icon("monitor", t["text_primary"], 15))
        elif self.theme_mgr.is_dark():
            self.quick_theme_btn.setText(tr("header.theme_dark"))
            self.quick_theme_btn.setIcon(get_icon("moon", t["text_primary"], 15))
        else:
            self.quick_theme_btn.setText(tr("header.theme_light"))
            self.quick_theme_btn.setIcon(get_icon("sun", t["text_primary"], 15))

    def _on_nav_clicked(self, idx: int):
        self.stack.set_current_index_animated(idx)
        if 0 <= idx < len(self.nav_buttons):
            self.nav_buttons[idx].setChecked(True)
        if hasattr(self, "page_title_label") and 0 <= idx < len(self.nav_items_data):
            self.page_title_label.setText(tr(self.nav_items_data[idx][0]))
        self._refresh_nav_icons()

    def _apply_sidebar_state(self, animate: bool = False):
        collapsed = self.is_sidebar_collapsed
        s = self.theme_mgr.ui_scale
        target_w = int(round((self.SIDEBAR_COLLAPSED_WIDTH if collapsed else self.SIDEBAR_EXPANDED_WIDTH) * s))
        nav_h = int(round(42 * s))

        if self._sidebar_anim is not None:
            try:
                self._sidebar_anim.stop()
            except RuntimeError:
                pass
            self._sidebar_anim = None

        if animate and self.isVisible():
            start_w = self.sidebar.width()
            spring_curve = QEasingCurve(QEasingCurve.Type.OutBack)
            spring_curve.setOvershoot(0.45)
            group = QParallelAnimationGroup(self)
            for prop in (b"minimumWidth", b"maximumWidth"):
                anim = QPropertyAnimation(self.sidebar, prop, group)
                anim.setDuration(260)
                anim.setStartValue(start_w)
                anim.setEndValue(target_w)
                anim.setEasingCurve(spring_curve)
                group.addAnimation(anim)
            self._sidebar_anim = group
            group.start()
        else:
            self.sidebar.setFixedWidth(target_w)

        self.collapse_btn.setText("" if collapsed else f" {tr('sidebar.collapse')}")
        self.collapse_btn.setProperty("collapsed", collapsed)
        self.collapse_btn.style().unpolish(self.collapse_btn)
        self.collapse_btn.style().polish(self.collapse_btn)
        self.footer_widget.setVisible(not collapsed)
        self.footer_divider.setVisible(not collapsed)

        for idx, (nav_key, _) in enumerate(self.nav_items_data):
            label_text = tr(nav_key)
            btn = self.nav_buttons[idx]
            btn.setFixedHeight(nav_h)
            btn.setText("" if collapsed else f"  {label_text}")
            btn.setToolTip(label_text)
            btn.setProperty("collapsed", collapsed)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _toggle_sidebar(self):
        self.is_sidebar_collapsed = not self.is_sidebar_collapsed
        self._apply_sidebar_state(animate=True)

        cfg = self.config_mgr.get()
        cfg.sidebar_collapsed = self.is_sidebar_collapsed
        self.config_mgr.save(cfg)

    def _cycle_theme_mode(self):
        current = self.theme_mgr.theme_mode
        cycle = {"light": "dark", "dark": "system", "system": "light"}
        next_mode = cycle.get(current, "light")
        self.theme_mgr.set_theme_mode(next_mode)

    def _refresh_nav_icons(self):
        t = self.theme_mgr.tokens()
        for idx, (_, icon_name) in enumerate(self.nav_items_data):
            btn = self.nav_buttons[idx]
            col = t["accent_title"] if btn.isChecked() else t["text_secondary"]
            btn.setIcon(get_icon(icon_name, col, 17))

    def _on_theme_updated(self, mode: str, accent: str):
        t = self.theme_mgr.tokens()
        disp = get_display_font_family()

        self.brand_icon.setPixmap(render_svg_pixmap("cat_mark", t["accent"], 28))
        self.lang_icon.setPixmap(render_svg_pixmap("globe", t["text_secondary"], 15))

        self.app_title_label.setStyleSheet(
            f'font-family: "{disp}", "Arial Narrow", sans-serif; '
            f"font-size: 20px; font-weight: 700; letter-spacing: 1.5px; "
            f"color: {t['text_primary']}; background: transparent;"
        )
        self.brand_sep.setStyleSheet(
            f'font-family: "{disp}", sans-serif; font-size: 16px; '
            f"color: {t['accent_title']}; background: transparent;"
        )
        self.brand_sub_label.setStyleSheet(
            f"font-size: 12px; letter-spacing: 1px; color: {t['text_secondary']}; background: transparent;"
        )

        self._update_theme_btn_label()

        self.quick_settings_btn.setIcon(get_icon("settings", t["text_primary"], 15))
        self.collapse_btn.setIcon(get_icon("sidebar_left", t["text_secondary"], 16))
        self.footer_divider.setStyleSheet(f"background-color: {t['border']}; border: none;")
        self.footer_title.setStyleSheet(
            f'font-family: "{disp}", sans-serif; font-size: 12px; font-weight: 600; '
            f"letter-spacing: 1.5px; color: {t['text_secondary']}; background: transparent;"
        )
        self.footer_sub.setStyleSheet(
            f"font-size: 11px; color: {t['text_muted']}; background: transparent;"
        )
        self._refresh_nav_icons()

    def _play_in_mmd_view(self, file_path_str: str):
        if file_path_str == "__nav_mmd__":
            self._on_nav_clicked(0)
            return
        if file_path_str == "__nav_download__":
            self._on_nav_clicked(1)
            return
        p = Path(file_path_str)
        if p.exists():
            self.mmd_view.player_widget.load_audio(p)
            self._on_nav_clicked(0)

    def _on_task_finished(self, task_id: str):
        task = self.task_manager.get_task(task_id)
        if task and task.mode == "mmd_wav" and task.output_file and task.is_mmd_valid is not None:
            from core.ffmpeg_engine import MMDVerificationResult
            res = MMDVerificationResult(
                is_valid=task.is_mmd_valid,
                codec="pcm_s16le",
                sample_rate=task.sample_rate,
                channels=task.channels,
                bit_depth=16,
                duration=0.0,
                format_name="wav",
                message=task.verification_msg,
                details=task.media_details,
            )
            self.mmd_view.show_verification_result(task.output_file, res)

    def closeEvent(self, event):
        if not getattr(self, "_is_closed", False):
            self._is_closed = True
            try:
                self.theme_mgr.theme_changed.disconnect(self._on_theme_updated)
            except (RuntimeError, TypeError):
                pass
            try:
                self.i18n.language_changed.disconnect(self._on_language_changed)
            except (RuntimeError, TypeError):
                pass
        if getattr(self, "_ytdlp_auto_worker", None) and self._ytdlp_auto_worker.isRunning():
            self._ytdlp_auto_worker.quit()
            self._ytdlp_auto_worker.wait(800)
        self.converter_view.shutdown_workers()
        self.download_view.close()
        self.converter_view.close()
        self.compressor_view.close()
        self.settings_view.close()
        super().closeEvent(event)
