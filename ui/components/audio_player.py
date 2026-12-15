"""
Audio Player Component with Waveform Integration for MMD Audio Downloader.
Uses PySide6.QtMultimedia for seamless playback and waveform synchronization,
with crisp vector icons, unconstrained layout height, and full Light/Dark theme support.
"""

from pathlib import Path
from typing import Optional
from PySide6.QtCore import QSize, QUrl, Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
)

from core.ffmpeg_engine import FFmpegEngine
from core.i18n import I18nManager, tr
from core.utils import format_time
from ui.components.waveform_widget import WaveformWidget
from ui.icons import get_icon, render_svg_pixmap
from ui.theme import ThemeManager, get_display_font_family


class AudioPlayerWidget(QFrame):
    """Audio preview player with playback controls and interactive waveform."""

    def __init__(self, ffmpeg_engine: Optional[FFmpegEngine] = None, parent=None):
        super().__init__(parent)
        self.setProperty("class", "card")
        self.ffmpeg_engine = ffmpeg_engine or FFmpegEngine()
        self.theme_mgr = ThemeManager()

        self.current_file: Optional[Path] = None
        self.duration_secs: float = 0.0

        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumHeight(156)

        # Defer QMediaPlayer / QAudioOutput creation until first audio load for instant startup
        self.player = None
        self.audio_output = None
        self._is_playing = False

        self._setup_ui()
        self._connect_signals()
        self.theme_mgr.theme_changed.connect(self._on_theme_changed)
        I18nManager().language_changed.connect(self._on_language_changed)
        self._apply_theme()

    def _ensure_player(self):
        if self.player is not None:
            return
        from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
        self.player = QMediaPlayer(self)
        self.audio_output = QAudioOutput(self)
        self.player.setAudioOutput(self.audio_output)
        self.audio_output.setVolume(self.vol_slider.value() / 100.0)
        self.player.positionChanged.connect(self._on_player_position_changed)
        self.player.durationChanged.connect(self._on_player_duration_changed)
        self.player.playbackStateChanged.connect(self._on_playback_state_changed)

    def _setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(16, 11, 16, 11)
        main_layout.setSpacing(8)

        # Header: Icon + Title + Monospace/Display Time Readout
        header_layout = QHBoxLayout()
        header_layout.setSpacing(8)

        self.icon_lbl = QLabel()
        self.icon_lbl.setFixedSize(18, 18)
        header_layout.addWidget(self.icon_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

        self.title_label = QLabel(tr("player.preview_title"))
        self.title_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        header_layout.addWidget(self.title_label, 1)

        self.time_label = QLabel("00:00 / 00:00")
        header_layout.addWidget(self.time_label, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        main_layout.addLayout(header_layout)

        # Interactive Waveform
        self.waveform = WaveformWidget(self)
        self.waveform.setFixedHeight(72)
        main_layout.addWidget(self.waveform)

        # Controls Row
        controls_layout = QHBoxLayout()
        controls_layout.setSpacing(10)

        self.play_btn = QPushButton(tr("player.play"))
        self.play_btn.setProperty("class", "primary")
        self.play_btn.setFixedHeight(34)
        self.play_btn.setMinimumWidth(88)
        self.play_btn.setIconSize(QSize(14, 14))
        self.play_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.play_btn.setToolTip(tr("player.play_tip"))
        self.play_btn.setEnabled(False)

        self.stop_btn = QPushButton(tr("player.stop"))
        self.stop_btn.setFixedHeight(34)
        self.stop_btn.setMinimumWidth(78)
        self.stop_btn.setIconSize(QSize(13, 13))
        self.stop_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.stop_btn.setToolTip(tr("player.stop_tip"))
        self.stop_btn.setEnabled(False)

        controls_layout.addWidget(self.play_btn)
        controls_layout.addWidget(self.stop_btn)

        controls_layout.addSpacing(12)

        self.vol_icon = QLabel()
        self.vol_icon.setFixedSize(16, 16)
        controls_layout.addWidget(self.vol_icon, 0, Qt.AlignmentFlag.AlignVCenter)

        self.vol_label = QLabel(tr("player.volume"))
        self.vol_label.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        self._sync_vol_label_width()
        controls_layout.addWidget(self.vol_label, 0, Qt.AlignmentFlag.AlignVCenter)

        self.vol_slider = QSlider(Qt.Orientation.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(80)
        self.vol_slider.setFixedWidth(120)
        controls_layout.addWidget(self.vol_slider)

        self.vol_val_label = QLabel("80%")
        self.vol_val_label.setFixedWidth(36)
        controls_layout.addWidget(self.vol_val_label, 0, Qt.AlignmentFlag.AlignVCenter)

        controls_layout.addStretch(1)
        main_layout.addLayout(controls_layout)

    def _connect_signals(self):
        self.play_btn.clicked.connect(self.toggle_play)
        self.stop_btn.clicked.connect(self.stop)
        self.vol_slider.valueChanged.connect(self._on_volume_changed)
        self.waveform.seek_requested.connect(self._on_waveform_seek)

    def _apply_theme(self):
        t = self.theme_mgr.tokens()
        disp = get_display_font_family()

        self.icon_lbl.setPixmap(render_svg_pixmap("waveform", t["accent_title"], 17))
        self.vol_icon.setPixmap(render_svg_pixmap("volume", t["text_secondary"], 15))
        self.title_label.setStyleSheet(
            f"font-weight: 600; font-size: 13.5px; color: {t['text_primary']}; background: transparent;"
        )
        self.time_label.setStyleSheet(
            f'font-family: "{disp}", sans-serif; font-size: 14px; font-weight: 600; '
            f"letter-spacing: 1px; color: {t['text_secondary']}; background: transparent;"
        )
        self.vol_label.setStyleSheet(f"color: {t['text_secondary']}; font-size: 12px; background: transparent;")
        self.vol_val_label.setStyleSheet(
            f'font-family: "{disp}", sans-serif; font-size: 13px; color: {t["text_muted"]}; background: transparent;'
        )
        self._refresh_playback_icons()
        self._sync_vol_label_width()

    def _sync_vol_label_width(self):
        self.vol_label.setMinimumWidth(self.vol_label.fontMetrics().horizontalAdvance(self.vol_label.text()) + 6)

    def _refresh_playback_icons(self):
        t = self.theme_mgr.tokens()
        play_col = t["cta_text"] if self.play_btn.isEnabled() else t["text_muted"]
        stop_col = t["text_primary"] if self.stop_btn.isEnabled() else t["text_muted"]
        self.play_btn.setIcon(get_icon("pause" if self._is_playing else "play", play_col, 14))
        self.stop_btn.setIcon(get_icon("stop", stop_col, 13))

    def _on_theme_changed(self, mode: str, accent: str):
        self._apply_theme()

    def _on_language_changed(self, _lang: str):
        self.retranslate()

    def retranslate(self):
        if self.current_file is None:
            self.title_label.setText(tr("player.preview_title"))
        self.play_btn.setText(tr("player.pause") if self._is_playing else tr("player.play"))
        self.play_btn.setToolTip(tr("player.play_tip"))
        self.stop_btn.setText(tr("player.stop"))
        self.stop_btn.setToolTip(tr("player.stop_tip"))
        self.vol_label.setText(tr("player.volume"))
        self._sync_vol_label_width()

    def load_audio(self, file_path: Path):
        """Load an audio file into the player and generate waveform peaks."""
        file_path = Path(file_path)
        if not file_path.exists():
            return

        self._ensure_player()
        self.stop()
        self.current_file = file_path
        self.title_label.setText(file_path.name)
        self.title_label.setToolTip(str(file_path))
        self.play_btn.setEnabled(True)
        self.stop_btn.setEnabled(True)
        self._refresh_playback_icons()
        self._sync_vol_label_width()

    def _sync_vol_label_width(self):
        self.vol_label.setMinimumWidth(self.vol_label.fontMetrics().horizontalAdvance(self.vol_label.text()) + 6)

        self.player.setSource(QUrl.fromLocalFile(str(file_path)))

        peaks = self.ffmpeg_engine.get_waveform_peaks(file_path, num_points=320)
        try:
            info = self.ffmpeg_engine.probe_media(file_path)
            self.duration_secs = info.duration
        except Exception:
            self.duration_secs = 0.0

        self.waveform.set_peaks(peaks, self.duration_secs)
        self.time_label.setText(f"00:00 / {format_time(self.duration_secs)}")

    def toggle_play(self):
        self._ensure_player()
        if self._is_playing:
            self.player.pause()
        else:
            self.player.play()

    def stop(self):
        if self.player is not None:
            self.player.stop()
        self._is_playing = False
        self.waveform.set_playback_pos(0.0)
        self._update_time_label(0)

    def _on_volume_changed(self, val: int):
        if self.audio_output is not None:
            self.audio_output.setVolume(val / 100.0)
        self.vol_val_label.setText(f"{val}%")

    def _on_player_position_changed(self, pos_ms: int):
        if self.player is None:
            return
        dur_ms = self.player.duration()
        if dur_ms > 0:
            norm_pos = pos_ms / float(dur_ms)
            self.waveform.set_playback_pos(norm_pos)
        self._update_time_label(pos_ms)

    def _on_player_duration_changed(self, dur_ms: int):
        if self.player is None:
            return
        if dur_ms > 0:
            self.duration_secs = dur_ms / 1000.0
            self._update_time_label(self.player.position())

    def _on_playback_state_changed(self, state):
        from PySide6.QtMultimedia import QMediaPlayer
        self._is_playing = (state == QMediaPlayer.PlaybackState.PlayingState)
        if self._is_playing:
            self.play_btn.setText(tr("player.pause"))
        else:
            self.play_btn.setText(tr("player.play"))
        self._refresh_playback_icons()
        self._sync_vol_label_width()

    def _sync_vol_label_width(self):
        self.vol_label.setMinimumWidth(self.vol_label.fontMetrics().horizontalAdvance(self.vol_label.text()) + 6)

    def _on_waveform_seek(self, norm_pos: float):
        if self.player is None:
            return
        dur_ms = self.player.duration()
        if dur_ms > 0:
            seek_ms = int(norm_pos * dur_ms)
            self.player.setPosition(seek_ms)

    def _update_time_label(self, pos_ms: int):
        cur_sec = pos_ms / 1000.0
        self.time_label.setText(f"{format_time(cur_sec)} / {format_time(self.duration_secs)}")
