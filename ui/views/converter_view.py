"""
Batch Local Media Converter View (03 / BATCH CONVERTER) for MMD Audio Downloader.
Features:
- Aligned 4x3 12-format card selector (with MMD badges on WAV & AVI)
- Universal dynamic output parameter panel (including converter-only ProRes 4444)
- Drag-and-drop single file, multi-file, and recursive folder import
- Audio-only -> Video/GIF foolproof guard banner & submission filter
- Live per-row progress %, overall batch progress bar, and instant batch cancellation
- Instant 4-language i18n switching & Light/Dark theme support
"""

from pathlib import Path
from typing import Dict, List, Optional
from PySide6.QtCore import QSize, Qt, QThread, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.config import ConfigManager
from core.ffmpeg_engine import FFmpegEngine, MediaInfo
from core.i18n import I18nManager, tr
from core.task_manager import TaskManager, TaskStatus
from core.utils import format_bytes
from ui.m3.widgets import M3Button, M3ProgressBar
from ui.components.format_card_selector import ALL_FORMAT_KEYS, VIDEO_FORMAT_KEYS, FormatCardSelector
from ui.components.format_options_panel import FormatOptionsPanel
from ui.components.hero_banner import HeroBannerWidget
from ui.components.responsive_container import CenteredPageContainer
from ui.components.styled_dialog import StyledDialog
from ui.components.toast import ToastManager, ToastType
from ui.icons import get_icon, render_svg_pixmap
from ui.theme import ThemeManager, hex_to_rgb


AUDIO_ONLY_EXTS = {".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus", ".wma"}


class ProbeWorker(QThread):
    """Background worker that probes media files via ffprobe without freezing UI."""

    item_probed = Signal(object, object)  # Path, Optional[MediaInfo]

    def __init__(self, ffmpeg_engine: FFmpegEngine, paths: List[Path]):
        super().__init__()
        self.ffmpeg_engine = ffmpeg_engine
        self.paths = list(paths)

    def run(self):
        for p in self.paths:
            if self.isInterruptionRequested():
                return
            info = None
            try:
                info = self.ffmpeg_engine.probe_media(p)
            except Exception:
                pass
            if not self.isInterruptionRequested():
                self.item_probed.emit(p, info)


class DropZoneWidget(QFrame):
    """Interactive editorial drop zone card with rose dashed border and crisp vector icon."""

    add_files_clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.theme_mgr = ThemeManager()
        self.i18n = I18nManager()
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self._is_hovered = False
        self.setMinimumHeight(188)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self._setup_ui()
        self.theme_mgr.theme_changed.connect(self._on_theme_changed)
        self.i18n.language_changed.connect(self._on_language_changed)
        self._apply_theme()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(8)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.icon_badge = QLabel()
        self.icon_badge.setFixedSize(48, 48)
        self.icon_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.icon_badge, 0, Qt.AlignmentFlag.AlignCenter)

        self.title_lbl = QLabel(tr("conv.drop_title"))
        self.title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.title_lbl)

        self.sub_lbl = QLabel(tr("conv.drop_sub"))
        self.sub_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.sub_lbl.setWordWrap(True)
        layout.addWidget(self.sub_lbl)

        pills_layout = QHBoxLayout()
        pills_layout.setSpacing(8)
        pills_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.pill_keys = ["conv.pill_batch", "conv.pill_gpu", "conv.pill_mmd"]
        self.pill_labels: List[QLabel] = []
        for k in self.pill_keys:
            pill = QLabel(tr(k))
            pills_layout.addWidget(pill)
            self.pill_labels.append(pill)

        layout.addLayout(pills_layout)
        layout.addSpacing(4)

        self.browse_btn = M3Button(tr("conv.browse_add"))
        self.browse_btn.setFixedHeight(35)
        self.browse_btn.setMinimumWidth(168)
        self.browse_btn.setIconSize(QSize(15, 15))
        self.browse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.browse_btn.clicked.connect(self.add_files_clicked.emit)
        layout.addWidget(self.browse_btn, 0, Qt.AlignmentFlag.AlignCenter)

    def retranslate(self):
        self.title_lbl.setText(tr("conv.drop_title"))
        self.sub_lbl.setText(tr("conv.drop_sub"))
        for pill, k in zip(self.pill_labels, self.pill_keys):
            pill.setText(tr(k))
        self.browse_btn.setText(tr("conv.browse_add"))

    def _on_language_changed(self, _lang: str):
        self.retranslate()

    def _apply_theme(self):
        t = self.theme_mgr.tokens()
        self.icon_badge.setPixmap(render_svg_pixmap("upload", t["accent_title"], 22))
        self.icon_badge.setStyleSheet(
            f"background-color: {t['accent_soft']}; border: 1px solid {t['accent_border']}; border-radius: 24px;"
        )
        self.title_lbl.setStyleSheet(
            f"font-size: 16px; font-weight: 700; color: {t['text_primary']}; background: transparent;"
        )
        self.sub_lbl.setStyleSheet(
            f"font-size: 13px; color: {t['text_secondary']}; background: transparent;"
        )
        for pill in self.pill_labels:
            pill.setStyleSheet(
                f"background-color: {t['accent_soft']}; color: {t['accent_title']}; "
                f"border: 1px solid {t['accent_border']}; border-radius: 4px; "
                f"padding: 3px 10px; font-size: 12px; font-weight: 600;"
            )
        self.browse_btn.setIcon(get_icon("folder", t["text_primary"], 15))
        self.update()

    def _on_theme_changed(self, _mode: str, _accent: str):
        self._apply_theme()

    def enterEvent(self, event):
        self._is_hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._is_hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.add_files_clicked.emit()
        super().mousePressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()
        radius = 8

        t = self.theme_mgr.tokens()
        r, g, b = hex_to_rgb(t["accent"])

        bg_col = QColor(t["bg_hover"] if self._is_hovered else t["bg_card"])
        border_col = QColor(r, g, b, 200 if self._is_hovered else 120)

        path = QPainterPath()
        path.addRoundedRect(1.5, 1.5, w - 3, h - 3, radius, radius)
        painter.fillPath(path, bg_col)

        pen = QPen(border_col, 1.6, Qt.PenStyle.DashLine)
        pen.setDashPattern([6, 4])
        painter.setPen(pen)
        painter.drawPath(path)
        painter.end()


class ConverterView(QWidget):
    """View for converting local audio, video, and GIF files in batch across 12 formats."""

    output_dir_changed = Signal(str)

    SUPPORTED_EXTS = {
        ".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus", ".wma",
        ".mp4", ".mkv", ".webm", ".mov", ".avi", ".wmv", ".ts", ".flv", ".gif",
    }

    def __init__(self, task_manager: TaskManager, parent=None):
        super().__init__(parent)
        self.task_manager = task_manager
        self.config_mgr = ConfigManager()
        self.ffmpeg_engine = self.task_manager.ffmpeg_engine
        self.theme_mgr = ThemeManager()
        self.i18n = I18nManager()

        self.file_items: List[Path] = []
        self.media_infos: Dict[str, MediaInfo] = {}
        self._probe_workers: List[ProbeWorker] = []
        self._task_row_paths: Dict[str, Path] = {}
        self._active_batch_ids: List[str] = []

        self._setup_ui()
        self.setAcceptDrops(True)
        self.task_manager.signals.task_updated.connect(self._on_task_updated)
        self.task_manager.signals.task_completed.connect(lambda tid: self._on_task_finished(tid, "common.completed"))
        self.task_manager.signals.task_failed.connect(lambda tid, _err: self._on_task_finished(tid, "common.failed"))
        self.task_manager.signals.task_cancelled.connect(lambda tid: self._on_task_finished(tid, "common.cancelled"))
        self.theme_mgr.theme_changed.connect(self._on_theme_changed)
        self.i18n.language_changed.connect(self._on_language_changed)
        self._apply_theme()

    def _setup_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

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
        main_layout = self._page_container.content_layout

        # 1. Editorial Page Header
        self.hero_banner = HeroBannerWidget(
            title=tr("conv.title"),
            desc=[tr("conv.desc")],
            badge_type="converter",
        )
        main_layout.addWidget(self.hero_banner)

        # 2. Drop Zone (visible when list empty)
        self.drop_zone = DropZoneWidget(self)
        self.drop_zone.setMinimumHeight(188)
        self.drop_zone.add_files_clicked.connect(self._on_add_files)
        main_layout.addWidget(self.drop_zone)

        # 3. File List Table (visible when files added)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels([
            tr("conv.col_name"),
            tr("conv.col_fmt"),
            tr("conv.col_spec"),
            tr("conv.col_dur"),
            tr("conv.col_size"),
            tr("conv.col_status"),
        ])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in range(1, 6):
            self.table.horizontalHeader().setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.setMinimumHeight(170)
        self.table.setMaximumHeight(260)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setVisible(False)
        main_layout.addWidget(self.table)

        # 4. Audio-only Guard Warning Banner
        self.guard_banner = QFrame()
        self.guard_banner.setVisible(False)
        guard_layout = QHBoxLayout(self.guard_banner)
        guard_layout.setContentsMargins(12, 8, 12, 8)
        guard_layout.setSpacing(8)
        self.guard_icon = QLabel()
        self.guard_icon.setFixedSize(16, 16)
        self.guard_label = QLabel("")
        self.guard_label.setWordWrap(True)
        guard_layout.addWidget(self.guard_icon, 0, Qt.AlignmentFlag.AlignVCenter)
        guard_layout.addWidget(self.guard_label, 1)
        main_layout.addWidget(self.guard_banner)

        # 5. Live Batch Progress Bar (visible during/after batch run)
        self.batch_prog_card = QFrame()
        self.batch_prog_card.setProperty("class", "card")
        self.batch_prog_card.setVisible(False)
        bp_layout = QHBoxLayout(self.batch_prog_card)
        bp_layout.setContentsMargins(14, 9, 14, 9)
        bp_layout.setSpacing(12)

        self.batch_prog_label = QLabel("")
        self.batch_prog_label.setProperty("class", "muted")
        self.batch_prog_bar = M3ProgressBar()
        self.batch_prog_bar.setRange(0, 100)
        self.batch_prog_bar.setValue(0)
        self.batch_prog_bar.setFixedHeight(7)

        self.cancel_batch_btn = M3Button(tr("conv.cancel_batch"))
        self.cancel_batch_btn.setProperty("class", "danger")
        self.cancel_batch_btn.setFixedHeight(30)
        self.cancel_batch_btn.setIconSize(QSize(13, 13))
        self.cancel_batch_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_batch_btn.clicked.connect(self._cancel_active_batch)

        bp_layout.addWidget(self.batch_prog_label)
        bp_layout.addWidget(self.batch_prog_bar, 1)
        bp_layout.addWidget(self.cancel_batch_btn)
        main_layout.addWidget(self.batch_prog_card)

        # 6. Action Bar (Add / Folder / Remove / Clear / Count / Convert CTA)
        action_bar = QHBoxLayout()
        action_bar.setSpacing(8)

        self.add_files_btn = M3Button(tr("conv.add_files"))
        self.add_files_btn.setFixedHeight(36)
        self.add_files_btn.setIconSize(QSize(14, 14))
        self.add_files_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self.add_folder_btn = M3Button(tr("conv.add_folder"))
        self.add_folder_btn.setFixedHeight(36)
        self.add_folder_btn.setIconSize(QSize(14, 14))
        self.add_folder_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self.remove_sel_btn = M3Button(tr("conv.remove_sel"))
        self.remove_sel_btn.setFixedHeight(36)
        self.remove_sel_btn.setIconSize(QSize(13, 13))
        self.remove_sel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.remove_sel_btn.setVisible(False)

        self.clear_btn = M3Button(tr("conv.clear_list"))
        self.clear_btn.setFixedHeight(36)
        self.clear_btn.setIconSize(QSize(13, 13))
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        for b in (self.add_files_btn, self.add_folder_btn, self.remove_sel_btn, self.clear_btn):
            b.setStyleSheet("QPushButton { padding: 5px 10px; }")

        self.count_label = QLabel("")
        self.count_label.setProperty("class", "muted")

        self.convert_all_btn = M3Button(tr("conv.start_batch", fmt="WAV"))
        self.convert_all_btn.setProperty("class", "primary")
        self.convert_all_btn.setFixedHeight(42)
        self.convert_all_btn.setMinimumWidth(210)
        self.convert_all_btn.setIconSize(QSize(15, 15))
        self.convert_all_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        action_bar.addWidget(self.add_files_btn)
        action_bar.addWidget(self.add_folder_btn)
        action_bar.addWidget(self.remove_sel_btn)
        action_bar.addWidget(self.clear_btn)
        action_bar.addSpacing(4)
        action_bar.addWidget(self.count_label)
        action_bar.addStretch(1)
        action_bar.addWidget(self.convert_all_btn)
        main_layout.addLayout(action_bar)

        # 7. 4x3 12-Format Selector
        self.fmt_section_lbl = QLabel(tr("conv.fmt_section"))
        self.fmt_section_lbl.setProperty("class", "section_title")
        main_layout.addWidget(self.fmt_section_lbl)

        self.format_selector = FormatCardSelector(
            default_format="WAV",
            formats=list(ALL_FORMAT_KEYS),
            parent=self,
        )
        self.format_selector.format_changed.connect(self._on_format_changed)
        main_layout.addWidget(self.format_selector)

        # 8. Universal Dynamic Output Options Panel (converter mode -> enables ProRes 4444)
        self.options_panel = FormatOptionsPanel(is_converter=True, show_save_dir=True, parent=self)
        self.options_panel.output_dir_changed.connect(self.output_dir_changed.emit)
        main_layout.addWidget(self.options_panel)

        main_layout.addStretch(1)

        scroll.setWidget(self._page_container)
        outer.addWidget(scroll)

        self.add_files_btn.clicked.connect(self._on_add_files)
        self.add_folder_btn.clicked.connect(self._on_add_folder)
        self.remove_sel_btn.clicked.connect(self._remove_selected_rows)
        self.clear_btn.clicked.connect(self._clear_list)
        self.convert_all_btn.clicked.connect(self._start_batch_conversion)

    def sync_output_dir(self, folder: str):
        self.options_panel.sync_output_dir(folder)

    def retranslate(self):
        self.hero_banner.set_eyebrow(tr("eyebrow.converter"))
        self.hero_banner.set_title(tr("conv.title"))
        self.hero_banner.set_desc([tr("conv.desc")])
        self.table.setHorizontalHeaderLabels([
            tr("conv.col_name"),
            tr("conv.col_fmt"),
            tr("conv.col_spec"),
            tr("conv.col_dur"),
            tr("conv.col_size"),
            tr("conv.col_status"),
        ])
        self.add_files_btn.setText(tr("conv.add_files"))
        self.add_folder_btn.setText(tr("conv.add_folder"))
        self.remove_sel_btn.setText(tr("conv.remove_sel"))
        self.clear_btn.setText(tr("conv.clear_list"))
        self.cancel_batch_btn.setText(tr("conv.cancel_batch"))
        self.fmt_section_lbl.setText(tr("conv.fmt_section"))
        fmt = self.format_selector.get_selected_format().upper()
        self.convert_all_btn.setText(tr("conv.start_batch", fmt=fmt))
        self._update_count_state()
        self._update_audio_only_guard()
        for r in range(self.table.rowCount()):
            st = self.table.item(r, 5)
            if st is not None:
                key = st.data(Qt.ItemDataRole.UserRole)
                pct = st.data(Qt.ItemDataRole.UserRole + 1)
                if key == "common.converting" and pct is not None:
                    st.setText(f"{tr(key)} {int(pct)}%")
                elif isinstance(key, str) and key:
                    st.setText(tr(key))
        if self._active_batch_ids:
            self._refresh_batch_progress()

    def _on_language_changed(self, _lang: str):
        self.retranslate()

    def _on_format_changed(self, fmt_key: str):
        fmt_u = fmt_key.upper()
        self.options_panel.set_format(fmt_u)
        self.convert_all_btn.setText(tr("conv.start_batch", fmt=fmt_u))
        self._update_audio_only_guard()

    def _is_file_audio_only(self, p: Path) -> bool:
        info = self.media_infos.get(str(p))
        if info is not None:
            return not info.has_video
        return p.suffix.lower() in AUDIO_ONLY_EXTS

    def _update_audio_only_guard(self):
        fmt = self.format_selector.get_selected_format().upper()
        if fmt not in VIDEO_FORMAT_KEYS or not self.file_items:
            self.guard_banner.setVisible(False)
            return
        audio_only_count = sum(1 for p in self.file_items if self._is_file_audio_only(p))
        if audio_only_count > 0:
            self.guard_label.setText(tr("conv.guard_audio_only", n=audio_only_count))
            self.guard_banner.setVisible(True)
        else:
            self.guard_banner.setVisible(False)

    def _apply_theme(self):
        t = self.theme_mgr.tokens()
        self.add_files_btn.setIcon(get_icon("folder", t["text_primary"], 15))
        self.add_folder_btn.setIcon(get_icon("folder_open", t["text_primary"], 15))
        self.remove_sel_btn.setIcon(get_icon("close", t["text_secondary"], 14))
        self.clear_btn.setIcon(get_icon("trash", t["text_secondary"], 14))
        self.convert_all_btn.setIcon(get_icon("play", t["cta_text"], 14))
        self.cancel_batch_btn.setIcon(get_icon("close", t["danger"], 13))
        self.guard_icon.setPixmap(render_svg_pixmap("alert", t["warning"], 16))
        self.guard_banner.setStyleSheet(
            f"background-color: {t['warning_soft']}; border: 1px solid {t['warning']}; border-radius: 5px;"
        )
        self.guard_label.setStyleSheet(f"color: {t['warning']}; font-size: 13px; font-weight: 600; background: transparent;")

    def _on_theme_changed(self, _mode: str, _accent: str):
        self._apply_theme()

    def _update_count_state(self):
        has_files = len(self.file_items) > 0
        self.drop_zone.setVisible(not has_files)
        self.table.setVisible(has_files)
        self.remove_sel_btn.setVisible(has_files)
        self.count_label.setText(tr("conv.count_files", n=len(self.file_items)) if has_files else "")
        self._update_audio_only_guard()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = []
        for u in event.mimeData().urls():
            p = Path(u.toLocalFile())
            if p.is_file() and p.suffix.lower() in self.SUPPORTED_EXTS:
                paths.append(p)
            elif p.is_dir():
                paths.extend([f for f in p.rglob("*") if f.is_file() and f.suffix.lower() in self.SUPPORTED_EXTS])
        self._add_paths_to_table(paths)

    def _on_add_files(self):
        files, _ = QFileDialog.getOpenFileNames(
            self,
            tr("conv.add_files"),
            "",
            "Media Files (*.mp3 *.wav *.flac *.m4a *.aac *.ogg *.opus *.mp4 *.mkv *.webm *.mov *.avi *.gif);;All Files (*.*)",
        )
        if files:
            self._add_paths_to_table([Path(f) for f in files])

    def _on_add_folder(self):
        folder = QFileDialog.getExistingDirectory(self, tr("conv.add_folder"))
        if folder:
            p = Path(folder)
            paths = [f for f in p.rglob("*") if f.is_file() and f.suffix.lower() in self.SUPPORTED_EXTS]
            self._add_paths_to_table(paths)

    def _add_paths_to_table(self, paths: List[Path]):
        new_paths = [p for p in paths if p not in self.file_items]
        if not new_paths:
            return

        start_row = len(self.file_items)
        self.file_items.extend(new_paths)
        self.table.setRowCount(len(self.file_items))

        for idx, p in enumerate(new_paths):
            row = start_row + idx
            name_item = QTableWidgetItem(p.name)
            name_item.setToolTip(str(p))
            self.table.setItem(row, 0, name_item)

            ext_item = QTableWidgetItem(p.suffix.upper().lstrip("."))
            ext_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 1, ext_item)

            spec_item = QTableWidgetItem(tr("common.reading"))
            spec_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 2, spec_item)

            dur_item = QTableWidgetItem("--:--")
            dur_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 3, dur_item)

            try:
                sz = format_bytes(p.stat().st_size)
            except Exception:
                sz = "--"
            sz_item = QTableWidgetItem(sz)
            sz_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 4, sz_item)

            status_item = QTableWidgetItem(tr("common.ready"))
            status_item.setData(Qt.ItemDataRole.UserRole, "common.ready")
            status_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 5, status_item)

        self._update_count_state()

        self._probe_workers = [w for w in self._probe_workers if w.isRunning()]
        worker = ProbeWorker(self.ffmpeg_engine, new_paths)
        worker.item_probed.connect(self._on_item_probed)
        worker.finished.connect(lambda w=worker: self._cleanup_probe_worker(w))
        self._probe_workers.append(worker)
        worker.start()

    def _cleanup_probe_worker(self, worker: ProbeWorker):
        if worker in self._probe_workers:
            self._probe_workers.remove(worker)
        worker.deleteLater()

    def _on_item_probed(self, p: Path, info: Optional[MediaInfo]):
        if not info:
            return
        try:
            row = self.file_items.index(p)
        except ValueError:
            return
        if row >= self.table.rowCount():
            return
        self.media_infos[str(p)] = info

        if info.has_video and info.video_stream:
            vc = info.video_stream.codec_name.upper()
            spec_text = f"{info.video_stream.width}x{info.video_stream.height}"
            if info.video_stream.fps:
                spec_text += f" · {info.video_stream.fps:g}fps"
            fmt_text = f"{p.suffix.upper().lstrip('.')} ({vc})"
        elif info.audio_stream:
            ac = info.audio_stream.codec_name.upper()
            sr = info.audio_stream.sample_rate
            ch = info.audio_stream.channels
            spec_text = f"{sr:,} Hz · {ch}ch" if sr else f"{ch}ch"
            fmt_text = f"{p.suffix.upper().lstrip('.')} ({ac})"
        else:
            fmt_text = p.suffix.upper().lstrip(".")
            spec_text = "--"

        ext_item = self.table.item(row, 1)
        if ext_item:
            ext_item.setText(fmt_text)

        spec_item = self.table.item(row, 2)
        if spec_item:
            spec_item.setText(spec_text)

        dur_item = self.table.item(row, 3)
        if dur_item:
            dur_item.setText(info.display_duration)

        self._update_audio_only_guard()

    def _refresh_batch_progress(self):
        if not self._active_batch_ids:
            self.batch_prog_card.setVisible(False)
            return
        total = len(self._active_batch_ids)
        done = 0
        sum_pct = 0.0
        has_running = False
        for tid in self._active_batch_ids:
            task = self.task_manager.get_task(tid)
            if not task:
                done += 1
                sum_pct += 100.0
                continue
            if task.status in (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED):
                done += 1
                sum_pct += 100.0 if task.status == TaskStatus.COMPLETED else task.progress
            else:
                has_running = True
                sum_pct += task.progress

        avg_pct = int(round(sum_pct / max(1, total)))
        self.batch_prog_card.setVisible(True)
        self.batch_prog_bar.setValue(avg_pct)
        self.batch_prog_label.setText(tr("conv.batch_progress", done=done, total=total, pct=avg_pct))
        self.cancel_batch_btn.setVisible(has_running)

    def _on_task_updated(self, task_id: str):
        p = self._task_row_paths.get(task_id)
        if p is None:
            return
        task = self.task_manager.get_task(task_id)
        if not task:
            return
        try:
            row = self.file_items.index(p)
        except ValueError:
            return
        if row < self.table.rowCount():
            status_item = self.table.item(row, 5)
            if status_item and task.status == TaskStatus.RUNNING:
                status_item.setData(Qt.ItemDataRole.UserRole, "common.converting")
                status_item.setData(Qt.ItemDataRole.UserRole + 1, int(task.progress))
                status_item.setText(f"{tr('common.converting')} {int(task.progress)}%")
        self._refresh_batch_progress()

    def _on_task_finished(self, task_id: str, status_key: str):
        p = self._task_row_paths.pop(task_id, None)
        if p is None:
            return
        try:
            row = self.file_items.index(p)
        except ValueError:
            return
        if row < self.table.rowCount():
            status_item = self.table.item(row, 5)
            if status_item:
                status_item.setData(Qt.ItemDataRole.UserRole, status_key)
                status_item.setData(Qt.ItemDataRole.UserRole + 1, None)
                status_item.setText(tr(status_key))
        self._refresh_batch_progress()

    def _cancel_active_batch(self):
        cancelled = 0
        for tid in list(self._active_batch_ids):
            task = self.task_manager.get_task(tid)
            if task and task.status in (TaskStatus.PENDING, TaskStatus.RUNNING):
                if self.task_manager.cancel_task(tid):
                    cancelled += 1
        self._refresh_batch_progress()
        if cancelled > 0:
            ToastManager.show_toast(
                self,
                title=tr("conv.toast_cancelled_title"),
                message=tr("conv.toast_cancelled_msg", n=cancelled),
                toast_type=ToastType.INFO,
            )

    def _remove_selected_rows(self):
        selected_rows = sorted({idx.row() for idx in self.table.selectedIndexes()}, reverse=True)
        for r in selected_rows:
            if 0 <= r < len(self.file_items):
                removed_path = self.file_items.pop(r)
                self.media_infos.pop(str(removed_path), None)
                self.table.removeRow(r)
        self._update_count_state()

    def _clear_list(self):
        self.file_items.clear()
        self.media_infos.clear()
        self._active_batch_ids.clear()
        self.table.setRowCount(0)
        self.batch_prog_card.setVisible(False)
        self._update_count_state()

    def _start_batch_conversion(self):
        if not self.file_items:
            StyledDialog.information(self, tr("conv.empty_title"), tr("conv.empty_msg"))
            return

        cfg = self.config_mgr.get()
        out_dir = cfg.output_dir
        fmt = self.format_selector.get_selected_format().upper()
        opts = self.options_panel.get_options(fmt)
        is_video_target = fmt in VIDEO_FORMAT_KEYS

        # Foolproof guard: check pure audio files when target is video or GIF
        valid_pairs = []
        skipped_rows = []
        for idx, p in enumerate(self.file_items):
            if is_video_target and self._is_file_audio_only(p):
                skipped_rows.append(idx)
            else:
                valid_pairs.append((idx, p))

        if not valid_pairs:
            StyledDialog.warning(
                self,
                tr("conv.guard_all_blocked_title"),
                tr("conv.guard_all_blocked_msg", fmt=fmt),
            )
            return

        for r in skipped_rows:
            status_item = self.table.item(r, 5)
            if status_item:
                status_item.setData(Qt.ItemDataRole.UserRole, "conv.guard_skipped")
                status_item.setData(Qt.ItemDataRole.UserRole + 1, None)
                status_item.setText(tr("conv.guard_skipped"))

        self._active_batch_ids.clear()
        for idx, p in valid_pairs:
            task = self.task_manager.add_convert_task(
                input_file=p,
                output_dir=out_dir,
                mode=opts["mode"],
                target_format=opts["target_format"],
                audio_quality=opts["audio_quality"],
                audio_codec=opts["audio_codec"],
                video_codec=opts["video_codec"],
                sample_rate=opts["sample_rate"],
                channels=opts["channels"],
                bit_depth=opts["bit_depth"],
                flac_level=opts["flac_level"],
                resolution=opts["resolution"],
                fps=opts["fps"],
                crf=opts["crf"],
                gif_colors=opts["gif_colors"],
                export_mmd_wav=opts["export_mmd_wav"],
            )
            self._task_row_paths[task.task_id] = p
            self._active_batch_ids.append(task.task_id)
            status_item = self.table.item(idx, 5)
            if status_item:
                status_item.setData(Qt.ItemDataRole.UserRole, "common.scheduled")
                status_item.setData(Qt.ItemDataRole.UserRole + 1, None)
                status_item.setText(tr("common.scheduled"))

        self._refresh_batch_progress()

        ToastManager.show_toast(
            self,
            title=tr("conv.toast_queued_title"),
            message=tr("conv.toast_queued_msg", n=len(valid_pairs), fmt=fmt),
            toast_type=ToastType.SUCCESS,
        )

    def shutdown_workers(self):
        remaining = []
        for w in list(self._probe_workers):
            try:
                w.requestInterruption()
                w.quit()
                if not w.wait(3000):
                    remaining.append(w)
            except RuntimeError:
                pass
        self._probe_workers = remaining

    def closeEvent(self, event):
        self.shutdown_workers()
        super().closeEvent(event)
