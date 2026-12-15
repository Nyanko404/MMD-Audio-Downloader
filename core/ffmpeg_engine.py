"""
FFmpeg and ffprobe engine for MMD Audio Downloader.
Handles media probing, MMD-compliant WAV conversion, generic audio/video conversion,
audio extraction, waveform generation, and strict ffprobe verification.
"""

import collections
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from core.i18n import tr
from core.utils import get_bin_dir, parse_time_to_seconds


@dataclass
class StreamInfo:
    codec_name: str = ""
    codec_type: str = ""  # "audio" or "video"
    sample_rate: int = 0
    channels: int = 0
    channel_layout: str = ""
    bits_per_sample: int = 0
    bit_rate: int = 0
    width: int = 0
    height: int = 0
    fps: float = 0.0


@dataclass
class MediaInfo:
    file_path: str = ""
    format_name: str = ""
    duration: float = 0.0
    size_bytes: int = 0
    bit_rate: int = 0
    has_audio: bool = False
    has_video: bool = False
    audio_stream: Optional[StreamInfo] = None
    video_stream: Optional[StreamInfo] = None
    tags: Dict[str, str] = field(default_factory=dict)

    @property
    def display_duration(self) -> str:
        from core.utils import format_time
        return format_time(self.duration)

    @property
    def display_size(self) -> str:
        from core.utils import format_bytes
        return format_bytes(self.size_bytes)


@dataclass
class MMDVerificationResult:
    is_valid: bool
    codec: str
    sample_rate: int
    channels: int
    bit_depth: int
    duration: float
    format_name: str
    message: str
    details: Dict[str, str] = field(default_factory=dict)


@dataclass
class GPUInfo:
    has_gpu: bool = False
    backend: str = "cpu"            # "nvenc", "qsv", "amf", "cpu"
    name: str = "CPU 軟體編碼"       # e.g. "NVIDIA NVENC 顯卡硬體加速 (極速)"
    h264_encoder: str = "libx264"
    hevc_encoder: str = "libx265"
    av1_encoder: str = "libsvtav1"
    extra_flags: List[str] = field(default_factory=list)
    hwaccel_flags: List[str] = field(default_factory=list)
    details: str = ""


class FFmpegEngine:
    """Core engine for all FFmpeg / ffprobe operations."""

    def __init__(self, custom_ffmpeg: Optional[str] = None, custom_ffprobe: Optional[str] = None):
        self.ffmpeg_path = self._find_binary("ffmpeg", custom_ffmpeg)
        self.ffprobe_path = self._find_binary("ffprobe", custom_ffprobe)
        self._cached_gpu_info: Optional[GPUInfo] = None

    def detect_gpu_acceleration(
        self,
        force_refresh: bool = False,
        use_gpu_override: Optional[bool] = None,
        preferred_backend_override: Optional[str] = None,
    ) -> GPUInfo:
        """
        Detect and verify working GPU hardware video encoders on the system:
        - NVIDIA NVENC (h264_nvenc)
        - Intel QuickSync (h264_qsv)
        - AMD AMF (h264_amf)
        Falls back cleanly to CPU (libx264) if no GPU is available or if disabled in config.
        """
        use_override = (use_gpu_override is not None or preferred_backend_override is not None)
        if self._cached_gpu_info is not None and not force_refresh and not use_override:
            return self._cached_gpu_info

        from core.config import ConfigManager
        cfg = ConfigManager().get()
        use_gpu = getattr(cfg, "use_gpu_acceleration", True) if use_gpu_override is None else use_gpu_override
        if not use_gpu:
            info = GPUInfo(
                has_gpu=False,
                backend="cpu",
                name="CPU 多核心編碼 (使用者手動停用顯卡)",
                h264_encoder="libx264",
                hevc_encoder="libx265",
                extra_flags=["-preset", "veryfast", "-threads", "0", "-pix_fmt", "yuv420p"],
                details="依使用者設定採用多核心 CPU 進行編碼"
            )
            if not use_override:
                self._cached_gpu_info = info
            return info

        preferred_backend = (
            getattr(cfg, "gpu_backend", "auto")
            if preferred_backend_override is None
            else preferred_backend_override
        )

        candidates = [
            ("nvenc", "h264_nvenc", "hevc_nvenc", "av1_nvenc", "NVIDIA NVENC 顯卡硬體加速",
             ["-preset", "p4", "-tune", "hq", "-b:v", "0", "-cq", "23", "-pix_fmt", "yuv420p"],
             ["-hwaccel", "cuda"]),
            ("qsv", "h264_qsv", "hevc_qsv", "av1_qsv", "Intel QuickSync 顯卡硬體加速",
             ["-preset", "veryfast", "-global_quality", "23"],
             ["-hwaccel", "qsv"]),
            ("amf", "h264_amf", "hevc_amf", "av1_amf", "AMD AMF 顯卡硬體加速",
             ["-quality", "speed", "-rc", "cqp", "-qp_i", "23", "-qp_p", "23", "-pix_fmt", "yuv420p"],
             ["-hwaccel", "d3d11va"]),
        ]

        if preferred_backend in ("nvenc", "qsv", "amf"):
            candidates.sort(key=lambda x: 0 if x[0] == preferred_backend else 1)
        elif preferred_backend == "cpu":
            candidates = []

        creationflags = 0
        if sys.platform == "win32":
            creationflags = subprocess.CREATE_NO_WINDOW

        for backend_id, h264_enc, hevc_enc, av1_enc, display_name, flags, hw_flags in candidates:
            try:
                test_cmd = [
                    self.ffmpeg_path, "-y",
                    "-f", "lavfi", "-i", "nullsrc=s=256x256:d=0.04",
                    "-c:v", h264_enc,
                    "-f", "null", "-"
                ]
                res = subprocess.run(
                    test_cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    timeout=4.0,
                    creationflags=creationflags
                )
                if res.returncode == 0:
                    info = GPUInfo(
                        has_gpu=True,
                        backend=backend_id,
                        name=display_name,
                        h264_encoder=h264_enc,
                        hevc_encoder=hevc_enc,
                        av1_encoder=av1_enc,
                        extra_flags=flags,
                        hwaccel_flags=hw_flags,
                        details=f"已成功啟用 {display_name}，視訊編碼速度大幅提升且降低 CPU 負載。"
                    )
                    if not use_override:
                        self._cached_gpu_info = info
                    return info
            except Exception:
                continue

        # Fallback to multi-threaded CPU
        info = GPUInfo(
            has_gpu=False,
            backend="cpu",
            name="CPU 多核心編碼",
            h264_encoder="libx264",
            hevc_encoder="libx265",
            extra_flags=["-preset", "veryfast", "-threads", "0", "-pix_fmt", "yuv420p"],
            details="未檢測到相容之獨立顯卡硬體編碼器，自動啟用多核心 CPU 高速編碼模式。"
        )
        if not use_override:
            self._cached_gpu_info = info
        return info

    def _find_binary(self, name: str, custom_path: Optional[str] = None) -> str:
        """Find the binary path prioritizing local bin/ folder, then system PATH."""
        exe_name = f"{name}.exe" if sys.platform == "win32" else name

        if custom_path and os.path.exists(custom_path):
            return custom_path

        # 1. Check local bin/ dir
        bin_dir = get_bin_dir()
        candidate = bin_dir / exe_name
        if candidate.is_file():
            return str(candidate)

        # 2. Check current working dir / bin
        local_cand = Path.cwd() / "bin" / exe_name
        if local_cand.is_file():
            return str(local_cand)

        # 3. Check system PATH
        path_binary = shutil.which(name)
        if path_binary:
            return path_binary

        # 4. Check common WinGet links on Windows
        winget_path = Path.home() / "AppData" / "Local" / "Microsoft" / "WinGet" / "Links" / exe_name
        if winget_path.is_file():
            return str(winget_path)

        return exe_name  # Fallback to plain name

    def is_available(self) -> Tuple[bool, str]:
        """Check if both ffmpeg and ffprobe are available and operational."""
        try:
            creationflags = 0
            if sys.platform == "win32":
                creationflags = subprocess.CREATE_NO_WINDOW

            p1 = subprocess.run(
                [self.ffmpeg_path, "-version"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                creationflags=creationflags,
                timeout=5
            )
            p2 = subprocess.run(
                [self.ffprobe_path, "-version"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                creationflags=creationflags,
                timeout=5
            )
            if p1.returncode == 0 and p2.returncode == 0:
                first_line = p1.stdout.splitlines()[0] if p1.stdout else "FFmpeg ready"
                return True, first_line
            return False, f"FFmpeg returned code {p1.returncode}, ffprobe returned code {p2.returncode}"
        except Exception as e:
            return False, f"無法啟動 FFmpeg: {str(e)}"

    def probe_media(self, file_path: Path) -> MediaInfo:
        """
        Probe a media file using ffprobe and return parsed MediaInfo.
        Raises RuntimeError on failure.
        """
        path_str = str(file_path)
        if not os.path.exists(path_str):
            raise FileNotFoundError(f"找不到檔案: {path_str}")

        cmd = [
            self.ffprobe_path,
            "-v", "quiet",
            "-print_format", "json",
            "-show_format",
            "-show_streams",
            path_str
        ]

        creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0

        res = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=creationflags,
            timeout=15
        )

        if res.returncode != 0:
            raise RuntimeError(f"ffprobe 解析失敗: {res.stderr.strip()}")

        try:
            data = json.loads(res.stdout)
        except json.JSONDecodeError as e:
            raise RuntimeError(f"無法解析 ffprobe JSON 輸出: {e}")

        format_data = data.get("format", {})
        streams_data = data.get("streams", [])

        media_info = MediaInfo(
            file_path=path_str,
            format_name=format_data.get("format_name", ""),
            duration=float(format_data.get("duration", 0.0) or 0.0),
            size_bytes=int(format_data.get("size", 0) or os.path.getsize(path_str)),
            bit_rate=int(format_data.get("bit_rate", 0) or 0),
            tags=format_data.get("tags", {})
        )

        for s in streams_data:
            codec_type = s.get("codec_type")
            codec_name = s.get("codec_name", "")

            if codec_type == "audio" and not media_info.has_audio:
                media_info.has_audio = True
                sr = int(s.get("sample_rate", 0) or 0)
                ch = int(s.get("channels", 0) or 0)
                br = int(s.get("bit_rate", 0) or 0)
                bits = int(s.get("bits_per_sample", 0) or s.get("bits_per_raw_sample", 0) or 0)

                media_info.audio_stream = StreamInfo(
                    codec_name=codec_name,
                    codec_type="audio",
                    sample_rate=sr,
                    channels=ch,
                    channel_layout=s.get("channel_layout", ""),
                    bits_per_sample=bits,
                    bit_rate=br
                )
            elif codec_type == "video" and not media_info.has_video:
                # Discard attached pictures (cover art) if tagged as attached_pic
                if s.get("disposition", {}).get("attached_pic", 0) == 1:
                    continue
                media_info.has_video = True
                w = int(s.get("width", 0) or 0)
                h = int(s.get("height", 0) or 0)
                # Compute fps
                r_frame_rate = s.get("r_frame_rate", "0/1")
                fps = 0.0
                try:
                    num, den = r_frame_rate.split("/")
                    fps = float(num) / float(den) if float(den) != 0 else 0.0
                except Exception:
                    pass

                v_br = int(s.get("bit_rate", 0) or 0)
                media_info.video_stream = StreamInfo(
                    codec_name=codec_name,
                    codec_type="video",
                    bit_rate=v_br,
                    width=w,
                    height=h,
                    fps=round(fps, 2)
                )

        return media_info

    def convert_to_mmd_wav(
        self,
        input_path: Path,
        output_path: Path,
        sample_rate: int = 44100,
        channels: int = 2,
        volume_gain_db: float = 0.0,
        trim_start: Optional[float] = None,
        trim_end: Optional[float] = None,
        remove_silence: bool = False,
        normalize: bool = False,
        progress_callback: Optional[Callable[[float, str], None]] = None,
        cancel_check: Optional[Callable[[], bool]] = None
    ) -> MMDVerificationResult:
        """
        Convert any audio or video file to a strict MMD-compliant WAV:
        - RIFF/WAVE container
        - Linear PCM 16-bit Signed (pcm_s16le)
        - 44,100 Hz (or specified)
        - Stereo (2 channels, or specified)
        - Verification via ffprobe.
        """
        output_path.parent.mkdir(parents=True, exist_ok=True)
        temp_output = output_path.with_suffix(".tmp.wav")

        # Probe duration for progress computation
        total_duration = 0.0
        try:
            info = self.probe_media(input_path)
            total_duration = info.duration
        except Exception:
            pass

        # Build FFmpeg command
        cmd = [self.ffmpeg_path, "-y"]

        # Trimming start (fast seek before input)
        if trim_start is not None and trim_start > 0:
            cmd.extend(["-ss", f"{trim_start:.3f}"])

        cmd.extend(["-i", str(input_path)])

        # Trimming end (duration or timestamp)
        if trim_end is not None and trim_end > (trim_start or 0):
            duration_to_cut = trim_end - (trim_start or 0)
            cmd.extend(["-t", f"{duration_to_cut:.3f}"])
            total_duration = duration_to_cut

        # Audio filters list
        af_filters = []
        if volume_gain_db != 0.0:
            af_filters.append(f"volume={volume_gain_db:.1f}dB")

        if remove_silence:
            # Removes silence at beginning and end, and trims long silence in middle
            af_filters.append("silenceremove=start_periods=1:start_duration=0.5:start_threshold=-50dB:stop_periods=1:stop_duration=0.5:stop_threshold=-50dB")

        if normalize:
            af_filters.append("loudnorm=I=-16:TP=-1.5:LRA=11")

        if af_filters:
            cmd.extend(["-af", ",".join(af_filters)])

        # MMD Standard WAV Specifications:
        # -vn: discard video
        # -c:a pcm_s16le: 16-bit signed PCM
        # -ar: sample rate (44100 Hz)
        # -ac: channels (2 for Stereo)
        # -f wav: RIFF/WAVE format
        cmd.extend([
            "-vn",
            "-c:a", "pcm_s16le",
            "-ar", str(sample_rate),
            "-ac", str(channels),
            "-f", "wav",
            str(temp_output)
        ])

        # Execute conversion and monitor progress
        self._run_ffmpeg_with_progress(
            cmd,
            total_duration=total_duration,
            progress_callback=progress_callback,
            cancel_check=cancel_check
        )

        # Move temp to final output (Cross-filesystem safe)
        if temp_output.exists():
            if output_path.exists():
                output_path.unlink()
            shutil.move(str(temp_output), str(output_path))
        else:
            raise RuntimeError("FFmpeg 轉檔未產生輸出檔案。")

        # Verify output via ffprobe
        verification = self.verify_mmd_wav(
            output_path,
            expected_sr=sample_rate,
            expected_ch=channels,
            expected_bits=16
        )

        return verification

    def verify_mmd_wav(
        self,
        wav_path: Path,
        expected_sr: int = 44100,
        expected_ch: int = 2,
        expected_bits: int = 16
    ) -> MMDVerificationResult:
        """
        Verify that a WAV file conforms strictly to MMD standards:
        - Format is WAV (RIFF/WAVE)
        - Codec is pcm_s16le
        - Sample rate matches expected (default 44100 Hz)
        - Channels match expected (default 2)
        - Bit depth is 16-bit
        """
        try:
            info = self.probe_media(wav_path)
        except Exception as e:
            return MMDVerificationResult(
                is_valid=False,
                codec="unknown",
                sample_rate=0,
                channels=0,
                bit_depth=0,
                duration=0.0,
                format_name="",
                message=f"無法以 ffprobe 讀取檔案: {str(e)}"
            )

        if not info.has_audio or not info.audio_stream:
            return MMDVerificationResult(
                is_valid=False,
                codec="none",
                sample_rate=0,
                channels=0,
                bit_depth=0,
                duration=0.0,
                format_name=info.format_name,
                message="檔案中未檢測到有效音軌。"
            )

        astream = info.audio_stream
        issues = []

        # 1. Format check: format_name should contain "wav"
        if "wav" not in info.format_name.lower():
            issues.append(f"容器格式不是標準 WAV (檢測為: {info.format_name})")

        # 2. Codec check: must be pcm_s16le
        if astream.codec_name.lower() != "pcm_s16le":
            issues.append(f"音訊編碼不是 16-bit PCM (檢測為: {astream.codec_name})，MMD 可能無法解碼！")

        # 3. Sample rate check
        if astream.sample_rate != expected_sr:
            issues.append(f"採樣率不符合 (檢測為: {astream.sample_rate} Hz，預期: {expected_sr} Hz)")

        # 4. Channels check
        if astream.channels != expected_ch:
            issues.append(f"聲道數不符合 (檢測為: {astream.channels} 聲道，預期: {expected_ch} 聲道)")

        # 5. Duration check
        if info.duration <= 0:
            issues.append("音訊時長為 0 秒或無效。")

        # Determine bit depth
        bit_depth = astream.bits_per_sample or (16 if astream.codec_name == "pcm_s16le" else 0)

        details = {
            "格式容器": info.format_name,
            "音訊編碼": astream.codec_name,
            "採樣率": f"{astream.sample_rate} Hz",
            "聲道數": f"{astream.channels} ({'Stereo 雙聲道' if astream.channels == 2 else 'Mono 單聲道'})",
            "位元深度": f"{bit_depth}-bit",
            "音訊時長": info.display_duration,
            "檔案大小": info.display_size
        }

        if issues:
            return MMDVerificationResult(
                is_valid=False,
                codec=astream.codec_name,
                sample_rate=astream.sample_rate,
                channels=astream.channels,
                bit_depth=bit_depth,
                duration=info.duration,
                format_name=info.format_name,
                message="；".join(issues),
                details=details
            )

        sr_khz = f"{astream.sample_rate / 1000.0:.1f}"
        ch_label = "Stereo" if astream.channels == 2 else ("Mono" if astream.channels == 1 else f"{astream.channels}ch")
        return MMDVerificationResult(
            is_valid=True,
            codec=astream.codec_name,
            sample_rate=astream.sample_rate,
            channels=astream.channels,
            bit_depth=bit_depth,
            duration=info.duration,
            format_name=info.format_name,
            message=f"完美符合 MMD 相容標準 ({bit_depth}-bit Signed PCM, {sr_khz} kHz, {ch_label} WAV)",
            details=details
        )

    @staticmethod
    def _build_gpu_quality_flags(gpu_info: GPUInfo, crf: Optional[int] = None) -> List[str]:
        """Build GPU encoder quality flags honoring dynamic CRF/CQ values."""
        cq = 23 if crf is None else max(0, min(51, int(crf)))
        if gpu_info.backend == "nvenc":
            return ["-preset", "p4", "-tune", "hq", "-rc", "vbr", "-cq", str(cq), "-b:v", "0", "-spatial-aq", "1", "-pix_fmt", "yuv420p"]
        if gpu_info.backend == "qsv":
            return ["-preset", "veryfast", "-global_quality", str(cq)]
        if gpu_info.backend == "amf":
            return ["-quality", "speed", "-rc", "cqp", "-qp_i", str(cq), "-qp_p", str(cq), "-pix_fmt", "yuv420p"]
        return list(gpu_info.extra_flags)

    @staticmethod
    def _build_scale_vf(
        resolution: str = "original",
        force_even: bool = False,
        max_height_only: bool = False,
        src_height: int = 0,
    ) -> Optional[str]:
        """Construct FFmpeg -vf scale expression with optional even-dimension enforcement."""
        filters: List[str] = []
        res_str = str(resolution or "original").strip().lower()
        target_h = 0
        if res_str not in ("", "original", "best", "source"):
            digits = re.findall(r"\d+", res_str)
            if digits:
                target_h = int(digits[0])

        if target_h > 0:
            if not (max_height_only and src_height > 0 and src_height <= target_h):
                filters.append(f"scale=-2:min(ih\\,{target_h})")

        if force_even:
            filters.append("scale=trunc(iw/2)*2:trunc(ih/2)*2")

        return ",".join(filters) if filters else None

    def convert_media(
        self,
        input_path: Path,
        output_path: Path,
        target_format: str,
        quality: str = "best",
        progress_callback: Optional[Callable[[float, str], None]] = None,
        cancel_check: Optional[Callable[[], bool]] = None,
        video_codec: str = "h264",
        audio_codec: Optional[str] = None,
        sample_rate: Optional[int] = None,
        channels: Optional[int] = None,
        bit_depth: int = 16,
        flac_level: int = 5,
        resolution: str = "original",
        fps: Optional[float] = None,
        crf: Optional[int] = None,
        gif_colors: int = 256,
        export_mmd_wav: bool = False,
    ) -> Path:
        """
        Generic audio, video, and GIF conversion across all 12 formats:
          Audio: WAV, MP3, FLAC, M4A, AAC, OGG, OPUS
          Video/Anim: MP4, MKV, AVI (MMD VFW), MOV (H.264 / ProRes), WEBM, GIF
        """
        output_path.parent.mkdir(parents=True, exist_ok=True)
        temp_output = output_path.with_suffix(f".tmp{output_path.suffix}")

        fmt = target_format.upper()
        audio_only_formats = {"WAV", "MP3", "FLAC", "M4A", "AAC", "OGG", "OPUS"}
        video_formats = {"MP4", "MKV", "AVI", "MOV", "WEBM", "GIF"}

        # Probe source media for duration, stream validation & audio-only guard
        total_duration = 0.0
        info: Optional[MediaInfo] = None
        try:
            info = self.probe_media(input_path)
            total_duration = info.duration
        except Exception:
            info = None

        # Foolproof guard: pure audio source cannot be converted to video or GIF
        if fmt in video_formats and info is not None and not info.has_video:
            raise ValueError(tr("worker.audio_only_blocked"))

        vcodec_req = (video_codec or ("utvideo" if fmt == "AVI" else ("vp9" if fmt == "WEBM" else "h264"))).lower()
        acodec_req = (audio_codec or "").lower()
        crf_val = 23 if crf is None else max(0, min(51, int(crf)))
        svt_crf = min(63, max(0, int(round(crf_val * 1.2))))
        vp9_crf = min(63, max(0, int(round(crf_val * 1.25))))

        def _video_audio_flags(default_codec: str = "aac") -> List[str]:
            ac = acodec_req or default_codec
            if ac in ("none", "an", "mute"):
                return ["-an"]
            if ac == "copy":
                return ["-c:a", "copy"]
            if ac == "flac":
                return ["-c:a", "flac", "-compression_level", str(max(0, min(8, flac_level)))]
            if ac == "pcm":
                return ["-c:a", "pcm_s16le", "-ar", "44100", "-ac", "2"]
            if ac == "opus":
                br_map = {"best": "192k", "320k": "256k", "256k": "256k", "192k": "192k", "128k": "128k", "96k": "96k", "64k": "64k"}
                br = br_map.get(quality.lower(), "192k")
                return ["-c:a", "libopus", "-b:a", br]
            br_map = {"best": "192k", "320k": "320k", "256k": "256k", "192k": "192k", "128k": "128k", "96k": "96k", "64k": "64k"}
            br = br_map.get(quality.lower(), "192k")
            return ["-c:a", "aac", "-b:a", br]

        # Build video filter & FPS flags for video formats (non-copy, non-GIF)
        src_h = info.video_stream.height if (info and info.video_stream) else 0
        vf_expr = None
        fps_flags: List[str] = []
        if fmt == "AVI":
            vf_expr = self._build_scale_vf(resolution, force_even=True, src_height=src_h)
            target_fps = fps if (fps and fps > 0) else (
                info.video_stream.fps if (fps == 0 and info and info.video_stream and info.video_stream.fps > 0) else 30.0
            )
            fps_flags = ["-r", f"{target_fps:g}", "-fps_mode", "cfr"]
        elif fmt in ("MP4", "MKV", "MOV", "WEBM") and vcodec_req != "copy":
            vf_expr = self._build_scale_vf(resolution, force_even=(resolution not in ("", "original", "best")), src_height=src_h)
            if fps and fps > 0:
                fps_flags = ["-r", f"{fps:g}"]

        used_gpu = False
        gpu_info: Optional[GPUInfo] = None
        will_use_gpu = False
        if fmt in ("MP4", "MKV") and vcodec_req in ("h264", "hevc", "av1"):
            gpu_info = self.detect_gpu_acceleration()
            will_use_gpu = gpu_info.has_gpu
        elif fmt == "MOV" and vcodec_req == "h264":
            gpu_info = self.detect_gpu_acceleration()
            will_use_gpu = gpu_info.has_gpu
        elif fmt == "WEBM" and vcodec_req == "av1":
            gpu_info = self.detect_gpu_acceleration()
            will_use_gpu = gpu_info.has_gpu

        cmd = [self.ffmpeg_path, "-y"]
        if will_use_gpu and gpu_info and gpu_info.hwaccel_flags and not vf_expr:
            cmd.extend(gpu_info.hwaccel_flags)

        cmd.extend(["-i", str(input_path)])

        if fmt in audio_only_formats:
            cmd.append("-vn")
            if fmt == "WAV":
                pcm_map = {16: "pcm_s16le", 24: "pcm_s24le", 32: "pcm_f32le"}
                pcm_codec = pcm_map.get(bit_depth, "pcm_s16le")
                sr = str(sample_rate or 44100)
                ch = str(channels or 2)
                cmd.extend(["-c:a", pcm_codec, "-ar", sr, "-ac", ch])
            elif fmt == "MP3":
                bitrate_map = {"best": "320k", "320k": "320k", "256k": "256k", "192k": "192k", "128k": "128k"}
                br = bitrate_map.get(quality.lower(), "320k")
                cmd.extend(["-c:a", "libmp3lame", "-b:a", br])
                if channels:
                    cmd.extend(["-ac", str(channels)])
                if acodec_req == "joint_stereo":
                    cmd.extend(["-joint_stereo", "1"])
                elif acodec_req == "stereo":
                    cmd.extend(["-joint_stereo", "0"])
            elif fmt == "FLAC":
                cmd.extend(["-c:a", "flac", "-compression_level", str(max(0, min(8, flac_level)))])
                if sample_rate:
                    cmd.extend(["-ar", str(sample_rate)])
                if bit_depth == 16:
                    cmd.extend(["-sample_fmt", "s16"])
                elif bit_depth == 24:
                    cmd.extend(["-sample_fmt", "s32"])
            elif fmt == "M4A":
                bitrate_map = {"best": "256k", "320k": "320k", "256k": "256k", "192k": "192k", "128k": "128k"}
                br = bitrate_map.get(quality.lower(), "256k")
                cmd.extend(["-c:a", "aac", "-b:a", br])
                if channels:
                    cmd.extend(["-ac", str(channels)])
                if acodec_req in ("mp4", "mp4_audio"):
                    cmd.extend(["-f", "mp4", "-movflags", "+faststart"])
                else:
                    cmd.extend(["-f", "ipod", "-movflags", "+faststart"])
            elif fmt == "AAC":
                src_acodec = info.audio_stream.codec_name.lower() if (info and info.audio_stream) else ""
                if acodec_req == "copy" and src_acodec == "aac":
                    cmd.extend(["-c:a", "copy", "-f", "adts"])
                else:
                    bitrate_map = {"best": "256k", "320k": "320k", "256k": "256k", "192k": "192k", "128k": "128k"}
                    br = bitrate_map.get(quality.lower(), "256k")
                    cmd.extend(["-c:a", "aac", "-b:a", br])
                    if channels:
                        cmd.extend(["-ac", str(channels)])
                    cmd.extend(["-f", "adts"])
            elif fmt == "OGG":
                bitrate_map = {"best": "192k", "256k": "256k", "192k": "192k", "128k": "128k", "320k": "256k"}
                br = bitrate_map.get(quality.lower(), "192k")
                if acodec_req == "vorbis":
                    cmd.extend(["-c:a", "libvorbis", "-b:a", br])
                else:
                    cmd.extend(["-c:a", "libopus", "-b:a", br])
                if channels:
                    cmd.extend(["-ac", str(channels)])
            elif fmt == "OPUS":
                cmd.extend(["-c:a", "libopus", "-b:a", "160k"])
        else:
            # Video / Animation output
            v_filter_args = ["-vf", vf_expr] if vf_expr else []

            if fmt == "MP4":
                a_flags = _video_audio_flags("aac")
                if vcodec_req == "copy":
                    cmd.extend(["-c:v", "copy", *a_flags, "-movflags", "+faststart"])
                elif will_use_gpu and gpu_info:
                    enc = (
                        gpu_info.hevc_encoder if vcodec_req == "hevc"
                        else (gpu_info.av1_encoder if vcodec_req == "av1" else gpu_info.h264_encoder)
                    )
                    cmd.extend([*v_filter_args, *fps_flags, "-c:v", enc])
                    cmd.extend(self._build_gpu_quality_flags(gpu_info, crf_val))
                    cmd.extend([*a_flags, "-movflags", "+faststart"])
                    used_gpu = True
                elif vcodec_req == "hevc":
                    cmd.extend([
                        *v_filter_args, *fps_flags,
                        "-c:v", "libx265", "-preset", "veryfast", "-crf", str(crf_val), "-threads", "0",
                        *a_flags, "-pix_fmt", "yuv420p", "-movflags", "+faststart"
                    ])
                elif vcodec_req == "av1":
                    cmd.extend([
                        *v_filter_args, *fps_flags,
                        "-c:v", "libsvtav1", "-preset", "8", "-crf", str(svt_crf), "-threads", "0",
                        *a_flags, "-pix_fmt", "yuv420p", "-movflags", "+faststart"
                    ])
                else:
                    cmd.extend([
                        *v_filter_args, *fps_flags,
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf_val), "-threads", "0",
                        *a_flags, "-pix_fmt", "yuv420p", "-movflags", "+faststart"
                    ])

            elif fmt == "MKV":
                a_flags = _video_audio_flags("copy")
                if vcodec_req == "copy":
                    cmd.extend(["-c:v", "copy", *a_flags])
                elif will_use_gpu and gpu_info:
                    enc = (
                        gpu_info.hevc_encoder if vcodec_req == "hevc"
                        else (gpu_info.av1_encoder if vcodec_req == "av1" else gpu_info.h264_encoder)
                    )
                    cmd.extend([*v_filter_args, *fps_flags, "-c:v", enc])
                    cmd.extend(self._build_gpu_quality_flags(gpu_info, crf_val))
                    cmd.extend(a_flags)
                    used_gpu = True
                elif vcodec_req == "hevc":
                    cmd.extend([
                        *v_filter_args, *fps_flags,
                        "-c:v", "libx265", "-preset", "veryfast", "-crf", str(crf_val),
                        "-threads", "0", "-pix_fmt", "yuv420p", *a_flags
                    ])
                elif vcodec_req == "av1":
                    cmd.extend([
                        *v_filter_args, *fps_flags,
                        "-c:v", "libsvtav1", "-preset", "8", "-crf", str(svt_crf),
                        "-threads", "0", "-pix_fmt", "yuv420p", *a_flags
                    ])
                else:
                    cmd.extend([
                        *v_filter_args, *fps_flags,
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf_val),
                        "-threads", "0", "-pix_fmt", "yuv420p", *a_flags
                    ])

            elif fmt == "AVI":
                # MMD VFW compatible AVI: UtVideo or Raw RGB24, forced even dimensions, forced CFR, default -an
                a_flags = _video_audio_flags("none")
                if vcodec_req == "rawvideo":
                    v_flags = ["-c:v", "rawvideo", "-pix_fmt", "bgr24"]
                else:
                    v_flags = ["-c:v", "utvideo", "-pix_fmt", "yuv420p"]
                cmd.extend([*v_filter_args, *fps_flags, *v_flags, *a_flags, "-f", "avi"])

            elif fmt == "MOV":
                a_flags = _video_audio_flags("aac")
                if vcodec_req == "prores_4444":
                    cmd.extend([
                        *v_filter_args, *fps_flags,
                        "-c:v", "prores_ks", "-profile:v", "4", "-pix_fmt", "yuva444p10le",
                        *a_flags, "-movflags", "+faststart"
                    ])
                elif vcodec_req == "prores_422":
                    cmd.extend([
                        *v_filter_args, *fps_flags,
                        "-c:v", "prores_ks", "-profile:v", "2", "-pix_fmt", "yuv422p10le",
                        *a_flags, "-movflags", "+faststart"
                    ])
                elif vcodec_req == "copy":
                    cmd.extend(["-c:v", "copy", *a_flags, "-movflags", "+faststart"])
                elif will_use_gpu and gpu_info:
                    cmd.extend([*v_filter_args, *fps_flags, "-c:v", gpu_info.h264_encoder])
                    cmd.extend(self._build_gpu_quality_flags(gpu_info, crf_val))
                    cmd.extend([*a_flags, "-movflags", "+faststart"])
                    used_gpu = True
                else:
                    cmd.extend([
                        *v_filter_args, *fps_flags,
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf_val), "-threads", "0",
                        *a_flags, "-pix_fmt", "yuv420p", "-movflags", "+faststart"
                    ])

            elif fmt == "WEBM":
                a_flags = _video_audio_flags("opus")
                if vcodec_req == "copy":
                    cmd.extend(["-c:v", "copy", "-c:a", "copy"])
                elif vcodec_req == "av1" and will_use_gpu and gpu_info:
                    cmd.extend([*v_filter_args, *fps_flags, "-c:v", gpu_info.av1_encoder])
                    cmd.extend(self._build_gpu_quality_flags(gpu_info, crf_val))
                    cmd.extend(a_flags)
                    used_gpu = True
                elif vcodec_req == "av1":
                    cmd.extend([
                        *v_filter_args, *fps_flags,
                        "-c:v", "libsvtav1", "-preset", "8", "-crf", str(svt_crf),
                        "-threads", "0", "-pix_fmt", "yuv420p", *a_flags
                    ])
                else:
                    cmd.extend([
                        *v_filter_args, *fps_flags,
                        "-c:v", "libvpx-vp9", "-crf", str(vp9_crf), "-b:v", "0",
                        "-row-mt", "1", "-deadline", "good", "-cpu-used", "4",
                        "-pix_fmt", "yuv420p", *a_flags
                    ])

            elif fmt == "GIF":
                if fps and fps > 0:
                    gif_fps = max(1, min(50, int(round(fps))))
                elif info and info.video_stream and info.video_stream.fps > 0:
                    gif_fps = max(1, min(50, int(round(info.video_stream.fps))))
                else:
                    gif_fps = 15
                width_str = "iw"
                res_s = str(resolution or "original").strip().lower()
                if res_s not in ("", "original", "best", "source"):
                    digits = re.findall(r"\d+", res_s)
                    if digits:
                        width_str = digits[0]
                colors = max(2, min(256, int(gif_colors or 256)))
                palette_vf = (
                    f"fps={gif_fps},scale={width_str}:-1:flags=lanczos,"
                    f"split[s0][s1];[s0]palettegen=max_colors={colors}[p];[s1][p]paletteuse"
                )
                cmd.extend(["-vf", palette_vf, "-an", "-loop", "0", "-f", "gif"])

        cmd.append(str(temp_output))

        try:
            self._run_ffmpeg_with_progress(
                cmd,
                total_duration=total_duration,
                progress_callback=progress_callback,
                cancel_check=cancel_check
            )
        except Exception:
            if cancel_check and cancel_check():
                temp_output.unlink(missing_ok=True)
                raise

            # WebM Copy fallback to VP9 + Opus when source streams are not WebM-compatible
            if fmt == "WEBM" and vcodec_req == "copy":
                temp_output.unlink(missing_ok=True)
                fallback_webm = [
                    self.ffmpeg_path, "-y", "-i", str(input_path),
                    "-c:v", "libvpx-vp9", "-crf", str(vp9_crf), "-b:v", "0",
                    "-row-mt", "1", "-deadline", "good", "-cpu-used", "4",
                    "-pix_fmt", "yuv420p", "-c:a", "libopus", "-b:a", "192k",
                    str(temp_output),
                ]
                self._run_ffmpeg_with_progress(
                    fallback_webm,
                    total_duration=total_duration,
                    progress_callback=progress_callback,
                    cancel_check=cancel_check
                )
            elif used_gpu:
                temp_output.unlink(missing_ok=True)
                default_ac = "opus" if fmt == "WEBM" else ("copy" if fmt == "MKV" else "aac")
                a_flags = _video_audio_flags(default_ac)
                faststart_flags = ["-movflags", "+faststart"] if fmt in ("MP4", "MOV") else []
                v_filter_args = ["-vf", vf_expr] if vf_expr else []

                # Step 1 fallback: retry requested GPU encoder without hwaccel decode
                fallback_ok = False
                if gpu_info and gpu_info.has_gpu:
                    if vcodec_req == "hevc":
                        req_gpu_enc = gpu_info.hevc_encoder
                    elif vcodec_req == "av1":
                        req_gpu_enc = gpu_info.av1_encoder
                    else:
                        req_gpu_enc = gpu_info.h264_encoder
                    retry_cmd = [
                        self.ffmpeg_path, "-y", "-i", str(input_path),
                        *v_filter_args, *fps_flags,
                        "-c:v", req_gpu_enc,
                        *self._build_gpu_quality_flags(gpu_info, crf_val),
                        *a_flags,
                        *faststart_flags,
                        str(temp_output),
                    ]
                    try:
                        self._run_ffmpeg_with_progress(
                            retry_cmd,
                            total_duration=total_duration,
                            progress_callback=progress_callback,
                            cancel_check=cancel_check
                        )
                        fallback_ok = True
                    except Exception:
                        temp_output.unlink(missing_ok=True)

                # Step 2 fallback: CPU encoder matching the user's requested codec
                if not fallback_ok:
                    if vcodec_req == "hevc":
                        cpu_v_flags = ["-c:v", "libx265", "-preset", "veryfast", "-crf", str(crf_val), "-threads", "0", "-pix_fmt", "yuv420p"]
                    elif vcodec_req == "av1":
                        cpu_v_flags = ["-c:v", "libsvtav1", "-preset", "8", "-crf", str(svt_crf), "-threads", "0", "-pix_fmt", "yuv420p"]
                    else:
                        cpu_v_flags = ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf_val), "-threads", "0", "-pix_fmt", "yuv420p"]

                    cpu_cmd = [
                        self.ffmpeg_path, "-y", "-i", str(input_path),
                        *v_filter_args, *fps_flags,
                        *cpu_v_flags,
                        *a_flags,
                        *faststart_flags,
                        str(temp_output),
                    ]
                    try:
                        self._run_ffmpeg_with_progress(
                            cpu_cmd,
                            total_duration=total_duration,
                            progress_callback=progress_callback,
                            cancel_check=cancel_check
                        )
                        fallback_ok = True
                    except Exception:
                        temp_output.unlink(missing_ok=True)
                        if vcodec_req not in ("hevc", "av1"):
                            raise

                # Step 3 last-resort fallback: universal libx264 (or VP9 for WebM)
                if not fallback_ok:
                    last_v = (
                        ["-c:v", "libvpx-vp9", "-crf", str(vp9_crf), "-b:v", "0", "-pix_fmt", "yuv420p"]
                        if fmt == "WEBM"
                        else ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf_val), "-threads", "0", "-pix_fmt", "yuv420p"]
                    )
                    last_cmd = [
                        self.ffmpeg_path, "-y", "-i", str(input_path),
                        *v_filter_args, *fps_flags,
                        *last_v,
                        *a_flags,
                        *faststart_flags,
                        str(temp_output),
                    ]
                    self._run_ffmpeg_with_progress(
                        last_cmd,
                        total_duration=total_duration,
                        progress_callback=progress_callback,
                        cancel_check=cancel_check
                    )
            else:
                raise

        if temp_output.exists():
            if output_path.exists():
                output_path.unlink()
            shutil.move(str(temp_output), str(output_path))
        else:
            raise RuntimeError(f"轉檔失敗，未產生目標檔案: {output_path.name}")

        # Companion MMD WAV export for AVI [MMD] when requested and source has audio
        if fmt == "AVI" and export_mmd_wav and (info is None or info.has_audio):
            if not (cancel_check and cancel_check()):
                wav_path = output_path.with_suffix(".wav")
                wav_cmd = [
                    self.ffmpeg_path, "-y",
                    "-i", str(input_path),
                    "-vn",
                    "-c:a", "pcm_s16le",
                    "-ar", "44100",
                    "-ac", "2",
                    "-f", "wav",
                    str(wav_path),
                ]
                try:
                    self._run_ffmpeg_with_progress(
                        wav_cmd,
                        total_duration=total_duration,
                        progress_callback=None,
                        cancel_check=cancel_check,
                    )
                except Exception:
                    # Do not fail AVI output if source turned out to have no decodable audio
                    if info is not None and info.has_audio:
                        raise

        return output_path

    def compress_media(
        self,
        input_path: Path,
        output_path: Path,
        spec,  # CompressionSpec
        progress_callback: Optional[Callable[[float, str], None]] = None,
        cancel_check: Optional[Callable[[], bool]] = None,
    ) -> Path:
        """
        Compress video or audio media according to a CompressionSpec:
        - Supports CRF, ABR, CBR, and Target Size (2-Pass) modes
        - Automatically uses GPU acceleration (NVENC / QSV / AMF) when applicable with CPU fallback
        """
        from core.compressor_engine import calculate_target_size_bitrates

        output_path.parent.mkdir(parents=True, exist_ok=True)
        temp_output = output_path.with_suffix(f".tmp{output_path.suffix}")

        info = self.probe_media(input_path)
        total_duration = info.duration
        container = (spec.container or "MP4").upper()

        # Audio-only compression path
        if not info.has_video:
            a_br = spec.audio_bitrate_kbps
            if spec.rate_control == "target_size" and spec.target_size_mb and total_duration > 0:
                _, a_br = calculate_target_size_bitrates(
                    spec.target_size_mb, total_duration, has_video=False, has_audio=True
                )
            ac = (spec.audio_codec or "aac").lower()
            out_ext = output_path.suffix.lower()

            def _build_audio_cmd(codec_choice: str) -> List[str]:
                c = [self.ffmpeg_path, "-y", "-i", str(input_path), "-vn"]
                if codec_choice == "copy":
                    c.extend(["-c:a", "copy"])
                elif codec_choice == "opus":
                    c.extend(["-c:a", "libopus", "-b:a", f"{a_br}k"])
                elif codec_choice == "mp3":
                    c.extend(["-c:a", "libmp3lame", "-b:a", f"{a_br}k"])
                else:
                    c.extend(["-c:a", "aac", "-b:a", f"{a_br}k"])
                if out_ext in (".m4a", ".mp4"):
                    c.extend(["-movflags", "+faststart"])
                c.append(str(temp_output))
                return c

            cmd = _build_audio_cmd(ac)
            try:
                self._run_ffmpeg_with_progress(
                    cmd, total_duration=total_duration, progress_callback=progress_callback, cancel_check=cancel_check
                )
            except Exception:
                if ac == "copy" and not (cancel_check and cancel_check()):
                    temp_output.unlink(missing_ok=True)
                    fallback_ac = "opus" if out_ext in (".ogg", ".webm", ".opus") else ("mp3" if out_ext == ".mp3" else "aac")
                    self._run_ffmpeg_with_progress(
                        _build_audio_cmd(fallback_ac),
                        total_duration=total_duration,
                        progress_callback=progress_callback,
                        cancel_check=cancel_check,
                    )
                else:
                    raise

            if temp_output.exists():
                if output_path.exists():
                    output_path.unlink()
                shutil.move(str(temp_output), str(output_path))
                return output_path
            raise RuntimeError(f"壓縮失敗，未產生目標檔案: {output_path.name}")

        # Video compression path
        vcodec_req = (spec.video_codec or "hevc").lower()
        if container == "WEBM" and vcodec_req in ("h264", "hevc"):
            vcodec_req = "vp9"

        src_h = info.video_stream.height if info.video_stream else 0
        src_fps = info.video_stream.fps if info.video_stream else 0.0
        vf_expr = self._build_scale_vf(
            spec.resolution,
            force_even=True,
            max_height_only=bool(spec.max_height_only),
            src_height=src_h,
        )
        v_filter_args = ["-vf", vf_expr] if vf_expr else []

        fps_flags: List[str] = []
        if spec.fps and spec.fps > 0:
            if not (spec.max_fps_only and src_fps > 0 and src_fps <= spec.fps):
                fps_flags = ["-r", f"{spec.fps:g}"]

        # Audio flags
        ac = (spec.audio_codec or "aac").lower()
        a_br = int(spec.audio_bitrate_kbps or 192)
        v_br = int(spec.video_bitrate_kbps or 0)

        use_two_pass = bool(spec.two_pass or spec.rate_control == "target_size")
        if spec.rate_control == "target_size" and spec.target_size_mb and total_duration > 0:
            v_br, a_br = calculate_target_size_bitrates(
                spec.target_size_mb,
                total_duration,
                has_video=True,
                has_audio=info.has_audio,
                preferred_audio_kbps=a_br,
            )

        src_acodec = info.audio_stream.codec_name.lower() if (info and info.audio_stream) else ""
        if not info.has_audio:
            safe_a_flags = ["-an"]
            a_flags = ["-an"]
        elif container == "WEBM":
            safe_a_flags = ["-c:a", "libopus", "-b:a", f"{a_br}k"]
            if ac == "copy" and src_acodec in ("opus", "vorbis"):
                a_flags = ["-c:a", "copy"]
            else:
                a_flags = list(safe_a_flags)
        else:
            safe_a_flags = ["-c:a", "aac", "-b:a", f"{a_br}k"]
            if ac == "copy":
                a_flags = ["-c:a", "copy"]
            elif ac == "opus":
                a_flags = ["-c:a", "libopus", "-b:a", f"{a_br}k"]
            elif ac == "mp3":
                a_flags = ["-c:a", "libmp3lame", "-b:a", f"{a_br}k"]
            else:
                a_flags = list(safe_a_flags)

        faststart_flags = ["-movflags", "+faststart"] if container == "MP4" else []
        null_sink = "NUL" if sys.platform == "win32" else "/dev/null"

        # 2-Pass Target Size encoding (try fast NVENC hardware multipass first, then multi-core CPU 2-pass, then single-pass ABR)
        if use_two_pass and v_br > 0:
            gpu_multipass_ok = False
            if vcodec_req in ("h264", "hevc", "av1"):
                gpu_info = self.detect_gpu_acceleration()
                if gpu_info.has_gpu and gpu_info.backend == "nvenc":
                    enc = (
                        gpu_info.hevc_encoder if vcodec_req == "hevc"
                        else (gpu_info.av1_encoder if vcodec_req == "av1" else gpu_info.h264_encoder)
                    )
                    if enc:
                        gpu_2p_cmd = [
                            self.ffmpeg_path, "-y", "-i", str(input_path.resolve()),
                            *v_filter_args, *fps_flags,
                            "-c:v", enc, "-preset", "p4", "-tune", "hq", "-multipass", "fullres",
                            "-rc", "vbr", "-b:v", f"{v_br}k",
                            "-maxrate", f"{int(v_br * 1.5)}k", "-bufsize", f"{v_br * 2}k",
                            "-pix_fmt", "yuv420p", *a_flags, *faststart_flags,
                            str(temp_output.resolve()),
                        ]
                        try:
                            self._run_ffmpeg_with_progress(
                                gpu_2p_cmd, total_duration=total_duration,
                                progress_callback=progress_callback, cancel_check=cancel_check,
                            )
                            gpu_multipass_ok = True
                        except Exception:
                            temp_output.unlink(missing_ok=True)
                            if cancel_check and cancel_check():
                                raise

            if not gpu_multipass_ok:
                try:
                    with tempfile.TemporaryDirectory(prefix="mmd_2pass_") as pass_dir:
                        def _p1_cb(p: float, _msg: str):
                            if progress_callback:
                                progress_callback(round(p * 0.45, 1), tr("worker.pass_progress", p=1, pct=p))

                        def _p2_cb(p: float, _msg: str):
                            if progress_callback:
                                progress_callback(round(45.0 + p * 0.55, 1), tr("worker.pass_progress", p=2, pct=p))

                        if vcodec_req == "hevc":
                            # Relative stats filename inside cwd=pass_dir avoids Windows drive-letter ':' & CJK issues in x265
                            p1_cmd = [
                                self.ffmpeg_path, "-y", "-i", str(input_path.resolve()),
                                *v_filter_args, *fps_flags,
                                "-c:v", "libx265", "-preset", "fast", "-b:v", f"{v_br}k",
                                "-x265-params", "pass=1:stats=x265_2pass.log:no-slow-firstpass=1",
                                "-threads", "0", "-pix_fmt", "yuv420p", "-an", "-f", "null", null_sink,
                            ]
                            p2_cmd = [
                                self.ffmpeg_path, "-y", "-i", str(input_path.resolve()),
                                *v_filter_args, *fps_flags,
                                "-c:v", "libx265", "-preset", "fast", "-b:v", f"{v_br}k",
                                "-x265-params", "pass=2:stats=x265_2pass.log",
                                "-threads", "0", "-pix_fmt", "yuv420p", *a_flags, *faststart_flags,
                                str(temp_output.resolve()),
                            ]
                        elif vcodec_req == "av1":
                            p1_cmd = [
                                self.ffmpeg_path, "-y", "-i", str(input_path.resolve()),
                                *v_filter_args, *fps_flags,
                                "-c:v", "libsvtav1", "-preset", "8", "-b:v", f"{v_br}k",
                                "-pass", "1", "-passlogfile", "ffpass",
                                "-threads", "0", "-pix_fmt", "yuv420p", "-an", "-f", "null", null_sink,
                            ]
                            p2_cmd = [
                                self.ffmpeg_path, "-y", "-i", str(input_path.resolve()),
                                *v_filter_args, *fps_flags,
                                "-c:v", "libsvtav1", "-preset", "8", "-b:v", f"{v_br}k",
                                "-pass", "2", "-passlogfile", "ffpass",
                                "-threads", "0", "-pix_fmt", "yuv420p", *a_flags, *faststart_flags,
                                str(temp_output.resolve()),
                            ]
                        elif vcodec_req == "vp9" or container == "WEBM":
                            p1_cmd = [
                                self.ffmpeg_path, "-y", "-i", str(input_path.resolve()),
                                *v_filter_args, *fps_flags,
                                "-c:v", "libvpx-vp9", "-b:v", f"{v_br}k", "-pass", "1",
                                "-passlogfile", "ffpass", "-tile-columns", "2", "-row-mt", "1",
                                "-deadline", "good", "-cpu-used", "4", "-threads", "0",
                                "-pix_fmt", "yuv420p", "-an", "-f", "null", null_sink,
                            ]
                            p2_cmd = [
                                self.ffmpeg_path, "-y", "-i", str(input_path.resolve()),
                                *v_filter_args, *fps_flags,
                                "-c:v", "libvpx-vp9", "-b:v", f"{v_br}k", "-pass", "2",
                                "-passlogfile", "ffpass", "-tile-columns", "2", "-row-mt", "1",
                                "-deadline", "good", "-cpu-used", "4", "-threads", "0",
                                "-pix_fmt", "yuv420p", *a_flags,
                                str(temp_output.resolve()),
                            ]
                        else:
                            # H.264 / fallback 2-pass with libx264
                            p1_cmd = [
                                self.ffmpeg_path, "-y", "-i", str(input_path.resolve()),
                                *v_filter_args, *fps_flags,
                                "-c:v", "libx264", "-preset", "fast", "-b:v", f"{v_br}k",
                                "-pass", "1", "-passlogfile", "ffpass",
                                "-threads", "0", "-pix_fmt", "yuv420p", "-an", "-f", "null", null_sink,
                            ]
                            p2_cmd = [
                                self.ffmpeg_path, "-y", "-i", str(input_path.resolve()),
                                *v_filter_args, *fps_flags,
                                "-c:v", "libx264", "-preset", "fast", "-b:v", f"{v_br}k",
                                "-pass", "2", "-passlogfile", "ffpass",
                                "-threads", "0", "-pix_fmt", "yuv420p", *a_flags, *faststart_flags,
                                str(temp_output.resolve()),
                            ]

                        self._run_ffmpeg_with_progress(
                            p1_cmd, total_duration=total_duration, progress_callback=_p1_cb, cancel_check=cancel_check, cwd=pass_dir
                        )
                        self._run_ffmpeg_with_progress(
                            p2_cmd, total_duration=total_duration, progress_callback=_p2_cb, cancel_check=cancel_check, cwd=pass_dir
                        )
                except Exception:
                    if cancel_check and cancel_check():
                        raise
                    temp_output.unlink(missing_ok=True)
                    abr_enc = "libvpx-vp9" if container == "WEBM" else "libx264"
                    abr_extra = ["-tile-columns", "2", "-row-mt", "1", "-deadline", "good", "-cpu-used", "4"] if container == "WEBM" else ["-preset", "veryfast"]
                    abr_cmd = [
                        self.ffmpeg_path, "-y", "-i", str(input_path.resolve()),
                        *v_filter_args, *fps_flags,
                        "-c:v", abr_enc, *abr_extra, "-b:v", f"{v_br}k",
                        "-threads", "0", "-pix_fmt", "yuv420p",
                        *safe_a_flags, *faststart_flags,
                        str(temp_output.resolve()),
                    ]
                    self._run_ffmpeg_with_progress(
                        abr_cmd, total_duration=total_duration, progress_callback=progress_callback, cancel_check=cancel_check
                    )
        else:
            # Single-pass CRF, ABR, or CBR with GPU acceleration + CPU fallback
            crf_val = max(0, min(51, int(spec.crf)))
            svt_crf = min(63, max(0, int(round(crf_val * 1.2))))
            vp9_crf = min(63, max(0, int(round(crf_val * 1.25))))

            gpu_info = self.detect_gpu_acceleration() if vcodec_req in ("h264", "hevc", "av1") else None
            will_use_gpu = bool(gpu_info and gpu_info.has_gpu)

            def _build_rate_flags(is_gpu: bool, enc_codec: str) -> List[str]:
                if spec.rate_control == "cbr" and v_br > 0:
                    return ["-b:v", f"{v_br}k", "-minrate", f"{v_br}k", "-maxrate", f"{v_br}k", "-bufsize", f"{v_br * 2}k"]
                if spec.rate_control == "abr" and v_br > 0:
                    return ["-b:v", f"{v_br}k"]
                if is_gpu and gpu_info:
                    return self._build_gpu_quality_flags(gpu_info, crf_val)
                if enc_codec == "av1":
                    return ["-preset", "8", "-crf", str(svt_crf)]
                if enc_codec == "vp9":
                    return ["-crf", str(vp9_crf), "-b:v", "0", "-tile-columns", "2", "-row-mt", "1", "-deadline", "good", "-cpu-used", "4"]
                return ["-preset", "veryfast", "-crf", str(crf_val)]

            used_gpu = False
            enc = ""
            if will_use_gpu and gpu_info:
                enc = (
                    gpu_info.hevc_encoder if vcodec_req == "hevc"
                    else (gpu_info.av1_encoder if vcodec_req == "av1" else gpu_info.h264_encoder)
                )

            cmd = [self.ffmpeg_path, "-y", "-i", str(input_path), *v_filter_args, *fps_flags]
            if will_use_gpu and gpu_info and enc:
                rc_flags = _build_rate_flags(True, vcodec_req)
                if spec.rate_control in ("abr", "cbr") and "-pix_fmt" not in rc_flags:
                    rc_flags.extend(["-pix_fmt", "yuv420p"])
                cmd.extend(["-c:v", enc, *rc_flags, *a_flags, *faststart_flags, str(temp_output)])
                used_gpu = True
            else:
                cpu_enc = {
                    "h264": "libx264",
                    "hevc": "libx265",
                    "av1": "libsvtav1",
                    "vp9": "libvpx-vp9",
                }.get(vcodec_req, "libx264")
                rc_flags = _build_rate_flags(False, vcodec_req)
                cmd.extend(["-c:v", cpu_enc, *rc_flags, "-threads", "0", "-pix_fmt", "yuv420p", *a_flags, *faststart_flags, str(temp_output)])

            try:
                self._run_ffmpeg_with_progress(cmd, total_duration=total_duration, progress_callback=progress_callback, cancel_check=cancel_check)
            except Exception:
                if (used_gpu or ac == "copy") and not (cancel_check and cancel_check()):
                    temp_output.unlink(missing_ok=True)
                    cpu_enc = {"h264": "libx264", "hevc": "libx265", "av1": "libsvtav1", "vp9": "libvpx-vp9"}.get(vcodec_req, "libx264")
                    rc_flags = _build_rate_flags(False, vcodec_req)
                    fallback_cmd = [
                        self.ffmpeg_path, "-y", "-i", str(input_path),
                        *v_filter_args, *fps_flags,
                        "-c:v", cpu_enc, *rc_flags, "-threads", "0", "-pix_fmt", "yuv420p",
                        *safe_a_flags, *faststart_flags, str(temp_output),
                    ]
                    try:
                        self._run_ffmpeg_with_progress(
                            fallback_cmd, total_duration=total_duration, progress_callback=progress_callback, cancel_check=cancel_check
                        )
                    except Exception:
                        if vcodec_req in ("hevc", "av1") and not (cancel_check and cancel_check()):
                            temp_output.unlink(missing_ok=True)
                            last_enc = "libvpx-vp9" if container == "WEBM" else "libx264"
                            last_rc = _build_rate_flags(False, "vp9" if container == "WEBM" else "h264")
                            last_cmd = [
                                self.ffmpeg_path, "-y", "-i", str(input_path),
                                *v_filter_args, *fps_flags,
                                "-c:v", last_enc, *last_rc, "-threads", "0", "-pix_fmt", "yuv420p",
                                *safe_a_flags, *faststart_flags, str(temp_output),
                            ]
                            self._run_ffmpeg_with_progress(
                                last_cmd, total_duration=total_duration, progress_callback=progress_callback, cancel_check=cancel_check
                            )
                        else:
                            raise
                else:
                    raise

        if temp_output.exists():
            if output_path.exists():
                output_path.unlink()
            shutil.move(str(temp_output), str(output_path))
            return output_path
        raise RuntimeError(f"壓縮失敗，未產生目標檔案: {output_path.name}")

    def get_waveform_peaks(self, file_path: Path, num_points: int = 300) -> List[float]:
        """
        Extract normalized peak amplitudes (0.0 to 1.0) across the file for waveform visualization.
        Uses ffmpeg to downsample audio to mono 8kHz raw 8-bit unsigned PCM for ultra-fast reading.
        """
        try:
            cmd = [
                self.ffmpeg_path,
                "-v", "quiet",
                "-i", str(file_path),
                "-ac", "1",
                "-ar", "8000",
                "-f", "u8",
                "-"
            ]
            creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            proc = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=creationflags,
                timeout=10
            )
            raw_bytes = proc.stdout
            if not raw_bytes:
                return [0.0] * num_points

            total_samples = len(raw_bytes)
            chunk_size = max(1, total_samples // num_points)
            peaks = []

            for i in range(num_points):
                start = i * chunk_size
                end = min(total_samples, start + chunk_size)
                if start >= total_samples:
                    peaks.append(0.0)
                    continue
                chunk = raw_bytes[start:end]
                # Samples are 0-255 with 128 as silence
                max_dev = max(abs(b - 128) for b in chunk)
                norm_peak = min(1.0, max_dev / 128.0)
                peaks.append(round(norm_peak, 3))

            return peaks
        except Exception as e:
            print(f"[FFmpegEngine] get_waveform_peaks failed: {e}")
            return [0.0] * num_points

    def _run_ffmpeg_with_progress(
        self,
        cmd: List[str],
        total_duration: float,
        progress_callback: Optional[Callable[[float, str], None]] = None,
        cancel_check: Optional[Callable[[], bool]] = None,
        cwd: Optional[str] = None,
    ) -> None:
        """Execute FFmpeg process while parsing time progression and supporting cancellation."""
        creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0

        # We tell ffmpeg to output progress to stderr
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            creationflags=creationflags,
            cwd=cwd,
        )

        time_pattern = re.compile(r"time=(\d+:\d+:\d+\.\d+|\d+\.\d+)")
        last_pct = 0.0
        stderr_history = collections.deque(maxlen=40)

        try:
            while True:
                if cancel_check and cancel_check():
                    proc.kill()
                    proc.wait()
                    raise InterruptedError(tr("worker.cancelled"))

                line = proc.stderr.readline()
                if not line and proc.poll() is not None:
                    break

                if line:
                    stderr_history.append(line)
                    if progress_callback and total_duration > 0:
                        match = time_pattern.search(line)
                        if match:
                            time_str = match.group(1)
                            current_secs = parse_time_to_seconds(time_str)
                            if current_secs is not None:
                                pct = min(99.0, (current_secs / total_duration) * 100.0)
                                if pct > last_pct:
                                    last_pct = pct
                                    progress_callback(pct, tr("worker.converting_pct", pct=pct))

            returncode = proc.wait()
            if returncode != 0:
                # Capture remaining stderr if any
                remaining = proc.stderr.read()
                if remaining:
                    stderr_history.extend(remaining.splitlines())
                error_summary = "".join(stderr_history)[-600:].strip()
                raise RuntimeError(f"FFmpeg 執行錯誤 (代碼 {returncode}):\n{error_summary}")

            if progress_callback:
                progress_callback(100.0, tr("worker.convert_done"))

        except Exception:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            raise
