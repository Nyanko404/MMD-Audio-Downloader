"""
Editorial Task Card Component for MMD Audio Downloader.
Displays real-time progress, speed, ETA, MMD compatibility badge, elided long titles,
interactive detail dialog, audio preview trigger, and file actions in both Light and Dark themes.
"""

import os
import subprocess
import sys
import time
from pathlib import Path
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
)

from core.i18n import I18nManager, tr
from core.task_manager import TaskItem, TaskStatus, TaskType
from core.utils import format_bytes, format_speed, format_time
from ui.m3.widgets import M3Button, M3ProgressBar
from ui.components.styled_dialog import StyledDialog
from ui.icons import get_icon, render_svg_pixmap
from ui.theme import ThemeManager, get_display_font_family


class TaskCard(QFrame):
    """Visual card representing a background download or conversion task."""

    cancel_clicked = Signal(str)
    retry_clicked = Signal(str)
    remove_clicked = Signal(str)
    play_clicked = Signal(str)

    def __init__(self, task: TaskItem, parent=None):
        super().__init__(parent)
        self.task = task
        self.theme_mgr = ThemeManager()
        self._raw_title = ""
        self._raw_sub = ""
        self.setProperty("class", "card")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._setup_ui()
        self.retranslate()
        self.theme_mgr.theme_changed.connect(self._on_theme_changed)
        I18nManager().language_changed.connect(self._on_language_changed)
        self._apply_theme()

    def _setup_ui(self):
        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(14, 12, 14, 12)
        main_layout.setSpacing(12)

        # 1. Left Media Icon Tile
        self.thumb_box = QLabel()
        self.thumb_box.setFixedSize(44, 44)
        self.thumb_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        main_layout.addWidget(self.thumb_box, 0, Qt.AlignmentFlag.AlignVCenter)

        # 2. Middle Details Column (constrained so right buttons never overflow even at 980px width)
        mid_col = QVBoxLayout()
        mid_col.setContentsMargins(0, 0, 0, 0)
        mid_col.setSpacing(5)

        # Row 1: Badges + Percentage
        badge_row = QHBoxLayout()
        badge_row.setContentsMargins(0, 0, 0, 0)
        badge_row.setSpacing(6)

        self.type_badge = QLabel("影音下載")
        badge_row.addWidget(self.type_badge)

        self.mode_badge = QLabel("MMD WAV")
        badge_row.addWidget(self.mode_badge)

        self.verify_pill = QLabel("MMD 驗證通過")
        self.verify_pill.setToolTip("已驗證：16-bit Signed PCM · 44.1 kHz · Stereo WAV")
        self.verify_pill.setVisible(False)
        badge_row.addWidget(self.verify_pill)

        badge_row.addStretch(1)

        self.pct_label = QLabel("0%")
        badge_row.addWidget(self.pct_label)
        mid_col.addLayout(badge_row)

        # Row 2: Title (Ignored horizontal policy so it never pushes buttons off-screen)
        self.title_label = QLabel()
        self.title_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.title_label.setMinimumWidth(80)
        mid_col.addWidget(self.title_label)

        # Row 3: Source URL / File Path
        self.sub_label = QLabel()
        self.sub_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.sub_label.setMinimumWidth(80)
        mid_col.addWidget(self.sub_label)

        # Row 4: Sleek Progress Bar
        self.progress_bar = M3ProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setFixedHeight(5)
        self.progress_bar.setTextVisible(False)
        mid_col.addWidget(self.progress_bar)

        # Row 5: Status summary
        self.status_label = QLabel("等候中...")
        self.status_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        mid_col.addWidget(self.status_label)

        main_layout.addLayout(mid_col, 1)

        # 3. Right Action Buttons (Compact padding so all buttons fit cleanly even at 980x680)
        right_box = QHBoxLayout()
        right_box.setContentsMargins(2, 0, 0, 0)
        right_box.setSpacing(5)
        right_box.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight)

        self.play_btn = M3Button("試聽")
        self.play_btn.setFixedHeight(32)
        self.play_btn.setIconSize(QSize(13, 13))
        self.play_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.play_btn.setToolTip("於 MMD WAV 播放器試聽")
        self.play_btn.clicked.connect(self._on_play_clicked)

        self.open_folder_btn = M3Button("開啟位置")
        self.open_folder_btn.setFixedHeight(32)
        self.open_folder_btn.setIconSize(QSize(13, 13))
        self.open_folder_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_folder_btn.setToolTip("在檔案總管中顯示檔案")
        self.open_folder_btn.clicked.connect(self._open_folder)

        self.retry_btn = M3Button("重試")
        self.retry_btn.setFixedHeight(32)
        self.retry_btn.setIconSize(QSize(13, 13))
        self.retry_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.retry_btn.clicked.connect(lambda: self.retry_clicked.emit(self.task.task_id))

        self.detail_btn = M3Button("詳細")
        self.detail_btn.setFixedHeight(32)
        self.detail_btn.setIconSize(QSize(13, 13))
        self.detail_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.detail_btn.setToolTip("查看任務詳細資訊")
        self.detail_btn.clicked.connect(self._show_details)

        self.cancel_btn = M3Button("取消")
        self.cancel_btn.setFixedHeight(32)
        self.cancel_btn.setProperty("class", "danger")
        self.cancel_btn.setIconSize(QSize(13, 13))
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.clicked.connect(lambda: self.cancel_clicked.emit(self.task.task_id))

        self.remove_btn = M3Button()
        self.remove_btn.setFixedSize(32, 32)
        self.remove_btn.setIconSize(QSize(14, 14))
        self.remove_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.remove_btn.setToolTip("從清單移除此紀錄")
        self.remove_btn.clicked.connect(lambda: self.remove_clicked.emit(self.task.task_id))

        for compact_btn in (self.play_btn, self.open_folder_btn, self.retry_btn, self.detail_btn, self.cancel_btn):
            compact_btn.setStyleSheet("QPushButton { padding: 4px 10px; font-size: 13px; }")
        self.remove_btn.setStyleSheet("QPushButton { padding: 0px; }")

        right_box.addWidget(self.play_btn)
        right_box.addWidget(self.open_folder_btn)
        right_box.addWidget(self.retry_btn)
        right_box.addWidget(self.detail_btn)
        right_box.addWidget(self.cancel_btn)
        right_box.addWidget(self.remove_btn)
        main_layout.addLayout(right_box)

    def _refresh_elided_texts(self):
        avail_w = max(120, self.title_label.width() - 4)
        fm_title = self.title_label.fontMetrics()
        self.title_label.setText(fm_title.elidedText(self._raw_title, Qt.TextElideMode.ElideRight, avail_w))
        fm_sub = self.sub_label.fontMetrics()
        self.sub_label.setText(fm_sub.elidedText(self._raw_sub, Qt.TextElideMode.ElideMiddle, avail_w))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._refresh_elided_texts()

    def _apply_theme(self):
        t = self.theme_mgr.tokens()
        disp = get_display_font_family()

        is_video = (self.task.mode == "video" or self.task.target_format.upper() in ("MP4", "MKV", "AVI", "MOV", "WEBM", "GIF"))
        if self.task.task_type == TaskType.COMPRESS:
            icon_name = "compress"
        elif is_video:
            icon_name = "film"
        elif self.task.mode == "mmd_wav":
            icon_name = "waveform"
        else:
            icon_name = "music"
        self.thumb_box.setPixmap(render_svg_pixmap(icon_name, t["accent_title"], 22))
        self.thumb_box.setStyleSheet(
            f"background-color: {t['accent_soft']}; border: 1px solid {t['accent_border']}; border-radius: 6px;"
        )

        self.type_badge.setStyleSheet(
            f"background-color: {t['bg_card_alt']}; color: {t['text_secondary']}; "
            f"border: 1px solid {t['border']}; border-radius: 3px; "
            f"padding: 1px 7px; font-size: 12px; font-weight: 600;"
        )
        self.mode_badge.setStyleSheet(
            f"background-color: {t['accent_soft']}; color: {t['accent_title']}; "
            f"border: 1px solid {t['accent_border']}; border-radius: 3px; "
            f"padding: 1px 7px; font-size: 12px; font-weight: 600;"
        )
        self.verify_pill.setStyleSheet(
            f"background-color: {t['success_soft']}; color: {t['success']}; "
            f"border: 1px solid {t['success']}; border-radius: 3px; "
            f"padding: 1px 7px; font-size: 12px; font-weight: 600;"
        )
        self.pct_label.setStyleSheet(
            f'font-family: "{disp}", sans-serif; font-size: 14px; font-weight: 700; '
            f"letter-spacing: 0.5px; color: {t['text_secondary']}; background: transparent;"
        )
        self.title_label.setStyleSheet(
            f"font-size: 14px; font-weight: 700; color: {t['text_primary']}; background: transparent;"
        )
        self.sub_label.setStyleSheet(
            f"font-size: 13px; color: {t['text_muted']}; background: transparent;"
        )

        if self.task.status in (TaskStatus.FAILED, TaskStatus.CANCELLED):
            status_col = t["danger"]
            self.progress_bar.setStyleSheet(
                f"QProgressBar {{ background-color: {t['danger_soft']}; border: none; border-radius: 4px; }}"
                f"QProgressBar::chunk {{ background-color: {t['danger']}; border-radius: 4px; }}"
            )
        elif self.task.status == TaskStatus.COMPLETED:
            status_col = t["success"]
            self.progress_bar.setStyleSheet("")
        else:
            status_col = t["text_secondary"]
            self.progress_bar.setStyleSheet("")
        self.status_label.setStyleSheet(f"color: {status_col}; font-size: 13px; background: transparent;")

        # Button vector icons
        self.play_btn.setIcon(get_icon("play", t["text_primary"], 13))
        self.open_folder_btn.setIcon(get_icon("folder_open", t["text_primary"], 14))
        self.retry_btn.setIcon(get_icon("refresh", t["text_primary"], 14))
        self.detail_btn.setIcon(get_icon("info", t["text_secondary"], 14))
        self.cancel_btn.setIcon(get_icon("close", t["danger"], 13))
        self.remove_btn.setIcon(get_icon("trash", t["text_muted"], 14))

    def update_task(self, task: TaskItem):
        self.task = task
        raw_t = (task.title or (Path(task.source).name if task.source else "任務")).strip()
        if len(raw_t) > 90:
            raw_t = raw_t[:89] + "…"
        self._raw_title = raw_t
        self._raw_sub = task.source or ""
        self.title_label.setToolTip(self._raw_title)
        self.sub_label.setToolTip(self._raw_sub)
        self._refresh_elided_texts()

        if task.task_type == TaskType.DOWNLOAD:
            self.type_badge.setText(tr("tasks.type_download"))
        elif task.task_type == TaskType.COMPRESS:
            self.type_badge.setText(tr("tasks.type_compress"))
        else:
            self.type_badge.setText(tr("tasks.type_convert"))
        if task.mode == "mmd_wav":
            self.mode_badge.setText("MMD WAV")
        elif (
            task.target_format.upper() == "M4A"
            and (
                (task.audio_codec or "").lower() in ("mp4", "mp4_audio")
                or (task.output_file or "").lower().endswith(".mp4")
            )
        ):
            self.mode_badge.setText("MP4 Audio")
        else:
            self.mode_badge.setText(f"{task.target_format.upper()}")

        pct = int(task.progress)
        self.progress_bar.setValue(pct)
        self.pct_label.setText(f"{pct}%")

        is_audio_output = (
            task.mode in ("mmd_wav", "audio")
            or task.target_format.upper() in ("WAV", "MP3", "FLAC", "M4A", "OGG", "OPUS", "AAC")
        )
        has_valid_file = bool(task.output_file and Path(task.output_file).exists())

        if task.status == TaskStatus.RUNNING:
            spd_str = format_speed(task.speed) if task.speed > 0 else ""
            eta_str = format_time(task.eta) if task.eta > 0 else ""
            if spd_str and eta_str:
                self.status_label.setText(tr("tasks.status_downloading", pct=pct, spd=spd_str, eta=eta_str))
            elif task.message:
                self.status_label.setText(task.message)
            else:
                self.status_label.setText(tr("tasks.status_processing", pct=pct))

            self.play_btn.setVisible(False)
            self.open_folder_btn.setVisible(False)
            self.retry_btn.setVisible(False)
            self.cancel_btn.setVisible(True)
            self.remove_btn.setVisible(False)
            self.verify_pill.setVisible(False)

        elif task.status == TaskStatus.COMPLETED:
            finish_time = time.strftime("%Y/%m/%d %H:%M", time.localtime(task.finished_at)) if task.finished_at else ""
            sz_bytes = task.downloaded_bytes or task.total_bytes
            if not sz_bytes and has_valid_file:
                try:
                    sz_bytes = Path(task.output_file).stat().st_size
                except Exception:
                    sz_bytes = 0
            sz_str = format_bytes(sz_bytes) if sz_bytes else ""
            meta_parts = [tr("common.completed")]
            if finish_time:
                meta_parts.append(finish_time)
            if sz_str:
                meta_parts.append(sz_str)
            self.status_label.setText(" · ".join(meta_parts))

            self.play_btn.setVisible(is_audio_output and has_valid_file)
            self.open_folder_btn.setVisible(True)
            self.retry_btn.setVisible(False)
            self.cancel_btn.setVisible(False)
            self.remove_btn.setVisible(True)

            if task.mode == "mmd_wav":
                self.verify_pill.setVisible(True)
                self.verify_pill.setText(tr("tasks.verify_ok") if task.is_mmd_valid else tr("tasks.verify_wav_done"))
                self.verify_pill.setToolTip(
                    task.verification_msg or tr("tasks.tip_verify")
                )
            else:
                self.verify_pill.setVisible(False)

        elif task.status in (TaskStatus.FAILED, TaskStatus.CANCELLED):
            err_msg = task.error_message or task.message or (tr("common.cancelled") if task.status == TaskStatus.CANCELLED else tr("common.failed"))
            self.status_label.setText(err_msg)
            self.play_btn.setVisible(False)
            self.open_folder_btn.setVisible(False)
            self.retry_btn.setVisible(True)
            self.cancel_btn.setVisible(False)
            self.remove_btn.setVisible(True)
            self.verify_pill.setVisible(False)

        else:
            self.status_label.setText(tr("tasks.status_queued"))
            self.play_btn.setVisible(False)
            self.open_folder_btn.setVisible(False)
            self.retry_btn.setVisible(False)
            self.cancel_btn.setVisible(True)
            self.remove_btn.setVisible(False)
            self.verify_pill.setVisible(False)

        self._apply_theme()

    def _on_play_clicked(self):
        if self.task.output_file and Path(self.task.output_file).exists():
            self.play_clicked.emit(self.task.output_file)

    def _show_details(self):
        type_map = {
            TaskType.DOWNLOAD: tr("tasks.type_download"),
            TaskType.COMPRESS: tr("tasks.type_compress"),
            TaskType.CONVERT: tr("tasks.type_convert"),
        }
        status_map = {
            TaskStatus.PENDING: tr("common.pending"),
            TaskStatus.RUNNING: tr("common.running"),
            TaskStatus.COMPLETED: tr("common.completed"),
            TaskStatus.FAILED: tr("common.failed"),
            TaskStatus.CANCELLED: tr("common.cancelled"),
        }
        lines = [
            tr("tasks.detail_name", val=self._raw_title),
            tr("tasks.detail_type", val=type_map.get(self.task.task_type, self.task.task_type.value)),
            tr("tasks.detail_format", fmt=self.task.target_format, mode=self.task.mode),
            tr("tasks.detail_status", status=status_map.get(self.task.status, self.task.status.value), pct=self.task.progress),
            tr("tasks.detail_source", val=self.task.source),
        ]
        if self.task.output_file:
            lines.append(tr("tasks.detail_output", val=self.task.output_file))
        if self.task.verification_msg:
            lines.append(tr("tasks.detail_verify", val=self.task.verification_msg))
        if self.task.media_details:
            lines.append(f"\n{tr('tasks.detail_specs')}")
            for k, v in self.task.media_details.items():
                lines.append(f"  · {k}: {v}")
        if self.task.error_message:
            lines.append(f"\n{tr('tasks.detail_error', val=self.task.error_message)}")
        StyledDialog.information(self, tr("tasks.detail_title"), "\n".join(lines))

    def _open_folder(self):
        folder = self.task.output_dir
        if self.task.output_file and Path(self.task.output_file).exists():
            p = Path(self.task.output_file)
            if sys.platform == "win32":
                subprocess.Popen(f'explorer /select,"{p}"')
                return
        if folder and Path(folder).exists():
            if sys.platform == "win32":
                os.startfile(folder)
            else:
                subprocess.Popen(["xdg-open", folder])

    def _on_theme_changed(self, mode: str, accent: str):
        self._apply_theme()

    def _on_language_changed(self, _lang: str):
        self.retranslate()

    def retranslate(self):
        self.play_btn.setText(tr("tasks.btn_play"))
        self.play_btn.setToolTip(tr("tasks.tip_play"))
        self.open_folder_btn.setText(tr("common.open_location"))
        self.open_folder_btn.setToolTip(tr("tasks.tip_open"))
        self.retry_btn.setText(tr("common.retry"))
        self.detail_btn.setText(tr("tasks.btn_detail"))
        self.detail_btn.setToolTip(tr("tasks.tip_detail"))
        self.cancel_btn.setText(tr("common.cancel"))
        self.remove_btn.setToolTip(tr("tasks.tip_remove"))
        self.update_task(self.task)
