"""
Automated PyInstaller Build Script for MMD Audio Downloader.
Defaults to instant-launch --onedir portable distribution (opens in < 1 second
with zero %TEMP% extraction overhead). Pass `--onefile` to build a single-file archive.
"""

import hashlib
import shutil
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

# Ensure UTF-8 stdout on Windows terminals
if sys.stdout.encoding.lower() != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def _create_shortcut(shortcut_path: Path, target_exe: Path, icon_path: Path):
    """Create a Windows .lnk shortcut pointing to the instant-launch executable."""
    if sys.platform != "win32":
        return
    ps_script = (
        f'$ws = New-Object -ComObject WScript.Shell; '
        f'$sc = $ws.CreateShortcut("{shortcut_path}"); '
        f'$sc.TargetPath = "{target_exe}"; '
        f'$sc.WorkingDirectory = "{target_exe.parent}"; '
        f'$sc.IconLocation = "{icon_path}"; '
        f'$sc.Save()'
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", ps_script], check=False)


def _package_self_caching_single_exe(
    root_dir: Path,
    dist_app_dir: Path,
    out_exe_path: Path,
    icon_path: Path,
):
    """Wrap the --onedir payload into a self-caching single-file standalone EXE."""
    if sys.platform != "win32":
        raise RuntimeError("Self-caching Windows EXE packager requires Windows.")

    csc_path = Path(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe")
    if not csc_path.is_file():
        raise FileNotFoundError(f"找不到 .NET C# 編譯器: {csc_path}")

    stub_cs = root_dir / "tools" / "launcher_stub.cs"
    if not stub_cs.is_file():
        raise FileNotFoundError(f"找不到啟動器原始碼: {stub_cs}")

    build_dir = root_dir / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    stub_exe = build_dir / "launcher_stub.exe"
    payload_zip = build_dir / "payload.zip"

    print("[Build] 正在編譯原生 Material 3 啟動器 (launcher_stub.exe)...")
    csc_cmd = [
        str(csc_path),
        "/nologo",
        "/target:winexe",
        "/optimize+",
        "/platform:x64",
        f"/win32icon:{icon_path}",
        "/reference:System.IO.Compression.dll",
        "/reference:System.IO.Compression.FileSystem.dll",
        f"/out:{stub_exe}",
        str(stub_cs),
    ]
    subprocess.run(csc_cmd, check=True)

    print(f"[Build] 正在壓縮執行環境至 {payload_zip.name}...")
    if payload_zip.exists():
        payload_zip.unlink()

    with zipfile.ZipFile(payload_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=3) as zf:
        for item in sorted(dist_app_dir.rglob("*")):
            if item.is_file():
                rel = item.relative_to(dist_app_dir).as_posix()
                zf.write(item, rel)

    hasher = hashlib.sha256()
    with payload_zip.open("rb") as pf:
        while True:
            chunk = pf.read(1024 * 1024)
            if not chunk:
                break
            hasher.update(chunk)
    build_id = hasher.hexdigest()[:16].encode("ascii")

    stub_size = stub_exe.stat().st_size
    payload_size = payload_zip.stat().st_size
    magic = b"MMDPACKV1" + (b"\x00" * 7)
    trailer = struct.pack("<qq16s16s", stub_size, payload_size, build_id, magic)

    print(f"[Build] 正在封裝單一執行檔: {out_exe_path} (buildId={build_id.decode('ascii')})...")
    with out_exe_path.open("wb") as out_f:
        with stub_exe.open("rb") as sf:
            shutil.copyfileobj(sf, out_f, 1024 * 1024)
        with payload_zip.open("rb") as pf:
            shutil.copyfileobj(pf, out_f, 1024 * 1024)
        out_f.write(trailer)

    size_mb = out_exe_path.stat().st_size / (1024 * 1024)
    print(f"[Build] 單一執行檔封裝完成: {out_exe_path} ({size_mb:.1f} MB)")


def build(onefile: bool = False, onedir_only: bool = False, repack_only: bool = False):
    root_dir = Path(__file__).resolve().parent
    dist_dir = root_dir / "dist"
    app_name = "MMD_Audio_Downloader"

    if repack_only and not onefile:
        dist_app_dir = dist_dir / app_name
        icon_path = root_dir / "assets" / "app_icon.ico"
        if not (dist_app_dir / f"{app_name}.exe").is_file():
            raise RuntimeError(f"找不到既有 --onedir 輸出，無法 repack: {dist_app_dir}")
        standalone_exe = dist_dir / f"{app_name}.exe"
        _package_self_caching_single_exe(root_dir, dist_app_dir, standalone_exe, icon_path)
        return

    mode_label = "Single-File (--onefile)" if onefile else "Instant-Launch Portable (--onedir)"
    print("=========================================================")
    print(f"  MMD Audio Downloader - Building {mode_label}")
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

    # 3. PyInstaller Command Arguments
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile" if onefile else "--onedir",
        "--windowed",  # No console window for GUI
        f"--name={app_name}",
        f"--icon={str(icon_path)}",
        f"--add-data={str(root_dir / 'assets')};assets",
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
    ]
    if onefile:
        cmd.extend([
            f"--add-binary={str(ffmpeg_bin)};bin",
            f"--add-binary={str(ffprobe_bin)};bin",
        ])
    cmd.append(str(root_dir / "main.py"))

    print(f"[Build] 正在執行 PyInstaller 打包程式 ({mode_label})...")
    subprocess.run(cmd, check=True)

    if onefile:
        exe_path = dist_dir / f"{app_name}.exe"
        if not exe_path.is_file():
            raise RuntimeError(f"打包完成但未找到主程式: {exe_path}")
        size_mb = exe_path.stat().st_size / (1024 * 1024)
        print("\n=========================================================")
        print("  [SUCCESS] Windows Single-File EXE Complete!")
        print(f"  EXE Path: {exe_path} ({size_mb:.1f} MB)")
        print("=========================================================")
    else:
        dist_app_dir = dist_dir / app_name
        target_bin_dir = dist_app_dir / "bin"
        target_bin_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ffmpeg_bin, target_bin_dir / "ffmpeg.exe")
        shutil.copy2(ffprobe_bin, target_bin_dir / "ffprobe.exe")
        shutil.copytree(root_dir / "assets", dist_app_dir / "assets", dirs_exist_ok=True)

        exe_path = dist_app_dir / f"{app_name}.exe"
        if not exe_path.is_file():
            raise RuntimeError(f"打包完成但未找到主程式: {exe_path}")

        shortcut_path = dist_dir / "MMD Audio Downloader.lnk"
        _create_shortcut(shortcut_path, exe_path, dist_app_dir / "assets" / "app_icon.ico")

        standalone_exe = None
        if not onedir_only:
            standalone_exe = dist_dir / f"{app_name}.exe"
            _package_self_caching_single_exe(root_dir, dist_app_dir, standalone_exe, icon_path)

        print("\n=========================================================")
        print("  [SUCCESS] Instant-Launch Portable Build Complete!")
        print(f"  Portable Dir:  {dist_app_dir}")
        if standalone_exe:
            print(f"  Single EXE:    {standalone_exe}")
        print(f"  Shortcut Path: {shortcut_path}")
        print("=========================================================")


if __name__ == "__main__":
    build(
        onefile=("--onefile" in sys.argv),
        onedir_only=("--onedir-only" in sys.argv),
        repack_only=("--repack-only" in sys.argv),
    )
