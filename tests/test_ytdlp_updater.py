"""Unit tests for URL normalization, error translation, and automatic yt-dlp hot-override updater."""

import hashlib
import io
import sys
import zipfile
from datetime import datetime, timedelta, timezone

import pytest

from core import ytdlp_updater
from core.config import ConfigManager
from core.downloader_engine import normalize_media_url, translate_download_error


def test_normalize_media_url_social_mirrors():
    assert normalize_media_url("  https://vxtwitter.com/user/status/123  ") == "https://x.com/user/status/123"
    assert normalize_media_url("https://fxtwitter.com/user/status/123?s=20") == "https://x.com/user/status/123?s=20"
    assert normalize_media_url("https://mobile.twitter.com/user/status/123") == "https://x.com/user/status/123"
    assert normalize_media_url("https://m.facebook.com/watch/?v=999") == "https://www.facebook.com/watch/?v=999"
    assert normalize_media_url("https://instagr.am/reel/abc/") == "https://www.instagram.com/reel/abc/"
    assert normalize_media_url("https://www.tiktok.com/@user/video/123") == "https://www.tiktok.com/@user/video/123"
    assert normalize_media_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    assert normalize_media_url("   ") == ""


def test_translate_download_error_social_platforms():
    assert "429" in translate_download_error(Exception("HTTP Error 429: Too Many Requests"))
    assert "登入" in translate_download_error(Exception("Instagram: login required or cookies needed"))
    assert "年齡" in translate_download_error(Exception("This video is age-restricted"))


def test_parse_version_tuple():
    assert ytdlp_updater.parse_version_tuple("2026.03.17") == (2026, 3, 17)
    assert ytdlp_updater.parse_version_tuple("2026.12.15") > ytdlp_updater.parse_version_tuple("2026.03.17")
    assert ytdlp_updater.parse_version_tuple("v2026.1.2") == (2026, 1, 2)


def test_download_and_install_ytdlp_wheel_and_override(tmp_path, monkeypatch):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("yt_dlp/__init__.py", "from .version import __version__\n")
        zf.writestr("yt_dlp/version.py", "__version__ = '2099.01.01'\n")
        zf.writestr("yt_dlp-2099.1.1.dist-info/METADATA", "Name: yt-dlp\n")
    whl_bytes = buf.getvalue()
    sha = hashlib.sha256(whl_bytes).hexdigest()

    class _FakeResp:
        def __init__(self, data: bytes):
            self._stream = io.BytesIO(data)

        def read(self, n=-1):
            return self._stream.read(n)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(ytdlp_updater.urllib.request, "urlopen", lambda req, timeout=60: _FakeResp(whl_bytes))

    override_dir = tmp_path / "yt_dlp_override"
    orig_sys_path = list(sys.path)
    try:
        installed_dir = ytdlp_updater.download_and_install_ytdlp_wheel(
            "https://example.invalid/yt_dlp-2099.1.1-py3-none-any.whl",
            expected_sha256=sha,
            override_dir=override_dir,
        )
        assert installed_dir == override_dir
        assert (override_dir / "yt_dlp" / "__init__.py").is_file()
        assert not (override_dir / "yt_dlp-2099.1.1.dist-info").exists()
        assert str(override_dir) == sys.path[0]

        import yt_dlp.version
        assert yt_dlp.version.__version__ == "2099.01.01"
    finally:
        sys.path[:] = orig_sys_path
        ytdlp_updater._purge_loaded_ytdlp_modules()


def test_download_wheel_rejects_bad_sha256(tmp_path, monkeypatch):
    class _FakeResp:
        def read(self, n=-1):
            return b"corrupted" if not getattr(self, "_done", False) else b""

        def __enter__(self):
            self._done = False
            return self

        def __exit__(self, *args):
            return False

    class _FakeRespOnce:
        def __init__(self):
            self._bio = io.BytesIO(b"corrupted")

        def read(self, n=-1):
            return self._bio.read(n)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(ytdlp_updater.urllib.request, "urlopen", lambda req, timeout=60: _FakeRespOnce())
    with pytest.raises(ValueError, match="SHA-256"):
        ytdlp_updater.download_and_install_ytdlp_wheel(
            "https://example.invalid/bad.whl",
            expected_sha256="0" * 64,
            override_dir=tmp_path / "yt_dlp_override",
        )


def test_check_and_update_ytdlp_interval_and_upgrade(tmp_path, monkeypatch):
    cfg_mgr = ConfigManager()
    cfg = cfg_mgr.get()
    orig_checked = cfg.ytdlp_last_checked
    try:
        cfg.ytdlp_last_checked = datetime.now(timezone.utc).isoformat()
        cfg_mgr.save(cfg)

        called = {"fetch": 0}
        monkeypatch.setattr(
            ytdlp_updater,
            "fetch_latest_ytdlp_release",
            lambda: (called.__setitem__("fetch", called["fetch"] + 1) or ("2099.01.01", "u", "s")),
        )
        ok, updated, _ver, _msg = ytdlp_updater.check_and_update_ytdlp(
            force=False, auto_install=True, min_interval_hours=24, override_dir=tmp_path / "ov"
        )
        assert ok is True and updated is False and called["fetch"] == 0

        # Force check triggers fetch and reports available update when auto_install=False
        cfg.ytdlp_last_checked = (datetime.now(timezone.utc) - timedelta(hours=48)).isoformat()
        cfg_mgr.save(cfg)
        ok, updated, _ver, msg = ytdlp_updater.check_and_update_ytdlp(
            force=True, auto_install=False, override_dir=tmp_path / "ov"
        )
        assert ok is True and updated is False and called["fetch"] == 1
        assert "2099.01.01" in msg
    finally:
        cfg.ytdlp_last_checked = orig_checked
        cfg_mgr.save(cfg)


def test_compress_media_two_pass_fallback_and_webm_audio_safety(tmp_path, monkeypatch):
    from core.compressor_engine import CompressionSpec
    from core.ffmpeg_engine import FFmpegEngine, MediaInfo, StreamInfo

    eng = FFmpegEngine(custom_ffmpeg="ffmpeg", custom_ffprobe="ffprobe")
    fake_info = MediaInfo(
        file_path=str(tmp_path / "in.mp4"),
        duration=10.0,
        size_bytes=10_000_000,
        format_name="mp4",
        has_video=True,
        has_audio=True,
        video_stream=StreamInfo(codec_name="h264", codec_type="video", width=1920, height=1080, fps=30.0),
        audio_stream=StreamInfo(codec_name="aac", codec_type="audio", sample_rate=44100, channels=2),
    )
    monkeypatch.setattr(eng, "probe_media", lambda _p: fake_info)
    monkeypatch.setattr(
        eng,
        "detect_gpu_acceleration",
        lambda *a, **kw: type("G", (), {"has_gpu": False, "backend": "cpu"})(),
    )

    recorded_cmds = []

    def fake_run(cmd, total_duration=0.0, progress_callback=None, cancel_check=None, cwd=None):
        recorded_cmds.append(list(cmd))
        # Fail 2-pass commands (-pass in cmd or x265-params), succeed on single-pass ABR fallback
        if "-pass" in cmd or "-x265-params" in cmd:
            raise RuntimeError("simulated 2-pass failure")
        out_path = tmp_path / "out.tmp.mp4"
        out_path.write_bytes(b"ok")

    monkeypatch.setattr(eng, "_run_ffmpeg_with_progress", fake_run)
    in_file = tmp_path / "in.mp4"
    in_file.write_bytes(b"src")
    out_file = tmp_path / "out.mp4"

    spec = CompressionSpec(
        container="MP4",
        video_codec="hevc",
        rate_control="target_size",
        target_size_mb=5.0,
        two_pass=True,
    )
    res = eng.compress_media(in_file, out_file, spec)
    assert res == out_file and out_file.exists()
    assert len(recorded_cmds) >= 2
    assert "-threads" in recorded_cmds[-1] and "0" in recorded_cmds[-1]

    # WEBM + audio_codec="copy" with AAC source must auto-switch to libopus (not -c:a copy)
    webm_cmds = []

    def fake_run_webm(cmd, total_duration=0.0, progress_callback=None, cancel_check=None, cwd=None):
        webm_cmds.append(list(cmd))
        (tmp_path / "out_w.tmp.webm").write_bytes(b"webm")

    monkeypatch.setattr(eng, "_run_ffmpeg_with_progress", fake_run_webm)
    webm_spec = CompressionSpec(container="WEBM", video_codec="vp9", audio_codec="copy", crf=30)
    eng.compress_media(in_file, tmp_path / "out_w.webm", webm_spec)
    assert "libopus" in webm_cmds[0] and "-c:a" in webm_cmds[0]
    assert "-tile-columns" in webm_cmds[0]
