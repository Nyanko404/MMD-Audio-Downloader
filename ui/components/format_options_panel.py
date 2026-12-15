"""
Universal Dynamic Output Settings Panel for MMD Audio Downloader.
Shared by 02 / MEDIA DOWNLOADER and 03 / BATCH CONVERTER across all 12 formats:
WAV, MP3, MP4, FLAC, M4A, MKV, AVI [MMD], MOV, WEBM, GIF, OGG, AAC.
Uses QComboBox itemData for language-independent parameter extraction and supports
instant 4-language retranslation with zero control clipping at 980x680.
"""

import re
from typing import Any, Dict, List, Optional, Tuple
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.config import ConfigManager
from core.i18n import I18nManager, tr
from ui.components.format_card_selector import ALL_FORMAT_KEYS
from ui.icons import get_icon
from ui.theme import ThemeManager


FORMAT_INDEX_MAP: Dict[str, int] = {k: idx for idx, k in enumerate(ALL_FORMAT_KEYS)}


class FormatOptionsPanel(QWidget):
    """Dynamic 12-format output parameter stack shared by Downloader & Converter."""

    output_dir_changed = Signal(str)

    def __init__(
        self,
        is_converter: bool = False,
        show_save_dir: bool = True,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.is_converter = is_converter
        self.show_save_dir = show_save_dir
        self.config_mgr = ConfigManager()
        self.theme_mgr = ThemeManager()
        self.i18n = I18nManager()

        self._save_inputs: List[QLineEdit] = []
        self._browse_buttons: List[QPushButton] = []
        self._section_titles: List[Tuple[QLabel, str]] = []
        self._field_labels: List[Tuple[QLabel, str]] = []
        self._combo_specs: List[Tuple[QComboBox, List[Tuple[str, Any]]]] = []
        self._dynamic_res_combos: List[QComboBox] = []

        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._setup_ui()
        self.theme_mgr.theme_changed.connect(self._on_theme_changed)
        self.i18n.language_changed.connect(self._on_language_changed)
        self._apply_theme()

    def _make_combo(self, items: List[Tuple[str, Any]], default_index: int = 0) -> QComboBox:
        """Create a combo box from (i18n_key_or_literal, userData) pairs."""
        cb = QComboBox()
        cb.setFixedHeight(35)
        for label_spec, data in items:
            cb.addItem(self._resolve_label(label_spec), data)
        if 0 <= default_index < cb.count():
            cb.setCurrentIndex(default_index)
        self._combo_specs.append((cb, items))
        return cb

    @staticmethod
    def _resolve_label(spec: str) -> str:
        if spec.startswith("literal:"):
            return spec[len("literal:"):]
        if spec.startswith("flac_lvl:"):
            n = int(spec.split(":")[1])
            return tr("opt.flac_lvl_default") if n == 5 else tr("opt.flac_lvl", n=n)
        if spec.startswith("gif_col:"):
            n = int(spec.split(":")[1])
            return tr("opt.gif_col", n=n)
        return tr(spec)

    def _build_param_card(
        self,
        fmt_key: str,
        fields: List[Tuple[str, QWidget]],
        extra_widget: Optional[QWidget] = None,
    ) -> Tuple[QWidget, Optional[QLineEdit]]:
        container = QWidget()
        v = QVBoxLayout(container)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        v.setAlignment(Qt.AlignmentFlag.AlignTop)

        card = QFrame()
        card.setProperty("class", "card")
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(18, 14, 18, 14)
        card_layout.setSpacing(10)
        card_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        title = QLabel(tr("opt.section_fmt", fmt=fmt_key))
        title.setProperty("class", "section_title")
        self._section_titles.append((title, fmt_key))
        card_layout.addWidget(title)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(9)

        for idx, (label_key, widget) in enumerate(fields):
            row = idx // 2
            col_pair = (idx % 2) * 2
            lbl = QLabel(tr(label_key))
            lbl.setProperty("class", "field_label")
            lbl.setFixedWidth(int(round(96 * self.theme_mgr.ui_scale)))
            self._field_labels.append((lbl, label_key))
            grid.addWidget(lbl, row, col_pair)
            grid.addWidget(widget, row, col_pair + 1)

        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)

        next_row = (len(fields) + 1) // 2

        if extra_widget is not None:
            grid.addWidget(extra_widget, next_row, 0, 1, 4)

        card_layout.addLayout(grid)
        v.addWidget(card)
        return container, None

    def _res_items(self) -> List[Tuple[str, Any]]:
        return [
            ("opt.res_original", "original"),
            ("opt.res_2160", "2160"),
            ("opt.res_1440", "1440"),
            ("opt.res_1080", "1080"),
            ("opt.res_720", "720"),
            ("opt.res_480", "480"),
        ]

    def _fps_items(self) -> List[Tuple[str, Any]]:
        return [
            ("opt.fps_orig", None),
            ("opt.fps_60", 60.0),
            ("opt.fps_30", 30.0),
            ("opt.fps_24", 24.0),
        ]

    def _crf_items(self) -> List[Tuple[str, Any]]:
        return [
            ("opt.crf_18", 18),
            ("opt.crf_23", 23),
            ("opt.crf_26", 26),
            ("opt.crf_30", 30),
        ]

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.param_stack = QStackedWidget()
        self.param_stack.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        # 0: WAV
        self.wav_spec_combo = self._make_combo([
            ("opt.wav_16_44", (44100, 16, "mmd_wav")),
            ("opt.wav_16_48", (48000, 16, "mmd_wav")),
            ("opt.wav_24_48", (48000, 24, "audio")),
        ], default_index=0)
        self.wav_ch_combo = self._make_combo([
            ("opt.ch_stereo", 2),
            ("opt.ch_mono", 1),
        ], default_index=0)
        page_wav, self.wav_save_input = self._build_param_card("WAV", [
            ("opt.wav_spec", self.wav_spec_combo),
            ("opt.channels", self.wav_ch_combo),
        ])

        # 1: MP3
        self.mp3_quality_combo = self._make_combo([
            ("literal:320 kbps", "320k"),
            ("literal:256 kbps", "256k"),
            ("literal:192 kbps", "192k"),
            ("literal:128 kbps", "128k"),
        ], default_index=0)
        self.mp3_enc_combo = self._make_combo([
            ("opt.mp3_stereo", "stereo"),
            ("opt.mp3_joint", "joint_stereo"),
        ], default_index=0)
        self.mp3_ch_combo = self._make_combo([
            ("opt.ch_stereo", 2),
            ("opt.ch_mono", 1),
        ], default_index=0)
        page_mp3, self.mp3_save_input = self._build_param_card("MP3", [
            ("opt.bitrate", self.mp3_quality_combo),
            ("opt.encoder", self.mp3_enc_combo),
            ("opt.channels", self.mp3_ch_combo),
        ])

        # 2: MP4
        self.mp4_res_combo = self._make_combo(self._res_items(), 0)
        self.mp4_fps_combo = self._make_combo(self._fps_items(), 0)
        self.mp4_vcodec_combo = self._make_combo([
            ("opt.vc_h264_gpu", "h264"),
            ("opt.vc_hevc_gpu", "hevc"),
            ("opt.vc_av1", "av1"),
            ("opt.vc_copy", "copy"),
        ], default_index=0)
        self.mp4_crf_combo = self._make_combo(self._crf_items(), default_index=1)
        self.mp4_acodec_combo = self._make_combo([
            ("opt.ac_aac_320", ("aac", "320k")),
            ("opt.ac_aac_192", ("aac", "192k")),
            ("opt.ac_copy", ("copy", "best")),
        ], default_index=0)
        self.mp4_vcodec_combo.currentIndexChanged.connect(self._sync_mp4_enabled)
        self._dynamic_res_combos.append(self.mp4_res_combo)
        page_mp4, self.mp4_save_input = self._build_param_card("MP4", [
            ("opt.resolution", self.mp4_res_combo),
            ("opt.fps", self.mp4_fps_combo),
            ("opt.vcodec", self.mp4_vcodec_combo),
            ("opt.quality", self.mp4_crf_combo),
            ("opt.acodec", self.mp4_acodec_combo),
        ])

        # 3: FLAC
        self.flac_level_combo = self._make_combo(
            [(f"flac_lvl:{n}", n) for n in range(9)],
            default_index=5,
        )
        self.flac_sr_combo = self._make_combo([
            ("opt.sr_orig", 0),
            ("literal:44.1 kHz", 44100),
            ("literal:48 kHz", 48000),
        ], default_index=0)
        self.flac_bit_combo = self._make_combo([
            ("opt.bit_orig", 0),
            ("literal:16-bit PCM", 16),
            ("literal:24-bit PCM", 24),
        ], default_index=0)
        page_flac, self.flac_save_input = self._build_param_card("FLAC", [
            ("opt.flac_level", self.flac_level_combo),
            ("opt.sample_rate", self.flac_sr_combo),
            ("opt.bit_depth", self.flac_bit_combo),
        ])

        # 4: M4A
        self.m4a_quality_combo = self._make_combo([
            ("literal:320 kbps", "320k"),
            ("literal:256 kbps", "256k"),
            ("literal:192 kbps", "192k"),
            ("literal:128 kbps", "128k"),
        ], default_index=1)
        self.m4a_ch_combo = self._make_combo([
            ("opt.ch_stereo", 2),
            ("opt.ch_mono", 1),
        ], default_index=0)
        self.m4a_cont_combo = self._make_combo([
            ("opt.m4a_apple", "m4a"),
            ("opt.m4a_mp4", "mp4_audio"),
        ], default_index=0)
        page_m4a, self.m4a_save_input = self._build_param_card("M4A", [
            ("opt.bitrate", self.m4a_quality_combo),
            ("opt.channels", self.m4a_ch_combo),
            ("opt.container", self.m4a_cont_combo),
        ])

        # 5: MKV
        self.mkv_res_combo = self._make_combo(self._res_items(), 0)
        self.mkv_fps_combo = self._make_combo(self._fps_items(), 0)
        self.mkv_vcodec_combo = self._make_combo([
            ("opt.vc_copy", "copy"),
            ("opt.vc_h264_gpu", "h264"),
            ("opt.vc_hevc_gpu", "hevc"),
            ("opt.vc_av1", "av1"),
        ], default_index=0)
        self.mkv_crf_combo = self._make_combo(self._crf_items(), default_index=1)
        self.mkv_acodec_combo = self._make_combo([
            ("opt.ac_copy", ("copy", "best")),
            ("opt.ac_aac_320", ("aac", "320k")),
            ("opt.ac_flac", ("flac", "best")),
        ], default_index=0)
        self.mkv_vcodec_combo.currentIndexChanged.connect(self._sync_mkv_enabled)
        self._dynamic_res_combos.append(self.mkv_res_combo)
        page_mkv, self.mkv_save_input = self._build_param_card("MKV", [
            ("opt.resolution", self.mkv_res_combo),
            ("opt.fps", self.mkv_fps_combo),
            ("opt.vcodec", self.mkv_vcodec_combo),
            ("opt.quality", self.mkv_crf_combo),
            ("opt.acodec", self.mkv_acodec_combo),
        ])

        # 6: AVI [MMD]
        self.avi_res_combo = self._make_combo(self._res_items(), 0)
        self.avi_fps_combo = self._make_combo([
            ("opt.fps_30_mmd", 30.0),
            ("opt.fps_60_cfr", 60.0),
            ("opt.fps_24_cfr", 24.0),
            ("opt.fps_orig_cfr", 0.0),
        ], default_index=0)
        self.avi_vcodec_combo = self._make_combo([
            ("opt.vc_utvideo", "utvideo"),
            ("opt.vc_rawvideo", "rawvideo"),
        ], default_index=0)
        self.avi_acodec_combo = self._make_combo([
            ("opt.ac_avi_none", "none"),
            ("opt.ac_pcm", "pcm"),
        ], default_index=0)
        self.avi_export_wav_check = QCheckBox(tr("opt.avi_export_wav"))
        self.avi_export_wav_check.setChecked(False)
        self._dynamic_res_combos.append(self.avi_res_combo)
        page_avi, self.avi_save_input = self._build_param_card("AVI", [
            ("opt.resolution", self.avi_res_combo),
            ("opt.fps", self.avi_fps_combo),
            ("opt.vcodec", self.avi_vcodec_combo),
            ("opt.acodec", self.avi_acodec_combo),
        ], extra_widget=self.avi_export_wav_check)

        # 7: MOV
        self.mov_res_combo = self._make_combo(self._res_items(), 0)
        self.mov_fps_combo = self._make_combo(self._fps_items(), 0)
        mov_codecs: List[Tuple[str, Any]] = [
            ("opt.vc_h264_compat", "h264"),
            ("opt.vc_prores_422", "prores_422"),
        ]
        if self.is_converter:
            mov_codecs.append(("opt.vc_prores_4444", "prores_4444"))
        self.mov_vcodec_combo = self._make_combo(mov_codecs, default_index=0)
        self.mov_crf_combo = self._make_combo(self._crf_items(), default_index=1)
        self.mov_acodec_combo = self._make_combo([
            ("opt.ac_aac_256", ("aac", "256k")),
            ("opt.ac_pcm", ("pcm", "best")),
            ("opt.ac_copy", ("copy", "best")),
        ], default_index=0)
        self.mov_vcodec_combo.currentIndexChanged.connect(self._sync_mov_enabled)
        self._dynamic_res_combos.append(self.mov_res_combo)
        page_mov, self.mov_save_input = self._build_param_card("MOV", [
            ("opt.resolution", self.mov_res_combo),
            ("opt.fps", self.mov_fps_combo),
            ("opt.vcodec", self.mov_vcodec_combo),
            ("opt.quality", self.mov_crf_combo),
            ("opt.acodec", self.mov_acodec_combo),
        ])

        # 8: WEBM
        self.webm_res_combo = self._make_combo(self._res_items(), 0)
        self.webm_fps_combo = self._make_combo(self._fps_items(), 0)
        self.webm_vcodec_combo = self._make_combo([
            ("opt.vc_vp9", "vp9"),
            ("opt.vc_av1", "av1"),
            ("opt.vc_webm_copy", "copy"),
        ], default_index=0)
        self.webm_crf_combo = self._make_combo(self._crf_items(), default_index=1)
        self.webm_acodec_combo = self._make_combo([
            ("opt.ac_opus_192", ("opus", "192k")),
            ("opt.ac_opus_128", ("opus", "128k")),
            ("opt.ac_copy", ("copy", "best")),
        ], default_index=0)
        self.webm_vcodec_combo.currentIndexChanged.connect(self._sync_webm_enabled)
        self._dynamic_res_combos.append(self.webm_res_combo)
        page_webm, self.webm_save_input = self._build_param_card("WEBM", [
            ("opt.resolution", self.webm_res_combo),
            ("opt.fps", self.webm_fps_combo),
            ("opt.vcodec", self.webm_vcodec_combo),
            ("opt.quality", self.webm_crf_combo),
            ("opt.acodec", self.webm_acodec_combo),
        ])

        # 9: GIF
        self.gif_width_combo = self._make_combo([
            ("opt.gif_w_orig", "original"),
            ("opt.gif_w_720", "720"),
            ("opt.gif_w_480", "480"),
        ], default_index=0)
        self.gif_fps_combo = self._make_combo([
            ("opt.fps_15", 15.0),
            ("opt.fps_24", 24.0),
            ("opt.fps_30", 30.0),
            ("opt.fps_60", 60.0),
            ("opt.fps_orig", None),
        ], default_index=0)
        self.gif_colors_combo = self._make_combo([
            ("gif_col:256", 256),
            ("gif_col:128", 128),
            ("gif_col:64", 64),
        ], default_index=0)
        page_gif, self.gif_save_input = self._build_param_card("GIF", [
            ("opt.width", self.gif_width_combo),
            ("opt.fps", self.gif_fps_combo),
            ("opt.gif_colors", self.gif_colors_combo),
        ])

        # 10: OGG
        self.ogg_codec_combo = self._make_combo([
            ("opt.ogg_opus", "opus"),
            ("opt.ogg_vorbis", "vorbis"),
        ], default_index=0)
        self.ogg_bitrate_combo = self._make_combo([
            ("literal:128 kbps", "128k"),
            ("literal:192 kbps", "192k"),
            ("literal:256 kbps", "256k"),
        ], default_index=1)
        page_ogg, self.ogg_save_input = self._build_param_card("OGG", [
            ("opt.acodec", self.ogg_codec_combo),
            ("opt.bitrate", self.ogg_bitrate_combo),
        ])

        # 11: AAC
        self.aac_quality_combo = self._make_combo([
            ("literal:320 kbps", ("aac", "320k")),
            ("literal:256 kbps", ("aac", "256k")),
            ("literal:192 kbps", ("aac", "192k")),
            ("literal:128 kbps", ("aac", "128k")),
            ("opt.aac_copy", ("copy", "best")),
        ], default_index=1)
        self.aac_ch_combo = self._make_combo([
            ("opt.ch_stereo", 2),
            ("opt.ch_mono", 1),
        ], default_index=0)
        self.aac_quality_combo.currentIndexChanged.connect(self._sync_aac_enabled)
        page_aac, self.aac_save_input = self._build_param_card("AAC", [
            ("opt.bitrate", self.aac_quality_combo),
            ("opt.channels", self.aac_ch_combo),
        ])

        for page in (
            page_wav, page_mp3, page_mp4, page_flac, page_m4a, page_mkv,
            page_avi, page_mov, page_webm, page_gif, page_ogg, page_aac,
        ):
            self.param_stack.addWidget(page)

        root.addWidget(self.param_stack)

        # Single shared Save Directory bar (eliminates 22 redundant widgets per panel)
        self.save_input: Optional[QLineEdit] = None
        if self.show_save_dir:
            save_card = QFrame()
            save_card.setProperty("class", "card")
            save_row = QHBoxLayout(save_card)
            save_row.setContentsMargins(18, 10, 18, 10)
            save_row.setSpacing(10)

            lbl_save = QLabel(tr("common.save_dir"))
            lbl_save.setProperty("class", "field_label")
            lbl_save.setFixedWidth(int(round(96 * self.theme_mgr.ui_scale)))
            self._field_labels.append((lbl_save, "common.save_dir"))

            self.save_input = QLineEdit(self.config_mgr.get().output_dir)
            self.save_input.setReadOnly(True)
            self.save_input.setFixedHeight(35)
            self._save_inputs.append(self.save_input)

            browse_btn = QPushButton(tr("common.browse"))
            browse_btn.setFixedHeight(35)
            browse_btn.setMinimumWidth(100)
            browse_btn.setIconSize(QSize(14, 14))
            browse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            browse_btn.clicked.connect(self._browse_save_directory)
            self._browse_buttons.append(browse_btn)

            save_row.addWidget(lbl_save)
            save_row.addWidget(self.save_input, 1)
            save_row.addWidget(browse_btn)
            root.setSpacing(8)
            root.addWidget(save_card)

        self.wav_save_input = self.save_input
        self.mp4_save_input = self.save_input

        self._sync_mp4_enabled()
        self._sync_mkv_enabled()
        self._sync_mov_enabled()
        self._sync_webm_enabled()
        self._sync_aac_enabled()
        self._sync_stack_height()

    def _sync_stack_height(self):
        current = self.param_stack.currentWidget()
        if current is not None:
            self.param_stack.setFixedHeight(current.sizeHint().height())

    def _sync_mp4_enabled(self):
        is_copy = (self.mp4_vcodec_combo.currentData() == "copy")
        self.mp4_crf_combo.setEnabled(not is_copy)
        self.mp4_fps_combo.setEnabled(not is_copy)
        if self.is_converter:
            self.mp4_res_combo.setEnabled(not is_copy)

    def _sync_mkv_enabled(self):
        is_copy = (self.mkv_vcodec_combo.currentData() == "copy")
        self.mkv_crf_combo.setEnabled(not is_copy)
        self.mkv_fps_combo.setEnabled(not is_copy)
        if self.is_converter:
            self.mkv_res_combo.setEnabled(not is_copy)

    def _sync_mov_enabled(self):
        vc = self.mov_vcodec_combo.currentData()
        self.mov_crf_combo.setEnabled(vc == "h264")

    def _sync_webm_enabled(self):
        is_copy = (self.webm_vcodec_combo.currentData() == "copy")
        self.webm_crf_combo.setEnabled(not is_copy)
        self.webm_fps_combo.setEnabled(not is_copy)
        if self.is_converter:
            self.webm_res_combo.setEnabled(not is_copy)

    def _sync_aac_enabled(self):
        data = self.aac_quality_combo.currentData()
        is_copy = isinstance(data, tuple) and data[0] == "copy"
        self.aac_ch_combo.setEnabled(not is_copy)

    def set_format(self, fmt_key: str):
        idx = FORMAT_INDEX_MAP.get(fmt_key.upper(), 0)
        self.param_stack.setCurrentIndex(idx)
        self._sync_stack_height()

    def sync_output_dir(self, folder: str):
        for inp in self._save_inputs:
            inp.setText(folder)

    def _browse_save_directory(self):
        folder = QFileDialog.getExistingDirectory(
            self, tr("dl.select_folder"), self.config_mgr.get().output_dir
        )
        if folder:
            cfg = self.config_mgr.get()
            cfg.output_dir = folder
            self.config_mgr.save(cfg)
            self.sync_output_dir(folder)
            self.output_dir_changed.emit(folder)

    def set_dynamic_resolutions(self, res_labels: List[str]):
        """Update video resolution combos after DownloadView parses online media formats."""
        if not res_labels:
            return
        for cb in self._dynamic_res_combos:
            cb.blockSignals(True)
            cb.clear()
            for idx, lbl in enumerate(res_labels):
                if idx == 0:
                    cb.addItem(tr("opt.res_original"), "original")
                else:
                    digits = re.findall(r"\d+", lbl)
                    val = digits[0] if digits else "original"
                    short_lbl = f"{val}p"
                    if val == "2160":
                        short_lbl = "2160p (4K)"
                    elif val == "1440":
                        short_lbl = "1440p (2K)"
                    cb.addItem(short_lbl, val)
            cb.setCurrentIndex(0)
            cb.blockSignals(False)

    def get_options(self, fmt_key: str) -> Dict[str, Any]:
        """Extract normalized parameters for TaskManager / FFmpegEngine / DownloaderEngine."""
        fmt = fmt_key.upper()
        opts: Dict[str, Any] = {
            "target_format": fmt,
            "mode": "audio",
            "audio_quality": "best",
            "audio_codec": "",
            "video_quality": "best",
            "video_codec": "h264",
            "resolution": "original",
            "fps": None,
            "crf": None,
            "gif_colors": 256,
            "export_mmd_wav": False,
            "sample_rate": 44100,
            "channels": 2,
            "bit_depth": 16,
            "flac_level": 5,
        }

        if fmt == "WAV":
            sr, bits, mode = self.wav_spec_combo.currentData() or (44100, 16, "mmd_wav")
            opts["mode"] = mode
            opts["sample_rate"] = sr
            opts["bit_depth"] = bits
            opts["channels"] = self.wav_ch_combo.currentData() or 2

        elif fmt == "MP3":
            opts["audio_quality"] = self.mp3_quality_combo.currentData() or "320k"
            opts["audio_codec"] = self.mp3_enc_combo.currentData() or "stereo"
            opts["channels"] = self.mp3_ch_combo.currentData() or 2

        elif fmt == "MP4":
            opts["mode"] = "video"
            res = self.mp4_res_combo.currentData() or "original"
            opts["resolution"] = res
            opts["video_quality"] = "best" if res == "original" else str(res)
            opts["fps"] = self.mp4_fps_combo.currentData()
            opts["video_codec"] = self.mp4_vcodec_combo.currentData() or "h264"
            opts["crf"] = None if opts["video_codec"] == "copy" else self.mp4_crf_combo.currentData()
            ac, aq = self.mp4_acodec_combo.currentData() or ("aac", "320k")
            opts["audio_codec"] = ac
            opts["audio_quality"] = aq

        elif fmt == "FLAC":
            opts["flac_level"] = int(self.flac_level_combo.currentData() if self.flac_level_combo.currentData() is not None else 5)
            opts["sample_rate"] = int(self.flac_sr_combo.currentData() or 0)
            opts["bit_depth"] = int(self.flac_bit_combo.currentData() or 0)

        elif fmt == "M4A":
            opts["audio_quality"] = self.m4a_quality_combo.currentData() or "256k"
            opts["channels"] = self.m4a_ch_combo.currentData() or 2
            opts["audio_codec"] = self.m4a_cont_combo.currentData() or "m4a"

        elif fmt == "MKV":
            opts["mode"] = "video"
            res = self.mkv_res_combo.currentData() or "original"
            opts["resolution"] = res
            opts["video_quality"] = "best" if res == "original" else str(res)
            opts["fps"] = self.mkv_fps_combo.currentData()
            opts["video_codec"] = self.mkv_vcodec_combo.currentData() or "copy"
            opts["crf"] = None if opts["video_codec"] == "copy" else self.mkv_crf_combo.currentData()
            ac, aq = self.mkv_acodec_combo.currentData() or ("copy", "best")
            opts["audio_codec"] = ac
            opts["audio_quality"] = aq

        elif fmt == "AVI":
            opts["mode"] = "video"
            res = self.avi_res_combo.currentData() or "original"
            opts["resolution"] = res
            opts["video_quality"] = "best" if res == "original" else str(res)
            fps_val = self.avi_fps_combo.currentData()
            opts["fps"] = 30.0 if fps_val is None else float(fps_val)
            opts["video_codec"] = self.avi_vcodec_combo.currentData() or "utvideo"
            opts["audio_codec"] = self.avi_acodec_combo.currentData() or "none"
            opts["export_mmd_wav"] = self.avi_export_wav_check.isChecked()

        elif fmt == "MOV":
            opts["mode"] = "video"
            res = self.mov_res_combo.currentData() or "original"
            opts["resolution"] = res
            opts["video_quality"] = "best" if res == "original" else str(res)
            opts["fps"] = self.mov_fps_combo.currentData()
            opts["video_codec"] = self.mov_vcodec_combo.currentData() or "h264"
            opts["crf"] = self.mov_crf_combo.currentData() if opts["video_codec"] == "h264" else None
            ac, aq = self.mov_acodec_combo.currentData() or ("aac", "256k")
            opts["audio_codec"] = ac
            opts["audio_quality"] = aq

        elif fmt == "WEBM":
            opts["mode"] = "video"
            res = self.webm_res_combo.currentData() or "original"
            opts["resolution"] = res
            opts["video_quality"] = "best" if res == "original" else str(res)
            opts["fps"] = self.webm_fps_combo.currentData()
            opts["video_codec"] = self.webm_vcodec_combo.currentData() or "vp9"
            opts["crf"] = None if opts["video_codec"] == "copy" else self.webm_crf_combo.currentData()
            ac, aq = self.webm_acodec_combo.currentData() or ("opus", "192k")
            opts["audio_codec"] = ac
            opts["audio_quality"] = aq

        elif fmt == "GIF":
            opts["mode"] = "video"
            w = self.gif_width_combo.currentData() or "original"
            opts["resolution"] = str(w)
            opts["video_quality"] = "best" if w == "original" else str(w)
            opts["fps"] = self.gif_fps_combo.currentData()
            opts["gif_colors"] = int(self.gif_colors_combo.currentData() or 256)

        elif fmt == "OGG":
            opts["audio_codec"] = self.ogg_codec_combo.currentData() or "opus"
            opts["audio_quality"] = self.ogg_bitrate_combo.currentData() or "192k"

        elif fmt == "AAC":
            ac, aq = self.aac_quality_combo.currentData() or ("aac", "256k")
            opts["audio_codec"] = ac
            opts["audio_quality"] = aq
            opts["channels"] = self.aac_ch_combo.currentData() or 2

        return opts

    def retranslate(self):
        for title_lbl, fmt_key in self._section_titles:
            title_lbl.setText(tr("opt.section_fmt", fmt=fmt_key))
        for field_lbl, key in self._field_labels:
            field_lbl.setText(tr(key))
        for btn in self._browse_buttons:
            btn.setText(tr("common.browse"))
        self.avi_export_wav_check.setText(tr("opt.avi_export_wav"))

        for cb, specs in self._combo_specs:
            # Preserve dynamic parsed resolutions if count differs from static specs
            if cb.count() == len(specs):
                for idx, (label_spec, _) in enumerate(specs):
                    cb.setItemText(idx, self._resolve_label(label_spec))
            elif cb.count() > 0:
                cb.setItemText(0, tr("opt.res_original"))

    def _apply_theme(self):
        t = self.theme_mgr.tokens()
        for btn in self._browse_buttons:
            btn.setIcon(get_icon("folder", t["text_primary"], 14))

    def _on_theme_changed(self, _mode: str, _accent: str):
        self._apply_theme()

    def _on_language_changed(self, _lang: str):
        self.retranslate()
