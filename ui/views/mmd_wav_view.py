"""
Hero View: MMD Compatible WAV Quick Processing Hub.
Streamlined 1-click conversion from web media or local files into strict MMD-standard
16-bit Signed PCM 44.1 kHz Stereo WAV, with editorial typography and full Light/Dark theme support.
"""

import os
import subprocess
import sys
from pathlib import Path
from typing import Optional
from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from core.config import ConfigManager
from core.ffmpeg_engine import MMDVerificationResult
from core.i18n import I18nManager, tr
from core.task_manager import TaskManager
from core.utils import parse_time_to_seconds
from ui.components.audio_player import AudioPlayerWidget
from ui.components.hero_banner import HeroBannerWidget
from ui.components.responsive_container import CenteredPageContainer
from ui.components.styled_dialog import StyledDialog
from ui.components.toast import ToastManager, ToastType
from ui.icons import get_icon, render_svg_pixmap
from ui.theme import ThemeManager, get_display_font_family


class MMDWavView(QWidget):
    """The central hero view dedicated to instant MMD WAV creation."""

    def __init__(self, task_manager: TaskManager, parent=None):
        super().__init__(parent)
        self.task_manager = task_manager
        self.config_mgr = ConfigManager()
        self.theme_mgr = ThemeManager()
        self.i18n = I18nManager()
        self.ffmpeg_engine = self.task_manager.ffmpeg_engine

        self.selected_local_file: Optional[Path] = None
        self.latest_output_file: Optional[str] = None
        self._last_ver_valid: Optional[bool] = None

        self._setup_ui()
        self.setAcceptDrops(True)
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
        self.hero_banner = HeroBannerWidget(
            title=tr("mmd.title"),
            desc=[tr("mmd.desc")],
            badge_type="wav",
        )
        layout.addWidget(self.hero_banner)

        # 2. Source Input Card
        source_card = QFrame()
        source_card.setProperty("class", "card")
        source_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        source_layout = QVBoxLayout(source_card)
        source_layout.setContentsMargins(18, 12, 18, 12)
        source_layout.setSpacing(8)

        # Card Header
        src_head = QHBoxLayout()
        src_head.setSpacing(8)
        self.src_icon_lbl = QLabel()
        self.src_icon_lbl.setFixedSize(18, 18)
        self.lbl_title = QLabel(tr("mmd.src_title"))
        self.lbl_title.setProperty("class", "section_title")
        self.lbl_sub = QLabel(tr("mmd.src_sub"))
        self.lbl_sub.setProperty("class", "muted")
        src_head.addWidget(self.src_icon_lbl, 0, Qt.AlignmentFlag.AlignVCenter)
        src_head.addWidget(self.lbl_title, 0, Qt.AlignmentFlag.AlignVCenter)
        src_head.addSpacing(8)
        src_head.addWidget(self.lbl_sub, 1, Qt.AlignmentFlag.AlignVCenter)
        source_layout.addLayout(src_head)

        # Row 1: URL Input
        row1 = QHBoxLayout()
        row1.setSpacing(10)
        self.lbl_url = QLabel(tr("mmd.lbl_url"))
        self.lbl_url.setProperty("class", "field_label")
        self.lbl_url.setFixedWidth(int(round(86 * self.theme_mgr.ui_scale)))

        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText(tr("mmd.url_ph"))
        self.url_input.setFixedHeight(36)
        self.url_input.textEdited.connect(self._on_url_edited)

        self.paste_url_btn = QPushButton(tr("mmd.paste_url"))
        self.paste_url_btn.setFixedHeight(36)
        self.paste_url_btn.setMinimumWidth(108)
        self.paste_url_btn.setIconSize(QSize(14, 14))
        self.paste_url_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.paste_url_btn.clicked.connect(self._paste_url)

        row1.addWidget(self.lbl_url)
        row1.addWidget(self.url_input, 1)
        row1.addWidget(self.paste_url_btn)
        source_layout.addLayout(row1)

        # Divider: --- 或 ---
        divider_box = QHBoxLayout()
        divider_box.setContentsMargins(0, 0, 0, 0)
        divider_box.setSpacing(12)
        self.line_left = QFrame()
        self.line_left.setFrameShape(QFrame.Shape.HLine)
        self.line_left.setFixedHeight(1)
        self.or_label = QLabel(tr("mmd.or"))
        self.line_right = QFrame()
        self.line_right.setFrameShape(QFrame.Shape.HLine)
        self.line_right.setFixedHeight(1)
        divider_box.addWidget(self.line_left, 1)
        divider_box.addWidget(self.or_label)
        divider_box.addWidget(self.line_right, 1)
        source_layout.addLayout(divider_box)

        # Row 2: Local File Input
        row2 = QHBoxLayout()
        row2.setSpacing(10)
        self.lbl_file = QLabel(tr("mmd.lbl_file"))
        self.lbl_file.setProperty("class", "field_label")
        self.lbl_file.setFixedWidth(int(round(86 * self.theme_mgr.ui_scale)))

        self.file_path_label = QLineEdit()
        self.file_path_label.setReadOnly(True)
        self.file_path_label.setPlaceholderText(tr("mmd.file_ph"))
        self.file_path_label.setFixedHeight(36)

        self.clear_file_btn = QPushButton()
        self.clear_file_btn.setFixedSize(36, 36)
        self.clear_file_btn.setIconSize(QSize(14, 14))
        self.clear_file_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_file_btn.setToolTip(tr("mmd.clear_file_tip"))
        self.clear_file_btn.setVisible(False)
        self.clear_file_btn.clicked.connect(self._clear_local_file)

        self.browse_btn = QPushButton(tr("common.browse_file"))
        self.browse_btn.setFixedHeight(36)
        self.browse_btn.setMinimumWidth(108)
        self.browse_btn.setIconSize(QSize(14, 14))
        self.browse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.browse_btn.clicked.connect(self._browse_file)

        row2.addWidget(self.lbl_file)
        row2.addWidget(self.file_path_label, 1)
        row2.addWidget(self.clear_file_btn)
        row2.addWidget(self.browse_btn)
        source_layout.addLayout(row2)

        layout.addWidget(source_card)

        # 3. MMD Compatible Output Settings Card (Collapsible for Minimalist M3 Expressive flow)
        self.opt_card = QFrame()
        opt_card = self.opt_card
        opt_card.setProperty("class", "card")
        opt_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        opt_card.setVisible(False)
        opt_layout = QVBoxLayout(opt_card)
        opt_layout.setContentsMargins(18, 12, 18, 12)
        opt_layout.setSpacing(10)

        opt_head = QHBoxLayout()
        opt_head.setSpacing(8)
        self.opt_icon_lbl = QLabel()
        self.opt_icon_lbl.setFixedSize(18, 18)
        self.opt_title = QLabel(tr("mmd.opt_title"))
        self.opt_title.setProperty("class", "section_title")
        self.bit_badge = QLabel(tr("mmd.bit_badge"))
        opt_head.addWidget(self.opt_icon_lbl, 0, Qt.AlignmentFlag.AlignVCenter)
        opt_head.addWidget(self.opt_title, 0, Qt.AlignmentFlag.AlignVCenter)
        opt_head.addStretch(1)
        opt_head.addWidget(self.bit_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        opt_layout.addLayout(opt_head)

        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(9)
        grid.setContentsMargins(0, 0, 0, 0)

        # Row 0: Sample rate & Channels
        self.lbl_sr = QLabel(tr("mmd.lbl_sr"))
        self.lbl_sr.setProperty("class", "field_label")
        self.lbl_sr.setFixedWidth(int(round(86 * self.theme_mgr.ui_scale)))
        self.sr_combo = QComboBox()
        self.sr_combo.addItem("44,100 Hz (MMD)", 44100)
        self.sr_combo.addItem("48,000 Hz", 48000)
        self.sr_combo.setFixedHeight(36)

        self.lbl_ch = QLabel(tr("mmd.lbl_ch"))
        self.lbl_ch.setProperty("class", "field_label")
        self.lbl_ch.setFixedWidth(int(round(86 * self.theme_mgr.ui_scale)))
        self.ch_combo = QComboBox()
        self.ch_combo.addItem(tr("opt.ch_stereo"), 2)
        self.ch_combo.addItem(tr("opt.ch_mono"), 1)
        self.ch_combo.setFixedHeight(36)

        grid.addWidget(self.lbl_sr, 0, 0)
        grid.addWidget(self.sr_combo, 0, 1)
        grid.addWidget(self.lbl_ch, 0, 2)
        grid.addWidget(self.ch_combo, 0, 3)

        # Row 1: Volume Gain & Trimming
        self.lbl_gain = QLabel(tr("mmd.lbl_gain"))
        self.lbl_gain.setProperty("class", "field_label")
        self.lbl_gain.setFixedWidth(int(round(86 * self.theme_mgr.ui_scale)))
        self.gain_spin = QDoubleSpinBox()
        self.gain_spin.setRange(-24.0, 24.0)
        self.gain_spin.setValue(0.0)
        self.gain_spin.setSingleStep(0.5)
        self.gain_spin.setSuffix(" dB")
        self.gain_spin.setFixedHeight(36)

        self.lbl_trim = QLabel(tr("mmd.lbl_trim"))
        self.lbl_trim.setProperty("class", "field_label")
        self.lbl_trim.setFixedWidth(int(round(86 * self.theme_mgr.ui_scale)))

        trim_box = QHBoxLayout()
        trim_box.setSpacing(8)
        self.trim_start_input = QLineEdit()
        self.trim_start_input.setPlaceholderText(tr("mmd.trim_start_ph"))
        self.trim_start_input.setFixedHeight(36)
        self.to_lbl = QLabel(tr("mmd.trim_to"))
        self.to_lbl.setProperty("class", "muted")
        self.trim_end_input = QLineEdit()
        self.trim_end_input.setPlaceholderText(tr("mmd.trim_end_ph"))
        self.trim_end_input.setFixedHeight(36)
        trim_box.addWidget(self.trim_start_input, 1)
        trim_box.addWidget(self.to_lbl)
        trim_box.addWidget(self.trim_end_input, 1)

        grid.addWidget(self.lbl_gain, 1, 0)
        grid.addWidget(self.gain_spin, 1, 1)
        grid.addWidget(self.lbl_trim, 1, 2)
        grid.addLayout(trim_box, 1, 3)

        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        opt_layout.addLayout(grid)

        # Row 2: Audio Post-Processing Checkboxes on dedicated uncrowded line
        chk_row = QHBoxLayout()
        chk_row.setContentsMargins(0, 2, 0, 0)
        chk_row.setSpacing(24)
        self.silence_check = QCheckBox(tr("mmd.chk_silence"))
        self.norm_check = QCheckBox(tr("mmd.chk_norm"))
        chk_row.addWidget(self.silence_check)
        chk_row.addWidget(self.norm_check)
        chk_row.addStretch(1)
        opt_layout.addLayout(chk_row)

        layout.addWidget(opt_card)

        # 4. Action Row: Collapsible Advanced Toggle (left) + Primary CTA (right)
        cta_row = QHBoxLayout()
        cta_row.setContentsMargins(0, 2, 0, 0)
        cta_row.setSpacing(12)

        self.adv_toggle_btn = QPushButton()
        self.adv_toggle_btn.setProperty("class", "toggle_btn")
        self.adv_toggle_btn.setCheckable(True)
        self.adv_toggle_btn.setChecked(False)
        self.adv_toggle_btn.setFixedHeight(40)
        self.adv_toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.adv_toggle_btn.toggled.connect(self._on_adv_toggled)
        cta_row.addWidget(self.adv_toggle_btn)

        cta_row.addStretch(1)

        self.process_btn = QPushButton(tr("mmd.btn_process"))
        self.process_btn.setProperty("class", "primary")
        self.process_btn.setFixedHeight(44)
        self.process_btn.setMinimumWidth(220)
        self.process_btn.setIconSize(QSize(17, 17))
        self.process_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.process_btn.clicked.connect(self._start_process)
        cta_row.addWidget(self.process_btn)
        layout.addLayout(cta_row)

        self.sr_combo.currentIndexChanged.connect(self._update_adv_toggle_label)
        self.ch_combo.currentIndexChanged.connect(self._update_adv_toggle_label)
        self.gain_spin.valueChanged.connect(self._update_adv_toggle_label)
        self._update_adv_toggle_label()

        # 5. Result Verification Card (Shown upon completion)
        self.result_card = QFrame()
        self.result_card.setProperty("class", "hero_card")
        self.result_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.result_card.setVisible(False)
        self.result_layout = QVBoxLayout(self.result_card)
        self.result_layout.setContentsMargins(18, 14, 18, 14)
        self.result_layout.setSpacing(8)

        self.result_badge = QLabel("")
        self.result_layout.addWidget(self.result_badge)

        self.details_label = QLabel("")
        self.details_label.setWordWrap(True)
        self.result_layout.addWidget(self.details_label)

        result_btns = QHBoxLayout()
        result_btns.setSpacing(10)
        self.result_open_btn = QPushButton(tr("common.open_file"))
        self.result_open_btn.setFixedHeight(34)
        self.result_open_btn.setMinimumWidth(104)
        self.result_open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.result_folder_btn = QPushButton(tr("mmd.btn_open_folder"))
        self.result_folder_btn.setFixedHeight(34)
        self.result_folder_btn.setMinimumWidth(134)
        self.result_folder_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        result_btns.addWidget(self.result_open_btn)
        result_btns.addWidget(self.result_folder_btn)
        result_btns.addStretch(1)
        self.result_layout.addLayout(result_btns)

        layout.addWidget(self.result_card)

        # 6. Audio Preview Player
        self.player_widget = AudioPlayerWidget(self.ffmpeg_engine)
        layout.addWidget(self.player_widget)

        layout.addStretch(1)

        scroll.setWidget(self._page_container)
        outer_layout.addWidget(scroll)

        self.result_open_btn.clicked.connect(self._open_result_file)
        self.result_folder_btn.clicked.connect(self._open_result_folder)

    def _on_adv_toggled(self, checked: bool):
        self.opt_card.setVisible(checked)
        self._update_adv_toggle_label()

    def _update_adv_toggle_label(self):
        sr = int(self.sr_combo.currentData() or 44100)
        ch = int(self.ch_combo.currentData() or 2)
        gain = self.gain_spin.value()
        sr_str = "44.1 kHz" if sr == 44100 else "48 kHz"
        ch_str = "Stereo" if ch == 2 else "Mono"
        arrow = "▴" if self.adv_toggle_btn.isChecked() else "▾"
        self.adv_toggle_btn.setText(f"進階音訊參數 ({sr_str} · {ch_str} · {gain:+.1f} dB)  {arrow}")

    def _apply_theme(self):
        t = self.theme_mgr.tokens()
        disp = get_display_font_family()

        self.src_icon_lbl.setPixmap(render_svg_pixmap("link", t["accent_title"], 17))
        self.opt_icon_lbl.setPixmap(render_svg_pixmap("sliders", t["accent_title"], 17))
        self.adv_toggle_btn.setIcon(get_icon("sliders", t["text_primary"], 14))

        self.paste_url_btn.setIcon(get_icon("clipboard", t["text_primary"], 14))
        self.browse_btn.setIcon(get_icon("folder", t["text_primary"], 14))
        self.clear_file_btn.setIcon(get_icon("close", t["text_secondary"], 14))
        self.process_btn.setIcon(get_icon("waveform", t["cta_text"], 17))
        self.result_open_btn.setIcon(get_icon("play", t["text_primary"], 13))
        self.result_folder_btn.setIcon(get_icon("folder_open", t["text_primary"], 14))

        self.line_left.setStyleSheet(f"background-color: {t['border']}; border: none;")
        self.line_right.setStyleSheet(f"background-color: {t['border']}; border: none;")
        self.or_label.setStyleSheet(
            f'font-family: "{disp}", sans-serif; font-size: 12px; letter-spacing: 1.5px; '
            f"color: {t['text_muted']}; background: transparent;"
        )
        self.bit_badge.setStyleSheet(
            f'font-family: "{disp}", sans-serif; font-size: 11.5px; font-weight: 600; letter-spacing: 1px; '
            f"color: {t['accent_title']}; background-color: {t['accent_soft']}; "
            f"border: 1px solid {t['accent_border']}; border-radius: 3px; padding: 3px 10px;"
        )
        self.details_label.setStyleSheet(f"font-size: 12.5px; color: {t['text_secondary']}; background: transparent;")
        if self._last_ver_valid is True:
            self.result_badge.setStyleSheet(f"color: {t['success']}; font-size: 14px; font-weight: 700; background: transparent;")
        elif self._last_ver_valid is False:
            self.result_badge.setStyleSheet(f"color: {t['warning']}; font-size: 14px; font-weight: 700; background: transparent;")

    def _on_theme_changed(self, mode: str, accent: str):
        self._apply_theme()

    def _on_language_changed(self, _lang: str):
        self.retranslate()

    def retranslate(self):
        self.hero_banner.set_eyebrow(tr("eyebrow.wav"))
        self.hero_banner.set_title(tr("mmd.title"))
        self.hero_banner.set_desc([tr("mmd.desc")])
        self.lbl_title.setText(tr("mmd.src_title"))
        self.lbl_sub.setText(tr("mmd.src_sub"))
        self.lbl_url.setText(tr("mmd.lbl_url"))
        self.url_input.setPlaceholderText(tr("mmd.url_ph"))
        self.paste_url_btn.setText(tr("mmd.paste_url"))
        self.or_label.setText(tr("mmd.or"))
        self.lbl_file.setText(tr("mmd.lbl_file"))
        self.file_path_label.setPlaceholderText(tr("mmd.file_ph"))
        self.clear_file_btn.setToolTip(tr("mmd.clear_file_tip"))
        self.browse_btn.setText(tr("common.browse_file"))
        self.opt_title.setText(tr("mmd.opt_title"))
        self.bit_badge.setText(tr("mmd.bit_badge"))
        self.lbl_sr.setText(tr("mmd.lbl_sr"))
        self.lbl_ch.setText(tr("mmd.lbl_ch"))
        self.ch_combo.setItemText(0, tr("opt.ch_stereo"))
        self.ch_combo.setItemText(1, tr("opt.ch_mono"))
        self.lbl_gain.setText(tr("mmd.lbl_gain"))
        self.lbl_trim.setText(tr("mmd.lbl_trim"))
        self.trim_start_input.setPlaceholderText(tr("mmd.trim_start_ph"))
        self.to_lbl.setText(tr("mmd.trim_to"))
        self.trim_end_input.setPlaceholderText(tr("mmd.trim_end_ph"))
        self.silence_check.setText(tr("mmd.chk_silence"))
        self.norm_check.setText(tr("mmd.chk_norm"))
        self.process_btn.setText(tr("mmd.btn_process"))
        self.result_open_btn.setText(tr("common.open_file"))
        self.result_folder_btn.setText(tr("mmd.btn_open_folder"))

    def _on_url_edited(self, text: str):
        if text.strip() and self.selected_local_file is not None:
            self._clear_local_file()

    def _clear_local_file(self):
        self.selected_local_file = None
        self.file_path_label.clear()
        self.clear_file_btn.setVisible(False)

    def _paste_url(self):
        clip = QApplication.clipboard().text().strip()
        if clip:
            self._clear_local_file()
            self.url_input.setText(clip)
            ToastManager.show_toast(
                self,
                title=tr("mmd.toast_paste"),
                message=clip[:60] + ("..." if len(clip) > 60 else ""),
                toast_type=ToastType.INFO,
            )

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        if urls:
            first_path = Path(urls[0].toLocalFile())
            if first_path.exists() and first_path.is_file():
                self.selected_local_file = first_path
                self.file_path_label.setText(str(first_path))
                self.clear_file_btn.setVisible(True)
                self.url_input.clear()
                self.player_widget.load_audio(first_path)

    def _browse_file(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            tr("mmd.browse_title"),
            "",
            "Media Files (*.mp3 *.mp4 *.flac *.m4a *.wav *.ogg *.opus *.mkv *.webm *.mov *.aac);;All Files (*.*)",
        )
        if file_path:
            p = Path(file_path)
            self.selected_local_file = p
            self.file_path_label.setText(str(p))
            self.clear_file_btn.setVisible(True)
            self.url_input.clear()
            self.player_widget.load_audio(p)

    def _start_process(self):
        url = self.url_input.text().strip()
        local_file = (
            self.selected_local_file
            if (self.selected_local_file and self.selected_local_file.exists())
            else None
        )

        if not url and not local_file:
            StyledDialog.warning(self, tr("mmd.no_src_title"), tr("mmd.no_src_msg"))
            return

        cfg = self.config_mgr.get()
        out_dir = cfg.output_dir

        sr = int(self.sr_combo.currentData() or 44100)
        ch = int(self.ch_combo.currentData() or 2)
        gain = self.gain_spin.value()
        t_start = parse_time_to_seconds(self.trim_start_input.text())
        t_end = parse_time_to_seconds(self.trim_end_input.text())
        rem_silence = self.silence_check.isChecked()
        norm = self.norm_check.isChecked()

        if local_file and local_file.exists():
            self.task_manager.add_convert_task(
                input_file=local_file,
                output_dir=out_dir,
                mode="mmd_wav",
                target_format="WAV",
                sample_rate=sr,
                channels=ch,
                volume_gain_db=gain,
                trim_start=t_start,
                trim_end=t_end,
                remove_silence=rem_silence,
                normalize=norm,
            )
            ToastManager.show_toast(
                self,
                title=tr("mmd.toast_conv_title"),
                message=tr("mmd.toast_conv_msg", name=local_file.name),
                toast_type=ToastType.SUCCESS,
            )
        elif url:
            self.task_manager.add_download_task(
                url=url,
                output_dir=out_dir,
                mode="mmd_wav",
                target_format="WAV",
                sample_rate=sr,
                channels=ch,
                volume_gain_db=gain,
                trim_start=t_start,
                trim_end=t_end,
                remove_silence=rem_silence,
                normalize=norm,
            )
            ToastManager.show_toast(
                self,
                title=tr("mmd.toast_dl_title"),
                message=tr("mmd.toast_dl_msg"),
                toast_type=ToastType.SUCCESS,
            )
            self.url_input.clear()

    def show_verification_result(self, task_output_file: str, verification: MMDVerificationResult):
        self.latest_output_file = task_output_file
        self._last_ver_valid = verification.is_valid
        self.result_card.setVisible(True)

        t = self.theme_mgr.tokens()
        if verification.is_valid:
            self.result_badge.setText(tr("mmd.verify_pass"))
            self.result_badge.setStyleSheet(f"color: {t['success']}; font-size: 14px; font-weight: 700; background: transparent;")
        else:
            self.result_badge.setText(tr("mmd.verify_warn", msg=verification.message))
            self.result_badge.setStyleSheet(f"color: {t['warning']}; font-size: 14px; font-weight: 700; background: transparent;")

        detail_text = "  ·  ".join([f"{k}: {v}" for k, v in verification.details.items()])
        self.details_label.setText(detail_text)

        p = Path(task_output_file)
        if p.exists():
            self.player_widget.load_audio(p)

    def _open_result_file(self):
        if self.latest_output_file and Path(self.latest_output_file).exists():
            if sys.platform == "win32":
                os.startfile(self.latest_output_file)
            else:
                subprocess.Popen(["xdg-open", self.latest_output_file])

    def _open_result_folder(self):
        if self.latest_output_file:
            p = Path(self.latest_output_file)
            if sys.platform == "win32":
                subprocess.Popen(f'explorer /select,"{p}"')
            else:
                subprocess.Popen(["xdg-open", str(p.parent)])
