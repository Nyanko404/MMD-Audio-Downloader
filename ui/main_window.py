"""
Main Window for MMD Audio Downloader.
Styled directly after https://frosty-sky-53a4.nekoeagame.workers.dev/:
- Clean editorial top header with Barlow Condensed brand lockup & crisp vector buttons
- Collapsible warm washi / deep charcoal sidebar with crisp SVG navigation icons
- Instant Light / Dark / System theme hot-reloading and view synchronization
"""

import sys
from pathlib import Path
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.config import ConfigManager
from core.task_manager import TaskManager
from core.utils import get_app_dir
from ui.components.animated_stack import AnimatedStackedWidget
from ui.icons import get_icon, render_svg_pixmap
from ui.theme import ThemeManager, get_display_font_family
from ui.views.converter_view import ConverterView
from ui.views.download_view import DownloadView
from ui.views.mmd_wav_view import MMDWavView
from ui.views.settings_view import SettingsView
from ui.views.task_manager_view import TaskManagerView


VIEW_TITLES = [
    "MMD WAV 專區",
    "影音下載",
    "格式轉換",
    "任務管理",
    "軟體設定",
]


class MainWindow(QMainWindow):
    """Main application window with Nyanko Editorial aesthetic and collapsible sidebar."""

    SIDEBAR_EXPANDED_WIDTH = 216
    SIDEBAR_COLLAPSED_WIDTH = 68

    def __init__(self):
        super().__init__()
        self.setWindowTitle("MMD Audio Downloader — 多功能影音下載與轉換器")
        self.resize(1200, 820)
        self.setMinimumSize(980, 680)

        icon_path = self._find_asset("app_icon.ico")
        if icon_path and icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        self.config_mgr = ConfigManager()
        cfg = self.config_mgr.get()
        self.task_manager = TaskManager(max_workers=cfg.max_concurrent_tasks)
        self.theme_mgr = ThemeManager()

        self.is_sidebar_collapsed = getattr(cfg, "sidebar_collapsed", False)

        self._setup_ui()
        self._apply_sidebar_state()
        self.theme_mgr.theme_changed.connect(self._on_theme_updated)
        self.theme_mgr.apply_theme(self)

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
        header_layout.setSpacing(12)

        # Brand mark (rose cat emblem matching reference website or app icon)
        self.brand_icon = QLabel()
        self.brand_icon.setFixedSize(30, 30)
        self.brand_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header_layout.addWidget(self.brand_icon)

        # Display brand title lockup
        self.app_title_label = QLabel("MMD AUDIO DOWNLOADER")
        header_layout.addWidget(self.app_title_label)

        self.brand_sep = QLabel("/")
        header_layout.addWidget(self.brand_sep)

        self.brand_sub_label = QLabel("影音下載與轉換工作站")
        header_layout.addWidget(self.brand_sub_label)

        # Hidden reference label for navigation tracking & automated tests
        self.page_title_label = QLabel(VIEW_TITLES[0])
        self.page_title_label.setVisible(False)
        header_layout.addWidget(self.page_title_label)

        header_layout.addStretch(1)

        # Quick Theme Switcher
        self.quick_theme_btn = QPushButton("主題：淺色")
        self.quick_theme_btn.setProperty("class", "header_btn")
        self.quick_theme_btn.setFixedHeight(34)
        self.quick_theme_btn.setMinimumWidth(114)
        self.quick_theme_btn.setIconSize(QSize(15, 15))
        self.quick_theme_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.quick_theme_btn.setToolTip("點擊循環切換：淺色 / 深色 / 跟隨系統")
        self.quick_theme_btn.clicked.connect(self._cycle_theme_mode)
        header_layout.addWidget(self.quick_theme_btn)

        # Quick Settings Button
        self.quick_settings_btn = QPushButton("軟體設定")
        self.quick_settings_btn.setProperty("class", "header_btn")
        self.quick_settings_btn.setFixedHeight(34)
        self.quick_settings_btn.setMinimumWidth(100)
        self.quick_settings_btn.setIconSize(QSize(15, 15))
        self.quick_settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.quick_settings_btn.clicked.connect(lambda: self._on_nav_clicked(4))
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
        self.collapse_btn = QPushButton("收合選單")
        self.collapse_btn.setProperty("class", "sidebar_toggle")
        self.collapse_btn.setFixedHeight(34)
        self.collapse_btn.setIconSize(QSize(16, 16))
        self.collapse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.collapse_btn.setToolTip("收合 / 展開側邊選單")
        self.collapse_btn.clicked.connect(self._toggle_sidebar)
        self.sidebar_layout.addWidget(self.collapse_btn)

        self.sidebar_layout.addSpacing(8)

        # Navigation Buttons
        self.nav_group = QButtonGroup(self)
        self.nav_buttons = []

        self.nav_items_data = [
            ("MMD WAV 專區", "waveform"),
            ("影音下載", "download"),
            ("格式轉換", "convert"),
            ("任務管理", "tasks"),
            ("軟體設定", "settings"),
        ]

        for idx, (label_text, icon_name) in enumerate(self.nav_items_data):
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

        # Clean Editorial Sidebar Footer (transparent — zero ugly rectangle!)
        self.footer_divider = QFrame()
        self.footer_divider.setFrameShape(QFrame.Shape.HLine)
        self.footer_divider.setFixedHeight(1)
        self.sidebar_layout.addWidget(self.footer_divider)

        self.footer_widget = QWidget()
        self.footer_widget.setStyleSheet("background: transparent;")
        footer_layout = QVBoxLayout(self.footer_widget)
        footer_layout.setContentsMargins(6, 8, 6, 4)
        footer_layout.setSpacing(2)

        self.footer_title = QLabel("MMD STUDIO · v1.0.0")
        self.footer_sub = QLabel("16-bit PCM WAV Engine")

        footer_layout.addWidget(self.footer_title)
        footer_layout.addWidget(self.footer_sub)
        self.sidebar_layout.addWidget(self.footer_widget)

        body_layout.addWidget(self.sidebar)

        # 3. Content View Stack
        self.stack = AnimatedStackedWidget()

        self.mmd_view = MMDWavView(self.task_manager)
        self.download_view = DownloadView(self.task_manager)
        self.converter_view = ConverterView(self.task_manager)
        self.tasks_view = TaskManagerView(self.task_manager)
        self.settings_view = SettingsView(self.task_manager)

        self.stack.addWidget(self.mmd_view)       # 0
        self.stack.addWidget(self.download_view)  # 1
        self.stack.addWidget(self.converter_view) # 2
        self.stack.addWidget(self.tasks_view)     # 3
        self.stack.addWidget(self.settings_view)  # 4

        body_layout.addWidget(self.stack, 1)
        root_v_layout.addLayout(body_layout, 1)

        # Signal Connections
        self.nav_group.idClicked.connect(self._on_nav_clicked)
        self.tasks_view.play_audio_requested.connect(self._play_in_mmd_view)
        self.download_view.view_tasks_requested.connect(lambda: self._on_nav_clicked(3))
        self.settings_view.output_dir_changed.connect(self.download_view.sync_output_dir)
        self.download_view.output_dir_changed.connect(self.settings_view.sync_output_dir)
        self.task_manager.signals.task_completed.connect(self._on_task_finished)

    def _on_nav_clicked(self, idx: int):
        self.stack.set_current_index_animated(idx)
        if 0 <= idx < len(self.nav_buttons):
            self.nav_buttons[idx].setChecked(True)
        if hasattr(self, "page_title_label") and 0 <= idx < len(VIEW_TITLES):
            self.page_title_label.setText(VIEW_TITLES[idx])
        self._refresh_nav_icons()

    def _apply_sidebar_state(self):
        collapsed = self.is_sidebar_collapsed
        self.sidebar.setFixedWidth(self.SIDEBAR_COLLAPSED_WIDTH if collapsed else self.SIDEBAR_EXPANDED_WIDTH)
        self.collapse_btn.setText("" if collapsed else " 收合選單")
        self.collapse_btn.setProperty("collapsed", collapsed)
        self.collapse_btn.style().unpolish(self.collapse_btn)
        self.collapse_btn.style().polish(self.collapse_btn)
        self.footer_widget.setVisible(not collapsed)
        self.footer_divider.setVisible(not collapsed)

        for idx, (label_text, _) in enumerate(self.nav_items_data):
            btn = self.nav_buttons[idx]
            btn.setText("" if collapsed else f"  {label_text}")
            btn.setProperty("collapsed", collapsed)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _toggle_sidebar(self):
        self.is_sidebar_collapsed = not self.is_sidebar_collapsed
        self._apply_sidebar_state()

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

        # Brand mark in active accent color
        self.brand_icon.setPixmap(render_svg_pixmap("cat_mark", t["accent"], 28))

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

        # Theme button text & icon
        tm_mode = self.theme_mgr.theme_mode
        if tm_mode == "system":
            self.quick_theme_btn.setText("主題：系統")
            self.quick_theme_btn.setIcon(get_icon("monitor", t["text_primary"], 15))
        elif mode == "dark":
            self.quick_theme_btn.setText("主題：深色")
            self.quick_theme_btn.setIcon(get_icon("moon", t["text_primary"], 15))
        else:
            self.quick_theme_btn.setText("主題：淺色")
            self.quick_theme_btn.setIcon(get_icon("sun", t["text_primary"], 15))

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
        self.download_view.close()
        self.converter_view.close()
        self.settings_view.close()
        super().closeEvent(event)
