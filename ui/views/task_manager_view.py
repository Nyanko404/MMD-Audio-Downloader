"""
Task Manager View for MMD Audio Downloader.
Displays real-time queue, status counters, filter tabs, history export,
and interactive task cards in both Light and Dark editorial themes.
"""

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Dict
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core.config import ConfigManager
from core.task_manager import TaskItem, TaskManager, TaskStatus
from ui.components.empty_state import EmptyStateWidget
from ui.components.hero_banner import HeroBannerWidget
from ui.components.task_card import TaskCard
from ui.components.toast import ToastManager, ToastType
from ui.icons import get_icon
from ui.theme import ThemeManager


class TaskManagerView(QWidget):
    """View managing active and historical download/conversion tasks."""

    play_audio_requested = Signal(str)

    def __init__(self, task_manager: TaskManager, parent=None):
        super().__init__(parent)
        self.task_manager = task_manager
        self.config_mgr = ConfigManager()
        self.theme_mgr = ThemeManager()
        self.card_widgets: Dict[str, TaskCard] = {}
        self.current_filter = "ALL"

        self._setup_ui()
        self._connect_signals()
        self._refresh_all_cards()
        self.theme_mgr.theme_changed.connect(self._on_theme_changed)
        self._apply_theme()

    def _setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(28, 22, 28, 22)
        main_layout.setSpacing(14)

        # 1. Editorial Page Header
        self.hero_banner = HeroBannerWidget(
            title="任務管理",
            desc=[
                "即時監控背景下載與批次轉檔佇列，掌握傳輸速率、剩餘時間與 MMD 驗證狀態。"
            ],
            badge_type="tasks",
        )
        main_layout.addWidget(self.hero_banner)

        # 2. Stats & Action Toolbar Card
        stats_card = QFrame()
        stats_card.setProperty("class", "card")
        stats_layout = QHBoxLayout(stats_card)
        stats_layout.setContentsMargins(16, 12, 16, 12)
        stats_layout.setSpacing(12)

        badges_row = QHBoxLayout()
        badges_row.setSpacing(8)

        self.pill_running = QLabel("執行中 0")
        self.pill_completed = QLabel("已完成 0")
        self.pill_failed = QLabel("失敗 / 取消 0")

        badges_row.addWidget(self.pill_running)
        badges_row.addWidget(self.pill_completed)
        badges_row.addWidget(self.pill_failed)
        stats_layout.addLayout(badges_row)

        stats_layout.addStretch(1)

        self.open_folder_btn = QPushButton("開啟下載目錄")
        self.open_folder_btn.setFixedHeight(34)
        self.open_folder_btn.setMinimumWidth(122)
        self.open_folder_btn.setIconSize(QSize(14, 14))
        self.open_folder_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self.clear_btn = QPushButton("清空已結束")
        self.clear_btn.setFixedHeight(34)
        self.clear_btn.setMinimumWidth(112)
        self.clear_btn.setIconSize(QSize(14, 14))
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self.export_btn = QPushButton("匯出記錄")
        self.export_btn.setFixedHeight(34)
        self.export_btn.setMinimumWidth(100)
        self.export_btn.setIconSize(QSize(14, 14))
        self.export_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        stats_layout.addWidget(self.open_folder_btn)
        stats_layout.addWidget(self.clear_btn)
        stats_layout.addWidget(self.export_btn)
        main_layout.addWidget(stats_card)

        # 3. Filter Tabs Row
        filter_bar = QHBoxLayout()
        filter_bar.setSpacing(8)
        self.filter_group = QButtonGroup(self)

        self.btn_all = QPushButton("全部任務")
        self.btn_running = QPushButton("執行中")
        self.btn_completed = QPushButton("已完成")
        self.btn_failed = QPushButton("失敗 / 取消")

        for b in (self.btn_all, self.btn_running, self.btn_completed, self.btn_failed):
            b.setCheckable(True)
            b.setProperty("class", "filter_tab")
            b.setFixedHeight(32)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            self.filter_group.addButton(b)
            filter_bar.addWidget(b)

        self.btn_all.setChecked(True)
        filter_bar.addStretch(1)
        main_layout.addLayout(filter_bar)

        # 4. Scrollable Task Cards Container
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self.cards_container = QWidget()
        self.cards_layout = QVBoxLayout(self.cards_container)
        self.cards_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.cards_layout.setContentsMargins(0, 2, 4, 8)
        self.cards_layout.setSpacing(10)

        self.empty_state = EmptyStateWidget(
            icon_text="tasks",
            title="目前沒有任何任務",
            description="您可以前往「影音下載」貼上網路連結，或至「MMD WAV 專區」轉換本機音訊檔案。",
            action_text="前往影音下載",
            action_callback=lambda: self.play_audio_requested.emit("__nav_download__"),
        )
        self.cards_layout.addWidget(self.empty_state)
        self.cards_layout.addStretch(1)

        self.scroll.setWidget(self.cards_container)
        main_layout.addWidget(self.scroll, 1)

        self.open_folder_btn.clicked.connect(self._open_downloads_folder)
        self.clear_btn.clicked.connect(self._clear_completed)
        self.export_btn.clicked.connect(self._export_history)
        self.filter_group.buttonClicked.connect(self._on_filter_changed)

    def _apply_theme(self):
        t = self.theme_mgr.tokens()

        self.pill_running.setStyleSheet(
            f"background-color: {t['accent_soft']}; color: {t['accent_title']}; "
            f"border: 1px solid {t['accent_border']}; border-radius: 4px; "
            f"padding: 4px 12px; font-size: 12.5px; font-weight: 700;"
        )
        self.pill_completed.setStyleSheet(
            f"background-color: {t['success_soft']}; color: {t['success']}; "
            f"border: 1px solid {t['success']}; border-radius: 4px; "
            f"padding: 4px 12px; font-size: 12.5px; font-weight: 700;"
        )
        self.pill_failed.setStyleSheet(
            f"background-color: {t['danger_soft']}; color: {t['danger']}; "
            f"border: 1px solid {t['danger']}; border-radius: 4px; "
            f"padding: 4px 12px; font-size: 12.5px; font-weight: 700;"
        )

        self.open_folder_btn.setIcon(get_icon("folder_open", t["text_primary"], 14))
        self.clear_btn.setIcon(get_icon("trash", t["text_secondary"], 14))
        self.export_btn.setIcon(get_icon("export", t["text_secondary"], 14))

    def _connect_signals(self):
        sig = self.task_manager.signals
        sig.task_added.connect(self._on_task_added)
        sig.task_updated.connect(self._on_task_updated)
        sig.task_completed.connect(self._on_task_completed)
        sig.task_failed.connect(self._on_task_failed)
        sig.task_cancelled.connect(self._on_task_cancelled)

    def _on_filter_changed(self, btn: QPushButton):
        if btn == self.btn_all:
            self.current_filter = "ALL"
        elif btn == self.btn_running:
            self.current_filter = "RUNNING"
        elif btn == self.btn_completed:
            self.current_filter = "COMPLETED"
        elif btn == self.btn_failed:
            self.current_filter = "FAILED"
        self._apply_filter()

    def _apply_filter(self):
        visible_count = 0
        for card in self.card_widgets.values():
            status = card.task.status
            should_show = (
                self.current_filter == "ALL"
                or (self.current_filter == "RUNNING" and status in (TaskStatus.RUNNING, TaskStatus.PENDING))
                or (self.current_filter == "COMPLETED" and status == TaskStatus.COMPLETED)
                or (self.current_filter == "FAILED" and status in (TaskStatus.FAILED, TaskStatus.CANCELLED))
            )
            card.setVisible(should_show)
            if should_show:
                visible_count += 1

        self.empty_state.setVisible(visible_count == 0)

    def _refresh_all_cards(self):
        for t in self.task_manager.get_all_tasks():
            self._add_or_update_card(t)
        self._update_stats_display()
        self._apply_filter()

    def _add_or_update_card(self, task: TaskItem):
        if task.task_id not in self.card_widgets:
            card = TaskCard(task, self.cards_container)
            card.cancel_clicked.connect(self.task_manager.cancel_task)
            card.retry_clicked.connect(self.task_manager.retry_task)
            card.remove_clicked.connect(self._remove_task_card)
            card.play_clicked.connect(self.play_audio_requested.emit)

            self.card_widgets[task.task_id] = card
            self.cards_layout.insertWidget(0, card)
        else:
            self.card_widgets[task.task_id].update_task(task)

    def _remove_task_card(self, task_id: str):
        if task_id in self.card_widgets:
            card = self.card_widgets.pop(task_id)
            self.cards_layout.removeWidget(card)
            card.deleteLater()
            self.task_manager.remove_task(task_id)
            self._update_stats_display()
            self._apply_filter()

    def _update_stats_display(self):
        tasks = self.task_manager.get_all_tasks()
        running = len([t for t in tasks if t.status in (TaskStatus.RUNNING, TaskStatus.PENDING)])
        completed = len([t for t in tasks if t.status == TaskStatus.COMPLETED])
        failed = len([t for t in tasks if t.status in (TaskStatus.FAILED, TaskStatus.CANCELLED)])

        self.pill_running.setText(f"執行中 {running}")
        self.pill_completed.setText(f"已完成 {completed}")
        self.pill_failed.setText(f"失敗 / 取消 {failed}")

    def _on_task_added(self, task_id: str):
        task = self.task_manager.get_task(task_id)
        if task:
            self._add_or_update_card(task)
            self._update_stats_display()
            self._apply_filter()

    def _on_task_updated(self, task_id: str):
        task = self.task_manager.get_task(task_id)
        if task and task_id in self.card_widgets:
            self.card_widgets[task_id].update_task(task)
            self._update_stats_display()

    def _on_task_completed(self, task_id: str):
        self._on_task_updated(task_id)
        self._apply_filter()

    def _on_task_failed(self, task_id: str, err: str):
        self._on_task_updated(task_id)
        self._apply_filter()

    def _on_task_cancelled(self, task_id: str):
        self._on_task_updated(task_id)
        self._apply_filter()

    def _open_downloads_folder(self):
        cfg = self.config_mgr.get()
        out_dir = cfg.output_dir
        if out_dir and Path(out_dir).exists():
            if sys.platform == "win32":
                os.startfile(out_dir)
            else:
                subprocess.Popen(["xdg-open", out_dir])
        else:
            QMessageBox.warning(self, "資料夾不存在", f"找不到下載目錄:\n{out_dir}")

    def _clear_completed(self):
        tasks = self.task_manager.get_all_tasks()
        removed = 0
        for t in tasks:
            if t.status in (TaskStatus.COMPLETED, TaskStatus.CANCELLED, TaskStatus.FAILED):
                self._remove_task_card(t.task_id)
                removed += 1
        ToastManager.show_toast(
            self,
            title="已清理任務清單",
            message=f"已移除 {removed} 筆已完成或已結束的任務紀錄",
            toast_type=ToastType.INFO,
        )

    def _export_history(self):
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "匯出任務記錄",
            "task_history.json",
            "JSON 檔案 (*.json);;所有檔案 (*.*)",
        )
        if file_path:
            tasks = [t.to_dict() for t in self.task_manager.get_all_tasks()]
            try:
                with open(file_path, "w", encoding="utf-8") as f:
                    json.dump(tasks, f, ensure_ascii=False, indent=2)
                ToastManager.show_toast(
                    self,
                    title="匯出成功",
                    message=f"已儲存任務記錄至：{Path(file_path).name}",
                    toast_type=ToastType.SUCCESS,
                )
            except Exception as e:
                QMessageBox.critical(self, "匯出失敗", f"無法寫入檔案: {e}")

    def _on_theme_changed(self, mode: str, accent: str):
        self._apply_theme()
