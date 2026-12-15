"""
Multi-Platform Media Downloader View (02 / MEDIA DOWNLOADER) for MMD Audio Downloader.
Supports YouTube, Bilibili, Niconico, single and batch URL downloading,
media metadata & 16:9 thumbnail preview, 4x3 12-format selector,
universal dynamic output parameter panel, GPU-accelerated encoding,
live download progress tracking, and instant 4-language i18n switching.
"""

from pathlib import Path
from typing import List, Optional
from PySide6.QtCore import QSize, Qt, QThread, Signal
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from core.config import ConfigManager
from core.downloader_engine import DownloaderEngine, ParsedMediaItem
from core.i18n import I18nManager, tr
from core.task_manager import TaskItem, TaskManager, TaskStatus, TaskType
from core.utils import format_bytes, format_speed, format_time
from ui.m3.widgets import M3Button, M3ProgressBar
from ui.components.format_card_selector import ALL_FORMAT_KEYS, FormatCardSelector
from ui.components.format_options_panel import FormatOptionsPanel
from ui.components.hero_banner import PageHeaderWidget
from ui.components.responsive_container import CenteredPageContainer
from ui.components.styled_dialog import StyledDialog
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
    """View for parsing and downloading online media across 12 formats."""

    view_tasks_requested = Signal()
    output_dir_changed = Signal(str)

    def __init__(self, task_manager: TaskManager, parent=None):
        super().__init__(parent)
        self.task_manager = task_manager
        self.config_mgr = ConfigManager()
        self.theme_mgr = ThemeManager()
        self.i18n = I18nManager()
        self.downloader = self.task_manager.downloader_engine
        self.current_parsed_items: List[ParsedMediaItem] = []
        self._parse_thread: Optional[ParseWorker] = None
        self._active_task_id: Optional[str] = None

        self._setup_ui()
        self._restore_preferences()
        self._connect_task_signals()
        self.theme_mgr.theme_changed.connect(self._on_theme_changed)
        self.i18n.language_changed.connect(self._on_language_changed)
        self._apply_theme()

    def _setup_ui(self):
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        self._page_container = CenteredPageContainer(
            max_width=1080,
            h_margin=32,
            v_margin_top=24,
            v_margin_bottom=28,
            spacing=16,
        )
        layout = self._page_container.content_layout

        # 1. Editorial Page Header
        self.page_header = PageHeaderWidget(
            title=tr("dl.title"),
            desc=[tr("dl.desc")],
            badge_type="download",
        )
        layout.addWidget(self.page_header)

        # 2. URL Input Card (Single & Batch toggle)
        url_card = QFrame()
        url_card.setProperty("class", "card")
        url_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        url_layout = QVBoxLayout(url_card)
        url_layout.setContentsMargins(16, 12, 16, 12)
        url_layout.setSpacing(10)

        input_bar = QHBoxLayout()
        input_bar.setSpacing(8)

        self.link_icon = QLabel()
        self.link_icon.setFixedSize(18, 18)
        input_bar.addWidget(self.link_icon, 0, Qt.AlignmentFlag.AlignVCenter)

        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText(tr("dl.url_ph"))
        self.url_input.setFixedHeight(48)
        self.url_input.textChanged.connect(self._on_url_text_changed)
        self.url_input.returnPressed.connect(self._start_parse)
        input_bar.addWidget(self.url_input, 1)

        self.paste_btn = M3Button(tr("dl.paste"))
        self.paste_btn.setFixedHeight(36)
        self.paste_btn.setMinimumWidth(78)
        self.paste_btn.setIconSize(QSize(14, 14))
        self.paste_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.paste_btn.clicked.connect(self._paste_clipboard)
        input_bar.addWidget(self.paste_btn)

        self.batch_toggle_btn = M3Button(tr("dl.batch_mode"))
        self.batch_toggle_btn.setProperty("class", "toggle_btn")
        self.batch_toggle_btn.setCheckable(True)
        self.batch_toggle_btn.setFixedHeight(36)
        self.batch_toggle_btn.setMinimumWidth(104)
        self.batch_toggle_btn.setIconSize(QSize(14, 14))
        self.batch_toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.batch_toggle_btn.toggled.connect(self._toggle_batch_mode)
        input_bar.addWidget(self.batch_toggle_btn)

        self.parse_btn = M3Button(tr("dl.parse"))
        self.parse_btn.setProperty("class", "accent")
        self.parse_btn.setFixedHeight(36)
        self.parse_btn.setMinimumWidth(102)
        self.parse_btn.setIconSize(QSize(14, 14))
        self.parse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.parse_btn.clicked.connect(self._start_parse)
        input_bar.addWidget(self.parse_btn)

        url_layout.addLayout(input_bar)

        self.batch_url_edit = QPlainTextEdit()
        self.batch_url_edit.setPlaceholderText(tr("dl.batch_ph"))
        self.batch_url_edit.setFixedHeight(48)
        self.batch_url_edit.setVisible(False)
        url_layout.addWidget(self.batch_url_edit)

        layout.addWidget(url_card)

        # 3. Parsed Media Preview Card
        self.preview_card = QFrame()
        self.preview_card.setProperty("class", "hero_card")
        self.preview_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.preview_card.setVisible(False)
        preview_layout = QHBoxLayout(self.preview_card)
        preview_layout.setContentsMargins(16, 12, 18, 12)
        preview_layout.setSpacing(16)

        self.thumb_widget = ThumbnailWidget(width=176, height=99, parent=self.preview_card)
        preview_layout.addWidget(self.thumb_widget)

        middle_info = QVBoxLayout()
        middle_info.setSpacing(6)
        middle_info.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        self.preview_platform_tag = QLabel("YouTube")
        middle_info.addWidget(self.preview_platform_tag, 0, Qt.AlignmentFlag.AlignLeft)

        self.preview_title = QLabel("")
        self.preview_title.setWordWrap(True)
        middle_info.addWidget(self.preview_title)

        self.preview_meta = QLabel("")
        self.preview_meta.setProperty("class", "muted")
        middle_info.addWidget(self.preview_meta)
        preview_layout.addLayout(middle_info, 1)

        layout.addWidget(self.preview_card)

        # 4. 4x3 Format Card Selector (12 Formats)
        self.fmt_title = QLabel(tr("dl.fmt_section"))
        self.fmt_title.setProperty("class", "section_title")
        layout.addWidget(self.fmt_title)

        self.format_selector = FormatCardSelector(
            default_format="WAV",
            formats=list(ALL_FORMAT_KEYS),
            parent=self,
        )
        self.format_selector.format_changed.connect(self._on_format_changed)
        layout.addWidget(self.format_selector)

        # 5. Universal Dynamic Parameter Stack (12 pages)
        self.options_panel = FormatOptionsPanel(is_converter=False, show_save_dir=True, parent=self)
        self.options_panel.output_dir_changed.connect(self.output_dir_changed.emit)
        layout.addWidget(self.options_panel)

        # Backward-compatible attribute aliases
        self.param_stack = self.options_panel.param_stack
        self.wav_save_input = self.options_panel.wav_save_input
        self.mp4_save_input = self.options_panel.mp4_save_input
        self.m4a_cont_combo = self.options_panel.m4a_cont_combo
        self.mp3_enc_combo = self.options_panel.mp3_enc_combo

        # 6. Primary CTA Button (right-aligned)
        dl_cta_row = QHBoxLayout()
        dl_cta_row.setContentsMargins(0, 2, 0, 0)
        dl_cta_row.addStretch(1)
        self.download_btn = M3Button(tr("dl.btn_download", fmt="WAV"))
        self.download_btn.setProperty("class", "primary")
        self.download_btn.setFixedHeight(44)
        self.download_btn.setMinimumWidth(220)
        self.download_btn.setIconSize(QSize(17, 17))
        self.download_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.download_btn.clicked.connect(self._start_download)
        dl_cta_row.addWidget(self.download_btn)
        layout.addLayout(dl_cta_row)

        # 7. Active Task Progress Section
        self.task_section = QWidget()
        self.task_section.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        task_sec_layout = QVBoxLayout(self.task_section)
        task_sec_layout.setContentsMargins(0, 4, 0, 0)
        task_sec_layout.setSpacing(8)

        self.task_sec_title = QLabel(tr("dl.active_title"))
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
        self.active_title_lbl = QLabel(tr("dl.waiting_task"))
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

        self.active_progress_bar = M3ProgressBar()
        self.active_progress_bar.setRange(0, 100)
        self.active_progress_bar.setValue(0)
        self.active_progress_bar.setFixedHeight(6)
        right_v.addWidget(self.active_progress_bar)

        self.active_speed_eta_lbl = QLabel(tr("dl.preparing"))
        self.active_speed_eta_lbl.setProperty("class", "muted")
        right_v.addWidget(self.active_speed_eta_lbl)
        active_layout.addLayout(right_v, 1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.active_tasks_btn = M3Button(tr("dl.queue_btn"))
        self.active_tasks_btn.setFixedHeight(32)
        self.active_tasks_btn.setMinimumWidth(84)
        self.active_tasks_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.active_tasks_btn.clicked.connect(self.view_tasks_requested.emit)

        self.active_cancel_btn = M3Button(tr("common.cancel"))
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

        scroll.setWidget(self._page_container)
        outer_layout.addWidget(scroll)

    def retranslate(self):
        self.page_header.set_eyebrow(tr("eyebrow.download"))
        self.page_header.set_title(tr("dl.title"))
        self.page_header.set_desc([tr("dl.desc")])
        self.url_input.setPlaceholderText(tr("dl.url_ph"))
        self.paste_btn.setText(tr("dl.paste"))
        self.batch_toggle_btn.setText(tr("dl.batch_mode"))
        if self._parse_thread and self._parse_thread.isRunning():
            self.parse_btn.setText(tr("dl.parsing"))
        else:
            self.parse_btn.setText(tr("dl.parse"))
        self.batch_url_edit.setPlaceholderText(tr("dl.batch_ph"))
        self.fmt_title.setText(tr("dl.fmt_section"))
        fmt = self.format_selector.get_selected_format().upper()
        self.download_btn.setText(tr("dl.btn_download", fmt=fmt))
        if self._active_task_id:
            running_count = len([t for t in self.task_manager.get_all_tasks() if t.status in (TaskStatus.RUNNING, TaskStatus.PENDING)])
            self.task_sec_title.setText(tr("dl.active_title_cnt", n=max(1, running_count)))
            task = self.task_manager.get_task(self._active_task_id)
            if task:
                self._update_task_ui(task)
        else:
            self.task_sec_title.setText(tr("dl.active_title"))
            self.active_title_lbl.setText(tr("dl.waiting_task"))
            self.active_speed_eta_lbl.setText(tr("dl.preparing"))
        self.active_tasks_btn.setText(tr("dl.queue_btn"))
        self.active_cancel_btn.setText(tr("common.cancel"))

    def _on_language_changed(self, _lang: str):
        self.retranslate()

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

        self.preview_title.setStyleSheet(
            f"font-size: 16px; font-weight: 700; color: {t['text_primary']}; background: transparent;"
        )
        self.preview_platform_tag.setStyleSheet(
            f'font-family: "{disp}", sans-serif; font-size: 12px; font-weight: 700; letter-spacing: 1px; '
            f"background-color: {t['accent_soft']}; color: {t['accent_title']}; "
            f"border: 1px solid {t['accent_border']}; border-radius: 3px; padding: 2px 8px;"
        )
        self.active_title_lbl.setStyleSheet(
            f"font-size: 14px; font-weight: 700; color: {t['text_primary']}; background: transparent;"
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
        self.options_panel.sync_output_dir(folder)

    def _paste_clipboard(self):
        clip_text = QApplication.clipboard().text().strip()
        if clip_text:
            if self.batch_url_edit.isVisible():
                self.batch_url_edit.setPlainText(clip_text)
            else:
                self.url_input.setText(clip_text)

    def _on_format_changed(self, fmt_key: str):
        fmt_u = fmt_key.upper()
        self.options_panel.set_format(fmt_u)
        self.download_btn.setText(tr("dl.btn_download", fmt=fmt_u))

        cfg = self.config_mgr.get()
        cfg.preferred_format = fmt_u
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
            StyledDialog.warning(self, tr("common.input_error"), tr("dl.no_url_msg"))
            return

        if self._parse_thread and self._parse_thread.isRunning():
            return

        self.parse_btn.setEnabled(False)
        self.parse_btn.setText(tr("dl.parsing"))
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
        self.parse_btn.setText(tr("dl.parse"))
        self.current_parsed_items = items

        if not items:
            StyledDialog.warning(self, tr("dl.parse_empty_title"), tr("dl.parse_empty_msg"))
            return

        first = items[0]
        self.preview_card.setVisible(True)

        if first.is_playlist:
            self.preview_title.setText(f"[Playlist · {first.playlist_count}] {first.playlist_title}")
        else:
            self.preview_title.setText(first.title)

        extractor = first.extractor or "Stream"
        dur_str = format_time(first.duration)
        res_summary = first.available_resolutions[0] if first.available_resolutions else "Max"

        self.preview_meta.setText(f"{dur_str}  ·  {res_summary}  ·  {extractor}")
        self.preview_platform_tag.setText(extractor.upper())

        if first.available_resolutions:
            self.options_panel.set_dynamic_resolutions(first.available_resolutions)

        if first.duration:
            self.thumb_widget.set_duration(dur_str)
        if first.thumbnail:
            self.thumb_widget.load_url(first.thumbnail)
        else:
            self.thumb_widget.show_placeholder()

    def _on_parse_error(self, err_msg: str):
        self.parse_btn.setEnabled(True)
        self.parse_btn.setText(tr("dl.parse"))
        self.thumb_widget.show_placeholder()
        StyledDialog.critical(self, tr("dl.parse_fail_title"), tr("dl.parse_fail_msg", err=err_msg))

    def _start_download(self):
        cfg = self.config_mgr.get()
        out_dir = cfg.output_dir

        fmt = self.format_selector.get_selected_format().upper()
        opts = self.options_panel.get_options(fmt)

        urls = []
        if self.batch_url_edit.isVisible():
            lines = self.batch_url_edit.toPlainText().splitlines()
            urls = [l.strip() for l in lines if l.strip() and not l.strip().startswith("#")]
        else:
            single = self.url_input.text().strip()
            if single:
                urls = [single]

        if not urls:
            StyledDialog.warning(self, tr("dl.no_dl_url_title"), tr("dl.no_dl_url_msg"))
            return

        added_count = 0
        last_task = None
        for u in urls:
            last_task = self.task_manager.add_download_task(
                url=u,
                output_dir=out_dir,
                mode=opts["mode"],
                target_format=opts["target_format"],
                audio_quality=opts["audio_quality"],
                audio_codec=opts["audio_codec"],
                video_quality=opts["video_quality"],
                video_codec=opts["video_codec"],
                sample_rate=opts["sample_rate"],
                channels=opts["channels"],
                bit_depth=opts["bit_depth"],
                flac_level=opts["flac_level"],
                fps=opts["fps"],
                crf=opts["crf"],
                gif_colors=opts["gif_colors"],
                export_mmd_wav=opts["export_mmd_wav"],
            )
            added_count += 1

        if last_task:
            self._active_task_id = last_task.task_id
            self._show_active_task(last_task)

        ToastManager.show_toast(
            self,
            title=tr("dl.toast_queued_title"),
            message=tr("dl.toast_queued_msg", n=added_count, fmt=fmt),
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
        self.task_sec_title.setText(tr("dl.active_title_cnt", n=max(1, running_count)))
        if hasattr(self, "thumb_widget") and self.thumb_widget._pixmap and not self.thumb_widget._pixmap.isNull():
            scaled_pix = self.thumb_widget._pixmap.scaled(
                56, 42, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation
            )
            self.active_thumb.setPixmap(scaled_pix)
        self._update_task_ui(task)

    def _update_task_ui(self, task: TaskItem):
        self.active_title_lbl.setText(task.title or Path(task.source).name or "Task")
        if task.mode == "mmd_wav" or task.target_format.upper() == "WAV":
            sr_khz = f"{(task.sample_rate or 44100) / 1000.0:.1f}"
            ch_lbl = "Stereo" if (task.channels or 2) == 2 else "Mono"
            bits = 16 if task.mode == "mmd_wav" else (task.bit_depth or 16)
            bit_lbl = "32-bit Float" if bits == 32 else f"{bits}-bit"
            self.active_sub_lbl.setText(f"WAV (PCM {bit_lbl} / {sr_khz} kHz / {ch_lbl})")
        elif task.mode == "video":
            self.active_sub_lbl.setText(f"{task.target_format} ({task.video_codec.upper()})")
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
            self.active_speed_eta_lbl.setText(f"{spd_str}  ·  ETA {eta_str}" if eta_str else spd_str)
        else:
            self.active_speed_eta_lbl.setText(task.message or tr("dl.preparing"))

        self.active_cancel_btn.setVisible(task.status in (TaskStatus.RUNNING, TaskStatus.PENDING))

    def _cancel_active_task(self):
        if self._active_task_id:
            self.task_manager.cancel_task(self._active_task_id)
