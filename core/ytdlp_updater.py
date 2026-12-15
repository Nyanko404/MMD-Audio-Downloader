"""
Automatic yt-dlp updater and runtime hot-override loader for MMD Audio Downloader.
Fetches the latest pure-Python yt-dlp wheel from PyPI, verifies SHA-256 integrity,
safely extracts `yt_dlp/` into a persistent user-data override directory, and
prepends it to `sys.path` so both source and frozen PyInstaller builds can
automatically stay up to date with platform extractor changes (YouTube, X, FB,
TikTok, Instagram, Bilibili, Niconico, etc.).
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional, Tuple

from core.config import ConfigManager

PYPI_YTDLP_JSON_URL = "https://pypi.org/pypi/yt-dlp/json"
_USER_AGENT = "MMD-Audio-Downloader/2.5.5 (+https://github.com/Nyanko404/MMD-Audio-Downloader)"


def get_ytdlp_override_dir() -> Path:
    """Return the persistent directory storing hot-updated yt_dlp package files."""
    cfg_mgr = ConfigManager()
    return cfg_mgr.config_path.parent / "yt_dlp_override"


def activate_ytdlp_override(override_dir: Optional[Path] = None) -> bool:
    """Prepend the override directory to sys.path if a valid yt_dlp package exists there."""
    target = Path(override_dir) if override_dir is not None else get_ytdlp_override_dir()
    init_file = target / "yt_dlp" / "__init__.py"
    if not init_file.is_file():
        return False
    target_str = str(target)
    if target_str in sys.path:
        sys.path.remove(target_str)
    sys.path.insert(0, target_str)
    return True


def _purge_loaded_ytdlp_modules() -> None:
    """Unload cached yt_dlp modules so the next import picks up the override."""
    for name in list(sys.modules.keys()):
        if name == "yt_dlp" or name.startswith("yt_dlp."):
            sys.modules.pop(name, None)


def parse_version_tuple(ver: str) -> Tuple[int, ...]:
    """Parse a CalVer/SemVer version string like '2026.03.17' into a comparable int tuple."""
    parts = []
    for seg in str(ver).strip().lstrip("vV").split("."):
        digits = "".join(ch for ch in seg if ch.isdigit())
        if digits:
            parts.append(int(digits))
        else:
            break
    return tuple(parts)


def get_installed_ytdlp_version() -> str:
    """Return the active yt_dlp.__version__ (preferring override if present)."""
    activate_ytdlp_override()
    import yt_dlp.version

    return str(getattr(yt_dlp.version, "__version__", "0.0.0"))


def fetch_latest_ytdlp_release(timeout: float = 10.0) -> Tuple[str, str, str]:
    """
    Query PyPI JSON API for the latest yt-dlp release wheel.
    Returns (version, wheel_url, sha256_hex).
    """
    req = urllib.request.Request(
        PYPI_YTDLP_JSON_URL,
        headers={"User-Agent": _USER_AGENT, "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    info = data.get("info") or {}
    latest_ver = str(info.get("version") or "").strip()
    urls = data.get("urls") or []
    wheel_entry = None
    for entry in urls:
        filename = str(entry.get("filename") or "")
        if entry.get("packagetype") == "bdist_wheel" and filename.endswith("py3-none-any.whl"):
            wheel_entry = entry
            break

    if not latest_ver or not wheel_entry or not wheel_entry.get("url"):
        raise RuntimeError("PyPI 未回傳有效的 yt-dlp wheel 發行資訊")

    sha256_hex = str((wheel_entry.get("digests") or {}).get("sha256") or "").strip().lower()
    return latest_ver, str(wheel_entry["url"]), sha256_hex


def download_and_install_ytdlp_wheel(
    wheel_url: str,
    expected_sha256: str = "",
    override_dir: Optional[Path] = None,
    timeout: float = 60.0,
) -> Path:
    """
    Download a yt-dlp pure-Python wheel, verify SHA-256, safely extract `yt_dlp/`
    into staging, atomically swap into `override_dir`, and activate it.
    """
    target_dir = Path(override_dir) if override_dir is not None else get_ytdlp_override_dir()
    target_dir.parent.mkdir(parents=True, exist_ok=True)
    staging_dir = target_dir.with_name(f"{target_dir.name}_staging")
    backup_dir = target_dir.with_name(f"{target_dir.name}_old")

    with tempfile.NamedTemporaryFile(suffix=".whl", delete=False) as tmp_f:
        tmp_whl = Path(tmp_f.name)

    try:
        req = urllib.request.Request(wheel_url, headers={"User-Agent": _USER_AGENT})
        hasher = hashlib.sha256()
        with urllib.request.urlopen(req, timeout=timeout) as resp, open(tmp_whl, "wb") as out_f:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                hasher.update(chunk)
                out_f.write(chunk)

        if expected_sha256:
            actual_sha = hasher.hexdigest().lower()
            if actual_sha != expected_sha256.lower():
                raise ValueError(
                    f"yt-dlp 封包 SHA-256 校驗失敗（預期 {expected_sha256}，實際 {actual_sha}）"
                )

        shutil.rmtree(staging_dir, ignore_errors=True)
        staging_dir.mkdir(parents=True, exist_ok=True)
        staging_root = staging_dir.resolve()

        with zipfile.ZipFile(tmp_whl, "r") as zf:
            for member in zf.infolist():
                norm_name = member.filename.replace("\\", "/")
                if not norm_name.startswith("yt_dlp/") or norm_name.endswith("/"):
                    continue
                if norm_name.startswith("/") or ".." in Path(norm_name).parts:
                    raise ValueError(f"Unsafe archive member path: {member.filename}")
                dest = (staging_dir / norm_name).resolve()
                if staging_root not in dest.parents:
                    raise ValueError(f"Zip-slip path rejected: {member.filename}")
                dest.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(member, "r") as src, open(dest, "wb") as dst:
                    shutil.copyfileobj(src, dst)

        if not (staging_dir / "yt_dlp" / "__init__.py").is_file():
            raise RuntimeError("解壓後的 yt_dlp 套件缺少 __init__.py")

        shutil.rmtree(backup_dir, ignore_errors=True)
        if target_dir.exists():
            target_dir.rename(backup_dir)
        staging_dir.rename(target_dir)
        shutil.rmtree(backup_dir, ignore_errors=True)

        _purge_loaded_ytdlp_modules()
        activate_ytdlp_override(target_dir)
        return target_dir
    except Exception:
        shutil.rmtree(staging_dir, ignore_errors=True)
        if not target_dir.exists() and backup_dir.exists():
            try:
                backup_dir.rename(target_dir)
            except Exception:
                pass
        raise
    finally:
        try:
            tmp_whl.unlink(missing_ok=True)
        except Exception:
            pass


def _within_check_interval(last_checked_iso: str, min_interval_hours: int) -> bool:
    if not last_checked_iso or min_interval_hours <= 0:
        return False
    try:
        last_dt = datetime.fromisoformat(last_checked_iso)
        if last_dt.tzinfo is None:
            last_dt = last_dt.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - last_dt) < timedelta(hours=min_interval_hours)
    except Exception:
        return False


def check_and_update_ytdlp(
    force: bool = False,
    auto_install: bool = True,
    min_interval_hours: int = 24,
    override_dir: Optional[Path] = None,
) -> Tuple[bool, bool, str, str]:
    """
    Check PyPI for a newer yt-dlp release and optionally install it to the hot-override directory.
    Returns (ok, updated, active_version, message).
    """
    try:
        activate_ytdlp_override(override_dir)
        current_ver = get_installed_ytdlp_version()
    except Exception:
        current_ver = "0.0.0"

    cfg_mgr = ConfigManager()
    cfg = cfg_mgr.get()

    if not force and _within_check_interval(getattr(cfg, "ytdlp_last_checked", ""), min_interval_hours):
        return True, False, current_ver, f"yt-dlp 已是最新版本 (v{current_ver})"

    try:
        latest_ver, wheel_url, sha256_hex = fetch_latest_ytdlp_release()
        cfg.ytdlp_last_checked = datetime.now(timezone.utc).isoformat()
        cfg_mgr.save(cfg)

        if parse_version_tuple(latest_ver) > parse_version_tuple(current_ver):
            if not auto_install:
                return True, False, current_ver, f"偵測到 yt-dlp 新版本 v{latest_ver}（目前 v{current_ver}）"
            download_and_install_ytdlp_wheel(
                wheel_url=wheel_url,
                expected_sha256=sha256_hex,
                override_dir=override_dir,
            )
            new_ver = get_installed_ytdlp_version()
            return True, True, new_ver, f"yt-dlp 已自動更新至 v{new_ver}（原 v{current_ver}）！"

        return True, False, current_ver, f"yt-dlp 已是最新版本 (v{current_ver})"
    except Exception as e:
        return False, False, current_ver, f"yt-dlp 檢查更新失敗: {e}"
