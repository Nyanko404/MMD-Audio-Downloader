"""
Settings View (06 / PREFERENCES) for MMD Audio Downloader.
Configures output directory, Theme Mode (Light/Dark/System), editorial Accent Color presets
& custom HEX picker, 4-language UI selector, concurrency, 12-format default, GPU hardware
acceleration backend, core binary status, and yt-dlp updates.
"""

import os
import subprocess
import sys
from pathlib import Path
from typing import List, Tuple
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
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.config import ConfigManager
from core.downloader_engine import DownloaderEngine
from core.i18n import I18nManager, SUPPORTED_LANGUAGES, tr
from core.task_manager import TaskManager
from ui.components.format_card_selector import ALL_FORMAT_KEYS
from ui.components.hero_banner import HeroBannerWidget
from ui.components.responsive_container import CenteredPageContainer
from ui.components.styled_dialog import StyledDialog
from ui.components.toast import ToastManager, ToastType
from ui.icons import get_icon, render_svg_pixmap
from ui.theme import PRESET_ACCENTS, ThemeManager, get_contrast_text_color, get_display_font_family


class UpdateWorker(QThread):
    finished = Signal(bool, str)

    def run(self):
        success, msg = DownloaderEngine.update_ytdlp()
        self.finished.emit(success, msg)


class HardwareProbeWorker(QThread):
    finished = Signal(bool, object)

    def __init__(self, ffmpeg_engine):
        super().__init__()
        self.ffmpeg_engine = ffmpeg_engine

    def run(self):
        ok, _ = self.ffmpeg_engine.is_available()
        gpu_info = self.ffmpeg_engine.detect_gpu_acceleration(force_refresh=False)
        self.finished.emit(ok, gpu_info)


class SettingsView(QWidget):
    """View for adjusting software preferences and viewing core system statuses."""

    output_dir_changed = Signal(str)

    def __init__(self, task_manager: TaskManager, parent=None):
        super().__init__(parent)
        self.task_manager = task_manager
        self.config_mgr = ConfigManager()
        self.theme_mgr = ThemeManager()
        self.i18n = I18nManager()
        self.ffmpeg_engine = self.task_manager.ffmpeg_engine
        self._update_thread = None
        self._probe_thread = None
        self._initial_probed = False
        self._card_icon_labels: List[Tuple[QLabel, str]] = []
        self._card_title_labels: List[Tuple[QLabel, str]] = []
        self._field_labels: List[Tuple[QLabel, str]] = []
        self._ffmpeg_ok = None
        self._gpu_info = None

        self._setup_ui()
        self._load_values()
        self.i18n.language_changed.connect(self._on_language_changed)
        self._apply_theme()

    def showEvent(self, event):
        super().showEvent(event)
        if not self._initial_probed:
            self._initial_probed = True
            self._start_initial_probe()

    def _start_initial_probe(self):
        if self._probe_thread and self._probe_thread.isRunning():
            return
        self._probe_thread = HardwareProbeWorker(self.ffmpeg_engine)
        self._probe_thread.finished.connect(self._on_initial_probe_done)
        self._probe_thread.start()

    def _on_initial_probe_done(self, ffmpeg_ok: bool, gpu_info):
        self._ffmpeg_ok = ffmpeg_ok
        self._gpu_info = gpu_info
        self._refresh_status_styles()

    def _make_card_header(self, icon_name: str, title_key: str) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 2)
        row.setSpacing(8)
        icon_lbl = QLabel()
        icon_lbl.setFixedSize(18, 18)
        self._card_icon_labels.append((icon_lbl, icon_name))
        title_lbl = QLabel(tr(title_key))
        title_lbl.setProperty("class", "section_title")
        self._card_title_labels.append((title_lbl, title_key))
        row.addWidget(icon_lbl, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(title_lbl, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addStretch(1)
        return row

    def _make_field_lbl(self, key: str, width: int = 104) -> QLabel:
        lbl = QLabel(tr(key))
        lbl.setProperty("class", "field_label")
        lbl.setFixedWidth(int(round(width * self.theme_mgr.ui_scale)))
        self._field_labels.append((lbl, key))
        return lbl

    def _setup_ui(self):
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        self._page_container = CenteredPageContainer(
            max_width=1020,
            h_margin=32,
            v_margin_top=24,
            v_margin_bottom=28,
            spacing=16,
        )
        layout = self._page_container.content_layout

        # 1. Editorial Page Header (06 / PREFERENCES)
        self.hero_banner = HeroBannerWidget(
            title=tr("set.title"),
            desc=[tr("set.desc")],
            badge_type="settings",
        )
        layout.addWidget(self.hero_banner)

        # Card 1: Output Directory
        self._card1 = QFrame()
        self._card1.setProperty("class", "card")
        c1_layout = QVBoxLayout(self._card1)
        c1_layout.setContentsMargins(20, 16, 20, 16)
        c1_layout.setSpacing(12)
        c1_layout.addLayout(self._make_card_header("folder", "set.card_dir"))

        row1 = QHBoxLayout()
        row1.setSpacing(10)
        lbl_dir = self._make_field_lbl("set.lbl_dir", 104)

        self.out_dir_input = QLineEdit()
        self.out_dir_input.setFixedHeight(36)

        self.browse_dir_btn = QPushButton(tr("common.browse"))
        self.browse_dir_btn.setFixedHeight(36)
        self.browse_dir_btn.setMinimumWidth(104)
        self.browse_dir_btn.setIconSize(QSize(14, 14))
        self.browse_dir_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self.open_dir_btn = QPushButton(tr("common.open_folder"))
        self.open_dir_btn.setFixedHeight(36)
        self.open_dir_btn.setMinimumWidth(116)
        self.open_dir_btn.setIconSize(QSize(14, 14))
        self.open_dir_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        row1.addWidget(lbl_dir)
        row1.addWidget(self.out_dir_input, 1)
        row1.addWidget(self.browse_dir_btn)
        row1.addWidget(self.open_dir_btn)
        c1_layout.addLayout(row1)
        layout.addWidget(self._card1)

        # Card 2: Appearance & Theme Colors & Language
        self._card2 = QFrame()
        self._card2.setProperty("class", "card")
        c2_layout = QVBoxLayout(self._card2)
        c2_layout.setContentsMargins(20, 16, 20, 16)
        c2_layout.setSpacing(12)
        c2_layout.addLayout(self._make_card_header("palette", "set.card_appearance"))

        grid2 = QGridLayout()
        grid2.setHorizontalSpacing(14)
        grid2.setVerticalSpacing(12)
        grid2.setContentsMargins(0, 0, 0, 0)

        grid2.addWidget(self._make_field_lbl("set.lbl_theme_mode", 104), 0, 0)

        self.theme_mode_combo = QComboBox()
        self.theme_mode_combo.setFixedHeight(36)
        self.theme_mode_combo.setMinimumWidth(205)
        self.theme_mode_combo.addItem(tr("set.theme_dark"), "dark")
        self.theme_mode_combo.addItem(tr("set.theme_light"), "light")
        self.theme_mode_combo.addItem(tr("set.theme_system"), "system")
        grid2.addWidget(self.theme_mode_combo, 0, 1)

        grid2.addWidget(self._make_field_lbl("set.lbl_lang", 74), 0, 2)

        self.lang_combo = QComboBox()
        self.lang_combo.setFixedHeight(36)
        for code, display_name in SUPPORTED_LANGUAGES:
            self.lang_combo.addItem(display_name, code)
        grid2.addWidget(self.lang_combo, 0, 3)

        grid2.addWidget(self._make_field_lbl("set.lbl_accent", 104), 1, 0, Qt.AlignmentFlag.AlignTop)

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

        self.custom_color_btn = QPushButton(tr("set.custom_color"))
        self.custom_color_btn.setFixedHeight(32)
        self.custom_color_btn.setIconSize(QSize(14, 14))
        self.custom_color_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.custom_color_btn.clicked.connect(self._pick_custom_color)
        custom_idx = len(PRESET_ACCENTS)
        accent_grid.addWidget(self.custom_color_btn, custom_idx // 3, custom_idx % 3)
        for col in range(3):
            accent_grid.setColumnStretch(col, 1)
        grid2.addLayout(accent_grid, 1, 1, 1, 3)

        grid2.addWidget(self._make_field_lbl("set.lbl_cur_accent", 104), 2, 0)

        cur_box = QHBoxLayout()
        cur_box.setSpacing(10)
        self.cur_color_preview = QLabel()
        self.cur_color_preview.setFixedSize(20, 20)
        self.cur_color_hex = QLabel(self.theme_mgr.accent_color)
        cur_box.addWidget(self.cur_color_preview)
        cur_box.addWidget(self.cur_color_hex)
        cur_box.addStretch(1)
        grid2.addLayout(cur_box, 2, 1, 1, 3)

        lbl_ui_scale = QLabel("介面縮放")
        lbl_ui_scale.setProperty("class", "field_label")
        lbl_ui_scale.setFixedWidth(int(round(104 * self.theme_mgr.ui_scale)))
        grid2.addWidget(lbl_ui_scale, 3, 0)

        self.ui_scale_combo = QComboBox()
        self.ui_scale_combo.setFixedHeight(36)
        self.ui_scale_combo.addItem("自動 (1080p / 2K / 4K)", "auto")
        self.ui_scale_combo.addItem("100% (1080p 標準)", "1.0")
        self.ui_scale_combo.addItem("125% (2K 推薦)", "1.25")
        self.ui_scale_combo.addItem("150% (2K / 4K)", "1.5")
        self.ui_scale_combo.addItem("175% (4K 推薦)", "1.75")
        self.ui_scale_combo.addItem("200% (4K 大字)", "2.0")
        self.ui_scale_combo.currentIndexChanged.connect(self._on_ui_scale_changed)
        grid2.addWidget(self.ui_scale_combo, 3, 1, 1, 3)

        grid2.setColumnStretch(1, 3)
        grid2.setColumnStretch(3, 2)
        c2_layout.addLayout(grid2)
        layout.addWidget(self._card2)

        # Card 3: Download, Task Queue & GPU Encoding
        self._card3 = QFrame()
        self._card3.setProperty("class", "card")
        c3_layout = QVBoxLayout(self._card3)
        c3_layout.setContentsMargins(20, 16, 20, 16)
        c3_layout.setSpacing(12)
        c3_layout.addLayout(self._make_card_header("sliders", "set.card_queue"))

        grid3 = QGridLayout()
        grid3.setHorizontalSpacing(14)
        grid3.setVerticalSpacing(12)
        grid3.setContentsMargins(0, 0, 0, 0)

        grid3.addWidget(self._make_field_lbl("set.lbl_conc", 104), 0, 0)

        self.concurrency_spin = QSpinBox()
        self.concurrency_spin.setRange(1, 8)
        self.concurrency_spin.setValue(3)
        self.concurrency_spin.setFixedHeight(36)
        grid3.addWidget(self.concurrency_spin, 0, 1)

        grid3.addWidget(self._make_field_lbl("set.lbl_pref_fmt", 112), 0, 2)

        self.pref_fmt_combo = QComboBox()
        self.pref_fmt_combo.setFixedHeight(36)
        for fk in ALL_FORMAT_KEYS:
            label = f"{fk} (MMD)" if fk in ("WAV", "AVI") else fk
            self.pref_fmt_combo.addItem(label, fk)
        grid3.addWidget(self.pref_fmt_combo, 0, 3)

        grid3.addWidget(self._make_field_lbl("set.lbl_gpu", 104), 1, 0)

        self.gpu_enable_check = QCheckBox(tr("set.chk_gpu"))
        self.gpu_enable_check.setChecked(True)
        grid3.addWidget(self.gpu_enable_check, 1, 1, 1, 3)

        self.gpu_backend_combo = QComboBox()
        self.gpu_backend_combo.setFixedHeight(36)
        self.gpu_backend_combo.setMinimumWidth(185)
        self.gpu_backend_combo.addItem(tr("set.gpu_auto"), "auto")
        self.gpu_backend_combo.addItem("NVIDIA NVENC", "nvenc")
        self.gpu_backend_combo.addItem("Intel QSV", "qsv")
        self.gpu_backend_combo.addItem("AMD AMF", "amf")
        self.gpu_backend_combo.addItem(tr("set.gpu_cpu"), "cpu")
        grid3.addWidget(self.gpu_backend_combo, 2, 1, 1, 3)

        grid3.setColumnStretch(1, 1)
        grid3.setColumnStretch(3, 1)
        c3_layout.addLayout(grid3)
        layout.addWidget(self._card3)

        # Card 4: Core Engine Status
        self._card4 = QFrame()
        self._card4.setProperty("class", "card")
        c4_layout = QVBoxLayout(self._card4)
        c4_layout.setContentsMargins(20, 16, 20, 16)
        c4_layout.setSpacing(12)
        c4_layout.addLayout(self._make_card_header("cpu", "set.card_engine"))

        grid4 = QGridLayout()
        grid4.setHorizontalSpacing(14)
        grid4.setVerticalSpacing(10)
        grid4.setContentsMargins(0, 0, 0, 0)

        grid4.addWidget(self._make_field_lbl("set.lbl_ffmpeg", 120), 0, 0)

        self.ffmpeg_status_lbl = QLabel(tr("set.checking"))
        self.ffmpeg_status_lbl.setWordWrap(True)
        grid4.addWidget(self.ffmpeg_status_lbl, 0, 1, 1, 2)

        grid4.addWidget(self._make_field_lbl("set.lbl_gpu_eng", 120), 1, 0)

        self.gpu_status_lbl = QLabel(tr("set.checking"))
        self.gpu_status_lbl.setWordWrap(True)
        grid4.addWidget(self.gpu_status_lbl, 1, 1)

        self.gpu_retest_btn = QPushButton(tr("set.retest_gpu"))
        self.gpu_retest_btn.setFixedHeight(32)
        self.gpu_retest_btn.setMinimumWidth(106)
        self.gpu_retest_btn.setIconSize(QSize(14, 14))
        self.gpu_retest_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        grid4.addWidget(self.gpu_retest_btn, 1, 2)

        grid4.addWidget(self._make_field_lbl("set.lbl_ytdlp", 120), 2, 0)

        self.ytdlp_status_lbl = QLabel(tr("set.ytdlp_ok"))
        self.ytdlp_status_lbl.setWordWrap(True)
        grid4.addWidget(self.ytdlp_status_lbl, 2, 1)

        self.update_ytdlp_btn = QPushButton(tr("set.check_update"))
        self.update_ytdlp_btn.setFixedHeight(32)
        self.update_ytdlp_btn.setMinimumWidth(106)
        self.update_ytdlp_btn.setIconSize(QSize(14, 14))
        self.update_ytdlp_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        grid4.addWidget(self.update_ytdlp_btn, 2, 2)

        grid4.setColumnStretch(1, 1)
        c4_layout.addLayout(grid4)
        layout.addWidget(self._card4)

        # Card 5: About
        self._card5 = QFrame()
        self._card5.setProperty("class", "card")
        c5_layout = QVBoxLayout(self._card5)
        c5_layout.setContentsMargins(20, 16, 20, 16)
        c5_layout.setSpacing(8)
        c5_layout.addLayout(self._make_card_header("info", "set.card_about"))

        self.about_desc = QLabel(tr("set.about_desc"))
        self.about_desc.setProperty("class", "muted")
        self.about_desc.setWordWrap(True)
        c5_layout.addWidget(self.about_desc)
        layout.addWidget(self._card5)

        # Save Button (right-aligned)
        save_row = QHBoxLayout()
        save_row.setContentsMargins(0, 4, 0, 0)
        save_row.addStretch(1)
        self.save_btn = QPushButton(tr("set.btn_save"))
        self.save_btn.setProperty("class", "primary")
        self.save_btn.setFixedHeight(42)
        self.save_btn.setMinimumWidth(200)
        self.save_btn.setIconSize(QSize(16, 16))
        self.save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        save_row.addWidget(self.save_btn)
        layout.addLayout(save_row)

        layout.addStretch(1)

        scroll.setWidget(self._page_container)
        outer_layout.addWidget(scroll)

        self.browse_dir_btn.clicked.connect(self._browse_dir)
        self.open_dir_btn.clicked.connect(self._open_dir)
        self.save_btn.clicked.connect(self._save_settings)
        self.update_ytdlp_btn.clicked.connect(self._trigger_ytdlp_update)
        self.gpu_retest_btn.clicked.connect(self._retest_gpu)
        self.gpu_enable_check.toggled.connect(self.gpu_backend_combo.setEnabled)
        self.theme_mode_combo.currentIndexChanged.connect(self._on_theme_mode_changed)
        self.lang_combo.currentIndexChanged.connect(self._on_lang_combo_changed)
        self.theme_mgr.theme_changed.connect(self._on_theme_changed)

    def _load_values(self):
        cfg = self.config_mgr.get()
        self.out_dir_input.setText(cfg.output_dir)
        self.concurrency_spin.setValue(cfg.max_concurrent_tasks)

        mode_idx = self.theme_mode_combo.findData(cfg.theme_mode)
        self.theme_mode_combo.blockSignals(True)
        self.theme_mode_combo.setCurrentIndex(mode_idx if mode_idx >= 0 else 1)
        self.theme_mode_combo.blockSignals(False)

        lang_idx = self.lang_combo.findData(self.i18n.get_language())
        self.lang_combo.blockSignals(True)
        if lang_idx >= 0:
            self.lang_combo.setCurrentIndex(lang_idx)
        self.lang_combo.blockSignals(False)

        pref = (getattr(cfg, "preferred_format", "WAV") or "WAV").upper()
        p_idx = self.pref_fmt_combo.findData(pref)
        if p_idx >= 0:
            self.pref_fmt_combo.setCurrentIndex(p_idx)

        gpu_enabled = getattr(cfg, "use_gpu_acceleration", True)
        self.gpu_enable_check.setChecked(gpu_enabled)
        self.gpu_backend_combo.setEnabled(gpu_enabled)
        b_idx = self.gpu_backend_combo.findData(getattr(cfg, "gpu_backend", "auto"))
        if b_idx >= 0:
            self.gpu_backend_combo.setCurrentIndex(b_idx)
        self._update_accent_preview(self.theme_mgr.accent_color)

        scale_pref = str(getattr(cfg, "ui_scale", "auto") or "auto").lower()
        s_idx = self.ui_scale_combo.findData(scale_pref)
        self.ui_scale_combo.blockSignals(True)
        if s_idx >= 0:
            self.ui_scale_combo.setCurrentIndex(s_idx)
        self.ui_scale_combo.blockSignals(False)

    def _on_ui_scale_changed(self, _idx: int):
        val = self.ui_scale_combo.currentData()
        if val:
            self.theme_mgr.set_ui_scale(str(val))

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
        self.hero_banner.set_eyebrow(tr("eyebrow.settings"))
        self.hero_banner.set_title(tr("set.title"))
        self.hero_banner.set_desc([tr("set.desc")])
        for lbl, key in self._card_title_labels:
            lbl.setText(tr(key))
        for lbl, key in self._field_labels:
            lbl.setText(tr(key))
        self.browse_dir_btn.setText(tr("common.browse"))
        self.open_dir_btn.setText(tr("common.open_folder"))
        self.theme_mode_combo.setItemText(0, tr("set.theme_dark"))
        self.theme_mode_combo.setItemText(1, tr("set.theme_light"))
        self.theme_mode_combo.setItemText(2, tr("set.theme_system"))
        self.custom_color_btn.setText(tr("set.custom_color"))
        self.gpu_enable_check.setText(tr("set.chk_gpu"))
        self.gpu_backend_combo.setItemText(0, tr("set.gpu_auto"))
        self.gpu_backend_combo.setItemText(4, tr("set.gpu_cpu"))
        self.gpu_retest_btn.setText(tr("set.retest_gpu"))
        self.update_ytdlp_btn.setText(tr("set.check_update"))
        self.refresh_ytdlp_status(getattr(self, "_ytdlp_version", None))
        self.about_desc.setText(tr("set.about_desc"))
        self.save_btn.setText(tr("set.btn_save"))
        self._refresh_status_styles()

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
        col = QColorDialog.getColor(initial, self, tr("set.custom_color"))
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

    def _on_theme_mode_changed(self, _idx: int):
        mode = self.theme_mode_combo.currentData() or "light"
        self.theme_mgr.set_theme_mode(mode)

    def _on_theme_changed(self, mode: str, accent: str):
        target_idx = self.theme_mode_combo.findData(self.theme_mgr.theme_mode)
        self.theme_mode_combo.blockSignals(True)
        if target_idx >= 0:
            self.theme_mode_combo.setCurrentIndex(target_idx)
        self.theme_mode_combo.blockSignals(False)
        self._apply_theme()

    def _refresh_status_styles(self):
        t = self.theme_mgr.tokens()
        if self._ffmpeg_ok is True:
            self.ffmpeg_status_lbl.setText(tr("set.ffmpeg_ok"))
            self.ffmpeg_status_lbl.setStyleSheet(f"color: {t['success']}; font-weight: 600; background: transparent;")
        elif self._ffmpeg_ok is False:
            self.ffmpeg_status_lbl.setText(tr("set.ffmpeg_err"))
            self.ffmpeg_status_lbl.setStyleSheet(f"color: {t['danger']}; font-weight: 600; background: transparent;")

        if self._gpu_info is not None:
            if self._gpu_info.has_gpu and self.gpu_enable_check.isChecked():
                self.gpu_status_lbl.setText(tr("set.gpu_enabled", name=self._gpu_info.name))
                self.gpu_status_lbl.setStyleSheet(f"color: {t['accent_title']}; font-weight: 700; background: transparent;")
            else:
                self.gpu_status_lbl.setText(tr("set.gpu_cpu_mode"))
                self.gpu_status_lbl.setStyleSheet(f"color: {t['text_secondary']}; font-weight: 500; background: transparent;")

    def _check_ffmpeg(self):
        ok, _ = self.ffmpeg_engine.is_available()
        self._ffmpeg_ok = ok
        self._refresh_status_styles()

    def _selected_gpu_backend(self) -> str:
        return self.gpu_backend_combo.currentData() or "auto"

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
        self.gpu_status_lbl.setText(tr("set.checking"))
        self.gpu_status_lbl.setStyleSheet(f"color: {t['warning']}; font-weight: 600; background: transparent;")
        self._check_gpu(force_refresh=True, use_ui_selection=True)
        ToastManager.show_toast(
            self,
            title=tr("set.toast_gpu_title"),
            message=self.gpu_status_lbl.text(),
            toast_type=ToastType.INFO,
        )

    def sync_output_dir(self, folder: str):
        self.out_dir_input.setText(folder)

    def _browse_dir(self):
        dir_path = QFileDialog.getExistingDirectory(self, tr("dl.select_folder"), self.out_dir_input.text())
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
            StyledDialog.warning(self, tr("common.warning"), tr("set.dir_missing_msg", path=p))

    def refresh_ytdlp_status(self, version: str | None = None):
        if version:
            self._ytdlp_version = version
        ver = version or getattr(self, "_ytdlp_version", None)
        base = tr("set.ytdlp_ok")
        self.ytdlp_status_lbl.setText(f"{base} · v{ver}" if ver else base)

    def _trigger_ytdlp_update(self):
        self.update_ytdlp_btn.setEnabled(False)
        self.update_ytdlp_btn.setText(tr("set.checking"))
        self._update_thread = UpdateWorker()
        self._update_thread.finished.connect(self._on_update_finished)
        self._update_thread.start()

    def _on_update_finished(self, success: bool, msg: str):
        self.update_ytdlp_btn.setEnabled(True)
        self.update_ytdlp_btn.setText(tr("set.check_update"))
        if success:
            try:
                from core.ytdlp_updater import get_installed_ytdlp_version
                self.refresh_ytdlp_status(get_installed_ytdlp_version())
            except Exception:
                pass
        ToastManager.show_toast(
            self,
            title="yt-dlp",
            message=msg,
            toast_type=ToastType.SUCCESS if success else ToastType.INFO,
        )

    def _save_settings(self):
        out_dir = self.out_dir_input.text().strip()
        if not out_dir:
            StyledDialog.warning(self, tr("common.input_error"), tr("set.dir_empty_msg"))
            return

        cfg = self.config_mgr.get()
        cfg.output_dir = out_dir
        cfg.max_concurrent_tasks = self.concurrency_spin.value()
        cfg.use_gpu_acceleration = self.gpu_enable_check.isChecked()
        cfg.gpu_backend = self._selected_gpu_backend()
        cfg.preferred_format = self.pref_fmt_combo.currentData() or "WAV"
        cfg.language = self.lang_combo.currentData() or self.i18n.get_language()

        self.config_mgr.save(cfg)
        self.task_manager.set_max_workers(cfg.max_concurrent_tasks)
        self.output_dir_changed.emit(out_dir)
        self._check_gpu(force_refresh=True)

        ToastManager.show_toast(
            self,
            title=tr("set.toast_saved_title"),
            message=tr("set.toast_saved_msg"),
            toast_type=ToastType.SUCCESS,
        )

    def closeEvent(self, event):
        if self._probe_thread and self._probe_thread.isRunning():
            self._probe_thread.quit()
            self._probe_thread.wait(1000)
        if self._update_thread and self._update_thread.isRunning():
            self._update_thread.quit()
            self._update_thread.wait(500)
        super().closeEvent(event)
