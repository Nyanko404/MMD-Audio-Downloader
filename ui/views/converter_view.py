"""
Batch Local Media Converter View for MMD Audio Downloader.
Features editorial drop zone with crisp vector icons, expanding file table (no dead voids),
per-row removal, background ffprobe inspection, and working batch conversion via TaskManager.
"""

from pathlib import Path
from typing import Dict, List, Optional
from PySide6.QtCore import QSize, Qt, QThread, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.config import ConfigManager
from core.ffmpeg_engine import FFmpegEngine, MediaInfo
from core.task_manager import TaskManager
from core.utils import format_bytes
from ui.components.hero_banner import HeroBannerWidget
from ui.components.toast import ToastManager, ToastType
from ui.icons import get_icon, render_svg_pixmap
from ui.theme import ThemeManager, hex_to_rgb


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
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self._is_hovered = False
        self.setMinimumHeight(280)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._setup_ui()
        self.theme_mgr.theme_changed.connect(self._on_theme_changed)
        self._apply_theme()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 32, 32, 32)
        layout.setSpacing(12)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # Center Icon Badge
        self.icon_badge = QLabel()
        self.icon_badge.setFixedSize(58, 58)
        self.icon_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.icon_badge, 0, Qt.AlignmentFlag.AlignCenter)

        # Title
        self.title_lbl = QLabel("拖曳音樂或影片檔案至此處，或點擊選擇檔案")
        self.title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.title_lbl)

        # Subtitle
        self.sub_lbl = QLabel("支援 MP3、MP4、FLAC、M4A、OGG、WAV、MKV、MOV 等格式，可一次匯入整個資料夾")
        self.sub_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.sub_lbl.setWordWrap(True)
        layout.addWidget(self.sub_lbl)

        # 3 Feature Pills
        pills_layout = QHBoxLayout()
        pills_layout.setSpacing(10)
        pills_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.pill_labels: List[QLabel] = []
        for text in ["多檔批次轉換", "GPU 硬體加速", "無損音質保留"]:
            pill = QLabel(text)
            pills_layout.addWidget(pill)
            self.pill_labels.append(pill)

        layout.addLayout(pills_layout)
        layout.addSpacing(6)

        # Browse Button
        self.browse_btn = QPushButton("瀏覽並加入檔案")
        self.browse_btn.setFixedHeight(38)
        self.browse_btn.setMinimumWidth(180)
        self.browse_btn.setIconSize(QSize(15, 15))
        self.browse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.browse_btn.clicked.connect(self.add_files_clicked.emit)
        layout.addWidget(self.browse_btn, 0, Qt.AlignmentFlag.AlignCenter)

    def _apply_theme(self):
        t = self.theme_mgr.tokens()
        self.icon_badge.setPixmap(render_svg_pixmap("upload", t["accent_title"], 26))
        self.icon_badge.setStyleSheet(
            f"background-color: {t['accent_soft']}; border: 1px solid {t['accent_border']}; border-radius: 29px;"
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
                f"padding: 4px 12px; font-size: 12px; font-weight: 600;"
            )
        self.browse_btn.setIcon(get_icon("folder", t["text_primary"], 15))
        self.update()

    def _on_theme_changed(self, mode: str, accent: str):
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
    """View for converting local audio and video files in batch."""

    SUPPORTED_EXTS = {
        ".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus",
        ".mp4", ".mkv", ".webm", ".mov", ".avi", ".wmv", ".ts",
    }

    def __init__(self, task_manager: TaskManager, parent=None):
        super().__init__(parent)
        self.task_manager = task_manager
        self.config_mgr = ConfigManager()
        self.ffmpeg_engine = self.task_manager.ffmpeg_engine
        self.theme_mgr = ThemeManager()

        self.file_items: List[Path] = []
        self.media_infos: Dict[str, MediaInfo] = {}
        self._probe_workers: List[ProbeWorker] = []
        self._task_row_paths: Dict[str, Path] = {}

        self._setup_ui()
        self.setAcceptDrops(True)
        self.task_manager.signals.task_completed.connect(lambda tid: self._on_task_status_changed(tid, "已完成"))
        self.task_manager.signals.task_failed.connect(lambda tid, _err: self._on_task_status_changed(tid, "失敗"))
        self.task_manager.signals.task_cancelled.connect(lambda tid: self._on_task_status_changed(tid, "已取消"))
        self.theme_mgr.theme_changed.connect(self._on_theme_changed)
        self._apply_theme()

    def _setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(28, 22, 28, 22)
        main_layout.setSpacing(16)

        # Target Format dropdown on the right of header
        fmt_container = QWidget()
        fmt_layout = QHBoxLayout(fmt_container)
        fmt_layout.setContentsMargins(0, 0, 0, 0)
        fmt_layout.setSpacing(10)

        self.lbl_target = QLabel("目標格式")
        self.lbl_target.setProperty("class", "field_label")
        self.batch_fmt_combo = QComboBox()
        self.batch_fmt_combo.setFixedHeight(36)
        self.batch_fmt_combo.setMinimumWidth(268)
        self.batch_fmt_combo.addItems([
            "MMD 專用 WAV (44.1 kHz / 16-bit)",
            "WAV (標準 44.1 kHz PCM)",
            "MP3 (最高音質 320 kbps)",
            "MP3 (標準音質 192 kbps)",
            "FLAC (無損壓縮音訊)",
            "M4A (AAC 256 kbps)",
            "MP4 (H.264 · GPU 加速)",
            "MP4 (HEVC / H.265 · GPU 加速)",
            "MKV (無損多軌影音容器)",
        ])
        fmt_layout.addWidget(self.lbl_target)
        fmt_layout.addWidget(self.batch_fmt_combo)

        # 1. Editorial Page Header
        self.hero_banner = HeroBannerWidget(
            title="格式轉換",
            desc=[
                "支援多種音訊與影片格式相互轉換，提供單檔與整個資料夾批次佇列處理。"
            ],
            badge_type="converter",
            right_widget=fmt_container,
        )
        main_layout.addWidget(self.hero_banner)

        # 2. Drop Zone (expands cleanly when empty — zero awkward dead void!)
        self.drop_zone = DropZoneWidget(self)
        self.drop_zone.add_files_clicked.connect(self._on_add_files)
        main_layout.addWidget(self.drop_zone, 1)

        # 3. File List Table (expands cleanly when files are added)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels([
            "檔案名稱", "格式 / 編碼", "採樣率", "聲道", "時長", "大小", "狀態"
        ])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in range(1, 7):
            self.table.horizontalHeader().setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(38)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setVisible(False)
        main_layout.addWidget(self.table, 1)

        # 4. Bottom Action Bar (sized cleanly so all buttons fit at 980x680 with zero overflow)
        action_bar = QHBoxLayout()
        action_bar.setSpacing(8)

        self.add_files_btn = QPushButton("加入檔案")
        self.add_files_btn.setFixedHeight(38)
        self.add_files_btn.setIconSize(QSize(14, 14))
        self.add_files_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self.add_folder_btn = QPushButton("加入資料夾")
        self.add_folder_btn.setFixedHeight(38)
        self.add_folder_btn.setIconSize(QSize(14, 14))
        self.add_folder_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self.remove_sel_btn = QPushButton("移除選取")
        self.remove_sel_btn.setFixedHeight(38)
        self.remove_sel_btn.setIconSize(QSize(13, 13))
        self.remove_sel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.remove_sel_btn.setVisible(False)

        self.clear_btn = QPushButton("清空清單")
        self.clear_btn.setFixedHeight(38)
        self.clear_btn.setIconSize(QSize(13, 13))
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        for b in (self.add_files_btn, self.add_folder_btn, self.remove_sel_btn, self.clear_btn):
            b.setStyleSheet("QPushButton { padding: 6px 11px; }")

        self.count_label = QLabel("")
        self.count_label.setProperty("class", "muted")

        self.convert_all_btn = QPushButton("開始批次轉換")
        self.convert_all_btn.setProperty("class", "primary")
        self.convert_all_btn.setFixedHeight(40)
        self.convert_all_btn.setIconSize(QSize(14, 14))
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

        self.add_files_btn.clicked.connect(self._on_add_files)
        self.add_folder_btn.clicked.connect(self._on_add_folder)
        self.remove_sel_btn.clicked.connect(self._remove_selected_rows)
        self.clear_btn.clicked.connect(self._clear_list)
        self.convert_all_btn.clicked.connect(self._start_batch_conversion)

    def _apply_theme(self):
        t = self.theme_mgr.tokens()
        self.add_files_btn.setIcon(get_icon("folder", t["text_primary"], 15))
        self.add_folder_btn.setIcon(get_icon("folder_open", t["text_primary"], 15))
        self.remove_sel_btn.setIcon(get_icon("close", t["text_secondary"], 14))
        self.clear_btn.setIcon(get_icon("trash", t["text_secondary"], 14))
        self.convert_all_btn.setIcon(get_icon("play", t["cta_text"], 14))

    def _on_theme_changed(self, mode: str, accent: str):
        self._apply_theme()

    def _update_count_state(self):
        has_files = len(self.file_items) > 0
        self.drop_zone.setVisible(not has_files)
        self.table.setVisible(has_files)
        self.remove_sel_btn.setVisible(has_files)
        self.count_label.setText(f"共 {len(self.file_items)} 個檔案" if has_files else "")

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
            "選取要轉檔的多媒體檔案",
            "",
            "影音檔案 (*.mp3 *.wav *.flac *.m4a *.aac *.ogg *.opus *.mp4 *.mkv *.webm *.mov);;所有檔案 (*.*)",
        )
        if files:
            self._add_paths_to_table([Path(f) for f in files])

    def _on_add_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "選取包含媒體的資料夾")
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

            sr_item = QTableWidgetItem("讀取中...")
            sr_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 2, sr_item)

            ch_item = QTableWidgetItem("--")
            ch_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 3, ch_item)

            dur_item = QTableWidgetItem("--:--")
            dur_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 4, dur_item)

            try:
                sz = format_bytes(p.stat().st_size)
            except Exception:
                sz = "--"
            sz_item = QTableWidgetItem(sz)
            sz_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 5, sz_item)

            status_item = QTableWidgetItem("就緒")
            status_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 6, status_item)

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

        codec_name = "--"
        if info.audio_stream:
            codec_name = info.audio_stream.codec_name.upper()
        elif info.video_stream:
            codec_name = f"{info.video_stream.codec_name.upper()} 影片"

        ext_item = self.table.item(row, 1)
        if ext_item:
            ext_item.setText(f"{p.suffix.upper().lstrip('.')} ({codec_name})")

        if info.audio_stream and info.audio_stream.sample_rate:
            sr_item = self.table.item(row, 2)
            if sr_item:
                sr_item.setText(f"{info.audio_stream.sample_rate:,} Hz")

        if info.audio_stream and info.audio_stream.channels:
            ch_item = self.table.item(row, 3)
            if ch_item:
                ch = info.audio_stream.channels
                ch_item.setText(f"{ch} 聲道 ({'立體' if ch == 2 else '單聲'})")

        dur_item = self.table.item(row, 4)
        if dur_item:
            dur_item.setText(info.display_duration)

    def _on_task_status_changed(self, task_id: str, status_text: str):
        p = self._task_row_paths.pop(task_id, None)
        if p is None:
            return
        try:
            row = self.file_items.index(p)
        except ValueError:
            return
        if row < self.table.rowCount():
            status_item = self.table.item(row, 6)
            if status_item:
                status_item.setText(status_text)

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
        self.table.setRowCount(0)
        self._update_count_state()

    def _start_batch_conversion(self):
        if not self.file_items:
            QMessageBox.information(self, "清單為空", "請先加入至少一個要轉檔的音訊或影片檔案！")
            return

        cfg = self.config_mgr.get()
        out_dir = cfg.output_dir
        combo_text = self.batch_fmt_combo.currentText()

        mode = "audio"
        fmt = "WAV"
        sr = 44100
        ch = 2
        quality = "best"
        video_codec = "h264"

        if "MMD 專用" in combo_text:
            mode = "mmd_wav"
            fmt = "WAV"
            sr = 44100
            ch = 2
        elif "WAV" in combo_text:
            fmt = "WAV"
            sr = 44100
        elif "MP3" in combo_text:
            fmt = "MP3"
            quality = "320k" if "320" in combo_text else "192k"
        elif "FLAC" in combo_text:
            fmt = "FLAC"
        elif "M4A" in combo_text:
            fmt = "M4A"
            quality = "256k"
        elif "MP4" in combo_text:
            mode = "video"
            fmt = "MP4"
            video_codec = "hevc" if "HEVC" in combo_text else "h264"
        elif "MKV" in combo_text:
            mode = "video"
            fmt = "MKV"
            video_codec = "copy"

        for idx, p in enumerate(self.file_items):
            task = self.task_manager.add_convert_task(
                input_file=p,
                output_dir=out_dir,
                mode=mode,
                target_format=fmt,
                audio_quality=quality,
                video_codec=video_codec,
                sample_rate=sr,
                channels=ch,
            )
            self._task_row_paths[task.task_id] = p
            status_item = self.table.item(idx, 6)
            if status_item:
                status_item.setText("已排程")

        ToastManager.show_toast(
            self,
            title="批次轉檔已加入任務佇列",
            message=f"已將 {len(self.file_items)} 個檔案排入轉檔程序，請至「任務管理」查看進度",
            toast_type=ToastType.SUCCESS,
        )

    def closeEvent(self, event):
        remaining = []
        for w in list(self._probe_workers):
            if w.isRunning():
                w.requestInterruption()
                w.quit()
                if not w.wait(3000):
                    remaining.append(w)
        self._probe_workers = remaining
        super().closeEvent(event)
