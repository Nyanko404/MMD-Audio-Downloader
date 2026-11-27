"""
Smart Media Compression Calculation & Real-Time Size Estimation Engine.
Handles:
- Extracting effective video/audio bitrates from MediaInfo (even when container hides per-stream bitrates)
- Mapping Smart Slider (10%–90%) and Quick Presets to FFmpeg encoding specs
- Target Size back-calculation for 2-Pass encoding
- Real-time output file size estimation for both Bitrate (ABR/CBR/Target Size) and CRF/Slider modes
"""

from dataclasses import dataclass
from typing import Optional, Tuple

from core.ffmpeg_engine import MediaInfo


CODEC_EFFICIENCY = {
    "h264": 1.00,
    "hevc": 0.65,
    "av1": 0.50,
    "vp9": 0.70,
    "copy": 1.00,
}

BASE_CRF = 23.0


@dataclass
class CompressionSpec:
    """Resolved encoding parameters for FFmpegEngine.compress_media."""
    container: str = "MP4"             # "MP4", "MKV", "WEBM", or audio container for audio-only
    video_codec: str = "hevc"          # "h264", "hevc", "av1", "vp9"
    rate_control: str = "crf"          # "crf", "abr", "cbr", "target_size"
    crf: int = 25                      # 0..51
    video_bitrate_kbps: Optional[int] = None
    target_size_mb: Optional[float] = None
    resolution: str = "original"       # "original", "2160", "1440", "1080", "720", "480"
    fps: Optional[float] = None        # None (original), 60, 30, 24
    audio_codec: str = "aac"           # "aac", "opus", "mp3", "copy"
    audio_bitrate_kbps: int = 192      # 64..320
    two_pass: bool = False
    max_height_only: bool = False      # Only downscale if source height > target height
    max_fps_only: bool = False         # Only lower fps if source fps > target fps


@dataclass
class SizeEstimate:
    original_bytes: int
    estimated_bytes: int
    saved_bytes: int
    saved_pct: float
    estimated_video_kbps: float
    estimated_audio_kbps: float
    is_smaller: bool


def extract_effective_bitrates(info: MediaInfo) -> Tuple[float, float]:
    """
    Return (video_kbps, audio_kbps) from MediaInfo with smart fallbacks
    when ffprobe reports 0 for per-stream bit_rate (common in MKV/WebM).
    """
    duration = max(0.0, float(info.duration or 0.0))
    total_kbps = float(info.bit_rate or 0) / 1000.0
    if total_kbps <= 0 and duration > 0 and info.size_bytes > 0:
        total_kbps = (info.size_bytes * 8.0) / (duration * 1000.0)

    v_kbps = 0.0
    a_kbps = 0.0

    if info.audio_stream:
        a_kbps = float(info.audio_stream.bit_rate or 0) / 1000.0
        if a_kbps <= 0:
            if not info.has_video and total_kbps > 0:
                a_kbps = total_kbps
            else:
                # Sensible fallback estimate for audio track inside a video
                ac = (info.audio_stream.codec_name or "").lower()
                if "pcm" in ac:
                    sr = info.audio_stream.sample_rate or 44100
                    ch = info.audio_stream.channels or 2
                    bits = info.audio_stream.bits_per_sample or 16
                    a_kbps = (sr * ch * bits) / 1000.0
                elif "flac" in ac:
                    a_kbps = 800.0
                else:
                    a_kbps = 128.0

    if info.has_video and info.video_stream:
        v_kbps = float(info.video_stream.bit_rate or 0) / 1000.0
        if v_kbps <= 0 and total_kbps > 0:
            v_kbps = max(100.0, total_kbps - a_kbps)
        elif v_kbps <= 0:
            # Ultimate fallback based on resolution
            h = info.video_stream.height or 720
            v_kbps = 8000.0 if h >= 2160 else (4000.0 if h >= 1080 else (2000.0 if h >= 720 else 800.0))

    return round(v_kbps, 1), round(a_kbps, 1)


def smart_slider_to_spec(
    compression_pct: int,
    preset_id: Optional[str] = None,
    has_video: bool = True,
) -> CompressionSpec:
    """
    Map Smart Slider compression percentage (10..90) or named quick preset
    into a concrete CompressionSpec.
    Presets:
    - "light":   25% / H.264 / CRF 21 / 256k
    - "social":  50% / HEVC  / CRF 25 / 192k
    - "extreme": 80% / HEVC  / <=1080p / <=30fps / CRF 29 / 128k
    """
    pct = max(10, min(90, int(compression_pct)))

    if not has_video:
        # Audio-only smart compression
        if pct <= 30:
            abr = 256
        elif pct <= 55:
            abr = 192
        elif pct <= 75:
            abr = 128
        else:
            abr = 96
        return CompressionSpec(
            container="M4A",
            video_codec="h264",
            rate_control="abr",
            crf=23,
            audio_codec="aac",
            audio_bitrate_kbps=abr,
        )

    if preset_id == "light":
        return CompressionSpec(
            container="MP4",
            video_codec="h264",
            rate_control="crf",
            crf=21,
            resolution="original",
            fps=None,
            audio_codec="aac",
            audio_bitrate_kbps=256,
        )
    if preset_id == "social":
        return CompressionSpec(
            container="MP4",
            video_codec="hevc",
            rate_control="crf",
            crf=25,
            resolution="original",
            fps=None,
            audio_codec="aac",
            audio_bitrate_kbps=192,
        )
    if preset_id == "extreme":
        return CompressionSpec(
            container="MP4",
            video_codec="hevc",
            rate_control="crf",
            crf=29,
            resolution="1080",
            fps=30.0,
            audio_codec="aac",
            audio_bitrate_kbps=128,
            max_height_only=True,
            max_fps_only=True,
        )

    # Piecewise linear interpolation through exact preset anchors:
    # 10% -> CRF 18, 25% -> CRF 21, 50% -> CRF 25, 80% -> CRF 29, 90% -> CRF 33
    if pct <= 25:
        crf = round(18 + (pct - 10) * (3.0 / 15.0))
        vcodec = "h264"
        abr = 256
        res = "original"
        fps = None
    elif pct <= 50:
        crf = round(21 + (pct - 25) * (4.0 / 25.0))
        vcodec = "hevc" if pct >= 40 else "h264"
        abr = 192
        res = "original"
        fps = None
    elif pct <= 80:
        crf = round(25 + (pct - 50) * (4.0 / 30.0))
        vcodec = "hevc"
        abr = 128 if pct >= 70 else 192
        res = "1080" if pct >= 75 else "original"
        fps = 30.0 if pct >= 75 else None
    else:
        crf = round(29 + (pct - 80) * (4.0 / 10.0))
        vcodec = "hevc"
        abr = 128
        res = "720" if pct >= 88 else "1080"
        fps = 30.0

    return CompressionSpec(
        container="MP4",
        video_codec=vcodec,
        rate_control="crf",
        crf=int(max(0, min(51, crf))),
        resolution=res,
        fps=fps,
        audio_codec="aac",
        audio_bitrate_kbps=abr,
        max_height_only=(res != "original"),
        max_fps_only=(fps is not None),
    )


def calculate_target_size_bitrates(
    target_size_mb: float,
    duration_secs: float,
    has_video: bool = True,
    has_audio: bool = True,
    preferred_audio_kbps: int = 128,
) -> Tuple[int, int]:
    """
    Back-calculate (video_kbps, audio_kbps) from a target file size in MB
    using: target_mb = ((v_kbps + a_kbps) * duration) / 8192 * 1.02
    """
    if duration_secs <= 0 or target_size_mb <= 0:
        return (1000 if has_video else 0), (preferred_audio_kbps if has_audio else 0)

    total_kbps = (target_size_mb * 8192.0) / (duration_secs * 1.02)

    if not has_video:
        a_kbps = max(32, min(320, int(total_kbps)))
        return 0, a_kbps

    if not has_audio:
        return max(100, int(total_kbps)), 0

    # Reserve reasonable audio bitrate while keeping >= 75% budget for video
    a_kbps = preferred_audio_kbps
    if total_kbps < a_kbps * 4:
        if total_kbps >= 384:
            a_kbps = 96
        elif total_kbps >= 200:
            a_kbps = 64
        else:
            a_kbps = max(32, int(total_kbps * 0.2))

    v_kbps = max(100, int(total_kbps - a_kbps))
    return v_kbps, int(a_kbps)


def estimate_output_size(info: MediaInfo, spec: CompressionSpec) -> SizeEstimate:
    """
    Real-time output size estimation engine.
    - Bitrate / Target Size mode:
        est_mb = ((video_kbps + audio_kbps) * duration_secs) / 8192 * 1.02
    - CRF / Slider mode:
        est_v_kbps = orig_v_kbps * res_ratio * fps_ratio * codec_eff * 2^((BASE_CRF - crf)/6)
        est_mb = ((est_v_kbps + est_a_kbps) * duration_secs) / 8192 * 1.02
    """
    orig_bytes = max(0, int(info.size_bytes or 0))
    duration = max(0.0, float(info.duration or 0.0))

    if duration <= 0 or orig_bytes <= 0:
        return SizeEstimate(
            original_bytes=orig_bytes,
            estimated_bytes=orig_bytes,
            saved_bytes=0,
            saved_pct=0.0,
            estimated_video_kbps=0.0,
            estimated_audio_kbps=0.0,
            is_smaller=True,
        )

    orig_v_kbps, orig_a_kbps = extract_effective_bitrates(info)

    # Audio-only source
    if not info.has_video:
        if spec.rate_control == "target_size" and spec.target_size_mb:
            _, est_a_kbps = calculate_target_size_bitrates(
                spec.target_size_mb, duration, has_video=False, has_audio=True
            )
        elif spec.audio_codec == "copy":
            est_a_kbps = orig_a_kbps
        else:
            est_a_kbps = float(spec.audio_bitrate_kbps)
        est_mb = (est_a_kbps * duration) / 8192.0 * 1.02
        est_bytes = max(1024, int(est_mb * 1024.0 * 1024.0))
        saved = orig_bytes - est_bytes
        saved_pct = (saved / float(orig_bytes)) * 100.0 if orig_bytes > 0 else 0.0
        return SizeEstimate(
            original_bytes=orig_bytes,
            estimated_bytes=est_bytes,
            saved_bytes=saved,
            saved_pct=saved_pct,
            estimated_video_kbps=0.0,
            estimated_audio_kbps=float(est_a_kbps),
            is_smaller=(est_bytes <= orig_bytes),
        )

    # Video source
    if not info.has_audio:
        est_a_kbps = 0.0
    elif spec.audio_codec == "copy":
        est_a_kbps = orig_a_kbps
    else:
        est_a_kbps = float(spec.audio_bitrate_kbps)

    if spec.rate_control == "target_size" and spec.target_size_mb:
        v_kbps, a_kbps = calculate_target_size_bitrates(
            spec.target_size_mb,
            duration,
            has_video=True,
            has_audio=info.has_audio,
            preferred_audio_kbps=spec.audio_bitrate_kbps,
        )
        est_v_kbps = float(v_kbps)
        est_a_kbps = float(a_kbps)
    elif spec.rate_control in ("abr", "cbr") and spec.video_bitrate_kbps:
        est_v_kbps = float(max(50, spec.video_bitrate_kbps))
    else:
        # CRF / Smart Slider model
        orig_h = (info.video_stream.height if info.video_stream else 0) or 1080
        orig_fps = (info.video_stream.fps if info.video_stream else 0.0) or 30.0

        # Resolution scaling ratio
        res_ratio = 1.0
        if spec.resolution and spec.resolution != "original":
            try:
                target_h = int("".join(ch for ch in str(spec.resolution) if ch.isdigit()))
                if target_h > 0 and orig_h > 0:
                    if spec.max_height_only and orig_h <= target_h:
                        res_ratio = 1.0
                    else:
                        res_ratio = min(1.0, (target_h / float(orig_h)) ** 2)
            except ValueError:
                res_ratio = 1.0

        # Frame rate ratio
        fps_ratio = 1.0
        if spec.fps and spec.fps > 0 and orig_fps > 0:
            if spec.max_fps_only and orig_fps <= spec.fps:
                fps_ratio = 1.0
            else:
                fps_ratio = min(1.0, float(spec.fps) / float(orig_fps))

        # Codec efficiency coefficient (e.g. HEVC = 0.65, AV1 = 0.50, H.264 = 1.0)
        codec_eff = CODEC_EFFICIENCY.get((spec.video_codec or "h264").lower(), 1.0)

        # Exponential CRF model: 2^((BASE_CRF - target_crf) / 6)
        crf_factor = 2.0 ** ((BASE_CRF - float(spec.crf)) / 6.0)

        est_v_kbps = max(50.0, orig_v_kbps * res_ratio * fps_ratio * codec_eff * crf_factor)

    est_mb = ((est_v_kbps + est_a_kbps) * duration) / 8192.0 * 1.02
    est_bytes = max(1024, int(est_mb * 1024.0 * 1024.0))
    saved = orig_bytes - est_bytes
    saved_pct = (saved / float(orig_bytes)) * 100.0 if orig_bytes > 0 else 0.0

    return SizeEstimate(
        original_bytes=orig_bytes,
        estimated_bytes=est_bytes,
        saved_bytes=saved,
        saved_pct=saved_pct,
        estimated_video_kbps=round(est_v_kbps, 1),
        estimated_audio_kbps=round(est_a_kbps, 1),
        is_smaller=(est_bytes <= orig_bytes),
    )
