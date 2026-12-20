use directories::ProjectDirs;
use serde::{Deserialize, Serialize};
use std::fs;
use std::path::PathBuf;

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(default)]
pub struct MmdWavConfig {
    pub sample_rate: u32,
    pub channels: u32,
    pub bit_depth: u32,
    pub volume_gain_db: f32,
    pub remove_silence: bool,
    pub normalize: bool,
}

impl Default for MmdWavConfig {
    fn default() -> Self {
        Self {
            sample_rate: 44100,
            channels: 2,
            bit_depth: 16,
            volume_gain_db: 0.0,
            remove_silence: false,
            normalize: false,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(default)]
pub struct AppConfig {
    pub output_dir: String,
    pub max_concurrent_tasks: usize,
    pub theme_mode: String,
    pub accent_color: String,
    pub language: String,
    pub ui_scale: String,
    pub preferred_format: String,
    pub use_gpu_acceleration: bool,
    pub gpu_backend: String,
    pub sidebar_collapsed: bool,
    pub auto_update_ytdlp: bool,
    pub ytdlp_channel: String,
    pub ytdlp_last_checked: String,
    pub mmd_wav: MmdWavConfig,
}

impl Default for AppConfig {
    fn default() -> Self {
        let default_out = directories::UserDirs::new()
            .and_then(|u| {
                u.download_dir()
                    .map(|p| p.join("MMD_Audio_Downloader").to_string_lossy().to_string())
            })
            .unwrap_or_else(|| "downloads".to_string());

        Self {
            output_dir: default_out,
            max_concurrent_tasks: 3,
            theme_mode: "dark".to_string(),
            accent_color: "#AF485B".to_string(),
            language: "zh_TW".to_string(),
            ui_scale: "auto".to_string(),
            preferred_format: "WAV".to_string(),
            use_gpu_acceleration: true,
            gpu_backend: "auto".to_string(),
            sidebar_collapsed: false,
            auto_update_ytdlp: true,
            ytdlp_channel: "nightly".to_string(),
            ytdlp_last_checked: String::new(),
            mmd_wav: MmdWavConfig::default(),
        }
    }
}

pub fn config_file_path() -> PathBuf {
    if let Some(proj) = ProjectDirs::from("com", "MMDStudio", "MMD_Audio_Downloader_Rust") {
        proj.config_dir().join("config.json")
    } else {
        PathBuf::from("mmd_rust_config.json")
    }
}

pub fn local_data_dir() -> PathBuf {
    if let Some(proj) = ProjectDirs::from("com", "MMDStudio", "MMD_Audio_Downloader_Rust") {
        proj.data_local_dir().to_path_buf()
    } else {
        PathBuf::from("mmd_rust_data")
    }
}

pub fn load_config() -> AppConfig {
    let path = config_file_path();
    if let Ok(raw) = fs::read_to_string(&path) {
        if let Ok(cfg) = serde_json::from_str::<AppConfig>(&raw) {
            return cfg;
        }
    }
    AppConfig::default()
}

pub fn save_config(cfg: &AppConfig) -> Result<(), String> {
    let path = config_file_path();
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent).map_err(|e| format!("建立設定目錄失敗: {e}"))?;
    }
    let json = serde_json::to_string_pretty(cfg).map_err(|e| format!("序列化設定失敗: {e}"))?;
    fs::write(&path, json).map_err(|e| format!("寫入設定檔失敗: {e}"))?;
    Ok(())
}

/// Detect Windows 10/11 AppsUseLightTheme preference without extra dependencies.
pub fn detect_windows_system_dark() -> bool {
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        let out = std::process::Command::new("reg")
            .args([
                "query",
                r"HKCU\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
                "/v",
                "AppsUseLightTheme",
            ])
            .creation_flags(0x08000000)
            .output();
        if let Ok(o) = out {
            let txt = String::from_utf8_lossy(&o.stdout);
            if txt.contains("0x1") {
                return false;
            }
            if txt.contains("0x0") {
                return true;
            }
        }
    }
    true
}
