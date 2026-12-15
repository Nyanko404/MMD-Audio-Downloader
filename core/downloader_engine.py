"""
yt-dlp Downloader Engine for MMD Audio Downloader.
Handles multi-platform video/audio extraction, playlists, progress tracking,
speed calculation, cancellation, retry, post-download MMD WAV conversion,
and robust video+audio stream merging with FFmpeg.
"""

import os
import re
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import urlparse, urlunparse

from core.ytdlp_updater import activate_ytdlp_override, check_and_update_ytdlp

SUPPORTED_PLATFORMS_SUMMARY = (
    "YouTube", "X (Twitter)", "Facebook", "TikTok",
    "Instagram", "Bilibili", "Niconico", "Twitch", "SoundCloud",
)

_DEFAULT_HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
}

_MIRROR_HOST_REWRITES = {
    "twitter.com": "x.com",
    "www.twitter.com": "x.com",
    "mobile.twitter.com": "x.com",
    "vxtwitter.com": "x.com",
    "www.vxtwitter.com": "x.com",
    "fxtwitter.com": "x.com",
    "www.fxtwitter.com": "x.com",
    "fixvx.com": "x.com",
    "fixupx.com": "x.com",
    "m.facebook.com": "www.facebook.com",
    "instagr.am": "www.instagram.com",
}


def normalize_media_url(url: str) -> str:
    """Trim whitespace and rewrite common social share/embed mirrors for yt-dlp."""
    cleaned = str(url or "").strip()
    if not cleaned:
        return ""
    try:
        parsed = urlparse(cleaned)
        host = (parsed.hostname or "").lower()
        if host in _MIRROR_HOST_REWRITES:
            new_host = _MIRROR_HOST_REWRITES[host]
            netloc = f"{new_host}:{parsed.port}" if parsed.port else new_host
            return urlunparse(parsed._replace(netloc=netloc))
    except Exception:
        pass
    return cleaned


def _get_yt_dlp():
    """Lazy-import yt_dlp on first use to keep application startup instant."""
    activate_ytdlp_override()
    import yt_dlp
    return yt_dlp


from core.ffmpeg_engine import FFmpegEngine, MMDVerificationResult
from core.i18n import tr
from core.utils import get_unique_filename, sanitize_filename


@dataclass
class VideoFormatOption:
    format_id: str
    ext: str
    resolution: str
    height: Optional[int]
    fps: Optional[float]
    filesize: Optional[int]
    note: str


@dataclass
class ParsedMediaItem:
    url: str
    title: str
    duration: float
    thumbnail: str
    uploader: str
    extractor: str
    formats: List[VideoFormatOption] = field(default_factory=list)
    available_resolutions: List[str] = field(default_factory=list)
    is_live: bool = False
    is_playlist: bool = False
    playlist_title: Optional[str] = None
    playlist_index: Optional[int] = None
    playlist_count: Optional[int] = None


def translate_download_error(err: Exception) -> str:
    """Translate raw yt-dlp/FFmpeg/network errors into user-friendly Traditional Chinese."""
    raw = str(err)

    if "Sign in to confirm you’re not a bot" in raw or "not a bot" in raw.lower():
        return "此平台暫時觸發機器人驗證機制，請稍候重試或更新 yt-dlp。"
    if "HTTP Error 429" in raw or "Too Many Requests" in raw or "rate-limit" in raw.lower():
        return "請求過於頻繁（HTTP 429 限流），請稍候數分鐘後重試。"
    if "login required" in raw.lower() or "log in" in raw.lower() or "cookies" in raw.lower():
        return "此平台內容需要登入授權或 Cookies 才能存取，請確認該影片為公開狀態或更新 yt-dlp。"
    if "age-restricted" in raw.lower() or "nsfw" in raw.lower() or "inappropriate" in raw.lower():
        return "此內容受年齡或敏感內容限制，無法直接公開擷取。"
    if "Private video" in raw or "This video is private" in raw:
        return "此影片為私人影片或需要授權存取，無法公開下載。"
    if "Video unavailable" in raw or "not available" in raw:
        return "此影片已被刪除、設為不公開，或在您所在的地區無法播放。"
    if "HTTP Error 403" in raw or "Forbidden" in raw:
        return "下載請求被伺服器拒絕 (403 Forbidden)，請嘗試更新 yt-dlp 或稍後重試。"
    if "IncompleteRead" in raw or "RemoteDisconnected" in raw or "Connection reset" in raw:
        return "網路連線異常中斷，請檢查網路連線後重試。"
    if "Unsupported url" in raw or "is not a valid URL" in raw:
        return "無效或不支援的影音網址，請確認網址完整性。"
    if "Postprocessing: ffprobe/ffmpeg failed to merge" in raw:
        return "FFmpeg 影音串流合併失敗，請確認轉碼核心已正確安裝。"
    if "No such file or directory" in raw:
        return f"找不到目標檔案或路徑存取受阻: {raw}"

    # Return cleaned first line
    first_line = raw.splitlines()[0] if raw else "未知錯誤"
    return f"下載發生錯誤: {first_line}"


class DownloaderEngine:
    """Wrapper for yt-dlp downloading and media parsing."""

    def __init__(self, ffmpeg_engine: Optional[FFmpegEngine] = None):
        self.ffmpeg_engine = ffmpeg_engine or FFmpegEngine()

    def parse_url(
        self,
        url: str,
        cancel_check: Optional[Callable[[], bool]] = None
    ) -> List[ParsedMediaItem]:
        """
        Parse media information for a single URL or playlist without downloading.
        Returns a list of ParsedMediaItem (1 item for single media, multiple for playlists).
        """
        url = normalize_media_url(url)
        ydl_opts = {
            "quiet": True,
            "no_warnings": True,
            "extract_flat": "in_playlist",  # Extract playlist entries without downloading
            "skip_download": True,
            "ffmpeg_location": self.ffmpeg_engine.ffmpeg_path,
            "enable_file_urls": True,
            "geo_bypass": True,
            "socket_timeout": 30,
            "extractor_retries": 3,
            "http_headers": dict(_DEFAULT_HTTP_HEADERS),
        }

        try:
            yt_dlp = _get_yt_dlp()
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                if cancel_check and cancel_check():
                    raise InterruptedError("解析已取消")

                info = ydl.extract_info(url, download=False)
                if not info:
                    raise ValueError("無法解析該網址，請確認網址正確且受支援。")

                # Check if playlist
                if "entries" in info:
                    entries = list(info.get("entries") or [])
                    items = []
                    playlist_title = info.get("title", "未命名播放清單")
                    total = len(entries)

                    for idx, entry in enumerate(entries, 1):
                        if not entry:
                            continue
                        entry_url = entry.get("url") or entry.get("webpage_url") or url
                        thumb = self._select_best_thumbnail(entry)
                        item = ParsedMediaItem(
                            url=entry_url,
                            title=entry.get("title", f"第 {idx} 部影片"),
                            duration=float(entry.get("duration") or 0.0),
                            thumbnail=thumb,
                            uploader=entry.get("uploader") or entry.get("channel") or "",
                            extractor=entry.get("extractor_key") or info.get("extractor_key", ""),
                            is_playlist=True,
                            playlist_title=playlist_title,
                            playlist_index=idx,
                            playlist_count=total
                        )
                        items.append(item)
                    return items
                else:
                    # Single media item
                    formats_list = []
                    unique_heights = set()

                    for f in info.get("formats", []):
                        vcodec = f.get("vcodec", "none")
                        acodec = f.get("acodec", "none")
                        h = f.get("height")
                        if h and isinstance(h, int) and h > 0:
                            unique_heights.add(h)

                        res = f.get("resolution") or (f"{h}p" if h else "純音訊")
                        if vcodec != "none" or acodec != "none":
                            formats_list.append(VideoFormatOption(
                                format_id=f.get("format_id", ""),
                                ext=f.get("ext", ""),
                                resolution=res,
                                height=h,
                                fps=f.get("fps"),
                                filesize=f.get("filesize") or f.get("filesize_approx"),
                                note=f.get("format_note", "")
                            ))

                    # Format available resolutions
                    sorted_heights = sorted(list(unique_heights), reverse=True)
                    res_labels = ["最佳可用畫質 (自動最高)"]
                    for h in sorted_heights:
                        if h >= 2160:
                            res_labels.append(f"{h}p (4K UHD)")
                        elif h >= 1440:
                            res_labels.append(f"{h}p (2K QHD)")
                        elif h >= 1080:
                            res_labels.append(f"{h}p (Full HD)")
                        elif h >= 720:
                            res_labels.append(f"{h}p (HD)")
                        else:
                            res_labels.append(f"{h}p (SD)")

                    thumb = self._select_best_thumbnail(info)

                    return [ParsedMediaItem(
                        url=info.get("webpage_url") or url,
                        title=info.get("title", "未命名媒體"),
                        duration=float(info.get("duration") or 0.0),
                        thumbnail=thumb,
                        uploader=info.get("uploader") or info.get("channel") or "",
                        extractor=info.get("extractor_key", ""),
                        formats=formats_list,
                        available_resolutions=res_labels,
                        is_live=bool(info.get("is_live", False)),
                        is_playlist=False
                    )]
        except Exception as e:
            if isinstance(e, InterruptedError):
                raise
            raise RuntimeError(translate_download_error(e)) from e

    def _select_best_thumbnail(self, info_dict: Dict[str, Any]) -> str:
        """Select the highest resolution thumbnail URL available from yt-dlp dict."""
        direct_thumb = info_dict.get("thumbnail")
        thumbs = info_dict.get("thumbnails")

        if thumbs and isinstance(thumbs, list):
            # Sort by width or preference if available
            valid_thumbs = [t for t in thumbs if isinstance(t, dict) and t.get("url")]
            if valid_thumbs:
                # Prefer largest width or highest preference
                sorted_thumbs = sorted(
                    valid_thumbs,
                    key=lambda x: (x.get("width") or 0) * (x.get("height") or 0) + (x.get("preference") or 0),
                    reverse=True
                )
                return sorted_thumbs[0]["url"]

        return direct_thumb or ""

    def download(
        self,
        url: str,
        output_dir: Path,
        mode: str = "mmd_wav",  # "mmd_wav", "audio", "video"
        target_format: str = "WAV",
        audio_quality: str = "best",
        video_quality: str = "best",
        video_codec: str = "h264",
        audio_codec: str = "",
        custom_filename: Optional[str] = None,
        progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
        cancel_check: Optional[Callable[[], bool]] = None,
        # Advanced MMD WAV & audio options
        sample_rate: int = 44100,
        channels: int = 2,
        bit_depth: int = 16,
        flac_level: int = 5,
        volume_gain_db: float = 0.0,
        trim_start: Optional[float] = None,
        trim_end: Optional[float] = None,
        remove_silence: bool = False,
        normalize: bool = False,
        # Extended video / GIF / MMD AVI options
        fps: Optional[float] = None,
        crf: Optional[int] = None,
        gif_colors: int = 256,
        export_mmd_wav: bool = False,
    ) -> Tuple[Path, Optional[MMDVerificationResult]]:
        """
        Download media from URL.
        - mode == "mmd_wav": Downloads best audio and converts to 44.1kHz 16-bit Stereo PCM WAV with ffprobe validation.
        - mode == "audio": Downloads and converts to WAV, MP3, FLAC, M4A, etc.
        - mode == "video": Downloads video+audio streams, merges with FFmpeg into MP4/MKV/WEBM, and validates audio+video presence.
        """
        url = normalize_media_url(url)
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        downloaded_files: List[str] = []
        postprocessor_files: List[str] = []

        yt_dlp = _get_yt_dlp()
        DownloadCancelled = yt_dlp.utils.DownloadCancelled

        def ydl_progress_hook(d: Dict[str, Any]):
            if cancel_check and cancel_check():
                raise DownloadCancelled("使用者取消下載")

            status = d.get("status")
            if status == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                downloaded = d.get("downloaded_bytes") or 0
                speed = d.get("speed") or 0.0
                eta = d.get("eta") or 0

                pct = 0.0
                if total > 0:
                    pct = (downloaded / total) * 100.0

                fn = d.get("filename", "")
                is_audio_part = any(ext in fn.lower() for ext in [".m4a", ".opus", ".f251", ".f140", ".webm"]) and "video" in mode
                msg_str = tr("worker.downloading_audio_pct", pct=pct) if is_audio_part else tr("worker.downloading_pct", pct=pct)

                if progress_callback:
                    progress_callback({
                        "status": "downloading",
                        "percentage": pct,
                        "downloaded_bytes": downloaded,
                        "total_bytes": total,
                        "speed": speed,
                        "eta": eta,
                        "filename": fn,
                        "message": msg_str
                    })

            elif status == "finished":
                fn = d.get("filename")
                if fn and fn not in downloaded_files:
                    downloaded_files.append(fn)
                if progress_callback:
                    progress_callback({
                        "status": "merging",
                        "percentage": 100.0,
                        "filename": fn,
                        "message": tr("worker.merging")
                    })

        def ydl_postprocessor_hook(d: Dict[str, Any]):
            if d.get("status") == "finished":
                fp = d.get("info_dict", {}).get("filepath")
                if fp and fp not in postprocessor_files:
                    postprocessor_files.append(fp)

        # Temporary directory
        temp_dir = output_dir / ".tmp_downloads"
        temp_dir.mkdir(parents=True, exist_ok=True)
        template = "%(title).80s.%(id)s.%(ext)s"

        ydl_opts: Dict[str, Any] = {
            "outtmpl": str(temp_dir / template),
            "progress_hooks": [ydl_progress_hook],
            "postprocessor_hooks": [ydl_postprocessor_hook],
            "quiet": True,
            "no_warnings": True,
            "ffmpeg_location": self.ffmpeg_engine.ffmpeg_path,
            "enable_file_urls": True,
            "retries": 3,
            "fragment_retries": 3,
            "extractor_retries": 3,
            "file_access_retries": 3,
            "concurrent_fragment_downloads": 8,
            "http_chunk_size": 10 * 1024 * 1024,
            "buffersize": 65536,
            "continuedl": True,
            "cachedir": False,
            "geo_bypass": True,
            "socket_timeout": 30,
            "http_headers": dict(_DEFAULT_HTTP_HEADERS),
            "windowsfilenames": True,
            "noplaylist": True,
        }

        target_fmt_upper = target_format.upper()

        if mode in ("mmd_wav", "audio"):
            # Best audio only
            ydl_opts["format"] = "bestaudio/best"
        else:
            # Video mode
            clean_res = re.sub(r"[^\d]", "", video_quality) if video_quality != "best" else ""

            if target_fmt_upper == "MP4":
                # Prefer native video stream matching requested codec + native AAC (m4a) audio for fast merging
                req_vc_pref = (video_codec or "h264").lower()
                if req_vc_pref == "av1":
                    vcodec_filter = "vcodec^=av01"
                elif req_vc_pref == "hevc":
                    vcodec_filter = "vcodec^=hev1"
                else:
                    vcodec_filter = "vcodec^=avc1"

                if clean_res:
                    ydl_opts["format"] = (
                        f"bestvideo[{vcodec_filter}][height<={clean_res}]+bestaudio[ext=m4a]/"
                        f"bestvideo[ext=mp4][height<={clean_res}]+bestaudio[ext=m4a]/"
                        f"bestvideo[{vcodec_filter}][height<={clean_res}]+bestaudio/"
                        f"bestvideo[height<={clean_res}]+bestaudio/best[height<={clean_res}]/best"
                    )
                else:
                    ydl_opts["format"] = (
                        f"bestvideo[{vcodec_filter}]+bestaudio[ext=m4a]/"
                        f"bestvideo[ext=mp4]+bestaudio[ext=m4a]/"
                        f"bestvideo[{vcodec_filter}]+bestaudio/"
                        "bestvideo+bestaudio/best"
                    )
                ydl_opts["merge_output_format"] = "mp4"
                if (audio_codec or "").lower() == "copy":
                    ydl_opts["postprocessor_args"] = {"merger": ["-c:v", "copy", "-c:a", "copy", "-movflags", "+faststart"]}
                else:
                    br_map = {"best": "192k", "320k": "320k", "256k": "256k", "192k": "192k", "128k": "128k"}
                    aac_br = br_map.get((audio_quality or "best").lower(), "192k")
                    ydl_opts["postprocessor_args"] = {"merger": ["-c:v", "copy", "-c:a", "aac", "-b:a", aac_br, "-movflags", "+faststart"]}

            elif target_fmt_upper == "MKV":
                if clean_res:
                    ydl_opts["format"] = f"bestvideo[height<={clean_res}]+bestaudio/best[height<={clean_res}]/best"
                else:
                    ydl_opts["format"] = "bestvideo+bestaudio/best"
                ydl_opts["merge_output_format"] = "mkv"

            elif target_fmt_upper == "WEBM":
                if clean_res:
                    ydl_opts["format"] = f"bestvideo[ext=webm][height<={clean_res}]+bestaudio[ext=webm]/bestvideo[height<={clean_res}]+bestaudio/best[height<={clean_res}]/best"
                else:
                    ydl_opts["format"] = "bestvideo[ext=webm]+bestaudio[ext=webm]/bestvideo+bestaudio/best"
                ydl_opts["merge_output_format"] = "webm"
            elif target_fmt_upper in ("AVI", "MOV", "GIF"):
                if clean_res and target_fmt_upper != "GIF":
                    ydl_opts["format"] = f"bestvideo[height<={clean_res}]+bestaudio/best[height<={clean_res}]/best"
                else:
                    ydl_opts["format"] = "bestvideo+bestaudio/best"
                ydl_opts["merge_output_format"] = "mkv"
            else:
                ydl_opts["format"] = "bestvideo+bestaudio/best"
                ydl_opts["merge_output_format"] = target_format.lower()

        try:
            yt_dlp = _get_yt_dlp()
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                if not info:
                    raise RuntimeError("下載未能取得媒體資料。")

                title = custom_filename or info.get("title", "media")
                title_clean = sanitize_filename(title)[:100]

                # Locate the downloaded / merged file:
                raw_downloaded = None

                # 1. Check postprocessor output (merged file)
                for pp_file in reversed(postprocessor_files):
                    p = Path(pp_file)
                    if p.exists() and p.stat().st_size > 0:
                        raw_downloaded = p
                        break

                # 2. Check requested_downloads
                if not raw_downloaded and "requested_downloads" in info:
                    for rd in info["requested_downloads"]:
                        fp = rd.get("filepath")
                        if fp and Path(fp).exists():
                            raw_downloaded = Path(fp)
                            break

                # 3. Check prepared filename
                if not raw_downloaded:
                    prep_fn = ydl.prepare_filename(info)
                    if prep_fn and Path(prep_fn).exists():
                        raw_downloaded = Path(prep_fn)

                # 4. Check downloaded_files
                if not raw_downloaded:
                    for df in reversed(downloaded_files):
                        p = Path(df)
                        if p.exists() and p.stat().st_size > 0:
                            raw_downloaded = p
                            break

                # 5. Fallback search in temp_dir
                if not raw_downloaded:
                    cands = sorted(temp_dir.glob(f"*{info.get('id', '')}*"), key=os.path.getmtime, reverse=True)
                    if cands:
                        raw_downloaded = cands[0]
                    else:
                        all_files = sorted(temp_dir.glob("*"), key=os.path.getmtime, reverse=True)
                        if all_files:
                            raw_downloaded = all_files[0]
                        else:
                            raise FileNotFoundError("找不到下載後的檔案，請重試或確認磁碟空間充足。")

                # Post-processing by Mode:
                if mode == "mmd_wav":
                    if progress_callback:
                        progress_callback({"status": "converting", "message": tr("worker.converting_mmd_wav")})

                    final_path = get_unique_filename(output_dir / f"{title_clean}.wav")

                    verification = self.ffmpeg_engine.convert_to_mmd_wav(
                        input_path=raw_downloaded,
                        output_path=final_path,
                        sample_rate=sample_rate,
                        channels=channels,
                        volume_gain_db=volume_gain_db,
                        trim_start=trim_start,
                        trim_end=trim_end,
                        remove_silence=remove_silence,
                        normalize=normalize,
                        progress_callback=lambda p, msg: progress_callback({"status": "converting", "percentage": p, "message": msg}) if progress_callback else None,
                        cancel_check=cancel_check
                    )

                    try:
                        raw_downloaded.unlink()
                    except Exception:
                        pass

                    return final_path, verification

                elif mode == "audio":
                    if target_format.upper() == "M4A" and (audio_codec or "").lower() in ("mp4", "mp4_audio"):
                        final_ext = "mp4"
                    else:
                        final_ext = target_format.lower()
                    final_path = get_unique_filename(output_dir / f"{title_clean}.{final_ext}")

                    if progress_callback:
                        progress_callback({"status": "converting", "message": tr("worker.converting_fmt", fmt=target_format.upper())})

                    self.ffmpeg_engine.convert_media(
                        input_path=raw_downloaded,
                        output_path=final_path,
                        target_format=target_format,
                        quality=audio_quality,
                        audio_codec=audio_codec or None,
                        progress_callback=lambda p, msg: progress_callback({"status": "converting", "percentage": p, "message": msg}) if progress_callback else None,
                        cancel_check=cancel_check,
                        sample_rate=sample_rate if target_format.upper() in ("WAV", "FLAC") else None,
                        channels=channels,
                        bit_depth=bit_depth,
                        flac_level=flac_level
                    )

                    try:
                        raw_downloaded.unlink()
                    except Exception:
                        pass

                    return final_path, None

                else:
                    # Video mode
                    ext = target_format.lower() if target_format else raw_downloaded.suffix.lstrip(".")
                    final_path = get_unique_filename(output_dir / f"{title_clean}.{ext}")

                    # Check stream completeness with ffprobe
                    probe_raw = self.ffmpeg_engine.probe_media(raw_downloaded)
                    raw_ext = raw_downloaded.suffix.lower().lstrip(".")
                    req_vcodec = (video_codec or "h264").lower()
                    req_acodec = (audio_codec or "").lower()
                    actual_vcodec = probe_raw.video_stream.codec_name.lower() if probe_raw.video_stream else ""
                    actual_acodec = probe_raw.audio_stream.codec_name.lower() if probe_raw.audio_stream else ""

                    # Determine if user explicitly requested a different video codec, FPS, CRF, or transcode-only format
                    codec_aliases = {
                        "h264": {"h264", "avc1", "avc"},
                        "hevc": {"hevc", "h265", "hev1", "hvc1"},
                        "av1": {"av1", "av01"},
                        "vp9": {"vp9", "vp09"},
                    }
                    must_transcode_format = (
                        ext in ("avi", "gif")
                        or (ext == "mov" and req_vcodec.startswith("prores"))
                        or (req_vcodec != "copy" and ((fps is not None and fps > 0) or crf is not None))
                    )
                    needs_video_transcode = must_transcode_format or (
                        req_vcodec in codec_aliases
                        and actual_vcodec
                        and actual_vcodec not in codec_aliases[req_vcodec]
                        and req_vcodec != "copy"
                    )
                    # Determine if audio needs transcode to satisfy requested audio_codec or MP4 compatibility
                    br_map = {"best": "192k", "320k": "320k", "256k": "256k", "192k": "192k", "128k": "128k"}
                    br_bps_map = {"320k": 320000, "256k": 256000, "192k": 192000, "128k": 128000}
                    aq_lower = (audio_quality or "best").lower()
                    aac_br = br_map.get(aq_lower, "192k")
                    merger_encoded_audio = bool(postprocessor_files and ext == "mp4" and req_acodec != "copy")
                    needs_audio_transcode = False
                    if probe_raw.has_audio:
                        if req_acodec == "flac" and actual_acodec != "flac":
                            needs_audio_transcode = True
                        elif req_acodec == "opus" and actual_acodec != "opus":
                            needs_audio_transcode = True
                        elif req_acodec == "pcm" and not actual_acodec.startswith("pcm_"):
                            needs_audio_transcode = True
                        elif req_acodec in ("none", "an"):
                            needs_audio_transcode = True
                        elif req_acodec == "aac" and not merger_encoded_audio:
                            if actual_acodec != "aac":
                                needs_audio_transcode = True
                            elif aq_lower in br_bps_map:
                                src_bps = probe_raw.audio_stream.bit_rate if probe_raw.audio_stream else 0
                                target_bps = br_bps_map[aq_lower]
                                if src_bps <= 0 or abs(src_bps - target_bps) / float(target_bps) > 0.15:
                                    needs_audio_transcode = True
                        elif not req_acodec and ext == "mp4" and actual_acodec not in ("aac", "mp3"):
                            needs_audio_transcode = True

                    # Case 1: Video codec / format explicitly requires GPU/CPU transcoding
                    if needs_video_transcode:
                        gpu_info = self.ffmpeg_engine.detect_gpu_acceleration()
                        badge = f" (⚡ {gpu_info.name})" if gpu_info.has_gpu else " (多核心 CPU)"
                        if progress_callback:
                            progress_callback({"status": "converting", "message": f"正在以高速{badge}編碼 {req_vcodec.upper()} {ext.upper()}..."})
                        default_ac = "none" if ext == "avi" else ("opus" if ext == "webm" else ("copy" if ext == "mkv" else "aac"))
                        self.ffmpeg_engine.convert_media(
                            input_path=raw_downloaded,
                            output_path=final_path,
                            target_format=target_format,
                            quality=audio_quality,
                            progress_callback=lambda p, msg: progress_callback({"status": "converting", "percentage": p, "message": msg}) if progress_callback else None,
                            cancel_check=cancel_check,
                            video_codec=req_vcodec,
                            audio_codec=req_acodec or default_ac,
                            resolution=video_quality if video_quality != "best" else "original",
                            fps=fps,
                            crf=crf,
                            gif_colors=gif_colors,
                            export_mmd_wav=export_mmd_wav,
                        )
                        try:
                            raw_downloaded.unlink()
                        except Exception:
                            pass

                    # Case 2: Downloaded file is already the requested container & video codec matches
                    elif raw_ext == ext and not needs_audio_transcode:
                        # ZERO transcode needed! Direct instant file move!
                        if final_path.exists():
                            final_path.unlink()
                        shutil.move(str(raw_downloaded), str(final_path))

                    else:
                        # Case 3: Fast stream-copy remux (or audio-only transcode while copying video track)
                        if progress_callback:
                            progress_callback({"status": "converting", "message": f"正在快速封裝至 {ext.upper()} (影像無損拷貝)..."})

                        if req_acodec == "copy":
                            a_cmd = ["-c:a", "copy"]
                        elif req_acodec in ("none", "an"):
                            a_cmd = ["-an"]
                        elif req_acodec == "flac":
                            a_cmd = ["-c:a", "flac", "-compression_level", str(max(0, min(8, flac_level)))]
                        elif req_acodec == "opus":
                            a_cmd = ["-c:a", "libopus", "-b:a", aac_br]
                        elif req_acodec == "pcm":
                            a_cmd = ["-c:a", "pcm_s16le", "-ar", "44100", "-ac", "2"]
                        elif req_acodec == "aac" or ext == "mp4":
                            a_cmd = ["-c:a", "aac", "-b:a", aac_br]
                        else:
                            a_cmd = ["-c:a", "copy"]

                        fast_remux_cmd = [
                            self.ffmpeg_engine.ffmpeg_path, "-y",
                            "-i", str(raw_downloaded),
                            "-c:v", "copy",
                            *a_cmd,
                        ]
                        if ext in ("mp4", "mov"):
                            fast_remux_cmd.extend(["-movflags", "+faststart"])
                        fast_remux_cmd.append(str(final_path))

                        remux_success = False
                        try:
                            self.ffmpeg_engine._run_ffmpeg_with_progress(
                                fast_remux_cmd,
                                total_duration=probe_raw.duration,
                                progress_callback=lambda p, msg: progress_callback({"status": "converting", "percentage": p, "message": msg}) if progress_callback else None,
                                cancel_check=cancel_check
                            )
                            if final_path.exists() and final_path.stat().st_size > 0:
                                remux_success = True
                                try:
                                    raw_downloaded.unlink()
                                except Exception:
                                    pass
                        except Exception:
                            remux_success = False

                        if not remux_success:
                            gpu_info = self.ffmpeg_engine.detect_gpu_acceleration()
                            badge = f" (⚡ {gpu_info.name})" if gpu_info.has_gpu else " (多核心 CPU)"
                            if progress_callback:
                                progress_callback({"status": "converting", "message": f"正在以高速{badge}編碼 {ext.upper()}..."})
                            default_ac = "none" if ext == "avi" else ("opus" if ext == "webm" else ("copy" if ext == "mkv" else "aac"))
                            self.ffmpeg_engine.convert_media(
                                input_path=raw_downloaded,
                                output_path=final_path,
                                target_format=target_format,
                                quality=audio_quality,
                                progress_callback=lambda p, msg: progress_callback({"status": "converting", "percentage": p, "message": msg}) if progress_callback else None,
                                cancel_check=cancel_check,
                                video_codec=req_vcodec,
                                audio_codec=req_acodec or default_ac,
                                resolution=video_quality if video_quality != "best" else "original",
                                fps=fps,
                                crf=crf,
                                gif_colors=gif_colors,
                                export_mmd_wav=export_mmd_wav,
                            )
                            try:
                                raw_downloaded.unlink()
                            except Exception:
                                pass

                    # Final verification of video and audio streams
                    final_probe = self.ffmpeg_engine.probe_media(final_path)
                    if not final_probe.has_video:
                        raise RuntimeError("下載後的影片檔案缺少影像串流！")

                    return final_path, None

        except Exception as e:
            # Clean up temporary downloaded files on error
            for f in downloaded_files + postprocessor_files:
                p = Path(f)
                if p.exists():
                    try:
                        p.unlink()
                    except Exception:
                        pass
            if isinstance(e, (InterruptedError, DownloadCancelled)):
                raise InterruptedError("使用者已取消下載作業。")
            raise RuntimeError(translate_download_error(e)) from e
        finally:
            try:
                if temp_dir.exists() and not list(temp_dir.iterdir()):
                    temp_dir.rmdir()
            except Exception:
                pass

    @staticmethod
    def update_ytdlp(force: bool = True) -> Tuple[bool, str]:
        """Check PyPI and hot-update yt-dlp to the latest release in both dev and frozen builds."""
        ok, _updated, _ver, msg = check_and_update_ytdlp(force=force, auto_install=True)
        return ok, msg
