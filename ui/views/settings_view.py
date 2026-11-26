"""
Settings View for MMD Audio Downloader.
Configures output directory, Theme Mode (Light/Dark/System), editorial Accent Color presets
& custom HEX picker, concurrency, GPU hardware acceleration backend, core binary status,
and yt-dlp updates — 100% theme-reactive with zero clipped controls.
"""

import os
import subprocess
import sys
from pathlib import Path
from PySide6.QtCore import QSize, Qt, QThread, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.config import ConfigManager
from core.downloader_engine import DownloaderEngine
from core.task_manager import TaskManager
from ui.components.hero_banner import HeroBannerWidget
from ui.components.toast import ToastManager, ToastType
from ui.icons import get_icon, render_svg_pixmap
from ui.theme import PRESET_ACCENTS, ThemeManager, get_contrast_text_color, get_display_font_family


class UpdateWorker(QThread):
    finished = Signal(bool, str)

    def run(self):
        success, msg = DownloaderEngine.update_ytdlp()
        self.finished.emit(success, msg)


class SettingsView(QWidget):
    """View for adjusting software preferences and viewing core system statuses."""

    output_dir_changed = Signal(str)

    def __init__(self, task_manager: TaskManager, parent=None):
        super().__init__(parent)
        self.task_manager = task_manager
        self.config_mgr = ConfigManager()
        self.theme_mgr = ThemeManager()
        self.ffmpeg_engine = self.task_manager.ffmpeg_engine
        self._update_thread = None
        self._card_icon_labels = []
        self._ffmpeg_ok = None
        self._gpu_info = None

        self._setup_ui()
        self._load_values()
        self._check_ffmpeg()
        self._check_gpu(force_refresh=False)
        self._apply_theme()

    def _make_card_header(self, icon_name: str, title_text: str) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 2)
        row.setSpacing(8)
        icon_lbl = QLabel()
        icon_lbl.setFixedSize(18, 18)
        self._card_icon_labels.append((icon_lbl, icon_name))
        title_lbl = QLabel(title_text)
        title_lbl.setProperty("class", "section_title")
        row.addWidget(icon_lbl, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(title_lbl, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addStretch(1)
        return row

    def _setup_ui(self):
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        layout.setSpacing(16)
        layout.setContentsMargins(28, 22, 28, 24)

        # 1. Editorial Page Header
        self.hero_banner = HeroBannerWidget(
            title="軟體設定",
            desc=[
                "自訂儲存路徑、外觀主題與強調色、GPU 顯卡硬體加速編碼及下載佇列參數。"
            ],
            badge_type="settings",
        )
        layout.addWidget(self.hero_banner)

        # Card 1: Output Directory
        card1 = QFrame()
        card1.setProperty("class", "card")
        c1_layout = QVBoxLayout(card1)
        c1_layout.setContentsMargins(20, 16, 20, 16)
        c1_layout.setSpacing(12)
        c1_layout.addLayout(self._make_card_header("folder", "下載與輸出目錄"))

        row1 = QHBoxLayout()
        row1.setSpacing(10)
        lbl_dir = QLabel("預設儲存目錄")
        lbl_dir.setProperty("class", "field_label")
        lbl_dir.setFixedWidth(104)

        self.out_dir_input = QLineEdit()
        self.out_dir_input.setFixedHeight(36)

        self.browse_dir_btn = QPushButton("瀏覽目錄")
        self.browse_dir_btn.setFixedHeight(36)
        self.browse_dir_btn.setMinimumWidth(104)
        self.browse_dir_btn.setIconSize(QSize(14, 14))
        self.browse_dir_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self.open_dir_btn = QPushButton("開啟資料夾")
        self.open_dir_btn.setFixedHeight(36)
        self.open_dir_btn.setMinimumWidth(116)
        self.open_dir_btn.setIconSize(QSize(14, 14))
        self.open_dir_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        row1.addWidget(lbl_dir)
        row1.addWidget(self.out_dir_input, 1)
        row1.addWidget(self.browse_dir_btn)
        row1.addWidget(self.open_dir_btn)
        c1_layout.addLayout(row1)
        layout.addWidget(card1)

        # Card 2: Appearance & Theme Colors
        card2 = QFrame()
        card2.setProperty("class", "card")
        c2_layout = QVBoxLayout(card2)
        c2_layout.setContentsMargins(20, 16, 20, 16)
        c2_layout.setSpacing(12)
        c2_layout.addLayout(self._make_card_header("palette", "介面外觀與主題色彩"))

        grid2 = QGridLayout()
        grid2.setHorizontalSpacing(14)
        grid2.setVerticalSpacing(12)
        grid2.setContentsMargins(0, 0, 0, 0)

        lbl_tm = QLabel("主題模式")
        lbl_tm.setProperty("class", "field_label")
        lbl_tm.setFixedWidth(104)
        grid2.addWidget(lbl_tm, 0, 0)

        self.theme_mode_combo = QComboBox()
        self.theme_mode_combo.setFixedHeight(36)
        self.theme_mode_combo.addItems([
            "深色模式 (Dark Studio)",
            "淺色模式 (Warm Paper)",
            "跟隨 Windows 系統",
        ])
        grid2.addWidget(self.theme_mode_combo, 0, 1)

        lbl_lang = QLabel("介面語言")
        lbl_lang.setProperty("class", "field_label")
        lbl_lang.setFixedWidth(74)
        grid2.addWidget(lbl_lang, 0, 2)

        self.lang_lbl = QLabel("繁體中文（台灣）")
        grid2.addWidget(self.lang_lbl, 0, 3)

        lbl_accent = QLabel("主題強調色")
        lbl_accent.setProperty("class", "field_label")
        lbl_accent.setFixedWidth(104)
        grid2.addWidget(lbl_accent, 1, 0, Qt.AlignmentFlag.AlignTop)

        accent_grid = QGridLayout()
        accent_grid.setContentsMargins(0, 0, 0, 0)
        accent_grid.setHorizontalSpacing(8)
        accent_grid.setVerticalSpacing(8)
        self.accent_buttons = {}
        for idx, (name, hex_code) in enumerate(PRESET_ACCENTS.items()):
            btn = QPushButton(name)
            btn.setFixedHeight(32)
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda checked, h=hex_code: self._set_accent(h))
            accent_grid.addWidget(btn, idx // 3, idx % 3)
            self.accent_buttons[hex_code] = btn

        self.custom_color_btn = QPushButton("自訂色碼")
        self.custom_color_btn.setFixedHeight(32)
        self.custom_color_btn.setIconSize(QSize(14, 14))
        self.custom_color_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.custom_color_btn.clicked.connect(self._pick_custom_color)
        custom_idx = len(PRESET_ACCENTS)
        accent_grid.addWidget(self.custom_color_btn, custom_idx // 3, custom_idx % 3)
        for col in range(3):
            accent_grid.setColumnStretch(col, 1)
        grid2.addLayout(accent_grid, 1, 1, 1, 3)

        lbl_cur = QLabel("當前強調色")
        lbl_cur.setProperty("class", "field_label")
        lbl_cur.setFixedWidth(104)
        grid2.addWidget(lbl_cur, 2, 0)

        cur_box = QHBoxLayout()
        cur_box.setSpacing(10)
        self.cur_color_preview = QLabel()
        self.cur_color_preview.setFixedSize(20, 20)
        self.cur_color_hex = QLabel(self.theme_mgr.accent_color)
        cur_box.addWidget(self.cur_color_preview)
        cur_box.addWidget(self.cur_color_hex)
        cur_box.addStretch(1)
        grid2.addLayout(cur_box, 2, 1, 1, 3)

        grid2.setColumnStretch(1, 1)
        grid2.setColumnStretch(3, 1)
        c2_layout.addLayout(grid2)
        layout.addWidget(card2)

        # Card 3: Download, Task Queue & GPU Encoding
        card3 = QFrame()
        card3.setProperty("class", "card")
        c3_layout = QVBoxLayout(card3)
        c3_layout.setContentsMargins(20, 16, 20, 16)
        c3_layout.setSpacing(12)
        c3_layout.addLayout(self._make_card_header("sliders", "下載佇列與硬體加速設定"))

        grid3 = QGridLayout()
        grid3.setHorizontalSpacing(14)
        grid3.setVerticalSpacing(12)
        grid3.setContentsMargins(0, 0, 0, 0)

        lbl_conc = QLabel("最大並行任務數")
        lbl_conc.setProperty("class", "field_label")
        lbl_conc.setFixedWidth(104)
        grid3.addWidget(lbl_conc, 0, 0)

        self.concurrency_spin = QSpinBox()
        self.concurrency_spin.setRange(1, 8)
        self.concurrency_spin.setValue(3)
        self.concurrency_spin.setFixedHeight(36)
        grid3.addWidget(self.concurrency_spin, 0, 1)

        lbl_pref = QLabel("預設首選格式")
        lbl_pref.setProperty("class", "field_label")
        lbl_pref.setFixedWidth(96)
        grid3.addWidget(lbl_pref, 0, 2)

        self.pref_fmt_combo = QComboBox()
        self.pref_fmt_combo.setFixedHeight(36)
        self.pref_fmt_combo.addItems(["WAV (MMD 專用)", "MP3", "MP4", "FLAC", "M4A", "MKV"])
        grid3.addWidget(self.pref_fmt_combo, 0, 3)

        lbl_gpu = QLabel("硬體編碼加速")
        lbl_gpu.setProperty("class", "field_label")
        lbl_gpu.setFixedWidth(104)
        grid3.addWidget(lbl_gpu, 1, 0)

        self.gpu_enable_check = QCheckBox("優先使用 GPU 顯卡硬體加速編碼（NVENC / QSV / AMF）")
        self.gpu_enable_check.setChecked(True)
        grid3.addWidget(self.gpu_enable_check, 1, 1, 1, 2)

        self.gpu_backend_combo = QComboBox()
        self.gpu_backend_combo.setFixedHeight(36)
        self.gpu_backend_combo.addItems([
            "自動偵測最佳 GPU",
            "NVIDIA NVENC",
            "Intel QSV",
            "AMD AMF",
            "僅用 CPU 多核心",
        ])
        grid3.addWidget(self.gpu_backend_combo, 1, 3)

        grid3.setColumnStretch(1, 1)
        grid3.setColumnStretch(3, 1)
        c3_layout.addLayout(grid3)
        layout.addWidget(card3)

        # Card 4: Core Engine Status
        card4 = QFrame()
        card4.setProperty("class", "card")
        c4_layout = QVBoxLayout(card4)
        c4_layout.setContentsMargins(20, 16, 20, 16)
        c4_layout.setSpacing(12)
        c4_layout.addLayout(self._make_card_header("cpu", "影音核心元件狀態"))

        grid4 = QGridLayout()
        grid4.setHorizontalSpacing(14)
        grid4.setVerticalSpacing(10)
        grid4.setContentsMargins(0, 0, 0, 0)

        lbl_ff = QLabel("FFmpeg 轉碼核心")
        lbl_ff.setProperty("class", "field_label")
        lbl_ff.setFixedWidth(120)
        grid4.addWidget(lbl_ff, 0, 0)

        self.ffmpeg_status_lbl = QLabel("檢查中...")
        self.ffmpeg_status_lbl.setWordWrap(True)
        grid4.addWidget(self.ffmpeg_status_lbl, 0, 1, 1, 2)

        lbl_gpus = QLabel("GPU 加速引擎")
        lbl_gpus.setProperty("class", "field_label")
        lbl_gpus.setFixedWidth(120)
        grid4.addWidget(lbl_gpus, 1, 0)

        self.gpu_status_lbl = QLabel("偵測中...")
        self.gpu_status_lbl.setWordWrap(True)
        grid4.addWidget(self.gpu_status_lbl, 1, 1)

        self.gpu_retest_btn = QPushButton("重新檢測")
        self.gpu_retest_btn.setFixedHeight(32)
        self.gpu_retest_btn.setMinimumWidth(106)
        self.gpu_retest_btn.setIconSize(QSize(14, 14))
        self.gpu_retest_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        grid4.addWidget(self.gpu_retest_btn, 1, 2)

        lbl_yt = QLabel("yt-dlp 解析模組")
        lbl_yt.setProperty("class", "field_label")
        lbl_yt.setFixedWidth(120)
        grid4.addWidget(lbl_yt, 2, 0)

        self.ytdlp_status_lbl = QLabel("就緒（支援 YouTube、Bilibili、Niconico 等平台）")
        self.ytdlp_status_lbl.setWordWrap(True)
        grid4.addWidget(self.ytdlp_status_lbl, 2, 1)

        self.update_ytdlp_btn = QPushButton("檢查更新")
        self.update_ytdlp_btn.setFixedHeight(32)
        self.update_ytdlp_btn.setMinimumWidth(106)
        self.update_ytdlp_btn.setIconSize(QSize(14, 14))
        self.update_ytdlp_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        grid4.addWidget(self.update_ytdlp_btn, 2, 2)

        grid4.setColumnStretch(1, 1)
        c4_layout.addLayout(grid4)
        layout.addWidget(card4)

        # Card 5: About
        card5 = QFrame()
        card5.setProperty("class", "card")
        c5_layout = QVBoxLayout(card5)
        c5_layout.setContentsMargins(20, 16, 20, 16)
        c5_layout.setSpacing(8)
        c5_layout.addLayout(self._make_card_header("info", "關於 MMD Audio Downloader"))

        self.about_desc = QLabel(
            "MMD Audio Downloader v1.0.0 — 專為 MMD 創作者打造的桌面影音下載與轉檔工具。\n"
            "授權條款：MIT License · 免費開源 · 內建 44.1 kHz / 16-bit Signed PCM WAV 相容檢驗。\n"
            "專案首頁：https://github.com/ychengyu/MMD-Audio-Downloader"
        )
        self.about_desc.setProperty("class", "muted")
        self.about_desc.setWordWrap(True)
        c5_layout.addWidget(self.about_desc)
        layout.addWidget(card5)

        # Full-Width Save Button
        self.save_btn = QPushButton("儲存並套用所有設定")
        self.save_btn.setProperty("class", "primary")
        self.save_btn.setFixedHeight(46)
        self.save_btn.setIconSize(QSize(16, 16))
        self.save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        layout.addWidget(self.save_btn)

        layout.addStretch(1)

        scroll.setWidget(content)
        outer_layout.addWidget(scroll)

        self.browse_dir_btn.clicked.connect(self._browse_dir)
        self.open_dir_btn.clicked.connect(self._open_dir)
        self.save_btn.clicked.connect(self._save_settings)
        self.update_ytdlp_btn.clicked.connect(self._trigger_ytdlp_update)
        self.gpu_retest_btn.clicked.connect(self._retest_gpu)
        self.gpu_enable_check.toggled.connect(self.gpu_backend_combo.setEnabled)
        self.theme_mode_combo.currentIndexChanged.connect(self._on_theme_mode_changed)
        self.theme_mgr.theme_changed.connect(self._on_theme_changed)

    def _load_values(self):
        cfg = self.config_mgr.get()
        self.out_dir_input.setText(cfg.output_dir)
        self.concurrency_spin.setValue(cfg.max_concurrent_tasks)

        mode_map = {"dark": 0, "light": 1, "system": 2}
        self.theme_mode_combo.blockSignals(True)
        self.theme_mode_combo.setCurrentIndex(mode_map.get(cfg.theme_mode, 1))
        self.theme_mode_combo.blockSignals(False)

        pref = getattr(cfg, "preferred_format", "WAV") or "WAV"
        for i in range(self.pref_fmt_combo.count()):
            if pref in self.pref_fmt_combo.itemText(i):
                self.pref_fmt_combo.setCurrentIndex(i)
                break

        gpu_enabled = getattr(cfg, "use_gpu_acceleration", True)
        self.gpu_enable_check.setChecked(gpu_enabled)
        self.gpu_backend_combo.setEnabled(gpu_enabled)
        backend_map = {"auto": 0, "nvenc": 1, "qsv": 2, "amf": 3, "cpu": 4}
        self.gpu_backend_combo.setCurrentIndex(backend_map.get(getattr(cfg, "gpu_backend", "auto"), 0))
        self._update_accent_preview(self.theme_mgr.accent_color)

    def _apply_theme(self):
        t = self.theme_mgr.tokens()
        disp = get_display_font_family()

        for lbl, icon_name in self._card_icon_labels:
            lbl.setPixmap(render_svg_pixmap(icon_name, t["accent_title"], 17))

        self.browse_dir_btn.setIcon(get_icon("folder", t["text_primary"], 14))
        self.open_dir_btn.setIcon(get_icon("folder_open", t["text_primary"], 14))
        self.custom_color_btn.setIcon(get_icon("palette", t["text_primary"], 14))
        self.gpu_retest_btn.setIcon(get_icon("refresh", t["text_primary"], 14))
        self.update_ytdlp_btn.setIcon(get_icon("refresh", t["text_primary"], 14))
        self.save_btn.setIcon(get_icon("save", t["cta_text"], 16))

        self.lang_lbl.setStyleSheet(f"color: {t['accent_title']}; font-weight: 700; background: transparent;")
        self.cur_color_hex.setStyleSheet(
            f'font-family: "{disp}", sans-serif; font-size: 14px; font-weight: 700; '
            f"letter-spacing: 1px; color: {t['text_primary']}; background: transparent;"
        )
        self.ytdlp_status_lbl.setStyleSheet(f"color: {t['success']}; font-weight: 600; background: transparent;")
        self._update_accent_preview(self.theme_mgr.accent_color)
        self._refresh_status_styles()

    def _set_accent(self, hex_code: str):
        self.theme_mgr.set_accent_color(hex_code)

    def _pick_custom_color(self):
        initial = QColor(self.theme_mgr.accent_color)
        col = QColorDialog.getColor(initial, self, "選取自訂主題強調色")
        if col.isValid():
            self._set_accent(col.name().upper())

    def _update_accent_preview(self, hex_code: str):
        t = self.theme_mgr.tokens()
        self.cur_color_preview.setStyleSheet(
            f"background-color: {hex_code}; border-radius: 10px; border: 1.5px solid {t['border_strong']};"
        )
        self.cur_color_hex.setText(hex_code.upper())

        hex_upper = hex_code.upper()
        for h, btn in self.accent_buttons.items():
            is_active = (h.upper() == hex_upper)
            btn.blockSignals(True)
            btn.setChecked(is_active)
            btn.blockSignals(False)
            active_border = t["text_primary"] if is_active else "transparent"
            btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: {h};
                    color: {get_contrast_text_color(h)};
                    font-weight: 700;
                    border: {2 if is_active else 1}px solid {active_border};
                    border-radius: 4px;
                    padding: 4px 12px;
                    font-size: 12px;
                }}
                QPushButton:hover {{
                    border: 2px solid {t['text_primary']};
                }}
            """)

    def _on_theme_mode_changed(self, idx: int):
        modes = ["dark", "light", "system"]
        mode = modes[idx] if idx < len(modes) else "light"
        self.theme_mgr.set_theme_mode(mode)

    def _on_theme_changed(self, mode: str, accent: str):
        mode_map = {"dark": 0, "light": 1, "system": 2}
        target_idx = mode_map.get(self.theme_mgr.theme_mode, 1)
        self.theme_mode_combo.blockSignals(True)
        self.theme_mode_combo.setCurrentIndex(target_idx)
        self.theme_mode_combo.blockSignals(False)
        self._apply_theme()

    def _refresh_status_styles(self):
        """Re-render cached FFmpeg & GPU status labels without spawning any subprocesses."""
        t = self.theme_mgr.tokens()
        if self._ffmpeg_ok is True:
            self.ffmpeg_status_lbl.setText("正常就緒（已載入內建 FFmpeg / ffprobe 核心）")
            self.ffmpeg_status_lbl.setStyleSheet(f"color: {t['success']}; font-weight: 600; background: transparent;")
        elif self._ffmpeg_ok is False:
            self.ffmpeg_status_lbl.setText("轉碼核心異常 — 請確認 bin/ffmpeg.exe 存在")
            self.ffmpeg_status_lbl.setStyleSheet(f"color: {t['danger']}; font-weight: 600; background: transparent;")

        if self._gpu_info is not None:
            if self._gpu_info.has_gpu and self.gpu_enable_check.isChecked():
                self.gpu_status_lbl.setText(f"已啟用 · {self._gpu_info.name}")
                self.gpu_status_lbl.setStyleSheet(f"color: {t['accent_title']}; font-weight: 700; background: transparent;")
            else:
                self.gpu_status_lbl.setText("CPU 多核心編碼模式（未啟用或未偵測到相容顯卡編碼器）")
                self.gpu_status_lbl.setStyleSheet(f"color: {t['text_secondary']}; font-weight: 500; background: transparent;")

    def _check_ffmpeg(self):
        ok, _ = self.ffmpeg_engine.is_available()
        self._ffmpeg_ok = ok
        self._refresh_status_styles()

    def _selected_gpu_backend(self) -> str:
        backend_list = ["auto", "nvenc", "qsv", "amf", "cpu"]
        idx = self.gpu_backend_combo.currentIndex()
        return backend_list[idx] if 0 <= idx < len(backend_list) else "auto"

    def _check_gpu(self, force_refresh: bool = False, use_ui_selection: bool = False):
        if use_ui_selection:
            self._gpu_info = self.ffmpeg_engine.detect_gpu_acceleration(
                force_refresh=True,
                use_gpu_override=self.gpu_enable_check.isChecked(),
                preferred_backend_override=self._selected_gpu_backend(),
            )
        else:
            self._gpu_info = self.ffmpeg_engine.detect_gpu_acceleration(force_refresh=force_refresh)
        self._refresh_status_styles()

    def _retest_gpu(self):
        t = self.theme_mgr.tokens()
        self.gpu_status_lbl.setText("正在重新檢測顯卡編碼器...")
        self.gpu_status_lbl.setStyleSheet(f"color: {t['warning']}; font-weight: 600; background: transparent;")
        self._check_gpu(force_refresh=True, use_ui_selection=True)
        ToastManager.show_toast(
            self,
            title="GPU 檢測完成",
            message=self.gpu_status_lbl.text(),
            toast_type=ToastType.INFO,
        )

    def sync_output_dir(self, folder: str):
        """Synchronize output directory input when updated from DownloadView."""
        self.out_dir_input.setText(folder)

    def _browse_dir(self):
        dir_path = QFileDialog.getExistingDirectory(self, "選取輸出目錄", self.out_dir_input.text())
        if dir_path:
            self.out_dir_input.setText(dir_path)

    def _open_dir(self):
        p = self.out_dir_input.text().strip()
        if p and Path(p).exists():
            if sys.platform == "win32":
                os.startfile(p)
            else:
                subprocess.Popen(["xdg-open", p])
        else:
            QMessageBox.warning(self, "路徑不存在", f"目錄不存在:\n{p}")

    def _trigger_ytdlp_update(self):
        self.update_ytdlp_btn.setEnabled(False)
        self.update_ytdlp_btn.setText("檢查中...")
        self._update_thread = UpdateWorker()
        self._update_thread.finished.connect(self._on_update_finished)
        self._update_thread.start()

    def _on_update_finished(self, success: bool, msg: str):
        self.update_ytdlp_btn.setEnabled(True)
        self.update_ytdlp_btn.setText("檢查更新")
        ToastManager.show_toast(
            self,
            title="解析模組更新" if success else "解析模組資訊",
            message=msg,
            toast_type=ToastType.SUCCESS if success else ToastType.INFO,
        )

    def _save_settings(self):
        out_dir = self.out_dir_input.text().strip()
        if not out_dir:
            QMessageBox.warning(self, "輸入錯誤", "輸出目錄不能為空！")
            return

        cfg = self.config_mgr.get()
        cfg.output_dir = out_dir
        cfg.max_concurrent_tasks = self.concurrency_spin.value()
        cfg.use_gpu_acceleration = self.gpu_enable_check.isChecked()

        backend_list = ["auto", "nvenc", "qsv", "amf", "cpu"]
        b_idx = self.gpu_backend_combo.currentIndex()
        if 0 <= b_idx < len(backend_list):
            cfg.gpu_backend = backend_list[b_idx]

        pref_map = ["WAV", "MP3", "MP4", "FLAC", "M4A", "MKV"]
        idx = self.pref_fmt_combo.currentIndex()
        if 0 <= idx < len(pref_map):
            cfg.preferred_format = pref_map[idx]

        self.config_mgr.save(cfg)
        self.task_manager.set_max_workers(cfg.max_concurrent_tasks)
        self.output_dir_changed.emit(out_dir)
        self._check_gpu(force_refresh=True)

        ToastManager.show_toast(
            self,
            title="設定已成功儲存",
            message="所有設定已寫入並即時套用生效！",
            toast_type=ToastType.SUCCESS,
        )

    def closeEvent(self, event):
        if self._update_thread and self._update_thread.isRunning():
            self._update_thread.quit()
            self._update_thread.wait(500)
        super().closeEvent(event)
