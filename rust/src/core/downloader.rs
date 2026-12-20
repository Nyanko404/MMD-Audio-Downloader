use crate::core::config::{load_config, local_data_dir, save_config};
use crate::core::ffmpeg::{ConvertOptions, FFmpegEngine, MmdWavOptions};
use crate::core::url_utils::{
    normalize_media_url, sanitize_filename, translate_download_error, unique_output_path,
};
use chrono::{DateTime, Duration, Utc};
use serde_json::Value;
use std::fs::{self, File};
use std::io::{BufRead, BufReader, Write};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::{Arc, OnceLock};

#[cfg(windows)]
use std::os::windows::process::CommandExt;

#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x08000000;

const GITHUB_YTDLP_STABLE_API: &str =
    "https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest";
const GITHUB_YTDLP_NIGHTLY_API: &str =
    "https://api.github.com/repos/yt-dlp/yt-dlp-nightly-builds/releases/latest";
const GITHUB_YTDLP_MASTER_API: &str =
    "https://api.github.com/repos/yt-dlp/yt-dlp-master-builds/releases/latest";

static JOB_COUNTER: AtomicU64 = AtomicU64::new(1);
static JS_RUNTIME_CACHE: OnceLock<Option<&'static str>> = OnceLock::new();

fn new_cmd(program: &str) -> Command {
    let mut cmd = Command::new(program);
    cmd.env("PYTHONUTF8", "1").env("PYTHONIOENCODING", "utf-8");
    #[cfg(windows)]
    cmd.creation_flags(CREATE_NO_WINDOW);
    cmd
}

fn detect_js_runtime() -> Option<&'static str> {
    *JS_RUNTIME_CACHE.get_or_init(|| {
        for rt in ["deno", "node"] {
            let ok = new_cmd(rt)
                .arg("--version")
                .stdout(Stdio::null())
                .stderr(Stdio::null())
                .status()
                .map(|s| s.success())
                .unwrap_or(false);
            if ok {
                return Some(rt);
            }
        }
        None
    })
}

#[derive(Debug, Clone)]
pub struct ParsedMediaInfo {
    pub title: String,
    pub uploader: String,
    pub duration: f64,
    pub extractor: String,
}

pub fn parse_version_tuple(ver: &str) -> Vec<u32> {
    ver.trim()
        .trim_start_matches(['v', 'V'])
        .split('.')
        .filter_map(|seg| {
            let digits: String = seg.chars().take_while(|c| c.is_ascii_digit()).collect();
            digits.parse::<u32>().ok()
        })
        .collect()
}

pub fn is_newer_version(latest: &str, current: &str) -> bool {
    if current.trim().is_empty() {
        return true;
    }
    parse_version_tuple(latest) > parse_version_tuple(current)
}

pub fn ytdlp_channel_api(channel: &str) -> (&'static str, &'static str) {
    match channel {
        "nightly" => (GITHUB_YTDLP_NIGHTLY_API, "Nightly 預覽版"),
        "master" => (GITHUB_YTDLP_MASTER_API, "Master 開發版"),
        _ => (GITHUB_YTDLP_STABLE_API, "Stable 正式版"),
    }
}

pub fn should_install_ytdlp(latest: &str, current: &str, channel: &str, force: bool) -> bool {
    if current.trim().is_empty() || is_newer_version(latest, current) {
        return true;
    }
    if force {
        let latest_t = parse_version_tuple(latest);
        let current_t = parse_version_tuple(current);
        let target_is_preview = matches!(channel, "nightly" | "master");
        let current_is_preview = current_t.len() >= 4;
        if target_is_preview != current_is_preview || latest_t != current_t {
            return true;
        }
    }
    false
}

pub fn managed_ytdlp_path() -> PathBuf {
    let name = if cfg!(windows) { "yt-dlp.exe" } else { "yt-dlp" };
    local_data_dir().join("bin").join(name)
}

pub fn find_ytdlp_binary() -> String {
    // 1. Managed copy downloaded by built-in updater takes priority
    let managed = managed_ytdlp_path();
    if managed.is_file() {
        return managed.to_string_lossy().to_string();
    }
    let name = if cfg!(windows) { "yt-dlp.exe" } else { "yt-dlp" };

    // 2. Auto-detect local install on PATH
    if let Some(path_var) = std::env::var_os("PATH") {
        for dir in std::env::split_paths(&path_var) {
            let p = dir.join(name);
            if p.is_file() {
                return p.to_string_lossy().to_string();
            }
        }
    }

    // 3. Adjacent & common Windows package manager paths
    let mut candidates = Vec::new();
    if let Ok(cur) = std::env::current_exe() {
        if let Some(dir) = cur.parent() {
            candidates.push(dir.join("bin").join(name));
            candidates.push(dir.join(name));
            candidates.push(dir.join("..").join("..").join("..").join("bin").join(name));
        }
    }
    candidates.push(PathBuf::from("bin").join(name));
    candidates.push(PathBuf::from("..").join("bin").join(name));
    #[cfg(windows)]
    {
        if let Some(local_app) = std::env::var_os("LOCALAPPDATA") {
            let la = PathBuf::from(local_app);
            candidates.push(la.join("Microsoft").join("WinGet").join("Links").join(name));
        }
        if let Some(profile) = std::env::var_os("USERPROFILE") {
            let up = PathBuf::from(profile);
            candidates.push(up.join("scoop").join("shims").join(name));
        }
        candidates.push(PathBuf::from(r"C:\ProgramData\chocolatey\bin").join(name));
    }
    for c in candidates {
        if c.is_file() {
            return c.to_string_lossy().to_string();
        }
    }
    name.to_string()
}

pub fn get_ytdlp_version() -> Option<String> {
    let bin = find_ytdlp_binary();
    let out = new_cmd(&bin).arg("--version").output().ok()?;
    if out.status.success() {
        let v = String::from_utf8_lossy(&out.stdout).trim().to_string();
        if !v.is_empty() {
            return Some(v);
        }
    }
    None
}

pub fn check_and_update_ytdlp(force: bool, channel: &str) -> (bool, bool, String, String) {
    let (api_url, ch_label) = ytdlp_channel_api(channel);
    let current = get_ytdlp_version().unwrap_or_default();
    let mut cfg = load_config();

    if !force && cfg.ytdlp_channel == channel && !cfg.ytdlp_last_checked.is_empty() {
        if let Ok(last) = DateTime::parse_from_rfc3339(&cfg.ytdlp_last_checked) {
            if Utc::now().signed_duration_since(last.with_timezone(&Utc)) < Duration::hours(24) {
                return (
                    true,
                    false,
                    current.clone(),
                    format!("yt-dlp 已是最新 {ch_label} (v{current})"),
                );
            }
        }
    }

    let resp = ureq::get(api_url)
        .set("User-Agent", "MMD-Audio-Downloader-Rust/2.5.5")
        .set("Accept", "application/vnd.github+json")
        .call();

    let json: Value = match resp {
        Ok(r) => match r.into_json::<Value>() {
            Ok(v) => v,
            Err(e) => return (false, false, current, format!("解析 GitHub JSON 失敗: {e}")),
        },
        Err(e) => {
            return (
                false,
                false,
                current,
                format!("檢查 yt-dlp 更新失敗: {e}"),
            );
        }
    };

    cfg.ytdlp_channel = channel.to_string();
    cfg.ytdlp_last_checked = Utc::now().to_rfc3339();
    let _ = save_config(&cfg);

    let latest = json
        .get("tag_name")
        .and_then(|x| x.as_str())
        .unwrap_or("")
        .trim()
        .to_string();

    if latest.is_empty() {
        return (false, false, current, "GitHub API 未回傳版本號".to_string());
    }

    if !should_install_ytdlp(&latest, &current, channel, force) {
        return (
            true,
            false,
            current.clone(),
            format!("yt-dlp 已是最新 {ch_label} (v{current})"),
        );
    }

    let target_asset_name = if cfg!(windows) { "yt-dlp.exe" } else { "yt-dlp" };
    let dl_url = json
        .get("assets")
        .and_then(|a| a.as_array())
        .and_then(|arr| {
            arr.iter()
                .find(|item| item.get("name").and_then(|n| n.as_str()) == Some(target_asset_name))
                .and_then(|item| item.get("browser_download_url").and_then(|u| u.as_str()))
        })
        .map(|s| s.to_string());

    let Some(url) = dl_url else {
        return (false, false, current, "找不到對應系統的 yt-dlp 執行檔資產".to_string());
    };

    let dest = managed_ytdlp_path();
    if let Some(parent) = dest.parent() {
        let _ = fs::create_dir_all(parent);
    }
    let tmp_dest = dest.with_extension("tmp_dl");

    match ureq::get(&url)
        .set("User-Agent", "MMD-Audio-Downloader-Rust/2.5.5")
        .call()
    {
        Ok(r) => {
            let mut reader = r.into_reader();
            let Ok(mut out_f) = File::create(&tmp_dest) else {
                return (false, false, current, "無法建立暫存檔".to_string());
            };
            if let Err(e) = std::io::copy(&mut reader, &mut out_f) {
                let _ = fs::remove_file(&tmp_dest);
                return (false, false, current, format!("下載 yt-dlp 失敗: {e}"));
            }
            let _ = out_f.flush();
            drop(out_f);
            if dest.exists() {
                let _ = fs::remove_file(&dest);
            }
            if let Err(e) = fs::rename(&tmp_dest, &dest) {
                let _ = fs::remove_file(&tmp_dest);
                return (
                    false,
                    false,
                    current,
                    format!("替換 yt-dlp 失敗（可能正被執行中的下載任務占用）: {e}"),
                );
            }
            (
                true,
                true,
                latest.clone(),
                format!("yt-dlp 已更新至 {ch_label} ({latest})！"),
            )
        }
        Err(e) => (false, false, current, format!("下載 yt-dlp 失敗: {e}")),
    }
}

pub fn parse_url(url: &str) -> Result<ParsedMediaInfo, String> {
    let clean_url = normalize_media_url(url);
    if clean_url.is_empty() {
        return Err("請輸入有效的網址".to_string());
    }
    let bin = find_ytdlp_binary();
    let mut args = vec![
        "--dump-single-json".to_string(),
        "--no-warnings".to_string(),
        "--flat-playlist".to_string(),
        "--geo-bypass".to_string(),
        "--no-cache-dir".to_string(),
    ];
    if let Some(rt) = detect_js_runtime() {
        args.extend(["--js-runtimes".to_string(), rt.to_string()]);
    }
    args.push(clean_url);

    let out = new_cmd(&bin)
        .args(&args)
        .output()
        .map_err(|e| format!("無法執行 yt-dlp: {e}"))?;

    if !out.status.success() {
        let err = String::from_utf8_lossy(&out.stderr);
        return Err(translate_download_error(&err));
    }

    let v: Value =
        serde_json::from_slice(&out.stdout).map_err(|e| format!("解析 yt-dlp JSON 失敗: {e}"))?;

    Ok(ParsedMediaInfo {
        title: v
            .get("title")
            .and_then(|x| x.as_str())
            .unwrap_or("未命名媒體")
            .to_string(),
        uploader: v
            .get("uploader")
            .and_then(|x| x.as_str())
            .unwrap_or("")
            .to_string(),
        duration: v.get("duration").and_then(|x| x.as_f64()).unwrap_or(0.0),
        extractor: v
            .get("extractor_key")
            .and_then(|x| x.as_str())
            .unwrap_or("")
            .to_string(),
    })
}

struct TempDirGuard(PathBuf);
impl Drop for TempDirGuard {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

fn read_title_from_info_json(dir: &Path) -> Option<String> {
    let entries = fs::read_dir(dir).ok()?;
    for entry in entries.filter_map(Result::ok) {
        let path = entry.path();
        let name = path.file_name().and_then(|n| n.to_str()).unwrap_or("");
        if !name.ends_with(".info.json") {
            continue;
        }
        let Ok(bytes) = fs::read(&path) else {
            continue;
        };
        let Ok(val) = serde_json::from_slice::<Value>(&bytes) else {
            continue;
        };
        for key in ["title", "fulltitle"] {
            if let Some(s) = val.get(key).and_then(|x| x.as_str()) {
                let t = s.trim();
                if !t.is_empty() {
                    return Some(t.to_string());
                }
            }
        }
    }
    None
}

fn run_ytdlp_attempt(
    bin: &str,
    base_args: &[String],
    extra_args: &[String],
    url: &str,
    direct_mp4: bool,
    cancel: &Arc<AtomicBool>,
    on_progress: &dyn Fn(f32, &str),
) -> Result<(), (bool, String)> {
    let mut cmd = new_cmd(bin);
    cmd.args(base_args)
        .args(extra_args)
        .arg(url)
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());

    let mut child = cmd
        .spawn()
        .map_err(|e| (false, format!("無法啟動 yt-dlp: {e}")))?;

    let stderr_handle = child.stderr.take().map(|se| {
        std::thread::spawn(move || {
            use std::io::Read;
            let mut buf = Vec::new();
            let mut se = se;
            let _ = se.read_to_end(&mut buf);
            String::from_utf8_lossy(&buf).into_owned()
        })
    });

    let mut cancelled = false;
    if let Some(stdout) = child.stdout.take() {
        let mut reader = BufReader::new(stdout);
        let mut buf = Vec::with_capacity(512);
        loop {
            buf.clear();
            match reader.read_until(b'\n', &mut buf) {
                Ok(0) => break,
                Ok(_) => {
                    if cancel.load(Ordering::Relaxed) {
                        let _ = child.kill();
                        cancelled = true;
                        break;
                    }
                    let line = String::from_utf8_lossy(&buf);
                    if let Some(idx) = line.find('%') {
                        let prefix = &line[..idx];
                        if let Some(num_str) = prefix.split_whitespace().last() {
                            if let Ok(pct) = num_str.parse::<f32>() {
                                let scale = if direct_mp4 { 0.96 } else { 0.75 };
                                on_progress(pct.clamp(0.0, 99.0) * scale, &format!("下載中 {pct:.1}%"));
                            }
                        }
                    }
                }
                Err(_) => break,
            }
        }
    }

    let status = child
        .wait()
        .map_err(|e| (false, format!("等待 yt-dlp 失敗: {e}")))?;
    let err_txt = stderr_handle
        .and_then(|h| h.join().ok())
        .unwrap_or_default();

    if cancelled || cancel.load(Ordering::Relaxed) {
        return Err((true, "已取消下載".to_string()));
    }
    if !status.success() {
        return Err((false, err_txt));
    }
    Ok(())
}

pub fn download_and_convert(
    ffmpeg: &FFmpegEngine,
    url: &str,
    output_dir: &Path,
    mode: &str, // "mmd_wav", "audio", "video"
    convert_opts: &ConvertOptions,
    mmd_opts: &MmdWavOptions,
    cancel: &Arc<AtomicBool>,
    on_progress: &dyn Fn(f32, &str),
) -> Result<(PathBuf, Option<String>), String> {
    let clean_url = normalize_media_url(url);
    fs::create_dir_all(output_dir).map_err(|e| format!("建立輸出目錄失敗: {e}"))?;

    let job_id = JOB_COUNTER.fetch_add(1, Ordering::Relaxed);
    let temp_dir = std::env::temp_dir()
        .join("mmd_audio_dl_rs")
        .join(format!("job_{}_{}", std::process::id(), job_id));
    fs::create_dir_all(&temp_dir).map_err(|e| format!("建立任務暫存目錄失敗: {e}"))?;
    let _guard = TempDirGuard(temp_dir.clone());

    let bin = find_ytdlp_binary();
    let template = temp_dir
        .join("%(id)s.%(ext)s")
        .to_string_lossy()
        .to_string();

    let mut args = vec![
        "--newline".to_string(),
        "--no-warnings".to_string(),
        "--no-playlist".to_string(),
        "--concurrent-fragments".to_string(),
        "8".to_string(),
        "--buffer-size".to_string(),
        "64K".to_string(),
        "--continue".to_string(),
        "--no-cache-dir".to_string(),
        "--geo-bypass".to_string(),
        "--retries".to_string(),
        "3".to_string(),
        "--extractor-retries".to_string(),
        "3".to_string(),
        "--fragment-retries".to_string(),
        "3".to_string(),
        "--socket-timeout".to_string(),
        "30".to_string(),
        "--no-mtime".to_string(),
        "--write-info-json".to_string(),
        "--no-write-playlist-metafiles".to_string(),
        "--ffmpeg-location".to_string(),
        ffmpeg.ffmpeg_path.clone(),
        "-o".to_string(),
        template,
    ];
    if let Some(rt) = detect_js_runtime() {
        args.extend(["--js-runtimes".to_string(), rt.to_string()]);
    }

    let fmt_upper = convert_opts.target_format.to_ascii_uppercase();
    let max_h: Option<u32> = convert_opts.resolution.parse::<u32>().ok();
    let direct_mp4 = mode == "video" && fmt_upper == "MP4" && convert_opts.fps.is_none();

    if mode == "mmd_wav" || mode == "audio" {
        args.extend(["-f".to_string(), "bestaudio/best".to_string()]);
    } else if direct_mp4 {
        let vc_filter = match convert_opts.video_codec.as_str() {
            "hevc" => "vcodec^=hev1",
            "av1" => "vcodec^=av01",
            _ => "vcodec^=avc1",
        };
        let selector = if let Some(h) = max_h {
            format!(
                "bestvideo[{vc_filter}][height<={h}]+bestaudio[ext=m4a]/bestvideo[ext=mp4][height<={h}]+bestaudio[ext=m4a]/bestvideo[height<={h}]+bestaudio/best[height<={h}]/best"
            )
        } else {
            format!(
                "bestvideo[{vc_filter}]+bestaudio[ext=m4a]/bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/best"
            )
        };
        let a_br = match convert_opts.quality.as_str() {
            "320k" => "320k",
            "256k" => "256k",
            "128k" => "128k",
            _ => "192k",
        };
        args.extend([
            "-f".to_string(),
            selector,
            "--merge-output-format".to_string(),
            "mp4".to_string(),
            "--postprocessor-args".to_string(),
            format!("merger:-c:v copy -c:a aac -b:a {a_br} -movflags +faststart"),
        ]);
    } else {
        let selector = if let Some(h) = max_h {
            format!("bestvideo[height<={h}]+bestaudio/best[height<={h}]/best")
        } else {
            "bestvideo+bestaudio/best".to_string()
        };
        args.extend([
            "-f".to_string(),
            selector,
            "--merge-output-format".to_string(),
            "mkv".to_string(),
        ]);
    }

    let first = run_ytdlp_attempt(&bin, &args, &[], &clean_url, direct_mp4, cancel, on_progress);
    match first {
        Ok(()) => {}
        Err((true, msg)) => return Err(msg),
        Err((false, err_txt)) => {
            let err_lower = err_txt.to_ascii_lowercase();
            let url_lower = clean_url.to_ascii_lowercase();
            let is_yt = url_lower.contains("youtube.com") || url_lower.contains("youtu.be");
            let is_403 = err_lower.contains("403") || err_lower.contains("forbidden");
            if is_yt && is_403 && !cancel.load(Ordering::Relaxed) {
                on_progress(5.0, "偵測到 403，正切換備用通道重試...");
                let fallback_args = vec![
                    "--extractor-args".to_string(),
                    "youtube:player_client=android_vr,web,tv".to_string(),
                    "--force-ipv4".to_string(),
                ];
                match run_ytdlp_attempt(
                    &bin,
                    &args,
                    &fallback_args,
                    &clean_url,
                    direct_mp4,
                    cancel,
                    on_progress,
                ) {
                    Ok(()) => {}
                    Err((true, msg)) => return Err(msg),
                    Err((false, err2)) => return Err(translate_download_error(&err2)),
                }
            } else {
                return Err(translate_download_error(&err_txt));
            }
        }
    }

    let captured_title = read_title_from_info_json(&temp_dir);

    // Locate the largest valid media file inside this job's isolated temp directory
    const IGNORED_EXTS: &[&str] = &[
        "part", "ytdl", "tmp", "json", "webp", "jpg", "jpeg", "png", "vtt", "srt", "txt",
    ];
    let downloaded = fs::read_dir(&temp_dir)
        .map_err(|e| format!("讀取暫存目錄失敗: {e}"))?
        .filter_map(Result::ok)
        .map(|e| e.path())
        .filter(|p| {
            p.is_file()
                && !p
                    .extension()
                    .and_then(|e| e.to_str())
                    .is_some_and(|e| IGNORED_EXTS.contains(&e.to_ascii_lowercase().as_str()))
        })
        .max_by_key(|p| p.metadata().map(|m| m.len()).unwrap_or(0))
        .ok_or_else(|| "下載完成但找不到輸出檔案".to_string())?;

    let raw_stem = captured_title
        .as_deref()
        .filter(|s| !s.trim().is_empty())
        .or_else(|| downloaded.file_stem().and_then(|s| s.to_str()))
        .unwrap_or("media");
    let clean_stem = sanitize_filename(raw_stem);
    let ext = if mode == "mmd_wav" {
        "wav".to_string()
    } else {
        convert_opts.target_format.to_ascii_lowercase()
    };
    let final_path = unique_output_path(output_dir, &clean_stem, &ext);

    let dl_is_mp4 = downloaded
        .extension()
        .is_some_and(|e| e.eq_ignore_ascii_case("mp4"));
    let verify_msg = if mode == "mmd_wav" || ext == "wav" {
        on_progress(80.0, "正在轉檔為 MMD 16-bit PCM WAV...");
        let res = ffmpeg.convert_to_mmd_wav(&downloaded, &final_path, mmd_opts, cancel, &|p, msg| {
            on_progress(75.0 + p * 0.25, msg);
        })?;
        Some(res.message)
    } else if direct_mp4 && dl_is_mp4 {
        on_progress(98.0, "正在寫入 MP4...");
        if fs::rename(&downloaded, &final_path).is_err() {
            fs::copy(&downloaded, &final_path).map_err(|e| format!("移動輸出檔失敗: {e}"))?;
        }
        None
    } else {
        on_progress(80.0, "正在進行格式轉檔...");
        ffmpeg.convert_media(&downloaded, &final_path, convert_opts, cancel, &|p, msg| {
            on_progress(75.0 + p * 0.25, msg);
        })?;
        None
    };

    on_progress(100.0, "完成");
    Ok((final_path, verify_msg))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_numeric_version_compare() {
        assert_eq!(parse_version_tuple("2026.03.17"), vec![2026, 3, 17]);
        assert!(is_newer_version("2026.10.01", "2026.9.25"));
        assert!(!is_newer_version("2026.9.25", "2026.10.01"));
        assert!(!is_newer_version("v2026.10.01", "2026.10.1"));
        assert!(is_newer_version("2026.10.01", ""));
        assert!(is_newer_version("2026.12.18.232715", "2026.12.12"));
        assert!(should_install_ytdlp("2026.12.18.232715", "2026.12.12", "nightly", false));
        assert!(should_install_ytdlp("2026.12.12", "2026.12.18.232715", "stable", true));
        assert!(!should_install_ytdlp("2026.12.18.232715", "2026.12.18.232715", "nightly", true));
        assert!(!should_install_ytdlp("2026.12.12", "2026.12.18.232715", "stable", false));
    }

    #[test]
    fn test_read_title_from_info_json_utf8() {
        let dir = std::env::temp_dir().join(format!("mmd_info_json_test_{}", std::process::id()));
        let _ = fs::create_dir_all(&dir);
        let json_path = dir.join("795p_Ozzqs4.info.json");
        let content = r#"{"id":"795p_Ozzqs4","title":"【初音ミク MMD】絶頂讃歌 / 和ぬか【YYB Orient Blossom Miku】"}"#;
        fs::write(&json_path, content.as_bytes()).unwrap();
        let title = read_title_from_info_json(&dir).expect("should read UTF-8 title");
        assert_eq!(
            title,
            "【初音ミク MMD】絶頂讃歌 / 和ぬか【YYB Orient Blossom Miku】"
        );
        assert_eq!(
            sanitize_filename(&title),
            "【初音ミク MMD】絶頂讃歌 _ 和ぬか【YYB Orient Blossom Miku】"
        );
        let _ = fs::remove_dir_all(&dir);
    }
}
