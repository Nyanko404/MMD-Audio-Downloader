"""
Automated PyInstaller Build Script for MMD Audio Downloader.
Packages a complete standalone single-file Windows executable (.exe) with bundled
FFmpeg, ffprobe, yt-dlp, fonts, and vector assets.
"""

import shutil
import subprocess
import sys
from pathlib import Path

# Ensure UTF-8 stdout on Windows terminals
if sys.stdout.encoding.lower() != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def build():
    root_dir = Path(__file__).resolve().parent
    dist_dir = root_dir / "dist"
    app_name = "MMD_Audio_Downloader"

    print("=========================================================")
    print("  MMD Audio Downloader - Building Standalone Single EXE  ")
    print("=========================================================")

    # 1. Terminate any running instances to avoid Windows file lock errors
    if sys.platform == "win32":
        try:
            subprocess.run(["taskkill", "/F", "/IM", "MMD_Audio_Downloader.exe"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(["taskkill", "/F", "/IM", "ffmpeg.exe"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(["taskkill", "/F", "/IM", "ffprobe.exe"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass

    # 2. Verify required source files and assets
    icon_path = root_dir / "assets" / "app_icon.ico"
    if not icon_path.exists():
        raise FileNotFoundError(f"找不到圖示檔案: {icon_path}")

    ffmpeg_bin = root_dir / "bin" / "ffmpeg.exe"
    ffprobe_bin = root_dir / "bin" / "ffprobe.exe"
    if not ffmpeg_bin.exists() or not ffprobe_bin.exists():
        raise FileNotFoundError("找不到 bin/ffmpeg.exe 或 bin/ffprobe.exe，請先放入 bin 資料夾中！")

    # Clean obsolete onedir output folder if present
    old_onedir = dist_dir / app_name
    if old_onedir.is_dir():
        print(f"[Build] 移除舊版資料夾式打包目錄: {old_onedir}")
        shutil.rmtree(old_onedir, ignore_errors=True)

    # 3. PyInstaller Command Arguments (--onefile standalone executable)
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",  # No console window for GUI
        f"--name={app_name}",
        f"--icon={str(icon_path)}",
        f"--add-data={str(root_dir / 'assets')};assets",
        f"--add-binary={str(ffmpeg_bin)};bin",
        f"--add-binary={str(ffprobe_bin)};bin",
        # Explicit hidden imports
        "--hidden-import=PySide6.QtCore",
        "--hidden-import=PySide6.QtWidgets",
        "--hidden-import=PySide6.QtGui",
        "--hidden-import=PySide6.QtSvg",
        "--hidden-import=PySide6.QtMultimedia",
        "--hidden-import=yt_dlp",
        "--hidden-import=yt_dlp.extractor",
        "--hidden-import=yt_dlp.extractor._extractors",
        "--hidden-import=yt_dlp.downloader",
        "--hidden-import=yt_dlp.postprocessor",
        str(root_dir / "main.py")
    ]

    print("[Build] 正在執行 PyInstaller 單檔打包程式 (含內嵌 FFmpeg 與字型圖示資源)...")
    subprocess.run(cmd, check=True)

    # 4. Verification of output
    exe_path = dist_dir / f"{app_name}.exe"
    if not exe_path.is_file():
        raise RuntimeError(f"打包完成但未找到主程式: {exe_path}")

    size_mb = exe_path.stat().st_size / (1024 * 1024)
    print("\n=========================================================")
    print("  [SUCCESS] Windows Standalone Single-File EXE Complete! ")
    print(f"  EXE Path: {exe_path} ({size_mb:.1f} MB)")
    print("=========================================================")


if __name__ == "__main__":
    build()
