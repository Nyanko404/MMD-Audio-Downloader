use crate::core::compressor::{calculate_target_size_bitrates, CompressionSpec};
use crate::core::url_utils::{format_bytes, format_time};
use crate::core::wav_analyzer::{verify_mmd_wav_pure_rust, WavVerificationResult};
use serde_json::Value;
use std::fs;
use std::io::{BufRead, BufReader};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::Arc;

static FFMPEG_JOB_ID: AtomicU64 = AtomicU64::new(1);

fn unique_tmp_path(output: &Path, ext_fallback: &str) -> PathBuf {
    let job_id = FFMPEG_JOB_ID.fetch_add(1, Ordering::Relaxed);
    let stem = output.file_stem().and_then(|s| s.to_str()).unwrap_or("out");
    let ext = output.extension().and_then(|s| s.to_str()).unwrap_or(ext_fallback);
    output.with_file_name(format!("{stem}.tmp_{job_id}.{ext}"))
}

#[cfg(windows)]
use std::os::windows::process::CommandExt;

#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x08000000;

fn new_cmd(program: &str) -> Command {
    let mut cmd = Command::new(program);
    #[cfg(windows)]
    cmd.creation_flags(CREATE_NO_WINDOW);
    cmd
}

#[derive(Debug, Clone, Default)]
pub struct MediaInfo {
    pub format_name: String,
    pub duration: f64,
    pub size_bytes: u64,
    pub bit_rate: u64,
    pub has_audio: bool,
    pub has_video: bool,
    pub video_codec: String,
    pub width: u32,
    pub height: u32,
    pub fps: f64,
    pub video_bit_rate: u64,
    pub audio_codec: String,
    pub sample_rate: u32,
    pub channels: u32,
    pub audio_bit_rate: u64,
}

impl MediaInfo {
    pub fn summary(&self) -> String {
        let mut parts = vec![format_bytes(self.size_bytes), format_time(self.duration)];
        if self.has_video && self.width > 0 && self.height > 0 {
            parts.push(format!("{}x{} @ {:.0}fps", self.width, self.height, self.fps));
            parts.push(self.video_codec.clone());
        }
        if self.has_audio {
            parts.push(format!("{} {}Hz", self.audio_codec, self.sample_rate));
        }
        parts.join(" · ")
    }
}

#[derive(Debug, Clone)]
pub struct GpuInfo {
    pub has_gpu: bool,
    pub backend: String,
    pub name: String,
    pub h264_encoder: String,
    pub hevc_encoder: String,
    pub av1_encoder: String,
}

impl Default for GpuInfo {
    fn default() -> Self {
        Self {
            has_gpu: false,
            backend: "cpu".to_string(),
            name: "CPU 多核心編碼".to_string(),
            h264_encoder: "libx264".to_string(),
            hevc_encoder: "libx265".to_string(),
            av1_encoder: "libsvtav1".to_string(),
        }
    }
}

#[derive(Debug, Clone)]
pub struct MmdWavOptions {
    pub sample_rate: u32,
    pub channels: u32,
    pub volume_gain_db: f32,
    pub trim_start: Option<f64>,
    pub trim_end: Option<f64>,
    pub remove_silence: bool,
    pub normalize: bool,
}

impl Default for MmdWavOptions {
    fn default() -> Self {
        Self {
            sample_rate: 44100,
            channels: 2,
            volume_gain_db: 0.0,
            trim_start: None,
            trim_end: None,
            remove_silence: false,
            normalize: false,
        }
    }
}

#[derive(Debug, Clone)]
pub struct ConvertOptions {
    pub target_format: String,
    pub quality: String,
    pub video_codec: String,
    pub audio_codec: String,
    pub resolution: String,
    pub fps: Option<f64>,
    pub sample_rate: u32,
    pub channels: u32,
    pub export_mmd_wav: bool,
    pub use_gpu: bool,
    pub gpu_backend: String,
}

impl Default for ConvertOptions {
    fn default() -> Self {
        Self {
            target_format: "WAV".to_string(),
            quality: "best".to_string(),
            video_codec: "h264".to_string(),
            audio_codec: "aac".to_string(),
            resolution: "best".to_string(),
            fps: None,
            sample_rate: 44100,
            channels: 2,
            export_mmd_wav: false,
            use_gpu: true,
            gpu_backend: "auto".to_string(),
        }
    }
}

#[derive(Debug, Clone)]
pub struct FFmpegEngine {
    pub ffmpeg_path: String,
    pub ffprobe_path: String,
}

impl FFmpegEngine {
    pub fn new() -> Self {
        Self {
            ffmpeg_path: find_binary("ffmpeg"),
            ffprobe_path: find_binary("ffprobe"),
        }
    }

    pub fn is_available(&self) -> bool {
        new_cmd(&self.ffmpeg_path)
            .arg("-version")
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .status()
            .map(|s| s.success())
            .unwrap_or(false)
    }

    pub fn detect_gpu_acceleration(&self, use_gpu: bool, preferred_backend: &str) -> GpuInfo {
        if !use_gpu || preferred_backend == "cpu" {
            return GpuInfo {
                name: "CPU 多核心編碼（已停用 GPU）".to_string(),
                ..Default::default()
            };
        }

        let mut candidates = vec![
            ("nvenc", "h264_nvenc", "hevc_nvenc", "av1_nvenc", "NVIDIA NVENC 顯卡硬體加速"),
            ("qsv", "h264_qsv", "hevc_qsv", "av1_qsv", "Intel QuickSync 顯卡硬體加速"),
            ("amf", "h264_amf", "hevc_amf", "av1_amf", "AMD AMF 顯卡硬體加速"),
        ];

        if matches!(preferred_backend, "nvenc" | "qsv" | "amf") {
            candidates.sort_by_key(|c| if c.0 == preferred_backend { 0 } else { 1 });
        }

        for (id, h264, hevc, av1, label) in candidates {
            let ok = new_cmd(&self.ffmpeg_path)
                .args([
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "nullsrc=s=256x256:d=0.04",
                    "-c:v",
                    h264,
                    "-f",
                    "null",
                    "-",
                ])
                .stdout(Stdio::null())
                .stderr(Stdio::null())
                .status()
                .map(|s| s.success())
                .unwrap_or(false);
            if ok {
                return GpuInfo {
                    has_gpu: true,
                    backend: id.to_string(),
                    name: label.to_string(),
                    h264_encoder: h264.to_string(),
                    hevc_encoder: hevc.to_string(),
                    av1_encoder: av1.to_string(),
                };
            }
        }

        GpuInfo::default()
    }

    pub fn probe_media(&self, path: &Path) -> Result<MediaInfo, String> {
        let out = new_cmd(&self.ffprobe_path)
            .args([
                "-v",
                "quiet",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                &path.to_string_lossy(),
            ])
            .output()
            .map_err(|e| format!("無法執行 ffprobe: {e}"))?;

        if !out.status.success() {
            return Err("ffprobe 無法解析該檔案".to_string());
        }

        let v: Value =
            serde_json::from_slice(&out.stdout).map_err(|e| format!("解析 ffprobe JSON 失敗: {e}"))?;

        let mut info = MediaInfo {
            size_bytes: fs::metadata(path).map(|m| m.len()).unwrap_or(0),
            ..Default::default()
        };

        if let Some(fmt) = v.get("format") {
            info.format_name = fmt.get("format_name").and_then(|x| x.as_str()).unwrap_or("").to_string();
            info.duration = fmt
                .get("duration")
                .and_then(|x| x.as_str())
                .and_then(|s| s.parse::<f64>().ok())
                .unwrap_or(0.0);
            info.bit_rate = fmt
                .get("bit_rate")
                .and_then(|x| x.as_str())
                .and_then(|s| s.parse::<u64>().ok())
                .unwrap_or(0);
        }

        if let Some(streams) = v.get("streams").and_then(|x| x.as_array()) {
            for s in streams {
                match s.get("codec_type").and_then(|x| x.as_str()).unwrap_or("") {
                    "video" if !info.has_video => {
                        info.has_video = true;
                        if info.duration <= 0.0 {
                            info.duration = s
                                .get("duration")
                                .and_then(|x| x.as_str())
                                .and_then(|d| d.parse::<f64>().ok())
                                .unwrap_or(0.0);
                        }
                        info.video_codec = s.get("codec_name").and_then(|x| x.as_str()).unwrap_or("").to_string();
                        info.width = s.get("width").and_then(|x| x.as_u64()).unwrap_or(0) as u32;
                        info.height = s.get("height").and_then(|x| x.as_u64()).unwrap_or(0) as u32;
                        info.video_bit_rate = s
                            .get("bit_rate")
                            .and_then(|x| x.as_str())
                            .and_then(|r| r.parse::<u64>().ok())
                            .unwrap_or(0);
                        if let Some(r_str) = s.get("r_frame_rate").and_then(|x| x.as_str()) {
                            let parts: Vec<&str> = r_str.split('/').collect();
                            if parts.len() == 2 {
                                if let (Ok(n), Ok(d)) = (parts[0].parse::<f64>(), parts[1].parse::<f64>()) {
                                    if d > 0.0 {
                                        info.fps = n / d;
                                    }
                                }
                            }
                        }
                    }
                    "audio" if !info.has_audio => {
                        info.has_audio = true;
                        if info.duration <= 0.0 {
                            info.duration = s
                                .get("duration")
                                .and_then(|x| x.as_str())
                                .and_then(|d| d.parse::<f64>().ok())
                                .unwrap_or(0.0);
                        }
                        info.audio_codec = s.get("codec_name").and_then(|x| x.as_str()).unwrap_or("").to_string();
                        info.sample_rate = s
                            .get("sample_rate")
                            .and_then(|x| x.as_str())
                            .and_then(|r| r.parse::<u32>().ok())
                            .unwrap_or(0);
                        info.channels = s.get("channels").and_then(|x| x.as_u64()).unwrap_or(0) as u32;
                        info.audio_bit_rate = s
                            .get("bit_rate")
                            .and_then(|x| x.as_str())
                            .and_then(|r| r.parse::<u64>().ok())
                            .unwrap_or(0);
                    }
                    _ => {}
                }
            }
        }

        Ok(info)
    }

    pub fn convert_to_mmd_wav(
        &self,
        input: &Path,
        output: &Path,
        opts: &MmdWavOptions,
        cancel: &Arc<AtomicBool>,
        on_progress: &dyn Fn(f32, &str),
    ) -> Result<WavVerificationResult, String> {
        if let Some(parent) = output.parent() {
            let _ = fs::create_dir_all(parent);
        }
        let duration = self.probe_media(input).map(|i| i.duration).unwrap_or(0.0);
        let tmp_out = unique_tmp_path(output, "wav");

        let mut args: Vec<String> = vec!["-y".into()];
        if let Some(start) = opts.trim_start {
            if start > 0.0 {
                args.extend(["-ss".into(), format!("{start:.3}")]);
            }
        }
        args.extend(["-i".into(), input.to_string_lossy().to_string()]);
        if let Some(end) = opts.trim_end {
            let start = opts.trim_start.unwrap_or(0.0);
            if end > start {
                args.extend(["-t".into(), format!("{:.3}", end - start)]);
            }
        }

        let mut filters = Vec::new();
        if opts.remove_silence {
            filters.push(
                "silenceremove=start_periods=1:start_threshold=-50dB:stop_periods=1:stop_threshold=-50dB".to_string(),
            );
        }
        if opts.volume_gain_db.abs() > 0.05 {
            filters.push(format!("volume={:.2}dB", opts.volume_gain_db));
        }
        if opts.normalize {
            filters.push("loudnorm=I=-16:TP=-1.5:LRA=11".to_string());
        }
        if !filters.is_empty() {
            args.extend(["-af".into(), filters.join(",")]);
        }

        args.extend([
            "-vn".into(),
            "-c:a".into(),
            "pcm_s16le".into(),
            "-ar".into(),
            opts.sample_rate.to_string(),
            "-ac".into(),
            opts.channels.to_string(),
            "-f".into(),
            "wav".into(),
            tmp_out.to_string_lossy().to_string(),
        ]);

        if let Err(e) = self.run_ffmpeg(&args, duration, cancel, on_progress, None) {
            let _ = fs::remove_file(&tmp_out);
            return Err(e);
        }
        if output.exists() {
            let _ = fs::remove_file(output);
        }
        fs::rename(&tmp_out, output).map_err(|e| format!("移動 WAV 輸出檔失敗: {e}"))?;

        verify_mmd_wav_pure_rust(output)
    }

    pub fn convert_media(
        &self,
        input: &Path,
        output: &Path,
        opts: &ConvertOptions,
        cancel: &Arc<AtomicBool>,
        on_progress: &dyn Fn(f32, &str),
    ) -> Result<PathBuf, String> {
        if let Some(parent) = output.parent() {
            let _ = fs::create_dir_all(parent);
        }
        let fmt = opts.target_format.to_ascii_uppercase();
        if fmt == "WAV" {
            let mmd = MmdWavOptions {
                sample_rate: opts.sample_rate,
                channels: opts.channels,
                ..Default::default()
            };
            self.convert_to_mmd_wav(input, output, &mmd, cancel, on_progress)?;
            return Ok(output.to_path_buf());
        }

        let info = self.probe_media(input).unwrap_or_default();
        let tmp_out = unique_tmp_path(output, "mp4");

        let br = match opts.quality.as_str() {
            "320k" => "320k",
            "256k" => "256k",
            "192k" => "192k",
            "128k" => "128k",
            _ => "256k",
        };

        let mut args: Vec<String> = vec!["-y".into(), "-i".into(), input.to_string_lossy().to_string()];
        let gpu = self.detect_gpu_acceleration(opts.use_gpu, &opts.gpu_backend);

        match fmt.as_str() {
            "MP3" => args.extend(["-vn".into(), "-c:a".into(), "libmp3lame".into(), "-b:a".into(), br.into()]),
            "FLAC" => args.extend(["-vn".into(), "-c:a".into(), "flac".into(), "-compression_level".into(), "5".into()]),
            "M4A" => args.extend(["-vn".into(), "-c:a".into(), "aac".into(), "-b:a".into(), br.into(), "-movflags".into(), "+faststart".into()]),
            "AAC" => {
                if opts.audio_codec == "copy" && info.audio_codec.eq_ignore_ascii_case("aac") {
                    args.extend(["-vn".into(), "-c:a".into(), "copy".into(), "-f".into(), "adts".into()]);
                } else {
                    args.extend(["-vn".into(), "-c:a".into(), "aac".into(), "-b:a".into(), br.into(), "-f".into(), "adts".into()]);
                }
            }
            "OGG" => {
                if opts.audio_codec == "vorbis" {
                    args.extend(["-vn".into(), "-c:a".into(), "libvorbis".into(), "-b:a".into(), br.into()]);
                } else {
                    args.extend(["-vn".into(), "-c:a".into(), "libopus".into(), "-b:a".into(), br.into()]);
                }
            }
            "AVI" => {
                args.extend([
                    "-vf".into(),
                    "scale=trunc(iw/2)*2:trunc(ih/2)*2".into(),
                    "-c:v".into(),
                    if opts.video_codec == "rawvideo" { "rawvideo" } else { "utvideo" }.into(),
                    "-pix_fmt".into(),
                    if opts.video_codec == "rawvideo" { "bgr24" } else { "yuv420p" }.into(),
                    "-an".into(),
                ]);
            }
            "GIF" => {
                let fps_val = opts.fps.unwrap_or(15.0).clamp(5.0, 30.0);
                args.extend([
                    "-vf".into(),
                    format!("fps={fps_val:.0},scale=640:-1:flags=lanczos,split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse"),
                    "-an".into(),
                ]);
            }
            _ => {
                let mut vf = vec!["scale=trunc(iw/2)*2:trunc(ih/2)*2".to_string()];
                if let Ok(h) = opts.resolution.parse::<u32>() {
                    vf.insert(0, format!("scale=-2:min(ih\\,{h})"));
                }
                args.extend(["-vf".into(), vf.join(",")]);
                if let Some(fps) = opts.fps {
                    if fps > 0.0 {
                        args.extend(["-r".into(), format!("{fps}")]);
                    }
                }
                if fmt == "MOV" && opts.video_codec == "prores" {
                    args.extend(["-c:v".into(), "prores_ks".into(), "-profile:v".into(), "2".into(), "-pix_fmt".into(), "yuv422p10le".into()]);
                } else {
                    let vc = if fmt == "WEBM" {
                        "libvpx-vp9"
                    } else if opts.video_codec == "hevc" {
                        if gpu.has_gpu { &gpu.hevc_encoder } else { "libx265" }
                    } else if opts.video_codec == "av1" {
                        if gpu.has_gpu { &gpu.av1_encoder } else { "libsvtav1" }
                    } else if gpu.has_gpu {
                        &gpu.h264_encoder
                    } else {
                        "libx264"
                    };
                    args.extend(["-c:v".into(), vc.into(), "-threads".into(), "0".into(), "-pix_fmt".into(), "yuv420p".into()]);
                    if fmt == "WEBM" {
                        args.extend(["-crf".into(), "32".into(), "-b:v".into(), "0".into(), "-tile-columns".into(), "2".into(), "-row-mt".into(), "1".into()]);
                    }
                }
                if info.has_audio {
                    if fmt == "WEBM" {
                        if opts.audio_codec == "copy" && matches!(info.audio_codec.as_str(), "opus" | "vorbis") {
                            args.extend(["-c:a".into(), "copy".into()]);
                        } else {
                            args.extend(["-c:a".into(), "libopus".into(), "-b:a".into(), "128k".into()]);
                        }
                    } else if opts.audio_codec == "copy" {
                        args.extend(["-c:a".into(), "copy".into()]);
                    } else {
                        args.extend(["-c:a".into(), "aac".into(), "-b:a".into(), "192k".into()]);
                    }
                }
                if fmt == "MP4" {
                    args.extend(["-movflags".into(), "+faststart".into()]);
                }
            }
        }
        args.push(tmp_out.to_string_lossy().to_string());

        let run_res = self.run_ffmpeg(&args, info.duration, cancel, on_progress, None);
        if run_res.is_err() && !cancel.load(Ordering::Relaxed) && !matches!(fmt.as_str(), "MP3" | "FLAC" | "M4A" | "AAC" | "OGG" | "GIF") {
            let _ = fs::remove_file(&tmp_out);
            let mut fb = if fmt == "AVI" {
                vec![
                    "-y".into(),
                    "-i".into(),
                    input.to_string_lossy().to_string(),
                    "-vf".into(),
                    "scale=trunc(iw/2)*2:trunc(ih/2)*2".into(),
                    "-c:v".into(),
                    "utvideo".into(),
                    "-pix_fmt".into(),
                    "yuv420p".into(),
                    "-an".into(),
                ]
            } else {
                let mut v = vec![
                    "-y".into(),
                    "-i".into(),
                    input.to_string_lossy().to_string(),
                    "-vf".into(),
                    "scale=trunc(iw/2)*2:trunc(ih/2)*2".into(),
                    "-c:v".into(),
                    if fmt == "WEBM" { "libvpx-vp9" } else { "libx264" }.into(),
                    "-threads".into(),
                    "0".into(),
                    "-pix_fmt".into(),
                    "yuv420p".into(),
                ];
                if info.has_audio {
                    v.extend([
                        "-c:a".into(),
                        if fmt == "WEBM" { "libopus" } else { "aac" }.into(),
                        "-b:a".into(),
                        "160k".into(),
                    ]);
                }
                if fmt == "MP4" {
                    v.extend(["-movflags".into(), "+faststart".into()]);
                }
                v
            };
            fb.push(tmp_out.to_string_lossy().to_string());
            if let Err(e) = self.run_ffmpeg(&fb, info.duration, cancel, on_progress, None) {
                let _ = fs::remove_file(&tmp_out);
                return Err(e);
            }
        } else if let Err(e) = run_res {
            let _ = fs::remove_file(&tmp_out);
            return Err(e);
        }

        if output.exists() {
            let _ = fs::remove_file(output);
        }
        fs::rename(&tmp_out, output).map_err(|e| format!("移動輸出檔失敗: {e}"))?;

        if fmt == "AVI" && opts.export_mmd_wav && info.has_audio && !cancel.load(Ordering::Relaxed) {
            let wav_out = output.with_extension("wav");
            let _ = self.convert_to_mmd_wav(input, &wav_out, &MmdWavOptions::default(), cancel, &|_, _| {});
        }

        Ok(output.to_path_buf())
    }

    #[allow(clippy::too_many_arguments)]
    fn run_two_pass_cpu(
        &self,
        input: &Path,
        tmp_out: &Path,
        container: &str,
        vf: &[String],
        fps_opt: Option<f64>,
        info: &MediaInfo,
        v_br: u32,
        safe_audio_args: &[String],
        faststart: &[String],
        cancel: &Arc<AtomicBool>,
        on_progress: &dyn Fn(f32, &str),
    ) -> Result<(), String> {
        let job_id = FFMPEG_JOB_ID.fetch_add(1, Ordering::Relaxed);
        let pass_dir = std::env::temp_dir().join(format!("mmd_2pass_{}_{}", std::process::id(), job_id));
        let _ = fs::create_dir_all(&pass_dir);
        let pass_log = pass_dir.join("passlog").to_string_lossy().to_string();
        let null_sink = if cfg!(windows) { "NUL" } else { "/dev/null" };

        let enc = if container == "WEBM" { "libvpx-vp9" } else { "libx264" };
        let maxrate = ((v_br as f32) * 1.20).round() as u32;
        let bufsize = v_br.saturating_mul(2);

        let mut common_v = vec![
            "-y".into(),
            "-i".into(),
            input.to_string_lossy().to_string(),
            "-vf".into(),
            vf.join(","),
        ];
        if let Some(fps) = fps_opt {
            common_v.extend(["-r".into(), format!("{fps}")]);
        }
        common_v.extend([
            "-c:v".into(), enc.into(),
            "-preset".into(), "medium".into(),
            "-b:v".into(), format!("{v_br}k"),
            "-maxrate".into(), format!("{maxrate}k"),
            "-bufsize".into(), format!("{bufsize}k"),
            "-threads".into(), "0".into(),
        ]);

        let mut p1 = common_v.clone();
        p1.extend([
            "-pass".into(), "1".into(),
            "-passlogfile".into(), pass_log.clone(),
            "-an".into(),
            "-f".into(), "null".into(),
            null_sink.into(),
        ]);
        if let Err(e) = self.run_ffmpeg(&p1, info.duration, cancel, &|p, _| {
            on_progress(p * 0.45, &format!("第 1/2 階段分析中 {p:.0}%"));
        }, None) {
            let _ = fs::remove_dir_all(&pass_dir);
            return Err(e);
        }

        let mut p2 = common_v;
        p2.extend([
            "-pass".into(), "2".into(),
            "-passlogfile".into(), pass_log,
            "-pix_fmt".into(), "yuv420p".into(),
        ]);
        p2.extend(safe_audio_args.iter().cloned());
        p2.extend(faststart.iter().cloned());
        p2.push(tmp_out.to_string_lossy().to_string());

        let res = self.run_ffmpeg(&p2, info.duration, cancel, &|p, _| {
            on_progress(45.0 + p * 0.54, &format!("第 2/2 階段精準壓縮中 {p:.0}%"));
        }, None);
        let _ = fs::remove_dir_all(&pass_dir);
        res
    }

    pub fn compress_media(
        &self,
        input: &Path,
        output: &Path,
        spec: &CompressionSpec,
        use_gpu: bool,
        gpu_backend: &str,
        cancel: &Arc<AtomicBool>,
        on_progress: &dyn Fn(f32, &str),
    ) -> Result<PathBuf, String> {
        if let Some(parent) = output.parent() {
            let _ = fs::create_dir_all(parent);
        }
        let info = self.probe_media(input).unwrap_or_default();
        let container = spec.container.to_ascii_uppercase();
        let tmp_out = unique_tmp_path(output, "mp4");

        let (mut v_br, mut a_br) = (spec.video_bitrate_kbps.unwrap_or(0), spec.audio_bitrate_kbps);
        if spec.rate_control == "target_size" {
            if let Some(mb) = spec.target_size_mb {
                let (vb, ab) = calculate_target_size_bitrates(mb, info.duration, info.has_video, info.has_audio, a_br);
                v_br = vb;
                a_br = ab;
            }
        }

        let safe_audio_args: Vec<String> = if !info.has_audio {
            vec!["-an".into()]
        } else if container == "WEBM" {
            vec!["-c:a".into(), "libopus".into(), "-b:a".into(), format!("{a_br}k")]
        } else if spec.audio_codec == "mp3" {
            vec!["-c:a".into(), "libmp3lame".into(), "-b:a".into(), format!("{a_br}k")]
        } else if spec.audio_codec == "opus" {
            vec!["-c:a".into(), "libopus".into(), "-b:a".into(), format!("{a_br}k")]
        } else if spec.audio_codec == "copy" {
            vec!["-c:a".into(), "copy".into()]
        } else {
            vec!["-c:a".into(), "aac".into(), "-b:a".into(), format!("{a_br}k")]
        };

        let mut vf = vec!["scale=trunc(iw/2)*2:trunc(ih/2)*2".to_string()];
        if spec.resolution != "original" {
            if let Ok(h) = spec.resolution.parse::<u32>() {
                if !(spec.max_height_only && info.height > 0 && info.height <= h) {
                    vf.insert(0, format!("scale=-2:min(ih\\,{h})"));
                }
            }
        }

        let fps_opt = spec
            .fps
            .filter(|&fps| !(spec.max_fps_only && info.fps > 0.0 && info.fps <= fps));

        let gpu = self.detect_gpu_acceleration(use_gpu, gpu_backend);
        let faststart: Vec<String> = if container == "MP4" {
            vec!["-movflags".into(), "+faststart".into()]
        } else {
            vec![]
        };

        // Real 2-pass / tightened NVENC multipass path for accurate target_size
        if spec.rate_control == "target_size" && v_br > 0 && info.has_video {
            let mut handled = false;
            if gpu.has_gpu && gpu.backend == "nvenc" && container != "WEBM" {
                let enc = match spec.video_codec.as_str() {
                    "hevc" => &gpu.hevc_encoder,
                    "av1" => &gpu.av1_encoder,
                    _ => &gpu.h264_encoder,
                };
                let mut args = vec![
                    "-y".into(),
                    "-i".into(),
                    input.to_string_lossy().to_string(),
                    "-vf".into(),
                    vf.join(","),
                ];
                if let Some(fps) = fps_opt {
                    args.extend(["-r".into(), format!("{fps}")]);
                }
                args.extend([
                    "-c:v".into(), enc.clone(),
                    "-preset".into(), "p5".into(),
                    "-tune".into(), "hq".into(),
                    "-multipass".into(), "fullres".into(),
                    "-rc".into(), "vbr".into(),
                    "-b:v".into(), format!("{v_br}k"),
                    "-maxrate".into(), format!("{}k", ((v_br as f32) * 1.12).round() as u32),
                    "-bufsize".into(), format!("{v_br}k"),
                    "-rc-lookahead".into(), "32".into(),
                    "-spatial-aq".into(), "1".into(),
                    "-pix_fmt".into(), "yuv420p".into(),
                ]);
                args.extend(safe_audio_args.iter().cloned());
                args.extend(faststart.iter().cloned());
                args.push(tmp_out.to_string_lossy().to_string());
                if self.run_ffmpeg(&args, info.duration, cancel, on_progress, None).is_ok() {
                    handled = true;
                } else {
                    let _ = fs::remove_file(&tmp_out);
                    if cancel.load(Ordering::Relaxed) {
                        return Err("已取消任務".to_string());
                    }
                }
            }
            if !handled {
                let cpu_audio = if !info.has_audio {
                    vec!["-an".into()]
                } else if container == "WEBM" {
                    vec!["-c:a".into(), "libopus".into(), "-b:a".into(), format!("{a_br}k")]
                } else {
                    vec!["-c:a".into(), "aac".into(), "-b:a".into(), format!("{a_br}k")]
                };
                if let Err(e) = self.run_two_pass_cpu(
                    input,
                    &tmp_out,
                    &container,
                    &vf,
                    fps_opt,
                    &info,
                    v_br,
                    &cpu_audio,
                    &faststart,
                    cancel,
                    on_progress,
                ) {
                    let _ = fs::remove_file(&tmp_out);
                    return Err(e);
                }
            }
            if output.exists() {
                let _ = fs::remove_file(output);
            }
            fs::rename(&tmp_out, output).map_err(|e| format!("移動壓縮檔失敗: {e}"))?;
            return Ok(output.to_path_buf());
        }

        // Source video bitrate cap to prevent CRF size bloat on already-compressed inputs
        let orig_v_kbps: u32 = if info.video_bit_rate > 0 {
            (info.video_bit_rate / 1000) as u32
        } else if info.duration > 0.0 && info.size_bytes > 0 {
            let total_k = ((info.size_bytes as f64 * 8.0) / info.duration / 1000.0) as u32;
            let a_k = if info.has_audio {
                if info.audio_bit_rate > 0 { (info.audio_bit_rate / 1000) as u32 } else { 192 }
            } else {
                0
            };
            total_k.saturating_sub(a_k)
        } else {
            0
        };

        let mut args = vec!["-y".into(), "-i".into(), input.to_string_lossy().to_string()];
        if info.has_video {
            args.extend(["-vf".into(), vf.join(",")]);
            if let Some(fps) = fps_opt {
                args.extend(["-r".into(), format!("{fps}")]);
            }

            if container == "WEBM" {
                args.extend([
                    "-c:v".into(), "libvpx-vp9".into(), "-tile-columns".into(), "2".into(),
                    "-row-mt".into(), "1".into(), "-deadline".into(), "good".into(),
                    "-cpu-used".into(), "4".into(), "-threads".into(), "0".into(),
                    "-pix_fmt".into(), "yuv420p".into(),
                ]);
                if v_br > 0 && matches!(spec.rate_control.as_str(), "abr" | "cbr") {
                    args.extend(["-b:v".into(), format!("{v_br}k")]);
                } else {
                    args.extend(["-crf".into(), spec.crf.min(63).to_string(), "-b:v".into(), "0".into()]);
                }
            } else if gpu.has_gpu {
                let enc = match spec.video_codec.as_str() {
                    "hevc" => &gpu.hevc_encoder,
                    "av1" => &gpu.av1_encoder,
                    _ => &gpu.h264_encoder,
                };
                args.extend(["-c:v".into(), enc.clone(), "-pix_fmt".into(), "yuv420p".into()]);
                if spec.rate_control == "cbr" && v_br > 0 {
                    args.extend([
                        "-b:v".into(), format!("{v_br}k"),
                        "-minrate".into(), format!("{v_br}k"),
                        "-maxrate".into(), format!("{v_br}k"),
                        "-bufsize".into(), format!("{}k", v_br * 2),
                    ]);
                } else if spec.rate_control == "abr" && v_br > 0 {
                    args.extend(["-b:v".into(), format!("{v_br}k")]);
                } else if gpu.backend == "nvenc" {
                    args.extend([
                        "-preset".into(), "p4".into(), "-tune".into(), "hq".into(),
                        "-rc".into(), "vbr".into(), "-cq".into(), spec.crf.to_string(),
                        "-b:v".into(), "0".into(), "-spatial-aq".into(), "1".into(),
                    ]);
                    if orig_v_kbps > 200 {
                        args.extend([
                            "-maxrate".into(), format!("{orig_v_kbps}k"),
                            "-bufsize".into(), format!("{}k", orig_v_kbps * 2),
                        ]);
                    }
                } else if gpu.backend == "qsv" {
                    args.extend(["-global_quality".into(), spec.crf.to_string()]);
                } else if gpu.backend == "amf" {
                    args.extend([
                        "-rc".into(), "cqp".into(),
                        "-qp_i".into(), spec.crf.to_string(),
                        "-qp_p".into(), spec.crf.to_string(),
                    ]);
                }
            } else {
                let enc = match spec.video_codec.as_str() {
                    "hevc" => "libx265",
                    "av1" => "libsvtav1",
                    _ => "libx264",
                };
                args.extend(["-c:v".into(), enc.into(), "-threads".into(), "0".into(), "-pix_fmt".into(), "yuv420p".into()]);
                if spec.rate_control == "cbr" && v_br > 0 {
                    args.extend([
                        "-b:v".into(), format!("{v_br}k"),
                        "-minrate".into(), format!("{v_br}k"),
                        "-maxrate".into(), format!("{v_br}k"),
                        "-bufsize".into(), format!("{}k", v_br * 2),
                    ]);
                } else if spec.rate_control == "abr" && v_br > 0 {
                    args.extend(["-b:v".into(), format!("{v_br}k")]);
                } else {
                    args.extend(["-preset".into(), "veryfast".into(), "-crf".into(), spec.crf.to_string()]);
                    if orig_v_kbps > 200 {
                        args.extend([
                            "-maxrate".into(), format!("{orig_v_kbps}k"),
                            "-bufsize".into(), format!("{}k", orig_v_kbps * 2),
                        ]);
                    }
                }
            }
        } else {
            args.push("-vn".into());
        }

        args.extend(safe_audio_args);
        args.extend(faststart.clone());
        args.push(tmp_out.to_string_lossy().to_string());

        let run_res = self.run_ffmpeg(&args, info.duration, cancel, on_progress, None);
        if run_res.is_err() && info.has_video && !cancel.load(Ordering::Relaxed) {
            let _ = fs::remove_file(&tmp_out);
            let mut fb = vec![
                "-y".into(),
                "-i".into(),
                input.to_string_lossy().to_string(),
                "-vf".into(),
                vf.join(","),
                "-c:v".into(),
                if container == "WEBM" { "libvpx-vp9" } else { "libx264" }.into(),
                "-threads".into(),
                "0".into(),
                "-pix_fmt".into(),
                "yuv420p".into(),
            ];
            if v_br > 0 && matches!(spec.rate_control.as_str(), "abr" | "cbr") {
                fb.extend(["-b:v".into(), format!("{v_br}k")]);
            } else {
                fb.extend(["-preset".into(), "veryfast".into(), "-crf".into(), spec.crf.to_string()]);
                if orig_v_kbps > 200 {
                    fb.extend([
                        "-maxrate".into(), format!("{orig_v_kbps}k"),
                        "-bufsize".into(), format!("{}k", orig_v_kbps * 2),
                    ]);
                }
            }
            if info.has_audio {
                fb.extend([
                    "-c:a".into(),
                    if container == "WEBM" { "libopus" } else { "aac" }.into(),
                    "-b:a".into(),
                    format!("{a_br}k"),
                ]);
            } else {
                fb.push("-an".into());
            }
            fb.extend(faststart);
            fb.push(tmp_out.to_string_lossy().to_string());
            if let Err(e) = self.run_ffmpeg(&fb, info.duration, cancel, on_progress, None) {
                let _ = fs::remove_file(&tmp_out);
                return Err(e);
            }
        } else if let Err(e) = run_res {
            let _ = fs::remove_file(&tmp_out);
            return Err(e);
        }

        if output.exists() {
            let _ = fs::remove_file(output);
        }
        fs::rename(&tmp_out, output).map_err(|e| format!("移動壓縮檔失敗: {e}"))?;
        Ok(output.to_path_buf())
    }

    fn run_ffmpeg(
        &self,
        args: &[String],
        total_duration: f64,
        cancel: &Arc<AtomicBool>,
        on_progress: &dyn Fn(f32, &str),
        cwd: Option<&Path>,
    ) -> Result<(), String> {
        let mut cmd = new_cmd(&self.ffmpeg_path);
        cmd.args(args)
            .args(["-progress", "pipe:1", "-nostats"])
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());
        if let Some(dir) = cwd {
            cmd.current_dir(dir);
        }

        let mut child = cmd.spawn().map_err(|e| format!("無法啟動 FFmpeg: {e}"))?;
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
            let mut buf = Vec::with_capacity(256);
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
                        if let Some(val) = line.strip_prefix("out_time_us=") {
                            if let Ok(us) = val.trim().parse::<f64>() {
                                if total_duration > 0.0 {
                                    let pct = ((us / 1_000_000.0) / total_duration * 100.0).clamp(0.0, 99.0) as f32;
                                    on_progress(pct, &format!("編碼中 {pct:.1}%"));
                                }
                            }
                        }
                    }
                    Err(_) => break,
                }
            }
        }

        let status = child.wait().map_err(|e| format!("等待 FFmpeg 結束失敗: {e}"))?;
        let err_txt = stderr_handle
            .and_then(|h| h.join().ok())
            .unwrap_or_default();

        if cancelled || cancel.load(Ordering::Relaxed) {
            return Err("已取消任務".to_string());
        }
        if status.success() {
            on_progress(100.0, "完成");
            Ok(())
        } else {
            let last_line = err_txt
                .lines()
                .rev()
                .find(|l| !l.trim().is_empty())
                .unwrap_or("FFmpeg 編碼失敗");
            Err(last_line.to_string())
        }
    }
}

pub fn find_binary(name: &str) -> String {
    let exe_name = if cfg!(windows) {
        format!("{name}.exe")
    } else {
        name.to_string()
    };

    // 1. Prefer user's locally installed binary on PATH
    if let Some(path_var) = std::env::var_os("PATH") {
        for dir in std::env::split_paths(&path_var) {
            let p = dir.join(&exe_name);
            if p.is_file() {
                return p.to_string_lossy().to_string();
            }
        }
    }

    // 2. Check managed & adjacent bin folders
    let mut candidates = vec![
        crate::core::config::local_data_dir().join("bin").join(&exe_name),
        PathBuf::from("bin").join(&exe_name),
        PathBuf::from("..").join("bin").join(&exe_name),
    ];
    if let Ok(cur) = std::env::current_exe() {
        if let Some(dir) = cur.parent() {
            candidates.push(dir.join("bin").join(&exe_name));
            candidates.push(dir.join(&exe_name));
            candidates.push(dir.join("..").join("..").join("..").join("bin").join(&exe_name));
        }
    }

    // 3. Common Windows package manager & manual install directories
    #[cfg(windows)]
    {
        if let Some(local_app) = std::env::var_os("LOCALAPPDATA") {
            let la = PathBuf::from(local_app);
            candidates.push(la.join("Microsoft").join("WinGet").join("Links").join(&exe_name));
        }
        if let Some(profile) = std::env::var_os("USERPROFILE") {
            let up = PathBuf::from(profile);
            candidates.push(up.join("scoop").join("shims").join(&exe_name));
            candidates.push(up.join("scoop").join("apps").join("ffmpeg").join("current").join("bin").join(&exe_name));
        }
        candidates.push(PathBuf::from(r"C:\ProgramData\chocolatey\bin").join(&exe_name));
        candidates.push(PathBuf::from(r"C:\ffmpeg\bin").join(&exe_name));
        candidates.push(PathBuf::from(r"C:\Program Files\ffmpeg\bin").join(&exe_name));
        candidates.push(PathBuf::from(r"C:\Program Files (x86)\ffmpeg\bin").join(&exe_name));
    }

    for c in candidates {
        if c.is_file() {
            return c.to_string_lossy().to_string();
        }
    }

    // 4. Shallow scan (2 levels) under WinGet Packages for *FFmpeg* installs
    #[cfg(windows)]
    if let Some(local_app) = std::env::var_os("LOCALAPPDATA") {
        let pkgs = PathBuf::from(local_app).join("Microsoft").join("WinGet").join("Packages");
        if let Ok(entries) = fs::read_dir(&pkgs) {
            for e in entries.flatten() {
                let name_lower = e.file_name().to_string_lossy().to_ascii_lowercase();
                if !name_lower.contains("ffmpeg") {
                    continue;
                }
                let direct = e.path().join("bin").join(&exe_name);
                if direct.is_file() {
                    return direct.to_string_lossy().to_string();
                }
                if let Ok(subs) = fs::read_dir(e.path()) {
                    for s in subs.flatten() {
                        let nested = s.path().join("bin").join(&exe_name);
                        if nested.is_file() {
                            return nested.to_string_lossy().to_string();
                        }
                    }
                }
            }
        }
    }

    exe_name
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Write;

    fn write_test_wav(path: &Path) {
        let sr: u32 = 44100;
        let ch: u16 = 2;
        let bits: u16 = 16;
        let frames: usize = 8820; // 0.2s
        let block_align = ch * (bits / 8);
        let byte_rate = sr * block_align as u32;
        let data_size = (frames * block_align as usize) as u32;
        let mut f = fs::File::create(path).unwrap();
        f.write_all(b"RIFF").unwrap();
        f.write_all(&(36 + data_size).to_le_bytes()).unwrap();
        f.write_all(b"WAVEfmt ").unwrap();
        f.write_all(&16u32.to_le_bytes()).unwrap();
        f.write_all(&1u16.to_le_bytes()).unwrap();
        f.write_all(&ch.to_le_bytes()).unwrap();
        f.write_all(&sr.to_le_bytes()).unwrap();
        f.write_all(&byte_rate.to_le_bytes()).unwrap();
        f.write_all(&block_align.to_le_bytes()).unwrap();
        f.write_all(&bits.to_le_bytes()).unwrap();
        f.write_all(b"data").unwrap();
        f.write_all(&data_size.to_le_bytes()).unwrap();
        for i in 0..frames {
            let v = ((i as f32 * 0.06).sin() * 12000.0) as i16;
            f.write_all(&v.to_le_bytes()).unwrap();
            f.write_all(&v.to_le_bytes()).unwrap();
        }
    }

    #[test]
    fn test_ffmpeg_pipeline_if_available() {
        let engine = FFmpegEngine::new();
        if !engine.is_available() {
            return;
        }
        let dir = std::env::temp_dir().join(format!("mmd_rs_ff_test_{}", std::process::id()));
        let _ = fs::create_dir_all(&dir);
        let src = dir.join("src.wav");
        let wav_out = dir.join("out_mmd.wav");
        let mp3_out = dir.join("out.mp3");
        let m4a_out = dir.join("out.m4a");
        write_test_wav(&src);
        let cancel = Arc::new(AtomicBool::new(false));

        let v = engine
            .convert_to_mmd_wav(&src, &wav_out, &MmdWavOptions::default(), &cancel, &|_, _| {})
            .expect("convert_to_mmd_wav failed");
        assert!(v.is_valid && wav_out.is_file());

        let conv_opts = ConvertOptions {
            target_format: "MP3".to_string(),
            quality: "192k".to_string(),
            ..Default::default()
        };
        engine
            .convert_media(&src, &mp3_out, &conv_opts, &cancel, &|_, _| {})
            .expect("convert_media MP3 failed");
        assert!(mp3_out.is_file() && fs::metadata(&mp3_out).unwrap().len() > 0);

        let spec = CompressionSpec {
            container: "M4A".to_string(),
            audio_codec: "aac".to_string(),
            audio_bitrate_kbps: 128,
            ..Default::default()
        };
        engine
            .compress_media(&src, &m4a_out, &spec, false, "cpu", &cancel, &|_, _| {})
            .expect("compress_media M4A failed");
        assert!(m4a_out.is_file() && fs::metadata(&m4a_out).unwrap().len() > 0);

        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn test_target_size_two_pass_accuracy_if_available() {
        let engine = FFmpegEngine::new();
        if !engine.is_available() {
            return;
        }
        let dir = std::env::temp_dir().join(format!("mmd_rs_2pass_test_{}", std::process::id()));
        let _ = fs::create_dir_all(&dir);
        let src = dir.join("src_vid.mp4");
        let out = dir.join("out_05mb.mp4");

        let ok = new_cmd(&engine.ffmpeg_path)
            .args([
                "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:d=3:r=30",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16",
                "-c:a", "aac", "-b:a", "128k",
                &src.to_string_lossy(),
            ])
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .status()
            .map(|s| s.success())
            .unwrap_or(false);
        if !ok {
            let _ = fs::remove_dir_all(&dir);
            return;
        }

        let cancel = Arc::new(AtomicBool::new(false));
        let spec = CompressionSpec {
            container: "MP4".to_string(),
            video_codec: "h264".to_string(),
            rate_control: "target_size".to_string(),
            target_size_mb: Some(0.5),
            audio_codec: "aac".to_string(),
            audio_bitrate_kbps: 128,
            two_pass: true,
            ..Default::default()
        };
        engine
            .compress_media(&src, &out, &spec, false, "cpu", &cancel, &|_, _| {})
            .expect("2-pass target_size failed");
        let bytes = fs::metadata(&out).unwrap().len();
        let mb = bytes as f64 / (1024.0 * 1024.0);
        assert!(
            (0.35..=0.65).contains(&mb),
            "expected ~0.50 MiB, got {mb:.3} MiB ({bytes} bytes)"
        );
        let _ = fs::remove_dir_all(&dir);
    }
}
