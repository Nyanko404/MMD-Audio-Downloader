"""
Deep Integration & Regression Tests for UI Views, Editorial Theme, Vector Icons,
TaskManager API fixes, ConverterView batch flow, Settings synchronization, and GPU conversion.
"""

import json
import sys
import time
from pathlib import Path
import pytest
from PySide6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.config import AppConfig, ConfigManager
from core.ffmpeg_engine import FFmpegEngine
from core.task_manager import TaskManager, TaskStatus
from ui.icons import SVG_ICONS, get_icon, render_svg_pixmap
from ui.main_window import MainWindow
from ui.theme import ThemeManager, get_display_font_family


FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def test_vector_svg_icons_all_render(qapp):
    """Verify every icon key renders a crisp non-null HiDPI pixmap and QIcon."""
    for name in SVG_ICONS.keys():
        pix = render_svg_pixmap(name, "#AF485B", 18)
        assert not pix.isNull(), f"Icon pixmap null for {name}"
        assert pix.devicePixelRatio() >= 2.0
        icon = get_icon(name, "#262524", 18)
        assert not icon.isNull(), f"QIcon null for {name}"


def test_editorial_theme_tokens_and_qss_validity(qapp):
    """Verify Warm Paper Light and Obsidian Dark tokens and clean QSS with no broken braces."""
    tm = ThemeManager()
    orig_mode = tm.theme_mode
    orig_accent = tm.accent_color

    try:
        tm.set_accent_color("#AF485B")
        tm.set_theme_mode("light")
        t_light = tm.tokens()
        from ui.m3.color import build_scheme
        m_light = build_scheme("#AF485B", False)
        assert t_light["bg_main"] == m_light["surface"]
        assert t_light["text_primary"] == m_light["onSurface"]
        assert t_light["accent"] == m_light["primary"]
        assert t_light["accent_soft"] == m_light["primaryContainer"]

        qss_light = tm.generate_stylesheet()
        assert qss_light.count("{") == qss_light.count("}"), "Unbalanced braces in Light QSS"
        assert m_light["surface"] in qss_light
        assert "#AF485B" in qss_light

        tm.set_theme_mode("dark")
        t_dark = tm.tokens()
        m_dark = build_scheme("#AF485B", True)
        assert t_dark["bg_main"] == m_dark["surface"]
        assert t_dark["text_primary"] == m_dark["onSurface"]
        assert t_dark["accent_title"] == m_dark["primary"]

        qss_dark = tm.generate_stylesheet()
        assert qss_dark.count("{") == qss_dark.count("}"), "Unbalanced braces in Dark QSS"
        assert m_dark["surface"] in qss_dark
        assert m_dark["primary"] in qss_dark

        disp = get_display_font_family()
        assert disp in ("Segoe UI Variable Display", "Segoe UI", "Noto Sans TC")
    finally:
        tm.set_theme_mode(orig_mode)
        tm.set_accent_color(orig_accent)


def test_config_v1_to_v2_palette_migration():
    """Verify legacy v1 #00D2B4 default migrates once to #AF485B while custom colors are preserved."""
    legacy = {"theme_mode": "light", "accent_color": "#00D2B4"}
    cfg = AppConfig.from_dict(legacy)
    assert cfg.accent_color == "#AF485B"
    assert cfg.theme_palette_version == 2

    custom = {"theme_mode": "dark", "accent_color": "#3B6EA5", "theme_palette_version": 2}
    cfg2 = AppConfig.from_dict(custom)
    assert cfg2.accent_color == "#3B6EA5"


def test_task_manager_get_task_and_to_dict(tmp_path):
    """Verify TaskManager.get_task(), add_conversion_task alias, and TaskItem.to_dict()."""
    tm = TaskManager(max_workers=2)
    src = FIXTURES_DIR / "test_stereo_440hz.mp3"
    assert src.exists()

    item = tm.add_conversion_task(
        input_file=src,
        output_dir=str(tmp_path),
        mode="mmd_wav",
        target_format="WAV",
    )

    fetched = tm.get_task(item.task_id)
    assert fetched is not None
    assert fetched.task_id == item.task_id

    # Wait for background conversion completion
    deadline = time.time() + 15
    while time.time() < deadline and item.status in (TaskStatus.PENDING, TaskStatus.RUNNING):
        time.sleep(0.1)

    assert item.status == TaskStatus.COMPLETED
    assert Path(item.output_file).exists()

    d = item.to_dict()
    assert d["task_id"] == item.task_id
    assert d["status"] == TaskStatus.COMPLETED.value
    assert d["is_mmd_valid"] is True
    # Ensure JSON serializable
    json.dumps(d, ensure_ascii=False)
    tm.remove_task(item.task_id)


def test_main_window_end_to_end_views_and_sync(qapp, tmp_path):
    """Test MainWindow navigation, empty-state redirect, DownloadView batch toggle, ConverterView table, Settings sync."""
    cfg_mgr = ConfigManager()
    orig_pref_fmt = cfg_mgr.get().preferred_format
    orig_collapsed = cfg_mgr.get().sidebar_collapsed
    win = MainWindow()
    win.show()
    qapp.processEvents()

    try:
        # 1. Empty-state navigation signal from TaskManagerView -> DownloadView
        win.tasks_view.play_audio_requested.emit("__nav_download__")
        assert win.stack.currentIndex() == 1

        win.tasks_view.play_audio_requested.emit("__nav_mmd__")
        assert win.stack.currentIndex() == 0

        # 2. DownloadView format switching across all 6 formats & batch toggle
        win._on_nav_clicked(1)
        win.stack._clear_all_effects()
        qapp.processEvents()
        for idx, fmt in enumerate(["WAV", "MP3", "MP4", "FLAC", "M4A", "MKV"]):
            win.download_view.format_selector.set_format(fmt)
            assert win.download_view.param_stack.currentIndex() == idx
            assert fmt in win.download_view.download_btn.text()

        win.download_view.batch_toggle_btn.setChecked(True)
        qapp.processEvents()
        assert win.download_view.batch_url_edit.isVisible() is True
        assert win.download_view.url_input.isEnabled() is False
        win.download_view.batch_toggle_btn.setChecked(False)
        qapp.processEvents()
        assert win.download_view.batch_url_edit.isVisible() is False

        # 3. SettingsView output_dir sync propagates to DownloadView
        win.settings_view.output_dir_changed.emit(str(tmp_path))
        assert win.download_view.wav_save_input.text() == str(tmp_path)
        assert win.download_view.mp4_save_input.text() == str(tmp_path)

        # 4. ConverterView add files & remove selected rows without crash
        win._on_nav_clicked(2)
        win.stack._clear_all_effects()
        qapp.processEvents()
        sample_mp3 = FIXTURES_DIR / "test_stereo_440hz.mp3"
        sample_vid = FIXTURES_DIR / "test_video_track.mp4"
        win.converter_view._add_paths_to_table([sample_mp3])
        win.converter_view._add_paths_to_table([sample_vid])
        qapp.processEvents()
        assert win.converter_view.table.rowCount() == 2
        assert win.converter_view.table.isVisible() is True
        assert win.converter_view.drop_zone.isVisible() is False

        win.converter_view._clear_list()
        qapp.processEvents()
        assert win.converter_view.table.rowCount() == 0
        assert win.converter_view.drop_zone.isVisible() is True

        # 5. Rapid animated stack switching leaves no stale opacity effect
        for idx in (1, 2, 3, 4, 0, 2):
            win._on_nav_clicked(idx)
        win.stack._clear_all_effects()
        for i in range(win.stack.count()):
            assert win.stack.widget(i).graphicsEffect() is None

        # 6. Collapsed sidebar toggle works symmetrically
        start_collapsed = win.is_sidebar_collapsed
        win._toggle_sidebar()
        assert win.is_sidebar_collapsed != start_collapsed
        win._toggle_sidebar()
        assert win.is_sidebar_collapsed == start_collapsed
    finally:
        win.close()
        cfg = cfg_mgr.get()
        cfg.preferred_format = orig_pref_fmt
        cfg.sidebar_collapsed = orig_collapsed
        cfg_mgr.save(cfg)


def test_minimum_size_layout_no_clipping_and_fast_theme_switch(qapp):
    """Verify zero button/combo clipping at 980x680, zero horizontal overflow, and fast theme switching."""
    from PySide6.QtGui import QFontMetrics
    from PySide6.QtWidgets import QComboBox, QPushButton, QScrollArea, QStyle, QStyleOptionComboBox

    tm = ThemeManager()
    orig_mode = tm.theme_mode
    orig_accent = tm.accent_color
    cfg_mgr = ConfigManager()
    orig_pref_fmt = cfg_mgr.get().preferred_format

    win = MainWindow()
    try:
        win.resize(980, 680)
        win.show()
        qapp.processEvents()

        # Theme switch must be fast (no synchronous ffmpeg/GPU probe subprocesses on theme change)
        t0 = time.perf_counter()
        tm.set_theme_mode("dark")
        qapp.processEvents()
        tm.set_theme_mode("light")
        qapp.processEvents()
        elapsed = time.perf_counter() - t0
        assert elapsed < 0.8, f"Theme toggle too slow ({elapsed:.2f}s) — possible subprocess blocking GUI"

        # Populate ConverterView so all bottom action bar buttons (incl. 移除選取) are visible
        win.converter_view._add_paths_to_table([FIXTURES_DIR / "test_stereo_440hz.mp3"])
        qapp.processEvents()

        # Check all 6 views for button overflow at 980x680
        for idx in range(6):
            win._on_nav_clicked(idx)
            win.stack._clear_all_effects()
            qapp.processEvents()
            view = win.stack.widget(idx)
            for btn in view.findChildren(QPushButton):
                if not btn.isVisible():
                    continue
                p = btn.parentWidget()
                if p:
                    assert btn.geometry().right() <= p.width() + 2, (
                        f"Button '{btn.text()}' overflows parent on view {idx}: "
                        f"right={btn.geometry().right()} > parent.w={p.width()}"
                    )

        # Check SettingsView (index 5) has no horizontal scrollbar at 980x680
        win._on_nav_clicked(5)
        win.stack._clear_all_effects()
        qapp.processEvents()
        sa = win.settings_view.findChild(QScrollArea)
        assert sa is not None
        assert sa.horizontalScrollBar().maximum() == 0, (
            f"SettingsView overflows horizontally at 980x680 (hbar max={sa.horizontalScrollBar().maximum()})"
        )

        # Check QComboBox edit rect fits all items cleanly across MMDWav, Download, Converter, Settings
        def assert_combos_fit(view_label, root):
            for cb in root.findChildren(QComboBox):
                if not cb.isVisible():
                    continue
                opt = QStyleOptionComboBox()
                cb.initStyleOption(opt)
                edit_rect = cb.style().subControlRect(
                    QStyle.ComplexControl.CC_ComboBox, opt, QStyle.SubControl.SC_ComboBoxEditField, cb
                )
                avail = edit_rect.width()
                f = cb.font()
                f.setPixelSize(13)
                fm = QFontMetrics(f)
                for i in range(cb.count()):
                    txt = cb.itemText(i)
                    tw = fm.horizontalAdvance(txt)
                    assert tw <= avail + 2, (
                        f"[{view_label}] Combo item clipped ({tw}px > {avail}px): {txt}"
                    )

        win._on_nav_clicked(0)
        win.stack._clear_all_effects()
        qapp.processEvents()
        assert_combos_fit("MMDWav", win.mmd_view)

        win._on_nav_clicked(1)
        win.stack._clear_all_effects()
        qapp.processEvents()
        for fmt in ["WAV", "MP3", "MP4", "FLAC", "M4A", "MKV"]:
            win.download_view.format_selector.set_format(fmt)
            qapp.processEvents()
            assert_combos_fit(f"Download/{fmt}", win.download_view.param_stack.currentWidget())

        win._on_nav_clicked(2)
        win.stack._clear_all_effects()
        qapp.processEvents()
        assert_combos_fit("Converter", win.converter_view)

        win._on_nav_clicked(3)
        win.stack._clear_all_effects()
        qapp.processEvents()
        assert_combos_fit("Compressor", win.compressor_view)

        win._on_nav_clicked(5)
        win.stack._clear_all_effects()
        qapp.processEvents()
        assert_combos_fit("Settings", win.settings_view)
    finally:
        win.close()
        tm.set_theme_mode(orig_mode)
        tm.set_accent_color(orig_accent)
        cfg = cfg_mgr.get()
        cfg.preferred_format = orig_pref_fmt
        cfg_mgr.save(cfg)


def test_ffmpeg_gpu_video_and_extended_audio_conversion(tmp_path):
    """Verify GPU-accelerated MP4/MKV codecs, audio_codec options, and 24-bit WAV via TaskManager."""
    engine = FFmpegEngine()
    ok, _ = engine.is_available()
    assert ok

    # Video conversion: H.264, HEVC, and stream copy + MKV FLAC audio
    src_vid = FIXTURES_DIR / "test_video_track.mp4"
    out_mp4 = tmp_path / "gpu_out_h264.mp4"
    res_vid = engine.convert_media(src_vid, out_mp4, target_format="MP4", video_codec="h264", audio_codec="aac", quality="320k")
    assert res_vid.exists() and res_vid.stat().st_size > 0
    info = engine.probe_media(res_vid)
    assert info.has_video is True
    assert info.video_stream.codec_name == "h264"

    out_hevc = tmp_path / "gpu_out_hevc.mp4"
    engine.convert_media(src_vid, out_hevc, target_format="MP4", video_codec="hevc", audio_codec="aac", quality="192k")
    hevc_info = engine.probe_media(out_hevc)
    assert hevc_info.has_video is True
    assert hevc_info.video_stream.codec_name == "hevc"

    out_copy = tmp_path / "out_copy.mp4"
    engine.convert_media(src_vid, out_copy, target_format="MP4", video_codec="copy", audio_codec="copy")
    copy_info = engine.probe_media(out_copy)
    assert copy_info.has_video is True

    out_mkv_flac = tmp_path / "out_mkv_flac.mkv"
    engine.convert_media(src_vid, out_mkv_flac, target_format="MKV", video_codec="copy", audio_codec="flac")
    mkv_info = engine.probe_media(out_mkv_flac)
    assert mkv_info.has_video is True
    assert mkv_info.audio_stream.codec_name == "flac"

    # Extended audio: 24-bit WAV via TaskManager (mode="audio", NOT forced into 16-bit MMD WAV)
    src_mp3 = FIXTURES_DIR / "test_stereo_440hz.mp3"
    tm = TaskManager(max_workers=2)
    item = tm.add_convert_task(
        input_file=src_mp3,
        output_dir=str(tmp_path),
        mode="audio",
        target_format="WAV",
        sample_rate=48000,
        channels=2,
        bit_depth=24,
    )
    deadline = time.time() + 15
    while time.time() < deadline and item.status in (TaskStatus.PENDING, TaskStatus.RUNNING):
        time.sleep(0.1)
    assert item.status == TaskStatus.COMPLETED
    wav_info = engine.probe_media(Path(item.output_file))
    assert wav_info.audio_stream.codec_name == "pcm_s24le"
    assert wav_info.audio_stream.sample_rate == 48000
    tm.remove_task(item.task_id)

    out_flac = tmp_path / "out.flac"
    engine.convert_media(src_mp3, out_flac, target_format="FLAC", flac_level=5, sample_rate=44100)
    flac_info = engine.probe_media(out_flac)
    assert flac_info.audio_stream.codec_name == "flac"

    out_m4a = tmp_path / "out.m4a"
    engine.convert_media(src_mp3, out_m4a, target_format="M4A", quality="256k")
    m4a_info = engine.probe_media(out_m4a)
    assert m4a_info.audio_stream.codec_name == "aac"


def test_downloader_engine_honors_video_and_audio_codecs(tmp_path):
    """Verify DownloaderEngine honors explicit video_codec (HEVC GPU) and audio_codec (FLAC on MKV)."""
    from core.downloader_engine import DownloaderEngine

    engine = FFmpegEngine()
    downloader = DownloaderEngine(engine)
    src_vid = (FIXTURES_DIR / "test_video_track.mp4").resolve()
    file_uri = src_vid.as_uri()

    # Request MP4 HEVC + AAC 320k
    out_hevc, _ = downloader.download(
        url=file_uri,
        output_dir=tmp_path,
        mode="video",
        target_format="MP4",
        video_codec="hevc",
        audio_codec="aac",
        audio_quality="320k",
        custom_filename="hevc_gpu_test",
    )
    assert out_hevc.exists()
    hevc_info = engine.probe_media(out_hevc)
    assert hevc_info.has_video is True
    assert hevc_info.video_stream.codec_name == "hevc"
    assert hevc_info.audio_stream.codec_name == "aac"

    # Request MKV copy video + FLAC audio
    out_mkv, _ = downloader.download(
        url=file_uri,
        output_dir=tmp_path,
        mode="video",
        target_format="MKV",
        video_codec="copy",
        audio_codec="flac",
        custom_filename="mkv_flac_test",
    )
    assert out_mkv.exists()
    mkv_info = engine.probe_media(out_mkv)
    assert mkv_info.has_video is True
    assert mkv_info.audio_stream.codec_name == "flac"


def test_pytest_config_isolation_preserves_user_appdata():
    """Verify pytest isolates ConfigManager and TaskManager away from the user's real APPDATA."""
    cfg_path = ConfigManager().config_path.resolve()
    hist_path = TaskManager().history_file.resolve()
    real_appdata = (Path.home() / "AppData" / "Roaming" / "MMD_Audio_Downloader").resolve()

    assert cfg_path.parent != real_appdata, f"ConfigManager wrote to real AppData: {cfg_path}"
    assert hist_path.parent != real_appdata, f"TaskManager wrote to real AppData: {hist_path}"


def test_mmd_wav_above_the_fold_at_1280x760(qapp):
    """Verify full AudioPlayerWidget controls fit cleanly above the fold on 1280x760."""
    from PySide6.QtWidgets import QScrollArea

    win = MainWindow()
    try:
        win.resize(1280, 760)
        win.show()
        win._on_nav_clicked(0)
        win.stack._clear_all_effects()
        qapp.processEvents()

        sa = win.mmd_view.findChild(QScrollArea)
        assert sa is not None
        vp_h = sa.viewport().height()
        pw = win.mmd_view.player_widget
        assert sa.verticalScrollBar().maximum() == 0, (
            f"MMDWavView should fit above the fold at 1280x760 (vscroll max={sa.verticalScrollBar().maximum()})"
        )
        assert pw.geometry().bottom() <= vp_h, (
            f"AudioPlayerWidget clipped at 1280x760: bottom={pw.geometry().bottom()} > viewport={vp_h}"
        )
        assert pw.y() + pw.play_btn.geometry().bottom() <= vp_h
        assert pw.y() + pw.vol_slider.geometry().bottom() <= vp_h
    finally:
        win.close()


def test_download_view_m4a_container_and_mp3_encoder_wiring(qapp, tmp_path):
    """Verify m4a_cont_combo (M4A vs MP4 Audio) and mp3_enc_combo are genuinely wired end-to-end."""
    from core.downloader_engine import DownloaderEngine

    engine = FFmpegEngine()
    downloader = DownloaderEngine(engine)
    src_vid = (FIXTURES_DIR / "test_video_track.mp4").resolve()
    file_uri = src_vid.as_uri()

    # 1. Verify DownloaderEngine outputs distinct M4A (.m4a, major_brand=M4A) vs MP4 Audio (.mp4, audio-only, major_brand=isom)
    out_m4a, _ = downloader.download(
        url=file_uri,
        output_dir=tmp_path,
        mode="audio",
        target_format="M4A",
        audio_quality="256k",
        audio_codec="m4a",
        channels=2,
        custom_filename="apple_container_test",
    )
    assert out_m4a.exists() and out_m4a.suffix == ".m4a"
    info_m4a = engine.probe_media(out_m4a)
    assert info_m4a.has_video is False
    assert info_m4a.has_audio is True
    assert info_m4a.audio_stream.codec_name == "aac"
    assert info_m4a.tags.get("major_brand", "").strip() == "M4A"

    out_mp4_audio, _ = downloader.download(
        url=file_uri,
        output_dir=tmp_path,
        mode="audio",
        target_format="M4A",
        audio_quality="256k",
        audio_codec="mp4_audio",
        channels=1,
        custom_filename="mp4_audio_container_test",
    )
    assert out_mp4_audio.exists() and out_mp4_audio.suffix == ".mp4"
    info_mp4a = engine.probe_media(out_mp4_audio)
    assert info_mp4a.has_video is False, "MP4 Audio must strip video stream"
    assert info_mp4a.has_audio is True
    assert info_mp4a.audio_stream.codec_name == "aac"
    assert info_mp4a.audio_stream.channels == 1
    assert info_mp4a.tags.get("major_brand", "").strip() == "isom"

    # 2. Verify MP3 explicit stereo vs joint_stereo produce distinct MP3 channel mode header bits
    def _count_mp3_channel_modes(mp3_path: Path):
        raw = mp3_path.read_bytes()
        counts = {0: 0, 1: 0, 2: 0, 3: 0}
        i = 0
        while i < len(raw) - 4:
            if raw[i] == 0xFF and (raw[i + 1] & 0xE0) == 0xE0 and (raw[i + 1] & 0x06) == 0x02:
                counts[(raw[i + 3] >> 6) & 0x03] += 1
                i += 100
            else:
                i += 1
        return counts

    out_mp3_st = tmp_path / "mp3_stereo.mp3"
    engine.convert_media(FIXTURES_DIR / "test_stereo_440hz.mp3", out_mp3_st, target_format="MP3", quality="192k", audio_codec="stereo", channels=2)
    assert out_mp3_st.exists() and engine.probe_media(out_mp3_st).audio_stream.codec_name == "mp3"
    st_modes = _count_mp3_channel_modes(out_mp3_st)
    assert st_modes[0] > st_modes[1], f"Expected Stereo(00) frames to dominate, got {st_modes}"

    out_mp3_js = tmp_path / "mp3_joint.mp3"
    engine.convert_media(FIXTURES_DIR / "test_stereo_440hz.mp3", out_mp3_js, target_format="MP3", quality="192k", audio_codec="joint_stereo", channels=2)
    assert out_mp3_js.exists() and engine.probe_media(out_mp3_js).audio_stream.codec_name == "mp3"
    js_modes = _count_mp3_channel_modes(out_mp3_js)
    assert js_modes[1] > js_modes[0], f"Expected JointStereo(01) frames to dominate, got {js_modes}"

    # 3. Verify DownloadView UI passes m4a_cont_combo & mp3_enc_combo selections to TaskManager
    win = MainWindow()
    try:
        captured = []
        orig_add = win.task_manager.add_download_task

        def fake_add(**kwargs):
            captured.append(kwargs)
            return None

        win.task_manager.add_download_task = fake_add
        try:
            win.download_view.format_selector.set_format("M4A")
            win.download_view.m4a_cont_combo.setCurrentIndex(1)  # "MP4 Audio"
            win.download_view.url_input.setText(file_uri)
            win.download_view._start_download()

            win.download_view.m4a_cont_combo.setCurrentIndex(0)  # "M4A (Apple 標準容器)"
            win.download_view.url_input.setText(file_uri)
            win.download_view._start_download()

            win.download_view.format_selector.set_format("MP3")
            win.download_view.mp3_enc_combo.setCurrentIndex(0)  # "LAME MP3 (立體聲)"
            win.download_view.url_input.setText(file_uri)
            win.download_view._start_download()

            win.download_view.mp3_enc_combo.setCurrentIndex(1)  # "LAME (Joint Stereo)"
            win.download_view.url_input.setText(file_uri)
            win.download_view._start_download()
        finally:
            win.task_manager.add_download_task = orig_add

        assert len(captured) == 4
        assert captured[0]["target_format"] == "M4A" and captured[0]["audio_codec"] == "mp4_audio"
        assert captured[1]["target_format"] == "M4A" and captured[1]["audio_codec"] == "m4a"
        assert captured[2]["target_format"] == "MP3" and captured[2]["audio_codec"] == "stereo"
        assert captured[3]["target_format"] == "MP3" and captured[3]["audio_codec"] == "joint_stereo"
    finally:
        win.close()


def test_toast_manager_survives_deleted_previous_toast(qapp):
    """Regression test: showing a second toast after an earlier WA_DeleteOnClose toast was deleted must not crash."""
    from PySide6.QtWidgets import QWidget
    from ui.components.toast import ToastManager, ToastType

    host = QWidget()
    host.resize(800, 600)
    host.show()
    try:
        t1 = ToastManager.show_toast(host, title="First", message="Auto-deleted", toast_type=ToastType.INFO, duration_ms=0)
        t1.close()
        qapp.processEvents()
        # Second toast must prune deleted C++ object without raising RuntimeError
        t2 = ToastManager.show_toast(host, title="Second", message="Still works", toast_type=ToastType.SUCCESS, duration_ms=0)
        assert t2.isVisible() is True
        t2.close()
        qapp.processEvents()
    finally:
        host.close()


def test_empty_state_description_not_vertically_clipped(qapp):
    """Regression test: TaskManagerView EmptyStateWidget description must not clip vertically."""
    win = MainWindow()
    try:
        for w, h in ((1280, 760), (980, 680)):
            win.resize(w, h)
            win.show()
            win._on_nav_clicked(4)
            win.stack._clear_all_effects()
            qapp.processEvents()

            es = win.tasks_view.empty_state
            if es.isVisible() and es.desc_lbl is not None:
                needed_h = es.desc_lbl.heightForWidth(es.desc_lbl.width())
                assert es.desc_lbl.height() >= needed_h, (
                    f"EmptyState desc_lbl vertically clipped at {w}x{h}: "
                    f"height={es.desc_lbl.height()} < heightForWidth={needed_h}"
                )
    finally:
        win.close()


def test_gpu_fallback_preserves_requested_hevc_codec(tmp_path):
    """Regression test: GPU encoder failure for HEVC must fall back to libx265 (HEVC), not silently downgrade to H.264."""
    from core.ffmpeg_engine import GPUInfo

    engine = FFmpegEngine()
    # Simulate a GPU whose HEVC hardware encoder fails
    engine._cached_gpu_info = GPUInfo(
        has_gpu=True,
        backend="nvenc",
        name="Simulated GPU without HEVC",
        h264_encoder="h264_nvenc",
        hevc_encoder="nonexistent_hevc_hw_encoder",
        av1_encoder="nonexistent_av1_hw_encoder",
        extra_flags=["-preset", "p4"],
        hwaccel_flags=["-hwaccel", "cuda"],
    )

    src_vid = FIXTURES_DIR / "test_video_track.mp4"
    out_hevc = tmp_path / "fallback_hevc.mp4"
    engine.convert_media(src_vid, out_hevc, target_format="MP4", video_codec="hevc", audio_codec="aac", quality="192k")
    info = engine.probe_media(out_hevc)
    assert info.has_video is True
    assert info.video_stream.codec_name == "hevc", f"Expected fallback to preserve HEVC, got {info.video_stream.codec_name}"


def test_wav_verification_message_taskcard_mp4_audio_and_dir_sync(qapp, tmp_path):
    """Verify dynamic WAV verification text, TaskCard MP4 Audio badge, and bidirectional dir sync."""
    from core.task_manager import TaskItem, TaskType
    from ui.components.task_card import TaskCard

    engine = FFmpegEngine()
    out_wav = tmp_path / "mono_48k.wav"
    ver = engine.convert_to_mmd_wav(FIXTURES_DIR / "test_stereo_440hz.mp3", out_wav, sample_rate=48000, channels=1)
    assert ver.is_valid is True
    assert "48.0 kHz" in ver.message and "Mono" in ver.message

    mp4_audio_task = TaskItem(
        task_id="mp4-audio-card-test",
        task_type=TaskType.DOWNLOAD,
        title="Test Track",
        source="https://example.com/audio",
        target_format="M4A",
        mode="audio",
        audio_codec="mp4_audio",
        audio_quality="256k",
        output_dir=str(tmp_path),
        output_file=str(tmp_path / "Test Track.mp4"),
        status=TaskStatus.COMPLETED,
        progress=100.0,
    )
    card = TaskCard(mp4_audio_task)
    assert card.mode_badge.text() == "MP4 Audio"
    card.close()

    win = MainWindow()
    try:
        win.download_view.output_dir_changed.emit(str(tmp_path))
        assert win.settings_view.out_dir_input.text() == str(tmp_path)

        win.download_view._update_task_ui(
            TaskItem(
                task_id="wav-sub-test",
                task_type=TaskType.DOWNLOAD,
                title="Test WAV",
                source="https://example.com/wav",
                target_format="WAV",
                mode="audio",
                sample_rate=48000,
                channels=1,
                bit_depth=24,
            )
        )
        assert "24-bit" in win.download_view.active_sub_lbl.text()
        assert "48.0 kHz" in win.download_view.active_sub_lbl.text()
        assert "Mono" in win.download_view.active_sub_lbl.text()
    finally:
        win.close()
