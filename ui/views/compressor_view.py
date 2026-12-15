"""
Media Compressor View (04 / MEDIA COMPRESSOR) for MMD Audio Downloader.
Features:
- Drag-and-drop or browse video/audio file import with ffprobe metadata inspection
- Dual-mode compression panel (QTabWidget):
  1. Smart Slider (10%–90% slider, 3 quick presets, Target Size 2-Pass specifier)
  2. Custom Parameters (Container, GPU Video Codec, CRF/ABR/CBR, Resolution, FPS, Audio Codec & Bitrate)
- Real-time estimated output file size readout updating live on every parameter change
- Live progress bar, cancellation, TaskManager integration, and 4-language i18n support
"""

from pathlib import Path
from typing import Any, List, Optional, Tuple
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.compressor_engine import (
    CompressionSpec,
    SizeEstimate,
    calculate_target_size_bitrates,
    estimate_output_size,
    extract_effective_bitrates,
    smart_slider_to_spec,
)
from core.config import ConfigManager
from core.ffmpeg_engine import MediaInfo
from core.i18n import I18nManager, tr
from core.task_manager import TaskManager, TaskStatus
from core.utils import format_bytes
from ui.components.hero_banner import HeroBannerWidget
from ui.components.responsive_container import CenteredPageContainer
from ui.components.styled_dialog import StyledDialog
from ui.components.toast import ToastManager, ToastType
from ui.icons import get_icon, render_svg_pixmap
from ui.theme import ThemeManager, get_display_font_family


class CompressorView(QWidget):
    """04 / MEDIA COMPRESSOR view with Smart Slider, Target Size 2-Pass, and Custom controls."""

    output_dir_changed = Signal(str)

    SUPPORTED_EXTS = {
        ".mp4", ".mkv", ".webm", ".mov", ".avi", ".wmv", ".ts", ".flv",
        ".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus",
    }

    def __init__(self, task_manager: TaskManager, parent=None):
        super().__init__(parent)
        self.task_manager = task_manager
        self.config_mgr = ConfigManager()
        self.theme_mgr = ThemeManager()
        self.i18n = I18nManager()
        self.ffmpeg_engine = self.task_manager.ffmpeg_engine

        self.current_file: Optional[Path] = None
        self.current_info: Optional[MediaInfo] = None
        self._active_preset: Optional[str] = "social"
        self._active_task_id: Optional[str] = None
        self._last_estimate: Optional[SizeEstimate] = None
        self._combo_specs: List[Tuple[QComboBox, List[Tuple[str, Any]]]] = []
        self._field_labels: List[Tuple[QLabel, str]] = []

        self._setup_ui()
        self.setAcceptDrops(True)
        self._connect_signals()
        self.theme_mgr.theme_changed.connect(self._on_theme_changed)
        self.i18n.language_changed.connect(self._on_language_changed)
        self._apply_theme()
        self._update_smart_ui_state()
        self._update_custom_rc_visibility()
        self._recalculate_estimate()

    def _make_combo(self, items: List[Tuple[str, Any]], default_index: int = 0) -> QComboBox:
        cb = QComboBox()
        cb.setFixedHeight(34)
        for label_spec, data in items:
            lbl = label_spec[8:] if label_spec.startswith("literal:") else tr(label_spec)
            cb.addItem(lbl, data)
        if 0 <= default_index < cb.count():
            cb.setCurrentIndex(default_index)
        self._combo_specs.append((cb, items))
        return cb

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
        layout = self._page_container.content_layout

        # 1. Editorial Page Header (04 / MEDIA COMPRESSOR)
        self.hero_banner = HeroBannerWidget(
            title=tr("comp.title"),
            desc=[tr("comp.desc")],
            badge_type="compressor",
        )
        layout.addWidget(self.hero_banner)

        # 2. Source File Selector & ffprobe Info Card
        source_card = QFrame()
        source_card.setProperty("class", "card")
        src_layout = QVBoxLayout(source_card)
        src_layout.setContentsMargins(18, 14, 18, 14)
        src_layout.setSpacing(10)

        top_bar = QHBoxLayout()
        top_bar.setSpacing(10)
        self.src_icon = QLabel()
        self.src_icon.setFixedSize(18, 18)
        self.file_name_lbl = QLabel(tr("comp.drop_title"))
        self.file_name_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

        self.pick_file_btn = QPushButton(tr("comp.select_file"))
        self.pick_file_btn.setProperty("class", "accent")
        self.pick_file_btn.setFixedHeight(34)
        self.pick_file_btn.setMinimumWidth(128)
        self.pick_file_btn.setIconSize(QSize(14, 14))
        self.pick_file_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        top_bar.addWidget(self.src_icon, 0, Qt.AlignmentFlag.AlignVCenter)
        top_bar.addWidget(self.file_name_lbl, 1)
        top_bar.addWidget(self.pick_file_btn)
        src_layout.addLayout(top_bar)

        self.drop_hint_lbl = QLabel(tr("comp.drop_sub"))
        self.drop_hint_lbl.setProperty("class", "muted")
        self.drop_hint_lbl.setWordWrap(True)
        src_layout.addWidget(self.drop_hint_lbl)

        # 6-metric ffprobe readout grid
        self.info_grid_frame = QFrame()
        self.info_grid_frame.setVisible(False)
        info_grid = QGridLayout(self.info_grid_frame)
        info_grid.setContentsMargins(0, 4, 0, 0)
        info_grid.setHorizontalSpacing(14)
        info_grid.setVerticalSpacing(6)

        self._metric_title_labels: List[Tuple[QLabel, str]] = []
        self._metric_val_labels: List[QLabel] = []
        metric_keys = [
            "comp.info_size", "comp.info_dur", "comp.info_res",
            "comp.info_fps", "comp.info_vbr", "comp.info_abr",
        ]
        for idx, mk in enumerate(metric_keys):
            r = idx // 3
            c = idx % 3
            cell = QFrame()
            cell_v = QVBoxLayout(cell)
            cell_v.setContentsMargins(10, 7, 10, 7)
            cell_v.setSpacing(2)
            k_lbl = QLabel(tr(mk))
            k_lbl.setProperty("class", "field_label")
            v_lbl = QLabel("--")
            cell_v.addWidget(k_lbl)
            cell_v.addWidget(v_lbl)
            self._metric_title_labels.append((k_lbl, mk))
            self._metric_val_labels.append(v_lbl)
            info_grid.addWidget(cell, r, c)
            info_grid.setColumnStretch(c, 1)
        self._metric_cells = [info_grid.itemAt(i).widget() for i in range(info_grid.count())]
        src_layout.addWidget(self.info_grid_frame)
        layout.addWidget(source_card)

        # 3. Real-Time Output Size Estimation Banner (Always prominent)
        self.est_card = QFrame()
        self.est_card.setProperty("class", "hero_card")
        est_layout = QHBoxLayout(self.est_card)
        est_layout.setContentsMargins(18, 12, 18, 12)
        est_layout.setSpacing(12)

        self.est_icon = QLabel()
        self.est_icon.setFixedSize(22, 22)
        est_layout.addWidget(self.est_icon, 0, Qt.AlignmentFlag.AlignVCenter)

        est_text_col = QVBoxLayout()
        est_text_col.setSpacing(2)
        self.est_title_lbl = QLabel(tr("comp.est_title"))
        self.est_title_lbl.setProperty("class", "field_label")
        self.est_value_lbl = QLabel(tr("comp.est_empty"))
        self.est_value_lbl.setWordWrap(True)
        est_text_col.addWidget(self.est_title_lbl)
        est_text_col.addWidget(self.est_value_lbl)
        est_layout.addLayout(est_text_col, 1)

        layout.addWidget(self.est_card)

        # 4. Dual-Mode Tab Panel (Smart Slider vs Custom Parameters)
        self.mode_tabs = QTabWidget()
        self.mode_tabs.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        # --- Tab 1: Smart Slider ---
        smart_tab = QWidget()
        smart_layout = QVBoxLayout(smart_tab)
        smart_layout.setContentsMargins(18, 16, 18, 16)
        smart_layout.setSpacing(12)

        slider_head = QHBoxLayout()
        self.slider_title_lbl = QLabel(tr("comp.slider_label"))
        self.slider_title_lbl.setProperty("class", "section_title")
        self.slider_readout_lbl = QLabel("")
        slider_head.addWidget(self.slider_title_lbl)
        slider_head.addStretch(1)
        slider_head.addWidget(self.slider_readout_lbl)
        smart_layout.addLayout(slider_head)

        slider_row = QHBoxLayout()
        slider_row.setSpacing(10)
        self.slider_low_lbl = QLabel(tr("comp.slider_low"))
        self.slider_low_lbl.setProperty("class", "muted")

        self.ratio_slider = QSlider(Qt.Orientation.Horizontal)
        self.ratio_slider.setRange(10, 90)
        self.ratio_slider.setValue(50)
        self.ratio_slider.setSingleStep(1)
        self.ratio_slider.setPageStep(5)

        self.slider_high_lbl = QLabel(tr("comp.slider_high"))
        self.slider_high_lbl.setProperty("class", "muted")

        slider_row.addWidget(self.slider_low_lbl)
        slider_row.addWidget(self.ratio_slider, 1)
        slider_row.addWidget(self.slider_high_lbl)
        smart_layout.addLayout(slider_row)

        # Quick Preset Buttons
        preset_row = QHBoxLayout()
        preset_row.setSpacing(8)
        self.presets_lbl = QLabel(tr("comp.presets_label"))
        self.presets_lbl.setProperty("class", "field_label")
        self.presets_lbl.setFixedWidth(int(round(86 * self.theme_mgr.ui_scale)))
        preset_row.addWidget(self.presets_lbl)

        self.preset_light_btn = QPushButton(tr("comp.preset_light"))
        self.preset_social_btn = QPushButton(tr("comp.preset_social"))
        self.preset_extreme_btn = QPushButton(tr("comp.preset_extreme"))
        for pb in (self.preset_light_btn, self.preset_social_btn, self.preset_extreme_btn):
            pb.setProperty("class", "toggle_btn")
            pb.setCheckable(True)
            pb.setFixedHeight(34)
            pb.setCursor(Qt.CursorShape.PointingHandCursor)
            pb.setStyleSheet("QPushButton { padding: 4px 10px; font-size: 12px; }")
            preset_row.addWidget(pb, 1)
        self.preset_social_btn.setChecked(True)
        smart_layout.addLayout(preset_row)

        # Divider
        div = QFrame()
        div.setFrameShape(QFrame.Shape.HLine)
        div.setFixedHeight(1)
        self._smart_div = div
        smart_layout.addWidget(div)

        # Target Size Specifier (2-Pass)
        self.target_size_chk = QCheckBox(tr("comp.target_size_chk"))
        smart_layout.addWidget(self.target_size_chk)

        target_row = QHBoxLayout()
        target_row.setSpacing(10)
        self.target_size_lbl = QLabel(tr("comp.target_size_lbl"))
        self.target_size_lbl.setProperty("class", "field_label")
        self.target_size_lbl.setFixedWidth(int(round(74 * self.theme_mgr.ui_scale)))

        self.target_size_spin = QDoubleSpinBox()
        self.target_size_spin.setRange(0.5, 10000.0)
        self.target_size_spin.setValue(25.0)
        self.target_size_spin.setSingleStep(5.0)
        self.target_size_spin.setDecimals(1)
        self.target_size_spin.setSuffix(" MB")
        self.target_size_spin.setFixedHeight(34)
        self.target_size_spin.setFixedWidth(int(round(130 * self.theme_mgr.ui_scale)))

        self.target_calc_lbl = QLabel("")
        self.target_calc_lbl.setProperty("class", "muted")
        self.target_calc_lbl.setWordWrap(True)

        target_row.addWidget(self.target_size_lbl)
        target_row.addWidget(self.target_size_spin)
        target_row.addWidget(self.target_calc_lbl, 1)
        smart_layout.addLayout(target_row)

        # --- Tab 2: Custom Parameters ---
        custom_tab = QWidget()
        custom_grid = QGridLayout(custom_tab)
        custom_grid.setContentsMargins(18, 16, 18, 16)
        custom_grid.setHorizontalSpacing(14)
        custom_grid.setVerticalSpacing(10)

        self.c_container_combo = self._make_combo([
            ("literal:MP4", "MP4"),
            ("literal:MKV", "MKV"),
            ("literal:WEBM", "WEBM"),
        ], 0)
        self.c_vcodec_combo = self._make_combo([
            ("opt.vc_h264_gpu", "h264"),
            ("opt.vc_hevc_gpu", "hevc"),
            ("opt.vc_av1", "av1"),
            ("opt.vc_vp9", "vp9"),
        ], 1)
        self.c_rc_combo = self._make_combo([
            ("comp.custom_rc_crf", "crf"),
            ("comp.custom_rc_abr", "abr"),
            ("comp.custom_rc_cbr", "cbr"),
        ], 0)

        # Rate control value widgets (CRF spin vs Bitrate spin + unit)
        self.c_crf_spin = QSpinBox()
        self.c_crf_spin.setRange(0, 51)
        self.c_crf_spin.setValue(23)
        self.c_crf_spin.setPrefix("CRF ")
        self.c_crf_spin.setFixedHeight(34)

        self.c_br_wrap = QWidget()
        br_h = QHBoxLayout(self.c_br_wrap)
        br_h.setContentsMargins(0, 0, 0, 0)
        br_h.setSpacing(6)
        self.c_br_spin = QDoubleSpinBox()
        self.c_br_spin.setRange(0.1, 100000.0)
        self.c_br_spin.setValue(2500.0)
        self.c_br_spin.setDecimals(1)
        self.c_br_spin.setFixedHeight(34)
        self.c_br_unit_combo = self._make_combo([
            ("literal:kbps", "kbps"),
            ("literal:Mbps", "mbps"),
        ], 0)
        self.c_br_unit_combo.setMinimumWidth(82)
        self.c_br_unit_combo.setMaximumWidth(96)
        br_h.addWidget(self.c_br_spin, 1)
        br_h.addWidget(self.c_br_unit_combo)
        self.c_br_wrap.setVisible(False)

        self.c_res_combo = self._make_combo([
            ("opt.res_original", "original"),
            ("opt.res_2160", "2160"),
            ("opt.res_1440", "1440"),
            ("opt.res_1080", "1080"),
            ("opt.res_720", "720"),
            ("opt.res_480", "480"),
        ], 0)
        self.c_fps_combo = self._make_combo([
            ("opt.fps_orig", None),
            ("opt.fps_60", 60.0),
            ("opt.fps_30", 30.0),
            ("opt.fps_24", 24.0),
        ], 0)
        self.c_acodec_combo = self._make_combo([
            ("literal:AAC", "aac"),
            ("literal:Opus", "opus"),
            ("literal:MP3", "mp3"),
            ("opt.ac_copy", "copy"),
        ], 0)
        self.c_abr_combo = self._make_combo([
            ("literal:64 kbps", 64),
            ("literal:96 kbps", 96),
            ("literal:128 kbps", 128),
            ("literal:192 kbps", 192),
            ("literal:256 kbps", 256),
            ("literal:320 kbps", 320),
        ], 3)

        def _add_field(row: int, col_pair: int, key: str, widget: QWidget) -> QLabel:
            lbl = QLabel(tr(key))
            lbl.setProperty("class", "field_label")
            lbl.setFixedWidth(int(round(106 * self.theme_mgr.ui_scale)))
            self._field_labels.append((lbl, key))
            custom_grid.addWidget(lbl, row, col_pair * 2)
            custom_grid.addWidget(widget, row, col_pair * 2 + 1)
            return lbl

        _add_field(0, 0, "comp.custom_container", self.c_container_combo)
        _add_field(0, 1, "comp.custom_vcodec", self.c_vcodec_combo)
        self.c_rc_combo.setMinimumWidth(182)
        _add_field(1, 0, "comp.custom_rc", self.c_rc_combo)
        self.c_rc_val_lbl = _add_field(1, 1, "comp.custom_crf", self.c_crf_spin)
        custom_grid.addWidget(self.c_br_wrap, 1, 3)
        _add_field(2, 0, "opt.resolution", self.c_res_combo)
        _add_field(2, 1, "opt.fps", self.c_fps_combo)
        _add_field(3, 0, "comp.custom_acodec", self.c_acodec_combo)
        _add_field(3, 1, "comp.custom_abr", self.c_abr_combo)

        custom_grid.setColumnStretch(1, 3)
        custom_grid.setColumnStretch(3, 2)

        self.mode_tabs.addTab(smart_tab, tr("comp.tab_smart"))
        self.mode_tabs.addTab(custom_tab, tr("comp.tab_custom"))
        layout.addWidget(self.mode_tabs)

        # 5. Output Directory + Action & Progress Card
        out_card = QFrame()
        out_card.setProperty("class", "card")
        out_v = QVBoxLayout(out_card)
        out_v.setContentsMargins(18, 12, 18, 12)
        out_v.setSpacing(10)

        dir_row = QHBoxLayout()
        dir_row.setSpacing(8)
        self.save_dir_lbl = QLabel(tr("common.save_dir"))
        self.save_dir_lbl.setProperty("class", "field_label")
        self.save_dir_lbl.setFixedWidth(int(round(74 * self.theme_mgr.ui_scale)))
        self._field_labels.append((self.save_dir_lbl, "common.save_dir"))

        self.save_dir_input = QLineEdit(self.config_mgr.get().output_dir)
        self.save_dir_input.setReadOnly(True)
        self.save_dir_input.setFixedHeight(35)

        self.browse_dir_btn = QPushButton(tr("common.browse"))
        self.browse_dir_btn.setFixedHeight(35)
        self.browse_dir_btn.setMinimumWidth(100)
        self.browse_dir_btn.setIconSize(QSize(14, 14))
        self.browse_dir_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        dir_row.addWidget(self.save_dir_lbl)
        dir_row.addWidget(self.save_dir_input, 1)
        dir_row.addWidget(self.browse_dir_btn)
        out_v.addLayout(dir_row)

        # Action row (right-aligned)
        cta_row = QHBoxLayout()
        cta_row.setSpacing(10)
        cta_row.addStretch(1)
        self.compress_btn = QPushButton(tr("comp.btn_start"))
        self.compress_btn.setProperty("class", "primary")
        self.compress_btn.setFixedHeight(42)
        self.compress_btn.setMinimumWidth(220)
        self.compress_btn.setIconSize(QSize(16, 16))
        self.compress_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self.cancel_btn = QPushButton(tr("comp.btn_cancel"))
        self.cancel_btn.setProperty("class", "danger")
        self.cancel_btn.setFixedHeight(42)
        self.cancel_btn.setMinimumWidth(106)
        self.cancel_btn.setIconSize(QSize(14, 14))
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.setVisible(False)

        cta_row.addWidget(self.cancel_btn)
        cta_row.addWidget(self.compress_btn)
        out_v.addLayout(cta_row)

        # Progress bar row
        self.prog_wrap = QWidget()
        self.prog_wrap.setVisible(False)
        pw_v = QVBoxLayout(self.prog_wrap)
        pw_v.setContentsMargins(0, 2, 0, 0)
        pw_v.setSpacing(4)
        pw_top = QHBoxLayout()
        self.prog_msg_lbl = QLabel(tr("comp.progress_idle"))
        self.prog_msg_lbl.setProperty("class", "muted")
        self.prog_pct_lbl = QLabel("0%")
        pw_top.addWidget(self.prog_msg_lbl, 1)
        pw_top.addWidget(self.prog_pct_lbl)
        self.prog_bar = QProgressBar()
        self.prog_bar.setRange(0, 100)
        self.prog_bar.setValue(0)
        self.prog_bar.setFixedHeight(6)
        pw_v.addLayout(pw_top)
        pw_v.addWidget(self.prog_bar)
        out_v.addWidget(self.prog_wrap)

        layout.addWidget(out_card)
        layout.addStretch(1)

        scroll.setWidget(self._page_container)
        outer.addWidget(scroll)

    def _connect_signals(self):
        self.pick_file_btn.clicked.connect(self._browse_file)
        self.browse_dir_btn.clicked.connect(self._browse_save_dir)
        self.compress_btn.clicked.connect(self._start_compression)
        self.cancel_btn.clicked.connect(self._cancel_compression)

        # Smart Slider & Presets & Target Size
        self.ratio_slider.valueChanged.connect(self._on_slider_moved)
        self.preset_light_btn.clicked.connect(lambda: self._apply_preset("light", 25))
        self.preset_social_btn.clicked.connect(lambda: self._apply_preset("social", 50))
        self.preset_extreme_btn.clicked.connect(lambda: self._apply_preset("extreme", 80))
        self.target_size_chk.toggled.connect(self._on_target_size_toggled)
        self.target_size_spin.valueChanged.connect(lambda *_: self._recalculate_estimate())

        # Custom tab controls
        self.mode_tabs.currentChanged.connect(lambda *_: self._recalculate_estimate())
        self.c_container_combo.currentIndexChanged.connect(self._on_container_changed)
        self.c_vcodec_combo.currentIndexChanged.connect(lambda *_: self._recalculate_estimate())
        self.c_rc_combo.currentIndexChanged.connect(self._on_rc_changed)
        self.c_crf_spin.valueChanged.connect(lambda *_: self._recalculate_estimate())
        self.c_br_spin.valueChanged.connect(lambda *_: self._recalculate_estimate())
        self.c_br_unit_combo.currentIndexChanged.connect(self._on_br_unit_changed)
        self.c_res_combo.currentIndexChanged.connect(lambda *_: self._recalculate_estimate())
        self.c_fps_combo.currentIndexChanged.connect(lambda *_: self._recalculate_estimate())
        self.c_acodec_combo.currentIndexChanged.connect(self._on_acodec_changed)
        self.c_abr_combo.currentIndexChanged.connect(lambda *_: self._recalculate_estimate())

        # TaskManager signals
        self.task_manager.signals.task_updated.connect(self._on_task_updated)
        self.task_manager.signals.task_completed.connect(self._on_task_done)
        self.task_manager.signals.task_failed.connect(self._on_task_done)
        self.task_manager.signals.task_cancelled.connect(self._on_task_done)

    def sync_output_dir(self, folder: str):
        self.save_dir_input.setText(folder)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        for u in event.mimeData().urls():
            p = Path(u.toLocalFile())
            if p.is_file() and p.suffix.lower() in self.SUPPORTED_EXTS:
                self.load_file(p)
                return

    def _browse_file(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            tr("comp.select_file"),
            "",
            "Media Files (*.mp4 *.mkv *.webm *.mov *.avi *.wmv *.mp3 *.wav *.flac *.m4a *.aac *.ogg *.opus);;All Files (*.*)",
        )
        if file_path:
            self.load_file(Path(file_path))

    def _browse_save_dir(self):
        folder = QFileDialog.getExistingDirectory(self, tr("dl.select_folder"), self.save_dir_input.text())
        if folder:
            cfg = self.config_mgr.get()
            cfg.output_dir = folder
            self.config_mgr.save(cfg)
            self.save_dir_input.setText(folder)
            self.output_dir_changed.emit(folder)

    def load_file(self, file_path: Path):
        """Probe media file with ffprobe and populate metadata readout & live size estimate."""
        file_path = Path(file_path)
        if not file_path.exists():
            return
        try:
            info = self.ffmpeg_engine.probe_media(file_path)
        except Exception as e:
            StyledDialog.critical(self, tr("common.error"), str(e))
            return

        self.current_file = file_path
        self.current_info = info

        self.file_name_lbl.setText(file_path.name)
        self.file_name_lbl.setToolTip(str(file_path))
        self.pick_file_btn.setText(tr("comp.change_file"))
        self.drop_hint_lbl.setVisible(False)
        self.info_grid_frame.setVisible(True)

        v_kbps, a_kbps = extract_effective_bitrates(info)
        res_txt = (
            f"{info.video_stream.width} × {info.video_stream.height}"
            if (info.has_video and info.video_stream)
            else tr("comp.info_audio_only")
        )
        fps_txt = (
            f"{info.video_stream.fps:g} fps"
            if (info.has_video and info.video_stream and info.video_stream.fps > 0)
            else "--"
        )
        vbr_txt = (
            f"{v_kbps / 1000.0:.2f} Mbps" if v_kbps >= 1000 else f"{int(round(v_kbps))} kbps"
        ) if info.has_video else "--"
        abr_txt = f"{int(round(a_kbps))} kbps" if info.has_audio else "--"

        vals = [info.display_size, info.display_duration, res_txt, fps_txt, vbr_txt, abr_txt]
        for lbl, val in zip(self._metric_val_labels, vals):
            lbl.setText(val)

        # Set a helpful default target size (50% of original, min 1.0 MB)
        orig_mb = max(1.0, round((info.size_bytes / (1024.0 * 1024.0)) * 0.5, 1))
        self.target_size_spin.blockSignals(True)
        self.target_size_spin.setValue(orig_mb)
        self.target_size_spin.blockSignals(False)

        self._update_audio_only_controls()
        self._update_smart_ui_state()
        self._recalculate_estimate()

    def _update_audio_only_controls(self):
        """Enable or disable video-only Custom controls when an audio-only file is loaded."""
        has_vid = self.current_info.has_video if self.current_info is not None else True
        for w in (
            self.c_container_combo,
            self.c_vcodec_combo,
            self.c_rc_combo,
            self.c_crf_spin,
            self.c_br_spin,
            self.c_br_unit_combo,
            self.c_res_combo,
            self.c_fps_combo,
        ):
            w.setEnabled(has_vid)

    def _apply_preset(self, preset_id: str, slider_val: int):
        self._active_preset = preset_id
        self.ratio_slider.blockSignals(True)
        self.ratio_slider.setValue(slider_val)
        self.ratio_slider.blockSignals(False)
        self.preset_light_btn.setChecked(preset_id == "light")
        self.preset_social_btn.setChecked(preset_id == "social")
        self.preset_extreme_btn.setChecked(preset_id == "extreme")
        self._update_smart_ui_state()
        self._recalculate_estimate()

    def _on_slider_moved(self, val: int):
        if val == 25:
            self._active_preset = "light"
        elif val == 50:
            self._active_preset = "social"
        elif val == 80:
            self._active_preset = "extreme"
        else:
            self._active_preset = None
        self.preset_light_btn.setChecked(self._active_preset == "light")
        self.preset_social_btn.setChecked(self._active_preset == "social")
        self.preset_extreme_btn.setChecked(self._active_preset == "extreme")
        self._update_smart_ui_state()
        self._recalculate_estimate()

    def _on_target_size_toggled(self, _checked: bool):
        self._update_smart_ui_state()
        self._recalculate_estimate()

    def _update_smart_ui_state(self):
        use_target = self.target_size_chk.isChecked()
        self.ratio_slider.setEnabled(not use_target)
        self.preset_light_btn.setEnabled(not use_target)
        self.preset_social_btn.setEnabled(not use_target)
        self.preset_extreme_btn.setEnabled(not use_target)
        self.target_size_spin.setEnabled(use_target)

        pct = self.ratio_slider.value()
        has_vid = self.current_info.has_video if self.current_info else True
        spec = smart_slider_to_spec(pct, self._active_preset, has_video=has_vid)
        if not has_vid:
            self.slider_readout_lbl.setText(
                tr("comp.slider_val_audio", pct=pct, audio=f"{spec.audio_bitrate_kbps}k")
            )
        else:
            codec_lbl = "H.265" if spec.video_codec == "hevc" else spec.video_codec.upper()
            self.slider_readout_lbl.setText(
                tr("comp.slider_val", pct=pct, codec=codec_lbl, crf=spec.crf, audio=f"{spec.audio_bitrate_kbps}k")
            )

    def _on_container_changed(self):
        cont = self.c_container_combo.currentData()
        if cont == "WEBM":
            vc = self.c_vcodec_combo.currentData()
            if vc in ("h264", "hevc"):
                # Switch to VP9 for WebM container compatibility
                idx = self.c_vcodec_combo.findData("vp9")
                if idx >= 0:
                    self.c_vcodec_combo.setCurrentIndex(idx)
            ac = self.c_acodec_combo.currentData()
            if ac in ("aac", "mp3"):
                idx = self.c_acodec_combo.findData("opus")
                if idx >= 0:
                    self.c_acodec_combo.setCurrentIndex(idx)
        self._recalculate_estimate()

    def _on_rc_changed(self):
        self._update_custom_rc_visibility()
        self._recalculate_estimate()

    def _update_custom_rc_visibility(self):
        rc = self.c_rc_combo.currentData()
        is_crf = (rc == "crf")
        self.c_crf_spin.setVisible(is_crf)
        self.c_br_wrap.setVisible(not is_crf)
        key = "comp.custom_crf" if is_crf else "comp.custom_vbr"
        self.c_rc_val_lbl.setText(tr(key))

    def _on_br_unit_changed(self):
        unit = self.c_br_unit_combo.currentData()
        self.c_br_spin.blockSignals(True)
        if unit == "mbps":
            cur = self.c_br_spin.value()
            if cur > 100:
                self.c_br_spin.setValue(round(cur / 1000.0, 2))
            self.c_br_spin.setRange(0.1, 200.0)
            self.c_br_spin.setSingleStep(0.5)
        else:
            cur = self.c_br_spin.value()
            if cur < 50:
                self.c_br_spin.setValue(round(cur * 1000.0, 0))
            self.c_br_spin.setRange(100.0, 100000.0)
            self.c_br_spin.setSingleStep(250.0)
        self.c_br_spin.blockSignals(False)
        self._recalculate_estimate()

    def _on_acodec_changed(self):
        is_copy = (self.c_acodec_combo.currentData() == "copy")
        self.c_abr_combo.setEnabled(not is_copy)
        self._recalculate_estimate()

    def build_current_spec(self) -> CompressionSpec:
        """Build a CompressionSpec representing the current UI tab and settings."""
        has_vid = self.current_info.has_video if self.current_info else True

        if self.mode_tabs.currentIndex() == 0:
            # Smart Slider tab
            if self.target_size_chk.isChecked():
                return CompressionSpec(
                    container="MP4" if has_vid else "M4A",
                    video_codec="h264",
                    rate_control="target_size",
                    target_size_mb=float(self.target_size_spin.value()),
                    resolution="original",
                    fps=None,
                    audio_codec="aac",
                    audio_bitrate_kbps=128,
                    two_pass=True,
                )
            return smart_slider_to_spec(
                self.ratio_slider.value(),
                preset_id=self._active_preset,
                has_video=has_vid,
            )

        # Custom Parameters tab
        rc = self.c_rc_combo.currentData() or "crf"
        v_kbps = None
        if rc in ("abr", "cbr"):
            raw_v = float(self.c_br_spin.value())
            unit = self.c_br_unit_combo.currentData() or "kbps"
            v_kbps = int(round(raw_v * 1000.0)) if unit == "mbps" else int(round(raw_v))

        cont = self.c_container_combo.currentData() or "MP4"
        acodec = self.c_acodec_combo.currentData() or "aac"
        if not has_vid:
            if acodec == "copy" and self.current_file is not None and self.current_file.suffix:
                cont = self.current_file.suffix.lstrip(".").upper()
            elif acodec == "mp3":
                cont = "MP3"
            elif acodec == "opus":
                cont = "OGG"
            else:
                cont = "M4A"

        return CompressionSpec(
            container=cont,
            video_codec=self.c_vcodec_combo.currentData() or "hevc",
            rate_control=rc,
            crf=int(self.c_crf_spin.value()),
            video_bitrate_kbps=v_kbps,
            resolution=self.c_res_combo.currentData() or "original",
            fps=self.c_fps_combo.currentData(),
            audio_codec=acodec,
            audio_bitrate_kbps=int(self.c_abr_combo.currentData() or 192),
            two_pass=False,
        )

    def _recalculate_estimate(self):
        spec = self.build_current_spec()
        if self.current_info is None:
            self._last_estimate = None
            self.est_value_lbl.setText(tr("comp.est_empty"))
            self.target_calc_lbl.setText("")
            return

        est = estimate_output_size(self.current_info, spec)
        self._last_estimate = est

        if self.mode_tabs.currentIndex() == 0 and self.target_size_chk.isChecked():
            v_kbps, a_kbps = calculate_target_size_bitrates(
                float(self.target_size_spin.value()),
                self.current_info.duration,
                has_video=self.current_info.has_video,
                has_audio=self.current_info.has_audio,
                preferred_audio_kbps=128,
            )
            if self.current_info.has_video:
                self.target_calc_lbl.setText(tr("comp.target_size_calc", vbr=v_kbps, abr=a_kbps))
            else:
                self.target_calc_lbl.setText(tr("comp.target_size_calc_audio", abr=a_kbps))
        else:
            self.target_calc_lbl.setText("")

        orig_str = format_bytes(est.original_bytes)
        est_str = format_bytes(est.estimated_bytes)
        t = self.theme_mgr.tokens()

        if est.is_smaller:
            saved_str = format_bytes(max(0, est.saved_bytes))
            self.est_value_lbl.setText(
                tr("comp.est_result", orig=orig_str, est=est_str, pct=max(0.0, est.saved_pct), saved=saved_str)
            )
            self.est_value_lbl.setStyleSheet(
                f"font-size: 15px; font-weight: 700; color: {t['success']}; background: transparent;"
            )
        else:
            diff_str = format_bytes(abs(est.saved_bytes))
            self.est_value_lbl.setText(
                tr("comp.est_larger", orig=orig_str, est=est_str, pct=abs(est.saved_pct), diff=diff_str)
            )
            self.est_value_lbl.setStyleSheet(
                f"font-size: 15px; font-weight: 700; color: {t['warning']}; background: transparent;"
            )

    def _start_compression(self):
        if not self.current_file or not self.current_file.exists():
            StyledDialog.warning(self, tr("common.warning"), tr("comp.no_file_msg"))
            return

        spec = self.build_current_spec()
        out_dir = self.save_dir_input.text().strip() or self.config_mgr.get().output_dir
        task = self.task_manager.add_compress_task(
            input_file=self.current_file,
            output_dir=out_dir,
            spec=spec,
        )
        self._active_task_id = task.task_id
        self.prog_wrap.setVisible(True)
        self.prog_bar.setValue(0)
        self.prog_pct_lbl.setText("0%")
        self.prog_msg_lbl.setText(f"{tr('common.compressing')}...")
        self.cancel_btn.setVisible(True)

        ToastManager.show_toast(
            self,
            title=tr("comp.toast_started_title"),
            message=tr("comp.toast_started_msg", name=self.current_file.name),
            toast_type=ToastType.INFO,
        )

    def _cancel_compression(self):
        if self._active_task_id:
            self.task_manager.cancel_task(self._active_task_id)

    def _on_task_updated(self, task_id: str):
        if task_id != self._active_task_id:
            return
        task = self.task_manager.get_task(task_id)
        if not task:
            return
        pct = int(task.progress)
        self.prog_bar.setValue(pct)
        self.prog_pct_lbl.setText(f"{pct}%")
        self.prog_msg_lbl.setText(task.message or f"{tr('common.compressing')} {pct}%")

    def _on_task_done(self, task_id: str, *_):
        if task_id != self._active_task_id:
            return
        task = self.task_manager.get_task(task_id)
        self.cancel_btn.setVisible(False)
        if not task:
            return
        if task.status == TaskStatus.COMPLETED:
            self.prog_bar.setValue(100)
            self.prog_pct_lbl.setText("100%")
            out_name = Path(task.output_file).name if task.output_file else ""
            if task.output_file and Path(task.output_file).exists():
                actual_sz = format_bytes(Path(task.output_file).stat().st_size)
                self.prog_msg_lbl.setText(f"{tr('common.completed')} · {out_name} ({actual_sz})")
            else:
                self.prog_msg_lbl.setText(tr("common.completed"))
            ToastManager.show_toast(
                self,
                title=tr("comp.toast_done_title"),
                message=tr("comp.toast_done_msg", name=out_name),
                toast_type=ToastType.SUCCESS,
            )
        elif task.status == TaskStatus.CANCELLED:
            self.prog_msg_lbl.setText(tr("common.cancelled"))
        else:
            self.prog_msg_lbl.setText(task.error_message or tr("common.failed"))

    def retranslate(self):
        self.hero_banner.set_eyebrow(tr("eyebrow.compressor"))
        self.hero_banner.set_title(tr("comp.title"))
        self.hero_banner.set_desc([tr("comp.desc")])

        if self.current_file is None:
            self.file_name_lbl.setText(tr("comp.drop_title"))
            self.pick_file_btn.setText(tr("comp.select_file"))
        else:
            self.pick_file_btn.setText(tr("comp.change_file"))
        self.drop_hint_lbl.setText(tr("comp.drop_sub"))

        for lbl, mk in self._metric_title_labels:
            lbl.setText(tr(mk))

        if self.current_info is not None and not self.current_info.has_video:
            self._metric_val_labels[2].setText(tr("comp.info_audio_only"))
        if self._active_task_id is None:
            self.prog_msg_lbl.setText(tr("comp.progress_idle"))

        self.est_title_lbl.setText(tr("comp.est_title"))
        self.mode_tabs.setTabText(0, tr("comp.tab_smart"))
        self.mode_tabs.setTabText(1, tr("comp.tab_custom"))
        self.slider_title_lbl.setText(tr("comp.slider_label"))
        self.slider_low_lbl.setText(tr("comp.slider_low"))
        self.slider_high_lbl.setText(tr("comp.slider_high"))
        self.presets_lbl.setText(tr("comp.presets_label"))
        self.preset_light_btn.setText(tr("comp.preset_light"))
        self.preset_social_btn.setText(tr("comp.preset_social"))
        self.preset_extreme_btn.setText(tr("comp.preset_extreme"))
        self.target_size_chk.setText(tr("comp.target_size_chk"))
        self.target_size_lbl.setText(tr("comp.target_size_lbl"))
        self.browse_dir_btn.setText(tr("common.browse"))
        self.compress_btn.setText(tr("comp.btn_start"))
        self.cancel_btn.setText(tr("comp.btn_cancel"))

        for lbl, key in self._field_labels:
            lbl.setText(tr(key))

        for cb, specs in self._combo_specs:
            for idx, (label_spec, _) in enumerate(specs):
                if idx < cb.count():
                    lbl = label_spec[8:] if label_spec.startswith("literal:") else tr(label_spec)
                    cb.setItemText(idx, lbl)

        self._update_smart_ui_state()
        self._update_custom_rc_visibility()
        self._recalculate_estimate()

    def _on_language_changed(self, _lang: str):
        self.retranslate()

    def _apply_theme(self):
        t = self.theme_mgr.tokens()
        disp = get_display_font_family()

        self.src_icon.setPixmap(render_svg_pixmap("film", t["accent_title"], 17))
        self.est_icon.setPixmap(render_svg_pixmap("gauge", t["accent_title"], 20))
        self.pick_file_btn.setIcon(get_icon("folder", t["accent_text"], 14))
        self.browse_dir_btn.setIcon(get_icon("folder", t["text_primary"], 14))
        self.compress_btn.setIcon(get_icon("compress", t["cta_text"], 16))
        self.cancel_btn.setIcon(get_icon("close", t["danger"], 14))

        self.file_name_lbl.setStyleSheet(
            f"font-size: 14px; font-weight: 700; color: {t['text_primary']}; background: transparent;"
        )
        self.slider_readout_lbl.setStyleSheet(
            f"font-size: 12.5px; font-weight: 700; color: {t['accent_title']}; background: transparent;"
        )
        self._smart_div.setStyleSheet(f"background-color: {t['border']}; border: none;")
        self.prog_pct_lbl.setStyleSheet(
            f'font-family: "{disp}", sans-serif; font-size: 13.5px; font-weight: 700; '
            f"color: {t['accent_title']}; background: transparent;"
        )
        for cell in self._metric_cells:
            cell.setStyleSheet(
                f"background-color: {t['bg_card_alt']}; border: 1px solid {t['border_light']}; border-radius: 5px;"
            )
        for v_lbl in self._metric_val_labels:
            v_lbl.setStyleSheet(
                f'font-family: "{disp}", sans-serif; font-size: 15px; font-weight: 700; '
                f"color: {t['text_primary']}; background: transparent;"
            )
        if self._last_estimate is None:
            self.est_value_lbl.setStyleSheet(
                f"font-size: 14px; font-weight: 600; color: {t['text_secondary']}; background: transparent;"
            )
        else:
            self._recalculate_estimate()

    def _on_theme_changed(self, _mode: str, _accent: str):
        self._apply_theme()
