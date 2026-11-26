"""
Multi-Platform Media Downloader View for MMD Audio Downloader.
Supports YouTube, Bilibili, Niconico, single and batch URL downloading,
media metadata & 16:9 thumbnail preview, spacious 3x2 format selector,
clean non-clipped 2-column parameter cards, GPU-accelerated video options,
and live download progress tracking in both Light and Dark editorial themes.
"""

import re
from pathlib import Path
from typing import List, Optional, Tuple
from PySide6.QtCore import QSize, Qt, QThread, Signal
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.config import ConfigManager
from core.downloader_engine import DownloaderEngine, ParsedMediaItem
from core.task_manager import TaskItem, TaskManager, TaskStatus, TaskType
from core.utils import format_bytes, format_speed, format_time
from ui.components.format_card_selector import FormatCardSelector
from ui.components.hero_banner import PageHeaderWidget
from ui.components.thumbnail_widget import ThumbnailWidget
from ui.components.toast import ToastManager, ToastType
from ui.icons import get_icon, render_svg_pixmap
from ui.theme import ThemeManager, get_display_font_family


class ParseWorker(QThread):
    finished = Signal(list)
    error = Signal(str)

    def __init__(self, downloader: DownloaderEngine, url: str):
        super().__init__()
        self.downloader = downloader
        self.url = url

    def run(self):
        try:
            items = self.downloader.parse_url(self.url)
            self.finished.emit(items)
        except Exception as e:
            self.error.emit(str(e))


class DownloadView(QWidget):
    """View for parsing and downloading online media."""

    view_tasks_requested = Signal()
    output_dir_changed = Signal(str)

    def __init__(self, task_manager: TaskManager, parent=None):
        super().__init__(parent)
        self.task_manager = task_manager
        self.config_mgr = ConfigManager()
        self.theme_mgr = ThemeManager()
        self.downloader = self.task_manager.downloader_engine
        self.current_parsed_items: List[ParsedMediaItem] = []
        self._parse_thread: Optional[ParseWorker] = None
        self._active_task_id: Optional[str] = None
        self._save_inputs: List[QLineEdit] = []
        self._browse_buttons: List[QPushButton] = []

        self._setup_ui()
        self._restore_preferences()
        self._connect_task_signals()
        self.theme_mgr.theme_changed.connect(self._on_theme_changed)
        self._apply_theme()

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
        self.page_header = PageHeaderWidget(
            title="影音下載",
            desc=[
                "支援 YouTube、Bilibili、Niconico 等平台，解析影片縮圖與可用畫質，下載為 WAV、MP3、MP4、FLAC、M4A 或 MKV。"
            ],
            badge_type="download",
        )
        layout.addWidget(self.page_header)

        # 2. URL Input Card (Single & Batch toggle)
        url_card = QFrame()
        url_card.setProperty("class", "card")
        url_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        url_layout = QVBoxLayout(url_card)
        url_layout.setContentsMargins(18, 14, 18, 14)
        url_layout.setSpacing(10)

        input_bar = QHBoxLayout()
        input_bar.setSpacing(10)

        self.link_icon = QLabel()
        self.link_icon.setFixedSize(18, 18)
        input_bar.addWidget(self.link_icon, 0, Qt.AlignmentFlag.AlignVCenter)

        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("輸入或貼上影音網址（例如：https://www.youtube.com/watch?v=...）")
        self.url_input.setFixedHeight(38)
        self.url_input.textChanged.connect(self._on_url_text_changed)
        self.url_input.returnPressed.connect(self._start_parse)
        input_bar.addWidget(self.url_input, 1)

        self.paste_btn = QPushButton("貼上")
        self.paste_btn.setFixedHeight(38)
        self.paste_btn.setMinimumWidth(84)
        self.paste_btn.setIconSize(QSize(14, 14))
        self.paste_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.paste_btn.clicked.connect(self._paste_clipboard)
        input_bar.addWidget(self.paste_btn)

        self.batch_toggle_btn = QPushButton("批次多網址")
        self.batch_toggle_btn.setProperty("class", "toggle_btn")
        self.batch_toggle_btn.setCheckable(True)
        self.batch_toggle_btn.setFixedHeight(38)
        self.batch_toggle_btn.setMinimumWidth(112)
        self.batch_toggle_btn.setIconSize(QSize(14, 14))
        self.batch_toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.batch_toggle_btn.toggled.connect(self._toggle_batch_mode)
        input_bar.addWidget(self.batch_toggle_btn)

        self.parse_btn = QPushButton("解析資訊")
        self.parse_btn.setProperty("class", "accent")
        self.parse_btn.setFixedHeight(38)
        self.parse_btn.setMinimumWidth(108)
        self.parse_btn.setIconSize(QSize(14, 14))
        self.parse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.parse_btn.clicked.connect(self._start_parse)
        input_bar.addWidget(self.parse_btn)

        url_layout.addLayout(input_bar)

        self.batch_url_edit = QPlainTextEdit()
        self.batch_url_edit.setPlaceholderText("每行一個網址，可一次貼上多個影音網址進行批次下載...\nhttps://...\nhttps://...")
        self.batch_url_edit.setFixedHeight(92)
        self.batch_url_edit.setVisible(False)
        url_layout.addWidget(self.batch_url_edit)

        layout.addWidget(url_card)

        # 3. Parsed Media Preview Card
        self.preview_card = QFrame()
        self.preview_card.setProperty("class", "hero_card")
        self.preview_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.preview_card.setVisible(False)
        preview_layout = QHBoxLayout(self.preview_card)
        preview_layout.setContentsMargins(16, 14, 18, 14)
        preview_layout.setSpacing(16)

        self.thumb_widget = ThumbnailWidget(width=176, height=99, parent=self.preview_card)
        preview_layout.addWidget(self.thumb_widget)

        middle_info = QVBoxLayout()
        middle_info.setSpacing(7)
        middle_info.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        self.preview_platform_tag = QLabel("YouTube")
        middle_info.addWidget(self.preview_platform_tag, 0, Qt.AlignmentFlag.AlignLeft)

        self.preview_title = QLabel("影片標題")
        self.preview_title.setWordWrap(True)
        middle_info.addWidget(self.preview_title)

        self.preview_meta = QLabel("時長：--  |  解析品質：最高  |  來源：--")
        self.preview_meta.setProperty("class", "muted")
        middle_info.addWidget(self.preview_meta)
        preview_layout.addLayout(middle_info, 1)

        layout.addWidget(self.preview_card)

        # 4. Format Card Selector (3x2 Spacious Editorial Grid)
        self.fmt_title = QLabel("輸出格式")
        self.fmt_title.setProperty("class", "section_title")
        layout.addWidget(self.fmt_title)

        self.format_selector = FormatCardSelector(
            default_format="WAV",
            formats=["WAV", "MP3", "MP4", "FLAC", "M4A", "MKV"],
            parent=self,
        )
        self.format_selector.format_changed.connect(self._on_format_changed)
        layout.addWidget(self.format_selector)

        # 5. Dynamic Parameter Stack (Spacious 2-column layout — ZERO clipping!)
        self.param_stack = QStackedWidget()
        self.param_stack.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        self.page_wav = self._create_wav_param_page()
        self.page_mp3 = self._create_mp3_param_page()
        self.page_mp4 = self._create_mp4_param_page()
        self.page_flac = self._create_flac_param_page()
        self.page_m4a = self._create_m4a_param_page()
        self.page_mkv = self._create_mkv_param_page()

        for page in (
            self.page_wav,
            self.page_mp3,
            self.page_mp4,
            self.page_flac,
            self.page_m4a,
            self.page_mkv,
        ):
            self.param_stack.addWidget(page)

        layout.addWidget(self.param_stack)

        # 6. Full-Width Primary CTA Button
        self.download_btn = QPushButton("立即下載 WAV")
        self.download_btn.setProperty("class", "primary")
        self.download_btn.setFixedHeight(46)
        self.download_btn.setIconSize(QSize(17, 17))
        self.download_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.download_btn.clicked.connect(self._start_download)
        layout.addWidget(self.download_btn)

        # 7. Active Task Progress Section
        self.task_section = QWidget()
        self.task_section.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        task_sec_layout = QVBoxLayout(self.task_section)
        task_sec_layout.setContentsMargins(0, 4, 0, 0)
        task_sec_layout.setSpacing(8)

        self.task_sec_title = QLabel("目前下載任務")
        self.task_sec_title.setProperty("class", "section_title")
        task_sec_layout.addWidget(self.task_sec_title)

        self.active_task_card = QFrame()
        self.active_task_card.setProperty("class", "card")
        active_layout = QHBoxLayout(self.active_task_card)
        active_layout.setContentsMargins(16, 12, 16, 12)
        active_layout.setSpacing(14)

        self.active_thumb = QLabel()
        self.active_thumb.setFixedSize(56, 42)
        self.active_thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        active_layout.addWidget(self.active_thumb)

        middle_task = QVBoxLayout()
        middle_task.setSpacing(3)
        self.active_title_lbl = QLabel("等候任務中...")
        self.active_title_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.active_sub_lbl = QLabel("WAV (PCM 16-bit / 44.1 kHz / Stereo)")
        self.active_sub_lbl.setProperty("class", "muted")
        middle_task.addWidget(self.active_title_lbl)
        middle_task.addWidget(self.active_sub_lbl)
        active_layout.addLayout(middle_task, 1)

        right_v = QVBoxLayout()
        right_v.setSpacing(5)
        stats_top = QHBoxLayout()
        self.active_bytes_lbl = QLabel("")
        self.active_bytes_lbl.setProperty("class", "muted")
        self.active_pct_lbl = QLabel("0%")
        stats_top.addWidget(self.active_bytes_lbl)
        stats_top.addStretch(1)
        stats_top.addWidget(self.active_pct_lbl)
        right_v.addLayout(stats_top)

        self.active_progress_bar = QProgressBar()
        self.active_progress_bar.setRange(0, 100)
        self.active_progress_bar.setValue(0)
        self.active_progress_bar.setFixedHeight(6)
        right_v.addWidget(self.active_progress_bar)

        self.active_speed_eta_lbl = QLabel("準備下載中...")
        self.active_speed_eta_lbl.setProperty("class", "muted")
        right_v.addWidget(self.active_speed_eta_lbl)
        active_layout.addLayout(right_v, 1)

        # Working action buttons: Open Task Manager & Cancel
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.active_tasks_btn = QPushButton("任務佇列")
        self.active_tasks_btn.setFixedHeight(32)
        self.active_tasks_btn.setMinimumWidth(88)
        self.active_tasks_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.active_tasks_btn.clicked.connect(self.view_tasks_requested.emit)

        self.active_cancel_btn = QPushButton("取消")
        self.active_cancel_btn.setProperty("class", "danger")
        self.active_cancel_btn.setFixedHeight(32)
        self.active_cancel_btn.setMinimumWidth(68)
        self.active_cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.active_cancel_btn.clicked.connect(self._cancel_active_task)

        btn_row.addWidget(self.active_tasks_btn)
        btn_row.addWidget(self.active_cancel_btn)
        active_layout.addLayout(btn_row)

        task_sec_layout.addWidget(self.active_task_card)
        self.task_section.setVisible(False)
        layout.addWidget(self.task_section)

        layout.addStretch(1)

        scroll.setWidget(content)
        outer_layout.addWidget(scroll)

    # ---------------- Parameter Card Builder (Clean 2-Column Grid) ----------------
    def _build_param_card(
        self,
        header_text: str,
        fields: List[Tuple[str, QWidget]],
    ) -> Tuple[QWidget, QLineEdit]:
        container = QWidget()
        v = QVBoxLayout(container)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        card = QFrame()
        card.setProperty("class", "card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(20, 16, 20, 16)
        card_layout.setSpacing(12)

        title = QLabel(header_text)
        title.setProperty("class", "section_title")
        card_layout.addWidget(title)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(10)

        for idx, (label_text, widget) in enumerate(fields):
            row = idx // 2
            col_pair = (idx % 2) * 2
            lbl = QLabel(label_text)
            lbl.setProperty("class", "field_label")
            lbl.setFixedWidth(74)
            widget.setFixedHeight(36)
            grid.addWidget(lbl, row, col_pair)
            grid.addWidget(widget, row, col_pair + 1)

        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)

        # Save Directory row spanning full width cleanly
        save_row_idx = (len(fields) + 1) // 2
        lbl_save = QLabel("儲存位置")
        lbl_save.setProperty("class", "field_label")
        lbl_save.setFixedWidth(74)

        save_wrap = QHBoxLayout()
        save_wrap.setSpacing(10)
        save_input = QLineEdit(self.config_mgr.get().output_dir)
        save_input.setReadOnly(True)
        save_input.setFixedHeight(36)
        self._save_inputs.append(save_input)

        browse_btn = QPushButton("瀏覽目錄")
        browse_btn.setFixedHeight(36)
        browse_btn.setMinimumWidth(104)
        browse_btn.setIconSize(QSize(14, 14))
        browse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        browse_btn.clicked.connect(self._browse_save_directory)
        self._browse_buttons.append(browse_btn)

        save_wrap.addWidget(save_input, 1)
        save_wrap.addWidget(browse_btn)

        grid.addWidget(lbl_save, save_row_idx, 0)
        grid.addLayout(save_wrap, save_row_idx, 1, 1, 3)

        card_layout.addLayout(grid)
        v.addWidget(card)
        return container, save_input

    def _create_wav_param_page(self) -> QWidget:
        self.wav_sr_combo = QComboBox()
        self.wav_sr_combo.addItems(["44,100 Hz (MMD 標準音質)", "48,000 Hz"])

        self.wav_bit_combo = QComboBox()
        self.wav_bit_combo.addItems(["16-bit Signed PCM (MMD)", "24-bit PCM", "32-bit Float PCM"])

        self.wav_ch_combo = QComboBox()
        self.wav_ch_combo.addItems(["Stereo 雙聲道 (MMD 預設)", "Mono 單聲道"])

        page, self.wav_save_input = self._build_param_card(
            "WAV 輸出設定（MMD 最佳相容建議）",
            [
                ("採樣頻率", self.wav_sr_combo),
                ("位元深度", self.wav_bit_combo),
                ("聲道配置", self.wav_ch_combo),
            ],
        )
        return page

    def _create_mp3_param_page(self) -> QWidget:
        self.mp3_quality_combo = QComboBox()
        self.mp3_quality_combo.addItems([
            "320 kbps (最高品質 · 推薦)",
            "256 kbps (極佳品質)",
            "192 kbps (標準音質)",
            "128 kbps (省空間容量)",
        ])

        self.mp3_enc_combo = QComboBox()
        self.mp3_enc_combo.addItems(["LAME MP3 (立體聲)", "LAME (Joint Stereo)"])

        self.mp3_ch_combo = QComboBox()
        self.mp3_ch_combo.addItems(["Stereo 雙聲道 (預設)", "Mono 單聲道"])

        page, self.mp3_save_input = self._build_param_card(
            "MP3 輸出音質設定",
            [
                ("位元率", self.mp3_quality_combo),
                ("編碼引擎", self.mp3_enc_combo),
                ("聲道配置", self.mp3_ch_combo),
            ],
        )
        return page

    def _create_mp4_param_page(self) -> QWidget:
        self.mp4_res_combo = QComboBox()
        self.mp4_res_combo.addItems([
            "最佳可用畫質 (自動最高)",
            "2160p (4K UHD)",
            "1440p (2K QHD)",
            "1080p (Full HD)",
            "720p (HD)",
            "480p (SD)",
        ])

        self.mp4_vcodec_combo = QComboBox()
        self.mp4_vcodec_combo.addItems(["H.264 / AVC (GPU 加速)", "HEVC / H.265 (GPU 加速)", "AV1 (高壓縮 · GPU)"])

        self.mp4_acodec_combo = QComboBox()
        self.mp4_acodec_combo.addItems(["AAC (320 kbps 高音質)", "AAC (192 kbps)", "保留原始音軌"])

        page, self.mp4_save_input = self._build_param_card(
            "MP4 影片輸出設定（完整影像與音訊）",
            [
                ("影片畫質", self.mp4_res_combo),
                ("視訊編碼", self.mp4_vcodec_combo),
                ("音訊編碼", self.mp4_acodec_combo),
            ],
        )
        return page

    def _create_flac_param_page(self) -> QWidget:
        self.flac_level_combo = QComboBox()
        self.flac_level_combo.addItems(["層級 5 (標準平衡 · 推薦)", "層級 8 (最大壓縮)", "層級 0 (最快編碼)"])

        self.flac_sr_combo = QComboBox()
        self.flac_sr_combo.addItems(["原始保留 (無失真)", "44,100 Hz (CD 標準)", "48,000 Hz"])

        self.flac_bit_combo = QComboBox()
        self.flac_bit_combo.addItems(["原始保留 (自適應)", "16-bit PCM", "24-bit Studio Master"])

        page, self.flac_save_input = self._build_param_card(
            "FLAC 無損音訊設定",
            [
                ("壓縮層級", self.flac_level_combo),
                ("採樣頻率", self.flac_sr_combo),
                ("位元深度", self.flac_bit_combo),
            ],
        )
        return page

    def _create_m4a_param_page(self) -> QWidget:
        self.m4a_quality_combo = QComboBox()
        self.m4a_quality_combo.addItems(["256 kbps (iTunes 推薦)", "320 kbps (最高音質)", "192 kbps (標準音質)"])

        self.m4a_ch_combo = QComboBox()
        self.m4a_ch_combo.addItems(["Stereo 雙聲道", "Mono 單聲道"])

        self.m4a_cont_combo = QComboBox()
        self.m4a_cont_combo.addItems(["M4A (Apple 標準容器)", "MP4 Audio"])

        page, self.m4a_save_input = self._build_param_card(
            "M4A (AAC) 輸出設定",
            [
                ("音訊位元率", self.m4a_quality_combo),
                ("聲道配置", self.m4a_ch_combo),
                ("容器封裝", self.m4a_cont_combo),
            ],
        )
        return page

    def _create_mkv_param_page(self) -> QWidget:
        self.mkv_res_combo = QComboBox()
        self.mkv_res_combo.addItems([
            "最佳可用畫質 (自動最高)",
            "2160p (4K UHD)",
            "1440p (2K QHD)",
            "1080p (Full HD)",
            "720p (HD)",
            "480p (SD)",
        ])

        self.mkv_vcodec_combo = QComboBox()
        self.mkv_vcodec_combo.addItems(["原始串流無損封裝 (極速)", "H.264 / AVC (GPU 加速)", "HEVC / H.265 (GPU 加速)"])

        self.mkv_acodec_combo = QComboBox()
        self.mkv_acodec_combo.addItems(["保留原始音軌", "AAC (320 kbps)", "FLAC (無損音軌)"])

        page, self.mkv_save_input = self._build_param_card(
            "MKV 影片輸出設定（多聲軌高畫質容器）",
            [
                ("影片畫質", self.mkv_res_combo),
                ("視訊編碼", self.mkv_vcodec_combo),
                ("音訊編碼", self.mkv_acodec_combo),
            ],
        )
        return page

    def _apply_theme(self):
        t = self.theme_mgr.tokens()
        disp = get_display_font_family()

        batch_on = self.batch_toggle_btn.isChecked()
        self.link_icon.setPixmap(render_svg_pixmap("link", t["accent_title"], 17))
        self.paste_btn.setIcon(get_icon("clipboard", t["text_primary"], 14))
        self.batch_toggle_btn.setIcon(get_icon("layers", t["accent_title"] if batch_on else t["text_primary"], 14))
        self.parse_btn.setIcon(get_icon("search", t["text_muted"] if batch_on else t["accent_text"], 14))
        self.download_btn.setIcon(get_icon("download", t["cta_text"], 17))
        self.active_tasks_btn.setIcon(get_icon("tasks", t["text_primary"], 14))
        self.active_cancel_btn.setIcon(get_icon("close", t["danger"], 13))

        for btn in self._browse_buttons:
            btn.setIcon(get_icon("folder", t["text_primary"], 14))

        self.preview_title.setStyleSheet(
            f"font-size: 15px; font-weight: 700; color: {t['text_primary']}; background: transparent;"
        )
        self.preview_platform_tag.setStyleSheet(
            f'font-family: "{disp}", sans-serif; font-size: 11.5px; font-weight: 700; letter-spacing: 1px; '
            f"background-color: {t['accent_soft']}; color: {t['accent_title']}; "
            f"border: 1px solid {t['accent_border']}; border-radius: 3px; padding: 2px 8px;"
        )
        self.active_title_lbl.setStyleSheet(
            f"font-size: 13.5px; font-weight: 700; color: {t['text_primary']}; background: transparent;"
        )
        self.active_pct_lbl.setStyleSheet(
            f'font-family: "{disp}", sans-serif; font-size: 14px; font-weight: 700; '
            f"color: {t['accent_title']}; background: transparent;"
        )
        if self.active_thumb.pixmap() is None or self.active_thumb.pixmap().isNull():
            self.active_thumb.setPixmap(render_svg_pixmap("download", t["accent_title"], 20))
        self.active_thumb.setStyleSheet(
            f"background-color: {t['accent_soft']}; border: 1px solid {t['accent_border']}; border-radius: 5px;"
        )

    def _on_theme_changed(self, mode: str, accent: str):
        self._apply_theme()

    def _toggle_batch_mode(self, checked: bool):
        self.batch_url_edit.setVisible(checked)
        self.url_input.setEnabled(not checked)
        self.parse_btn.setEnabled(not checked)
        t = self.theme_mgr.tokens()
        self.batch_toggle_btn.setIcon(get_icon("layers", t["accent_title"] if checked else t["text_primary"], 14))
        self.parse_btn.setIcon(get_icon("search", t["text_muted"] if checked else t["accent_text"], 14))
        if checked:
            self.preview_card.setVisible(False)
            self.batch_url_edit.setFocus()

    def sync_output_dir(self, folder: str):
        """Synchronize output directory fields when updated from SettingsView."""
        for inp in self._save_inputs:
            inp.setText(folder)

    def _browse_save_directory(self):
        folder = QFileDialog.getExistingDirectory(self, "選取儲存資料夾", self.config_mgr.get().output_dir)
        if folder:
            cfg = self.config_mgr.get()
            cfg.output_dir = folder
            self.config_mgr.save(cfg)
            self.sync_output_dir(folder)
            self.output_dir_changed.emit(folder)

    def _paste_clipboard(self):
        clip_text = QApplication.clipboard().text().strip()
        if clip_text:
            if self.batch_url_edit.isVisible():
                self.batch_url_edit.setPlainText(clip_text)
            else:
                self.url_input.setText(clip_text)

    def _on_format_changed(self, fmt_key: str):
        mapping = {"WAV": 0, "MP3": 1, "MP4": 2, "FLAC": 3, "M4A": 4, "MKV": 5}
        idx = mapping.get(fmt_key.upper(), 0)
        self.param_stack.setCurrentIndex(idx)
        self.download_btn.setText(f"立即下載 {fmt_key.upper()}")

        cfg = self.config_mgr.get()
        cfg.preferred_format = fmt_key.upper()
        self.config_mgr.save(cfg)

    def _restore_preferences(self):
        cfg = self.config_mgr.get()
        pref = getattr(cfg, "preferred_format", "WAV") or "WAV"
        self.format_selector.set_format(pref)
        self._on_format_changed(pref)

    def _on_url_text_changed(self, text: str):
        if not text.strip():
            self.preview_card.setVisible(False)
            self.thumb_widget.clear()

    def _start_parse(self):
        url = self.url_input.text().strip()
        if not url:
            QMessageBox.warning(self, "輸入錯誤", "請先輸入有效的影音網址！")
            return

        if self._parse_thread and self._parse_thread.isRunning():
            return

        self.parse_btn.setEnabled(False)
        self.parse_btn.setText("解析中...")
        self.thumb_widget.clear()

        self._parse_thread = ParseWorker(self.downloader, url)
        self._parse_thread.finished.connect(self._on_parse_success)
        self._parse_thread.error.connect(self._on_parse_error)
        self._parse_thread.start()

    def closeEvent(self, event):
        if self._parse_thread and self._parse_thread.isRunning():
            self._parse_thread.quit()
            self._parse_thread.wait(500)
        super().closeEvent(event)

    def _on_parse_success(self, items: List[ParsedMediaItem]):
        self.parse_btn.setEnabled(True)
        self.parse_btn.setText("解析資訊")
        self.current_parsed_items = items

        if not items:
            QMessageBox.warning(self, "解析結果", "未能在該網址找到可用的音訊或影片。")
            return

        first = items[0]
        self.preview_card.setVisible(True)

        if first.is_playlist:
            self.preview_title.setText(f"[播放清單 · 共 {first.playlist_count} 支影片] {first.playlist_title}")
        else:
            self.preview_title.setText(first.title)

        extractor = first.extractor or "線上串流"
        dur_str = format_time(first.duration)
        res_summary = first.available_resolutions[0] if first.available_resolutions else "最高"

        self.preview_meta.setText(f"時長：{dur_str}  ·  解析品質：{res_summary}  ·  來源：{extractor}")
        self.preview_platform_tag.setText(extractor.upper())

        if first.available_resolutions:
            self.mp4_res_combo.clear()
            self.mp4_res_combo.addItems(first.available_resolutions)
            self.mkv_res_combo.clear()
            self.mkv_res_combo.addItems(first.available_resolutions)

        if first.duration:
            self.thumb_widget.set_duration(dur_str)
        if first.thumbnail:
            self.thumb_widget.load_url(first.thumbnail)
        else:
            self.thumb_widget.show_placeholder()

    def _on_parse_error(self, err_msg: str):
        self.parse_btn.setEnabled(True)
        self.parse_btn.setText("解析資訊")
        self.thumb_widget.show_placeholder()
        QMessageBox.critical(self, "解析失敗", f"無法解析此網址：\n{err_msg}")

    def _start_download(self):
        cfg = self.config_mgr.get()
        out_dir = cfg.output_dir

        fmt = self.format_selector.get_selected_format().upper()
        is_video = fmt in ("MP4", "MKV", "WEBM", "MOV")
        mode = "mmd_wav" if fmt == "WAV" else ("video" if is_video else "audio")

        audio_q = "best"
        audio_codec = ""
        video_q = "best"
        video_codec = "h264"
        sr = 44100
        ch = 2
        bit_depth = 16
        flac_level = 5

        if fmt == "WAV":
            sr = 44100 if "44,100" in self.wav_sr_combo.currentText() else 48000
            ch = 2 if "Stereo" in self.wav_ch_combo.currentText() else 1
            bit_txt = self.wav_bit_combo.currentText()
            if "24-bit" in bit_txt:
                bit_depth = 24
                mode = "audio"
            elif "32-bit" in bit_txt:
                bit_depth = 32
                mode = "audio"
        elif fmt == "MP3":
            t = self.mp3_quality_combo.currentText()
            audio_q = "320k" if "320" in t else ("256k" if "256" in t else ("192k" if "192" in t else "128k"))
            ch = 2 if "Stereo" in self.mp3_ch_combo.currentText() else 1
            audio_codec = "joint_stereo" if "Joint" in self.mp3_enc_combo.currentText() else "stereo"
        elif fmt == "MP4":
            digits = re.findall(r"\d+", self.mp4_res_combo.currentText())
            video_q = digits[0] if digits else "best"
            vc_txt = self.mp4_vcodec_combo.currentText()
            video_codec = "hevc" if "HEVC" in vc_txt else ("av1" if "AV1" in vc_txt else "h264")
            ac_txt = self.mp4_acodec_combo.currentText()
            if "保留原始" in ac_txt:
                audio_codec = "copy"
            elif "320" in ac_txt:
                audio_codec = "aac"
                audio_q = "320k"
            else:
                audio_codec = "aac"
                audio_q = "192k"
        elif fmt == "MKV":
            digits = re.findall(r"\d+", self.mkv_res_combo.currentText())
            video_q = digits[0] if digits else "best"
            vc_txt = self.mkv_vcodec_combo.currentText()
            video_codec = "hevc" if "HEVC" in vc_txt else ("h264" if "H.264" in vc_txt else "copy")
            ac_txt = self.mkv_acodec_combo.currentText()
            if "FLAC" in ac_txt:
                audio_codec = "flac"
            elif "AAC" in ac_txt:
                audio_codec = "aac"
                audio_q = "320k"
            else:
                audio_codec = "copy"
        elif fmt == "FLAC":
            lvl_txt = self.flac_level_combo.currentText()
            flac_level = 8 if "8" in lvl_txt else (0 if "0" in lvl_txt else 5)
            sr_txt = self.flac_sr_combo.currentText()
            sr = 44100 if "44,100" in sr_txt else (48000 if "48,000" in sr_txt else 0)
            bit_txt = self.flac_bit_combo.currentText()
            bit_depth = 16 if "16-bit" in bit_txt else (24 if "24-bit" in bit_txt else 0)
        elif fmt == "M4A":
            t = self.m4a_quality_combo.currentText()
            audio_q = "256k" if "256" in t else ("320k" if "320" in t else "192k")
            ch = 2 if "Stereo" in self.m4a_ch_combo.currentText() else 1
            audio_codec = "mp4_audio" if "MP4" in self.m4a_cont_combo.currentText() else "m4a"

        urls = []
        if self.batch_url_edit.isVisible():
            lines = self.batch_url_edit.toPlainText().splitlines()
            urls = [l.strip() for l in lines if l.strip() and not l.strip().startswith("#")]
        else:
            single = self.url_input.text().strip()
            if single:
                urls = [single]

        if not urls:
            QMessageBox.warning(self, "無下載網址", "請輸入至少一個有效的影音網址！")
            return

        added_count = 0
        last_task = None
        for u in urls:
            last_task = self.task_manager.add_download_task(
                url=u,
                output_dir=out_dir,
                mode=mode,
                target_format=fmt,
                audio_quality=audio_q,
                audio_codec=audio_codec,
                video_quality=video_q,
                video_codec=video_codec,
                sample_rate=sr,
                channels=ch,
                bit_depth=bit_depth,
                flac_level=flac_level,
            )
            added_count += 1

        if last_task:
            self._active_task_id = last_task.task_id
            self._show_active_task(last_task)

        ToastManager.show_toast(
            self,
            title="已加入下載佇列",
            message=f"已成功排入 {added_count} 筆「{fmt}」下載任務！",
            toast_type=ToastType.SUCCESS,
        )

        if not self.batch_url_edit.isVisible():
            self.url_input.clear()
        else:
            self.batch_url_edit.clear()

    # ---------------- Active Task Progress Section ----------------
    def _connect_task_signals(self):
        self.task_manager.signals.task_added.connect(self._on_task_added)
        self.task_manager.signals.task_updated.connect(self._on_task_updated)
        self.task_manager.signals.task_completed.connect(self._on_task_finished)
        self.task_manager.signals.task_failed.connect(self._on_task_finished)
        self.task_manager.signals.task_cancelled.connect(self._on_task_finished)

    def _on_task_added(self, task_id: str):
        task = self.task_manager.get_task(task_id)
        if task and task.task_type == TaskType.DOWNLOAD:
            self._active_task_id = task.task_id
            self._show_active_task(task)

    def _on_task_updated(self, task_id: str):
        if self._active_task_id == task_id:
            task = self.task_manager.get_task(task_id)
            if task:
                self._update_task_ui(task)

    def _on_task_finished(self, task_id: str, *_):
        if self._active_task_id == task_id:
            task = self.task_manager.get_task(task_id)
            if task:
                self._update_task_ui(task)

    def _show_active_task(self, task: TaskItem):
        self.task_section.setVisible(True)
        running_count = len([t for t in self.task_manager.get_all_tasks() if t.status in (TaskStatus.RUNNING, TaskStatus.PENDING)])
        self.task_sec_title.setText(f"目前下載任務（執行中 {max(1, running_count)}）")
        if hasattr(self, "thumb_widget") and self.thumb_widget._pixmap and not self.thumb_widget._pixmap.isNull():
            scaled_pix = self.thumb_widget._pixmap.scaled(
                56, 42, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation
            )
            self.active_thumb.setPixmap(scaled_pix)
        self._update_task_ui(task)

    def _update_task_ui(self, task: TaskItem):
        self.active_title_lbl.setText(task.title or Path(task.source).name or "任務")
        if task.mode == "mmd_wav" or task.target_format.upper() == "WAV":
            sr_khz = f"{(task.sample_rate or 44100) / 1000.0:.1f}"
            ch_lbl = "Stereo" if (task.channels or 2) == 2 else "Mono"
            bits = 16 if task.mode == "mmd_wav" else (task.bit_depth or 16)
            bit_lbl = "32-bit Float" if bits == 32 else f"{bits}-bit"
            self.active_sub_lbl.setText(f"WAV (PCM {bit_lbl} / {sr_khz} kHz / {ch_lbl})")
        elif task.mode == "video":
            self.active_sub_lbl.setText(f"{task.target_format}（完整影片 · {task.video_codec.upper()}）")
        elif task.target_format.upper() == "M4A" and (task.audio_codec or "").lower() in ("mp4", "mp4_audio"):
            self.active_sub_lbl.setText(f"MP4 Audio ({task.audio_quality})")
        else:
            self.active_sub_lbl.setText(f"{task.target_format} ({task.audio_quality})")

        pct = int(task.progress)
        self.active_progress_bar.setValue(pct)
        self.active_pct_lbl.setText(f"{pct}%")

        if getattr(task, "total_bytes", 0) > 0:
            self.active_bytes_lbl.setText(f"{format_bytes(task.downloaded_bytes)} / {format_bytes(task.total_bytes)}")
        elif getattr(task, "downloaded_bytes", 0) > 0:
            self.active_bytes_lbl.setText(format_bytes(task.downloaded_bytes))
        else:
            self.active_bytes_lbl.setText("")

        spd_val = task.speed
        spd_str = format_speed(spd_val) if isinstance(spd_val, (int, float)) and spd_val > 0 else ""
        eta_val = task.eta
        eta_str = format_time(eta_val) if isinstance(eta_val, (int, float)) and eta_val > 0 else ""

        if task.status == TaskStatus.RUNNING and spd_str:
            self.active_speed_eta_lbl.setText(f"{spd_str}  ·  剩餘約 {eta_str}" if eta_str else spd_str)
        else:
            self.active_speed_eta_lbl.setText(task.message or "準備下載中...")

        self.active_cancel_btn.setVisible(task.status in (TaskStatus.RUNNING, TaskStatus.PENDING))

    def _cancel_active_task(self):
        if self._active_task_id:
            self.task_manager.cancel_task(self._active_task_id)
