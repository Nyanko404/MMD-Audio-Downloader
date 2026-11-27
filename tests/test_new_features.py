"""
Comprehensive Test Suite for New Features:
1. 4-Language i18n System (zh_TW, zh_CN, en, ja) — dictionary parity, live switching, persistence, layout fit
2. 12-Format 4x3 Grid & Dynamic Output Parameters in DownloadView and ConverterView
3. Real FFmpeg Conversion for all new formats (AVI [MMD UtVideo/RGB24 + odd-res even-fix + CFR + companion .wav],
   MOV [H.264 / ProRes 422 / ProRes 4444], WEBM [VP9 / AV1 / Copy], GIF [2-pass palette], OGG [Opus/Vorbis], AAC [ADTS/Copy])
4. Audio-Only -> Video/GIF Foolproof Guard (Engine + UI)
5. 04 / MEDIA COMPRESSOR — ffprobe inspection, Smart Slider & Presets, 2-Pass Target Size, Custom CRF/ABR/CBR,
   Real-Time Size Estimation Engine, and real FFmpeg compression execution
"""

import json
import math
import subprocess
import sys
import time
from pathlib import Path
import pytest
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QPushButton,
    QStyle,
    QStyleOptionButton,
    QStyleOptionComboBox,
)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.compressor_engine import (
    CompressionSpec,
    calculate_target_size_bitrates,
    estimate_output_size,
    smart_slider_to_spec,
)
from core.config import ConfigManager
from core.ffmpeg_engine import FFmpegEngine, MediaInfo, StreamInfo
from core.i18n import I18nManager, SUPPORTED_LANGUAGES, TRANSLATIONS, tr
from core.task_manager import TaskStatus, TaskType
from ui.components.format_card_selector import ALL_FORMAT_KEYS
from ui.components.task_card import TaskCard
from ui.main_window import MainWindow


FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def test_i18n_dictionary_parity_and_persistence(qapp):
    """Verify 100% key parity across zh_TW, zh_CN, en, ja and persistent storage."""
    base_keys = set(TRANSLATIONS["zh_TW"].keys())
    assert len(base_keys) > 150

    for code, _label in SUPPORTED_LANGUAGES:
        assert code in TRANSLATIONS, f"Missing locale {code}"
        locale_keys = set(TRANSLATIONS[code].keys())
        missing = base_keys - locale_keys
        extra = locale_keys - base_keys
        assert not missing, f"Locale {code} missing keys: {sorted(missing)}"
        assert not extra, f"Locale {code} has extra keys: {sorted(extra)}"
        for k, v in TRANSLATIONS[code].items():
            assert isinstance(v, str) and v.strip(), f"Empty translation for {code}.{k}"

    i18n = I18nManager()
    orig_lang = i18n.get_language()
    try:
        for code in ("en", "ja", "zh_CN", "zh_TW"):
            i18n.set_language(code)
            assert i18n.get_language() == code
            assert ConfigManager().get().language == code
            # Verify persisted on disk
            saved = json.loads(ConfigManager().config_path.read_text(encoding="utf-8"))
            assert saved["language"] == code
    finally:
        i18n.set_language(orig_lang)


def test_i18n_live_switching_and_zero_clipping_all_4_languages(qapp):
    """Verify instant UI switching across all 4 languages with zero button/combo clipping at 980x680."""
    i18n = I18nManager()
    orig_lang = i18n.get_language()
    win = MainWindow()
    try:
        win.resize(980, 680)
        win.show()
        qapp.processEvents()

        # Verify top-bar language combo has all 4 languages
        assert win.lang_combo.count() == 4
        assert [win.lang_combo.itemData(i) for i in range(4)] == ["zh_TW", "zh_CN", "en", "ja"]

        # Verify live switching via top-bar dropdown updates all views & synced settings combo
        for code, expected_nav0, expected_comp_nav in [
            ("en", "MMD WAV Studio", "Compressor"),
            ("ja", "MMD WAV 作成", "ファイル圧縮"),
            ("zh_CN", "MMD WAV 专区", "压缩文件"),
            ("zh_TW", "MMD WAV 專區", "壓縮檔案"),
        ]:
            idx = win.lang_combo.findData(code)
            win.lang_combo.setCurrentIndex(idx)
            qapp.processEvents()
            assert expected_nav0 in win.nav_buttons[0].text()
            assert expected_comp_nav in win.nav_buttons[3].text()
            assert win.settings_view.lang_combo.currentData() == code
            assert win.download_view.format_selector.cards["AVI"].tag_label.text() == TRANSLATIONS[code]["fmt.AVI.tag"]
            assert win.compressor_view.hero_banner.title_label.text() == TRANSLATIONS[code]["comp.title"]
            # Ensure HeroBannerWidget.set_desc leaves no orphaned ghost QLabels after live language switch
            from PySide6.QtWidgets import QLabel as _QLabel
            hb = win.compressor_view.hero_banner
            assert len(hb.findChildren(_QLabel)) == 3 + len(hb.desc_labels)

            # Check header & all 6 views for QComboBox clipping at 980x680
            def assert_combos_fit(scope_label, root):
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
                        assert tw <= avail + 3, (
                            f"[{code}/{scope_label}] Combo clipped ({tw}px > {avail}px): '{txt}'"
                        )

            assert_combos_fit("Header", win.header_bar)
            # Check all 12 format option pages in DownloadView
            win._on_nav_clicked(1)
            win.stack._clear_all_effects()
            qapp.processEvents()
            for fmt in ALL_FORMAT_KEYS:
                win.download_view.format_selector.set_format(fmt)
                qapp.processEvents()
                assert_combos_fit(f"Download/{fmt}", win.download_view.param_stack.currentWidget())

            # Check CompressorView both tabs
            win._on_nav_clicked(3)
            win.stack._clear_all_effects()
            win.compressor_view.mode_tabs.setCurrentIndex(1)
            qapp.processEvents()
            assert_combos_fit("Compressor/Custom", win.compressor_view)
            win.compressor_view.mode_tabs.setCurrentIndex(0)
            qapp.processEvents()

            # Check SettingsView
            win._on_nav_clicked(5)
            win.stack._clear_all_effects()
            qapp.processEvents()
            assert_combos_fit("Settings", win.settings_view)
    finally:
        win.close()
        i18n.set_language(orig_lang)


def test_zero_button_label_and_card_clipping_all_4_languages(qapp):
    """Verify zero clipping on buttons, field_labels, and FormatCards at 980x680 across all 4 languages."""
    from PySide6.QtWidgets import QLabel
    i18n = I18nManager()
    orig_lang = i18n.get_language()
    win = MainWindow()
    try:
        win.resize(980, 680)
        win.show()
        qapp.processEvents()

        for lang in ("zh_TW", "zh_CN", "en", "ja"):
            i18n.set_language(lang)
            qapp.processEvents()

            # Check sidebar navigation buttons (expanded, checked/bold state) and collapse button
            assert not win.is_sidebar_collapsed
            for nav_idx, nav_btn in enumerate(win.nav_buttons):
                win._on_nav_clicked(nav_idx)
                win.stack._clear_all_effects()
                qapp.processEvents()
                opt = QStyleOptionButton()
                nav_btn.initStyleOption(opt)
                contents = nav_btn.style().subElementRect(
                    QStyle.SubElement.SE_PushButtonContents, opt, nav_btn
                )
                fm = QFontMetrics(nav_btn.font())
                tw = fm.horizontalAdvance(nav_btn.text())
                icon_w = (nav_btn.iconSize().width() + 4) if not nav_btn.icon().isNull() else 0
                assert tw + icon_w <= contents.width(), (
                    f"[{lang}/sidebar/nav{nav_idx}] Nav button clipped: "
                    f"'{nav_btn.text()}' needs {tw + icon_w}px > contents {contents.width()}px"
                )

            opt_col = QStyleOptionButton()
            win.collapse_btn.initStyleOption(opt_col)
            col_contents = win.collapse_btn.style().subElementRect(
                QStyle.SubElement.SE_PushButtonContents, opt_col, win.collapse_btn
            )
            col_fm = QFontMetrics(win.collapse_btn.font())
            col_need = col_fm.horizontalAdvance(win.collapse_btn.text()) + win.collapse_btn.iconSize().width() + 4
            assert col_need <= col_contents.width(), (
                f"[{lang}/sidebar/collapse] Collapse button clipped: {col_need}px > {col_contents.width()}px"
            )

            # Check top header bar fits cleanly at 980px width across all theme modes
            orig_theme = win.theme_mgr.theme_mode
            try:
                for tm_mode in ("light", "dark", "system"):
                    win.theme_mgr.set_theme_mode(tm_mode)
                    qapp.processEvents()
                    assert win.header_bar.sizeHint().width() <= win.header_bar.width(), (
                        f"[{lang}/header/{tm_mode}] Header bar overflow: "
                        f"sizeHint={win.header_bar.sizeHint().width()}px > w={win.header_bar.width()}px"
                    )
                    for hbtn in (win.quick_theme_btn, win.quick_settings_btn):
                        assert hbtn.width() >= hbtn.sizeHint().width(), (
                            f"[{lang}/header/{tm_mode}] Header button '{hbtn.text()}' squeezed: "
                            f"w={hbtn.width()}px < sizeHint={hbtn.sizeHint().width()}px"
                        )
            finally:
                win.theme_mgr.set_theme_mode(orig_theme)
                qapp.processEvents()

            for idx in range(6):
                win._on_nav_clicked(idx)
                win.stack._clear_all_effects()
                qapp.processEvents()
                page = win.stack.widget(idx)
                for btn in page.findChildren(QPushButton):
                    if not btn.isVisible() or not btn.text().strip():
                        continue
                    fm = QFontMetrics(btn.font())
                    tw = fm.horizontalAdvance(btn.text())
                    icon_w = (btn.iconSize().width() + 6) if not btn.icon().isNull() else 0
                    assert tw + icon_w + 10 <= btn.width(), (
                        f"[{lang}/view{idx}] Button clipped: '{btn.text()}' needs {tw+icon_w+10}px > w={btn.width()}px"
                    )
                for lbl in page.findChildren(QLabel):
                    if not lbl.isVisible() or lbl.property("class") != "field_label":
                        continue
                    fm = QFontMetrics(lbl.font())
                    tw = fm.horizontalAdvance(lbl.text())
                    assert tw <= lbl.width() + 2, (
                        f"[{lang}/view{idx}] field_label clipped: '{lbl.text()}' {tw}px > w={lbl.width()}px"
                    )

            # Check all 12 FormatOptionsPanel pages
            win._on_nav_clicked(1)
            win.stack._clear_all_effects()
            for fmt in ALL_FORMAT_KEYS:
                win.download_view.format_selector.set_format(fmt)
                qapp.processEvents()
                page = win.download_view.param_stack.currentWidget()
                for lbl in page.findChildren(QLabel):
                    if not lbl.isVisible() or lbl.property("class") != "field_label":
                        continue
                    fm = QFontMetrics(lbl.font())
                    tw = fm.horizontalAdvance(lbl.text())
                    assert tw <= lbl.width() + 2, (
                        f"[{lang}/FormatOpt/{fmt}] field_label clipped: '{lbl.text()}' {tw}px > w={lbl.width()}px"
                    )

            # Check CompressorView Custom tab field_labels
            win._on_nav_clicked(3)
            win.stack._clear_all_effects()
            win.compressor_view.mode_tabs.setCurrentIndex(1)
            qapp.processEvents()
            for lbl in win.compressor_view.findChildren(QLabel):
                if not lbl.isVisible() or lbl.property("class") != "field_label":
                    continue
                fm = QFontMetrics(lbl.font())
                tw = fm.horizontalAdvance(lbl.text())
                assert tw <= lbl.width() + 2, (
                    f"[{lang}/CompCustom] field_label clipped: '{lbl.text()}' {tw}px > w={lbl.width()}px"
                )
            win.compressor_view.mode_tabs.setCurrentIndex(0)
            qapp.processEvents()
    finally:
        win.close()
        i18n.set_language(orig_lang)


def test_12_format_4x3_grid_avi_badge_and_prores4444_converter_only(qapp):
    """Verify 4x3 12-card grid on Downloader & Converter, AVI red MMD badge, ProRes 4444 converter-only."""
    win = MainWindow()
    try:
        for view in (win.download_view, win.converter_view):
            sel = view.format_selector
            assert list(sel.cards.keys()) == ALL_FORMAT_KEYS
            assert len(sel.cards) == 12
            grid = sel.layout()
            # Verify 4 columns x 3 rows placement
            for idx, key in enumerate(ALL_FORMAT_KEYS):
                item = grid.itemAtPosition(idx // 4, idx % 4)
                assert item is not None and item.widget() is sel.cards[key]
            # Verify AVI has red MMD badge
            avi_card = sel.cards["AVI"]
            assert avi_card.mmd_pill is not None
            assert avi_card.mmd_pill.text() == "MMD"
            assert "#C8374A" in avi_card.mmd_pill.styleSheet()

        # Verify MOV ProRes 4444 is ONLY in ConverterView, NOT in DownloadView
        dl_mov_codecs = [
            win.download_view.options_panel.mov_vcodec_combo.itemData(i)
            for i in range(win.download_view.options_panel.mov_vcodec_combo.count())
        ]
        conv_mov_codecs = [
            win.converter_view.options_panel.mov_vcodec_combo.itemData(i)
            for i in range(win.converter_view.options_panel.mov_vcodec_combo.count())
        ]
        assert "prores_422" in dl_mov_codecs
        assert "prores_4444" not in dl_mov_codecs
        assert "prores_422" in conv_mov_codecs
        assert "prores_4444" in conv_mov_codecs

        # Verify AVI defaults: UtVideo, 30 fps CFR, -an (none)
        avi_opts = win.converter_view.options_panel.get_options("AVI")
        assert avi_opts["video_codec"] == "utvideo"
        assert avi_opts["fps"] == 30.0
        assert avi_opts["audio_codec"] == "none"

        # Verify FLAC exposes Level 0..8 with default Level 5
        flac_cb = win.converter_view.options_panel.flac_level_combo
        assert [flac_cb.itemData(i) for i in range(flac_cb.count())] == list(range(9))
        assert flac_cb.currentData() == 5

        # Verify sidebar numbering/eyebrows: 04 Compressor, 05 Tasks, 06 Settings
        assert "04" in win.compressor_view.hero_banner.eyebrow_label.text()
        assert "05" in win.tasks_view.hero_banner.eyebrow_label.text()
        assert "06" in win.settings_view.hero_banner.eyebrow_label.text()
    finally:
        win.close()


def test_all_new_formats_real_ffmpeg_conversion(tmp_path):
    """Run real FFmpeg conversions for AVI[MMD], MOV[ProRes], WEBM, GIF, OGG, AAC and verify with ffprobe."""
    engine = FFmpegEngine()
    src_vid = FIXTURES_DIR / "test_video_track.mp4"
    src_mp3 = FIXTURES_DIR / "test_stereo_440hz.mp3"

    # 0. Create an odd-resolution test video (321x241) to verify AVI even-resolution enforcement!
    odd_vid = tmp_path / "odd_res.mp4"
    subprocess.run(
        [
            engine.ffmpeg_path, "-y",
            "-f", "lavfi", "-i", "testsrc=size=321x241:rate=25:duration=1",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
            "-c:v", "libx264", "-pix_fmt", "yuv444p", "-c:a", "aac",
            str(odd_vid),
        ],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )

    # 1. AVI [MMD] UtVideo + forced even resolution + 30fps CFR + -an + companion MMD .wav
    out_avi_ut = tmp_path / "mmd_utvideo.avi"
    engine.convert_media(
        odd_vid, out_avi_ut,
        target_format="AVI", video_codec="utvideo", audio_codec="none",
        fps=30.0, export_mmd_wav=True,
    )
    assert out_avi_ut.exists()
    avi_info = engine.probe_media(out_avi_ut)
    assert avi_info.has_video is True
    assert avi_info.has_audio is False, "AVI MMD default must strip audio (-an)"
    assert avi_info.video_stream.codec_name == "utvideo"
    assert avi_info.video_stream.width % 2 == 0 and avi_info.video_stream.height % 2 == 0
    assert avi_info.video_stream.width == 320 and avi_info.video_stream.height == 240
    assert abs(avi_info.video_stream.fps - 30.0) < 0.1

    companion_wav = out_avi_ut.with_suffix(".wav")
    assert companion_wav.exists(), "Companion MMD .wav was not exported"
    ver = engine.verify_mmd_wav(companion_wav)
    assert ver.is_valid is True

    # 2. AVI [MMD] Raw RGB24
    out_avi_raw = tmp_path / "mmd_raw.avi"
    engine.convert_media(
        src_vid, out_avi_raw,
        target_format="AVI", video_codec="rawvideo", audio_codec="none", fps=30.0,
    )
    raw_info = engine.probe_media(out_avi_raw)
    assert raw_info.video_stream.codec_name == "rawvideo"
    assert raw_info.has_audio is False

    # 3. MOV: Apple ProRes 422 and ProRes 4444
    out_mov_422 = tmp_path / "prores422.mov"
    engine.convert_media(src_vid, out_mov_422, target_format="MOV", video_codec="prores_422", audio_codec="aac")
    mov_422_info = engine.probe_media(out_mov_422)
    assert mov_422_info.video_stream.codec_name == "prores"

    out_mov_4444 = tmp_path / "prores4444.mov"
    engine.convert_media(src_vid, out_mov_4444, target_format="MOV", video_codec="prores_4444", audio_codec="pcm")
    mov_4444_info = engine.probe_media(out_mov_4444)
    assert mov_4444_info.video_stream.codec_name == "prores"
    assert mov_4444_info.audio_stream.codec_name == "pcm_s16le"

    # 4. WEBM: VP9 + Opus
    out_webm = tmp_path / "out_vp9.webm"
    engine.convert_media(src_vid, out_webm, target_format="WEBM", video_codec="vp9", audio_codec="opus", crf=26)
    webm_info = engine.probe_media(out_webm)
    assert webm_info.video_stream.codec_name == "vp9"
    assert webm_info.audio_stream.codec_name == "opus"

    # 5. GIF: 2-pass palette (64 colors, 480px width, 15fps)
    out_gif = tmp_path / "anim.gif"
    engine.convert_media(src_vid, out_gif, target_format="GIF", resolution="480", fps=15.0, gif_colors=64)
    gif_info = engine.probe_media(out_gif)
    assert gif_info.has_video is True and gif_info.has_audio is False
    assert gif_info.video_stream.codec_name == "gif"
    assert gif_info.video_stream.width == 480

    # 6. OGG: Opus & Vorbis
    out_ogg_opus = tmp_path / "out_opus.ogg"
    engine.convert_media(src_mp3, out_ogg_opus, target_format="OGG", audio_codec="opus", quality="192k")
    assert engine.probe_media(out_ogg_opus).audio_stream.codec_name == "opus"

    out_ogg_vorbis = tmp_path / "out_vorbis.ogg"
    engine.convert_media(src_mp3, out_ogg_vorbis, target_format="OGG", audio_codec="vorbis", quality="128k")
    assert engine.probe_media(out_ogg_vorbis).audio_stream.codec_name == "vorbis"

    # 7. AAC: ADTS transcode and lossless copy from MP4
    out_aac_copy = tmp_path / "extracted.aac"
    engine.convert_media(src_vid, out_aac_copy, target_format="AAC", audio_codec="copy")
    aac_copy_info = engine.probe_media(out_aac_copy)
    assert aac_copy_info.has_video is False and aac_copy_info.audio_stream.codec_name == "aac"

    out_aac_enc = tmp_path / "encoded.aac"
    engine.convert_media(src_mp3, out_aac_enc, target_format="AAC", audio_codec="aac", quality="256k")
    aac_enc_info = engine.probe_media(out_aac_enc)
    assert aac_enc_info.audio_stream.codec_name == "aac"


def test_audio_only_to_video_gif_foolproof_guard(qapp, tmp_path):
    """Verify pure audio sources cannot be converted to video or GIF in both FFmpegEngine and ConverterView."""
    engine = FFmpegEngine()
    src_mp3 = FIXTURES_DIR / "test_stereo_440hz.mp3"
    src_vid = FIXTURES_DIR / "test_video_track.mp4"

    # 1. Backend FFmpegEngine guard
    for bad_fmt in ("MP4", "MKV", "AVI", "MOV", "WEBM", "GIF"):
        with pytest.raises(ValueError, match="純音訊"):
            engine.convert_media(src_mp3, tmp_path / f"blocked.{bad_fmt.lower()}", target_format=bad_fmt)

    # 2. UI ConverterView guard (warning banner + skipping audio-only in mixed batch)
    win = MainWindow()
    try:
        win.show()
        win._on_nav_clicked(2)
        win.stack._clear_all_effects()
        qapp.processEvents()
        cv = win.converter_view
        cv._add_paths_to_table([src_mp3, src_vid])
        # Inject probed media info directly to avoid race with QThread
        cv.media_infos[str(src_mp3)] = engine.probe_media(src_mp3)
        cv.media_infos[str(src_vid)] = engine.probe_media(src_vid)

        cv.format_selector.set_format("GIF")
        qapp.processEvents()
        assert cv.guard_banner.isVisible() is True

        # Switch back to WAV -> guard banner hides
        cv.format_selector.set_format("WAV")
        qapp.processEvents()
        assert cv.guard_banner.isVisible() is False

        # Mixed batch to GIF should ONLY schedule the video file and mark the mp3 as skipped
        cv.format_selector.set_format("GIF")
        captured = []
        orig_add = win.task_manager.add_convert_task

        def fake_convert(**kwargs):
            captured.append(kwargs)
            from core.task_manager import TaskItem
            return TaskItem(task_id=f"fake-{len(captured)}", task_type=TaskType.CONVERT, title="t", source=str(kwargs["input_file"]))

        win.task_manager.add_convert_task = fake_convert
        try:
            cv._start_batch_conversion()
        finally:
            win.task_manager.add_convert_task = orig_add

        assert len(captured) == 1
        assert Path(captured[0]["input_file"]) == src_vid
        assert cv.table.item(0, 5).text() == tr("conv.guard_skipped")
    finally:
        win.close()


def test_compressor_size_estimation_formulas_and_edge_cases():
    """Verify exact Bitrate/Target Size and CRF/Slider estimation math plus edge cases."""
    sample_info = MediaInfo(
        file_path="demo.mp4",
        format_name="mp4",
        duration=120.0,
        size_bytes=120 * 1024 * 1024,  # 120 MB
        bit_rate=8_000_000,
        has_audio=True,
        has_video=True,
        video_stream=StreamInfo(codec_name="h264", codec_type="video", bit_rate=7_808_000, width=1920, height=1080, fps=60.0),
        audio_stream=StreamInfo(codec_name="aac", codec_type="audio", bit_rate=192_000, sample_rate=48000, channels=2),
    )

    # 1. ABR/CBR exact formula: ((v_kbps + a_kbps) * duration) / 8192 * 1.02
    spec_abr = CompressionSpec(rate_control="abr", video_bitrate_kbps=2000, audio_codec="aac", audio_bitrate_kbps=128)
    est_abr = estimate_output_size(sample_info, spec_abr)
    expected_mb = ((2000 + 128) * 120.0) / 8192.0 * 1.02
    assert math.isclose(est_abr.estimated_bytes / (1024 * 1024), expected_mb, rel_tol=1e-3)
    assert est_abr.is_smaller is True and est_abr.saved_pct > 70.0

    # 2. CRF + HEVC (0.65) + 720p + 30fps formula verification
    spec_crf = CompressionSpec(
        video_codec="hevc", rate_control="crf", crf=29, resolution="720", fps=30.0,
        audio_codec="aac", audio_bitrate_kbps=128,
    )
    est_crf = estimate_output_size(sample_info, spec_crf)
    expected_v = 7808.0 * ((720.0 / 1080.0) ** 2) * (30.0 / 60.0) * 0.65 * (2.0 ** ((23.0 - 29.0) / 6.0))
    assert math.isclose(est_crf.estimated_video_kbps, expected_v, rel_tol=1e-2)
    assert est_crf.is_smaller is True

    # 3. Target Size 2-Pass bitrate back-calculation round-trip
    v_kbps, a_kbps = calculate_target_size_bitrates(25.0, 120.0, has_video=True, has_audio=True, preferred_audio_kbps=128)
    recomputed_mb = ((v_kbps + a_kbps) * 120.0) / 8192.0 * 1.02
    assert abs(recomputed_mb - 25.0) < 0.25

    # 4. Smart presets exact specs
    p_light = smart_slider_to_spec(25, "light")
    assert p_light.crf == 21
    p_social = smart_slider_to_spec(50, "social")
    assert p_social.video_codec == "hevc" and p_social.crf == 25 and p_social.audio_bitrate_kbps == 192
    p_extreme = smart_slider_to_spec(80, "extreme")
    assert p_extreme.resolution == "1080" and p_extreme.fps == 30.0 and p_extreme.crf == 29 and p_extreme.audio_bitrate_kbps == 128

    # 5. Edge case: zero duration does not divide by zero
    zero_info = MediaInfo(duration=0.0, size_bytes=0)
    est_zero = estimate_output_size(zero_info, spec_crf)
    assert est_zero.estimated_bytes == 0 and est_zero.saved_pct == 0.0

    # 6. Edge case: audio-only source
    audio_info = MediaInfo(
        duration=180.0, size_bytes=30 * 1024 * 1024, has_video=False, has_audio=True,
        audio_stream=StreamInfo(codec_name="pcm_s16le", codec_type="audio", bit_rate=1411200),
    )
    est_audio = estimate_output_size(audio_info, smart_slider_to_spec(50, has_video=False))
    assert est_audio.is_smaller is True and est_audio.estimated_video_kbps == 0.0


def test_ffmpeg_compress_media_crf_cbr_and_2pass_target_size(tmp_path):
    """Run real FFmpeg compress_media for Smart CRF, Custom CBR, Target Size 2-Pass, and audio-only."""
    engine = FFmpegEngine()
    src_vid = FIXTURES_DIR / "test_video_track.mp4"
    src_mp3 = FIXTURES_DIR / "test_stereo_440hz.mp3"

    # 1. Smart Slider CRF (HEVC)
    out_crf = tmp_path / "smart_hevc.mp4"
    engine.compress_media(src_vid, out_crf, smart_slider_to_spec(50, "social"))
    assert out_crf.exists() and out_crf.stat().st_size > 0
    assert engine.probe_media(out_crf).video_stream.codec_name == "hevc"

    # 2. Custom CBR
    out_cbr = tmp_path / "custom_cbr.mp4"
    spec_cbr = CompressionSpec(
        container="MP4", video_codec="h264", rate_control="cbr",
        video_bitrate_kbps=400, audio_codec="aac", audio_bitrate_kbps=96,
    )
    engine.compress_media(src_vid, out_cbr, spec_cbr)
    assert out_cbr.exists() and engine.probe_media(out_cbr).video_stream.codec_name == "h264"

    # 3. Target Size 2-Pass (verify completion + zero leftover passlog files)
    out_2pass = tmp_path / "target_2pass.mp4"
    spec_2p = CompressionSpec(
        container="MP4", video_codec="h264", rate_control="target_size",
        target_size_mb=0.3, audio_codec="aac", audio_bitrate_kbps=96, two_pass=True,
    )
    engine.compress_media(src_vid, out_2pass, spec_2p)
    assert out_2pass.exists() and out_2pass.stat().st_size > 0
    assert list(tmp_path.glob(".ffpass_*")) == [], "Temporary 2-pass log files were not cleaned up"

    # 4. Audio-only compression
    out_audio = tmp_path / "compressed_audio.m4a"
    engine.compress_media(src_mp3, out_audio, smart_slider_to_spec(60, has_video=False))
    assert out_audio.exists() and engine.probe_media(out_audio).audio_stream.codec_name == "aac"


def test_compressor_view_ui_and_task_card(qapp, tmp_path):
    """End-to-end test of CompressorView file probing, live estimation, task submission, and TaskCard badge."""
    win = MainWindow()
    try:
        win.show()
        win._on_nav_clicked(3)
        win.stack._clear_all_effects()
        qapp.processEvents()

        cv = win.compressor_view
        src_vid = FIXTURES_DIR / "test_video_track.mp4"
        cv.load_file(src_vid)
        qapp.processEvents()

        assert cv.info_grid_frame.isVisible() is True
        assert "320" in cv._metric_val_labels[2].text()
        assert "→" in cv.est_value_lbl.text()

        # Presets update slider and estimate live
        cv.preset_light_btn.click()
        assert cv.ratio_slider.value() == 25
        cv.preset_extreme_btn.click()
        assert cv.ratio_slider.value() == 80

        # Toggle Target Size mode
        cv.target_size_chk.setChecked(True)
        qapp.processEvents()
        assert cv.ratio_slider.isEnabled() is False
        assert "2-Pass" in cv.target_calc_lbl.text()

        # Switch to Custom tab and toggle ABR
        cv.mode_tabs.setCurrentIndex(1)
        cv.c_rc_combo.setCurrentIndex(1)  # ABR
        qapp.processEvents()
        assert cv.c_br_wrap.isVisible() is True
        assert cv.c_crf_spin.isVisible() is False

        # Submit a real compress task via TaskManager and verify TaskCard renders Compress badge
        cv.mode_tabs.setCurrentIndex(0)
        cv.target_size_chk.setChecked(False)
        spec = cv.build_current_spec()
        task = win.task_manager.add_compress_task(src_vid, str(tmp_path), spec)
        deadline = time.time() + 15
        while time.time() < deadline and task.status in (TaskStatus.PENDING, TaskStatus.RUNNING):
            qapp.processEvents()
            time.sleep(0.1)

        assert task.status == TaskStatus.COMPLETED
        assert Path(task.output_file).exists()

        card = TaskCard(task)
        assert card.type_badge.text() == tr("tasks.type_compress")
        card.close()
        win.task_manager.remove_task(task.task_id)
    finally:
        win.close()


def test_2pass_hevc_av1_windows_cjk_path_audio_copy_and_gif_orig_fps(tmp_path):
    """Regression tests for 2-Pass HEVC/AV1 on Windows CJK paths, audio copy fallback, and GIF original FPS."""
    engine = FFmpegEngine()
    src_vid = FIXTURES_DIR / "test_video_track.mp4"
    src_mp3 = FIXTURES_DIR / "test_stereo_440hz.mp3"
    cjk_dir = tmp_path / "mmd test 測試目錄"
    cjk_dir.mkdir(parents=True, exist_ok=True)

    # 1. 2-Pass HEVC on Windows path with drive colon, spaces, and CJK characters
    out_hevc_2p = cjk_dir / "hevc_2pass.mp4"
    spec_hevc = CompressionSpec(
        container="MP4", video_codec="hevc", rate_control="target_size",
        target_size_mb=0.3, audio_codec="aac", audio_bitrate_kbps=96, two_pass=True,
    )
    engine.compress_media(src_vid, out_hevc_2p, spec_hevc)
    assert out_hevc_2p.exists() and out_hevc_2p.stat().st_size > 0
    assert engine.probe_media(out_hevc_2p).video_stream.codec_name == "hevc"

    # 2. 2-Pass AV1 into WEBM container
    out_av1_2p = cjk_dir / "av1_2pass.webm"
    spec_av1 = CompressionSpec(
        container="WEBM", video_codec="av1", rate_control="target_size",
        target_size_mb=0.3, audio_codec="opus", audio_bitrate_kbps=96, two_pass=True,
    )
    engine.compress_media(src_vid, out_av1_2p, spec_av1)
    assert out_av1_2p.exists() and out_av1_2p.stat().st_size > 0
    av1_info = engine.probe_media(out_av1_2p)
    assert av1_info.video_stream.codec_name == "av1"
    assert av1_info.audio_stream.codec_name == "opus"

    # 3. Audio-only WAV with audio_codec="copy" targeting .m4a falls back cleanly instead of crashing
    wav_src = cjk_dir / "src.wav"
    engine.convert_to_mmd_wav(src_mp3, wav_src)
    out_m4a_copy = cjk_dir / "wav_copy.m4a"
    engine.compress_media(wav_src, out_m4a_copy, CompressionSpec(container="M4A", audio_codec="copy", audio_bitrate_kbps=192))
    assert out_m4a_copy.exists() and engine.probe_media(out_m4a_copy).audio_stream.codec_name == "aac"

    # 4. GIF with fps=None ("Original FPS") preserves source video FPS (~24fps) instead of forcing 15fps
    src_info = engine.probe_media(src_vid)
    out_gif_orig = cjk_dir / "orig_fps.gif"
    engine.convert_media(src_vid, out_gif_orig, target_format="GIF", resolution="original", fps=None, gif_colors=128)
    gif_info = engine.probe_media(out_gif_orig)
    assert gif_info.video_stream.codec_name == "gif"
    if src_info.video_stream and src_info.video_stream.fps >= 20:
        assert gif_info.video_stream.fps >= 20.0


def test_downloader_engine_file_uri_new_formats(tmp_path):
    """Verify DownloaderEngine.download() end-to-end routing for AVI(+WAV), MOV ProRes, WEBM, GIF, OGG, AAC."""
    from core.downloader_engine import DownloaderEngine

    engine = FFmpegEngine()
    dl = DownloaderEngine(engine)
    vid_uri = (FIXTURES_DIR / "test_video_track.mp4").resolve().as_uri()

    p_avi, _ = dl.download(
        vid_uri, tmp_path / "avi_out",
        mode="video", target_format="AVI", video_codec="utvideo", audio_codec="none",
        fps=30.0, export_mmd_wav=True,
    )
    assert p_avi.exists() and engine.probe_media(p_avi).video_stream.codec_name == "utvideo"
    assert p_avi.with_suffix(".wav").exists()
    assert engine.verify_mmd_wav(p_avi.with_suffix(".wav")).is_valid is True

    p_mov, _ = dl.download(
        vid_uri, tmp_path / "mov_out",
        mode="video", target_format="MOV", video_codec="prores_422", audio_codec="aac",
    )
    assert p_mov.exists() and engine.probe_media(p_mov).video_stream.codec_name == "prores"

    p_gif, _ = dl.download(
        vid_uri, tmp_path / "gif_out",
        mode="video", target_format="GIF", video_quality="480", fps=15.0, gif_colors=64,
    )
    assert p_gif.exists() and engine.probe_media(p_gif).video_stream.codec_name == "gif"

    p_ogg, _ = dl.download(
        vid_uri, tmp_path / "ogg_out",
        mode="audio", target_format="OGG", audio_codec="opus", audio_quality="192k",
    )
    assert p_ogg.exists() and engine.probe_media(p_ogg).audio_stream.codec_name == "opus"

    p_aac, _ = dl.download(
        vid_uri, tmp_path / "aac_out",
        mode="audio", target_format="AAC", audio_codec="copy",
    )
    assert p_aac.exists() and engine.probe_media(p_aac).audio_stream.codec_name == "aac"


def test_cold_start_non_chinese_i18n_and_audio_only_compressor_ux(qapp):
    """Verify widgets created under English locale have zero Traditional Chinese text & audio-only compressor UX."""
    from ui.components.audio_player import AudioPlayerWidget
    from ui.components.thumbnail_widget import ThumbnailWidget
    from core.task_manager import TaskItem

    i18n = I18nManager()
    orig_lang = i18n.get_language()
    try:
        i18n.set_language("en")
        dummy_task = TaskItem(
            task_id="t-en", task_type=TaskType.COMPRESS, title="clip.mp4",
            source="clip.mp4", target_format="MP4", mode="compress",
            status=TaskStatus.COMPLETED, progress=100.0,
        )
        card = TaskCard(dummy_task)
        assert card.open_folder_btn.text() == tr("common.open_location")
        assert card.detail_btn.text() == tr("tasks.btn_detail")
        assert card.status_label.text().startswith("Done")
        card.close()

        player = AudioPlayerWidget()
        assert player.play_btn.text() == "Play"
        assert player.stop_btn.text() == "Stop"
        assert player.title_label.text() == "Audio Preview"
        player.close()

        thumb = ThumbnailWidget()
        assert thumb.status_text.text() == "Waiting for media..."
        thumb.close()

        # CompressorView audio-only UX
        win = MainWindow()
        try:
            cv = win.compressor_view
            cv.load_file(FIXTURES_DIR / "test_stereo_440hz.mp3")
            qapp.processEvents()
            assert "Audio Only" in cv.slider_readout_lbl.text()
            assert "CRF" not in cv.slider_readout_lbl.text()
            assert cv.c_vcodec_combo.isEnabled() is False
            cv.mode_tabs.setCurrentIndex(1)
            copy_idx = cv.c_acodec_combo.findData("copy")
            cv.c_acodec_combo.setCurrentIndex(copy_idx)
            spec = cv.build_current_spec()
            assert spec.container == "MP3"
        finally:
            win.close()
    finally:
        i18n.set_language(orig_lang)
