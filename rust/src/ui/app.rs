use crate::core::compressor::CompressionSpec;
use crate::core::config::{load_config, save_config, AppConfig};
use crate::core::downloader::{self, ParsedMediaInfo};
use crate::core::ffmpeg::{GpuInfo, MediaInfo};
use crate::core::i18n::{tr, Lang};
use crate::core::task_manager::{TaskItem, TaskManager, TaskStatus};
use crate::core::wav_analyzer::extract_wav_peaks_pure_rust;
use crate::ui::audio_player::AudioPreviewPlayer;
use crate::ui::icons::paint_icon;
use crate::ui::theme::{self, apply_visuals, display_font, load_cjk_fonts, resolve_is_dark};
use crate::ui::views;
use crate::ui::widgets::{nav_button, render_icon_btn, render_primary_btn, styled_dropdown};
use eframe::egui::{
    self, Align, Color32, CornerRadius, Frame, Layout, Pos2, RichText, Stroke, Vec2,
};
use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};

const MEDIA_EXTS: &[&str] = &[
    "mp3", "mp4", "wav", "flac", "m4a", "mkv", "webm", "ogg", "aac", "mov", "avi", "gif", "opus",
];

pub fn media_exts() -> &'static [&'static str] {
    MEDIA_EXTS
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ActiveView {
    MmdWav,
    Download,
    Converter,
    Compressor,
    Tasks,
    Settings,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum AlertKind {
    Error,
    Warning,
    #[allow(dead_code)]
    Info,
}

#[derive(Debug, Clone)]
pub struct AlertDialog {
    pub kind: AlertKind,
    pub title: String,
    pub message: String,
    pub copied_until: Option<Instant>,
    pub opened_at: Instant,
}

#[derive(Debug, Clone)]
pub struct ToastMsg {
    title: String,
    message: String,
    color: Color32,
    icon: &'static str,
    ttl: f32,
    max_ttl: f32,
}

pub struct MmdApp {
    pub cfg: AppConfig,
    pub lang: Lang,
    pub view: ActiveView,
    pub task_mgr: TaskManager,
    pub audio_player: AudioPreviewPlayer,

    // Async slots
    pub ytdlp_status: Arc<Mutex<(String, Option<String>)>>,
    pub gpu_info: Arc<Mutex<Option<GpuInfo>>>,
    pub ffmpeg_ok: Arc<Mutex<Option<bool>>>,
    pub parse_result: Arc<Mutex<Option<Result<ParsedMediaInfo, String>>>>,
    pub conv_file_infos: Arc<Mutex<HashMap<PathBuf, MediaInfo>>>,
    toasts: Vec<ToastMsg>,
    pub alert_dialog: Option<AlertDialog>,
    pub detail_task: Option<TaskItem>,
    pub is_fullscreen: bool,

    // View 01: MMD WAV
    pub mmd_url: String,
    pub mmd_file: String,
    pub mmd_sr: u32,
    pub mmd_ch: u32,
    pub mmd_gain: f32,
    pub mmd_trim_start: String,
    pub mmd_trim_end: String,
    pub mmd_remove_silence: bool,
    pub mmd_normalize: bool,
    pub mmd_show_adv: bool,
    pub mmd_peaks: Vec<f32>,
    pub mmd_loaded_name: String,
    pub mmd_last_result: Option<(PathBuf, String, bool)>,

    // View 02: Download
    pub dl_url: String,
    pub dl_batch_mode: bool,
    pub dl_batch_urls: String,
    pub dl_format: String,
    pub dl_res: String,
    pub dl_quality: String,
    pub dl_vcodec: String,
    pub dl_acodec: String,
    pub dl_export_wav: bool,
    pub dl_parsed: Option<ParsedMediaInfo>,
    pub dl_parsing: bool,

    // View 03: Converter
    pub conv_files: Vec<PathBuf>,
    pub conv_format: String,
    pub conv_res: String,
    pub conv_quality: String,
    pub conv_vcodec: String,
    pub conv_acodec: String,
    pub conv_export_wav: bool,

    // View 04: Compressor
    pub comp_file: String,
    pub comp_info: Option<MediaInfo>,
    pub comp_tab: usize,
    pub comp_slider_pct: u32,
    pub comp_preset: Option<String>,
    pub comp_use_target_size: bool,
    pub comp_target_mb: f64,
    pub comp_custom: CompressionSpec,
    pub comp_custom_vbr: u32,
    pub comp_custom_fps_idx: usize,

    // View 05: Tasks
    pub task_filter: usize,

    // Zoom & style cache
    last_scale_pref: String,
    auto_zoom_resolved: bool,
    styles_applied_key: String,
    last_dark_titlebar: Option<bool>,
    brand_tex: Option<egui::TextureHandle>,
    prev_view: ActiveView,
    view_dir: f32,
    view_anim_start: Instant,
    sidebar_anim_from: f32,
    sidebar_anim_target: f32,
    sidebar_anim_start: Instant,
}

impl MmdApp {
    pub fn new(cc: &eframe::CreationContext<'_>) -> Self {
        load_cjk_fonts(&cc.egui_ctx);
        let cfg = load_config();
        let init_side_w = if cfg.sidebar_collapsed { 68.0 } else { 216.0 };
        let init_dark = resolve_is_dark(&cfg.theme_mode);
        cc.egui_ctx.send_viewport_cmd(egui::ViewportCommand::SetTheme(if init_dark {
            egui::SystemTheme::Dark
        } else {
            egui::SystemTheme::Light
        }));
        let lang = Lang::from_code(&cfg.language);
        let task_mgr = TaskManager::new(cfg.max_concurrent_tasks);

        let ytdlp_status = Arc::new(Mutex::new((String::new(), None)));
        let gpu_info = Arc::new(Mutex::new(None));
        let ffmpeg_ok = Arc::new(Mutex::new(None));

        // Background hardware probe
        {
            let ff = task_mgr.ffmpeg.clone();
            let g_slot = gpu_info.clone();
            let f_slot = ffmpeg_ok.clone();
            let use_gpu = cfg.use_gpu_acceleration;
            let backend = cfg.gpu_backend.clone();
            thread::spawn(move || {
                let ok = ff.is_available();
                if let Ok(mut g) = f_slot.lock() {
                    *g = Some(ok);
                }
                let info = ff.detect_gpu_acceleration(use_gpu, &backend);
                if let Ok(mut g) = g_slot.lock() {
                    *g = Some(info);
                }
            });
        }

        // Background yt-dlp version check (and auto-update when enabled)
        {
            let y_slot = ytdlp_status.clone();
            let ch = cfg.ytdlp_channel.clone();
            let auto_upd = cfg.auto_update_ytdlp;
            thread::spawn(move || {
                if auto_upd {
                    let (_ok, _updated, ver, msg) = downloader::check_and_update_ytdlp(false, &ch);
                    if let Ok(mut s) = y_slot.lock() {
                        *s = (msg, if ver.is_empty() { None } else { Some(ver) });
                    }
                } else {
                    let ver = downloader::get_ytdlp_version().unwrap_or_default();
                    if let Ok(mut s) = y_slot.lock() {
                        *s = (String::new(), if ver.is_empty() { None } else { Some(ver) });
                    }
                }
            });
        }

        // Load real brand PNG logo once into GPU texture
        let brand_tex = image::load_from_memory(include_bytes!("../../../assets/app_icon.png"))
            .ok()
            .map(|img| {
                let rgba = img.to_rgba8();
                let size = [rgba.width() as usize, rgba.height() as usize];
                let color_img = egui::ColorImage::from_rgba_unmultiplied(size, rgba.as_raw());
                cc.egui_ctx
                    .load_texture("brand_logo", color_img, egui::TextureOptions::LINEAR)
            });

        Self {
            mmd_sr: cfg.mmd_wav.sample_rate,
            mmd_ch: cfg.mmd_wav.channels,
            mmd_gain: cfg.mmd_wav.volume_gain_db,
            mmd_remove_silence: cfg.mmd_wav.remove_silence,
            mmd_normalize: cfg.mmd_wav.normalize,
            dl_format: cfg.preferred_format.clone(),
            conv_format: cfg.preferred_format.clone(),
            cfg,
            lang,
            view: ActiveView::MmdWav,
            task_mgr,
            audio_player: AudioPreviewPlayer::new(),
            ytdlp_status,
            gpu_info,
            ffmpeg_ok,
            parse_result: Arc::new(Mutex::new(None)),
            conv_file_infos: Arc::new(Mutex::new(HashMap::new())),
            toasts: Vec::new(),
            alert_dialog: None,
            detail_task: None,
            is_fullscreen: false,
            mmd_url: String::new(),
            mmd_file: String::new(),
            mmd_trim_start: String::new(),
            mmd_trim_end: String::new(),
            mmd_show_adv: false,
            mmd_peaks: Vec::new(),
            mmd_loaded_name: String::new(),
            mmd_last_result: None,
            dl_url: String::new(),
            dl_batch_mode: false,
            dl_batch_urls: String::new(),
            dl_res: "best".to_string(),
            dl_quality: "best".to_string(),
            dl_vcodec: "h264".to_string(),
            dl_acodec: "aac".to_string(),
            dl_export_wav: false,
            dl_parsed: None,
            dl_parsing: false,
            conv_files: Vec::new(),
            conv_res: "original".to_string(),
            conv_quality: "best".to_string(),
            conv_vcodec: "h264".to_string(),
            conv_acodec: "aac".to_string(),
            conv_export_wav: false,
            comp_file: String::new(),
            comp_info: None,
            comp_tab: 0,
            comp_slider_pct: 50,
            comp_preset: Some("social".to_string()),
            comp_use_target_size: false,
            comp_target_mb: 25.0,
            comp_custom: CompressionSpec::default(),
            comp_custom_vbr: 2500,
            comp_custom_fps_idx: 0,
            task_filter: 0,
            last_scale_pref: String::new(),
            auto_zoom_resolved: false,
            styles_applied_key: String::new(),
            last_dark_titlebar: None,
            brand_tex,
            prev_view: ActiveView::MmdWav,
            view_dir: 1.0,
            view_anim_start: Instant::now() - std::time::Duration::from_secs(1),
            sidebar_anim_from: init_side_w,
            sidebar_anim_target: init_side_w,
            sidebar_anim_start: Instant::now() - std::time::Duration::from_secs(1),
        }
    }

    pub fn show_toast(&mut self, text: impl Into<String>, color: Color32) {
        let icon = if color.r() > color.g().saturating_add(40) {
            "alert"
        } else if color.g() > color.r().saturating_add(25) {
            "check"
        } else {
            "info"
        };
        let msg = text.into();
        if self.toasts.len() >= 4 {
            self.toasts.remove(0);
        }
        self.toasts.push(ToastMsg {
            title: String::new(),
            message: msg,
            color,
            icon,
            ttl: 3.6,
            max_ttl: 3.6,
        });
    }

    pub fn show_dialog(
        &mut self,
        kind: AlertKind,
        title: impl Into<String>,
        message: impl Into<String>,
    ) {
        self.alert_dialog = Some(AlertDialog {
            kind,
            title: title.into(),
            message: message.into(),
            copied_until: None,
            opened_at: Instant::now(),
        });
    }

    pub fn probe_conv_files_async(&self, paths: Vec<PathBuf>) {
        let missing: Vec<PathBuf> = if let Ok(map) = self.conv_file_infos.lock() {
            paths
                .into_iter()
                .filter(|p| !map.contains_key(p))
                .collect()
        } else {
            return;
        };
        if missing.is_empty() {
            return;
        }
        let ff = self.task_mgr.ffmpeg.clone();
        let slot = self.conv_file_infos.clone();
        thread::spawn(move || {
            for p in missing {
                if let Ok(info) = ff.probe_media(&p) {
                    if let Ok(mut map) = slot.lock() {
                        map.insert(p, info);
                    }
                }
            }
        });
    }

    pub fn load_preview_audio(&mut self, path: &Path) {
        self.mmd_peaks = extract_wav_peaks_pure_rust(path, 160);
        let dur = self
            .task_mgr
            .ffmpeg
            .probe_media(path)
            .map(|i| i.duration)
            .unwrap_or(0.0);
        let _ = self.audio_player.load_file(path, dur);
        self.mmd_loaded_name = path
            .file_name()
            .and_then(|s| s.to_str())
            .unwrap_or("")
            .to_string();
    }

    pub fn paste_clipboard() -> Option<String> {
        arboard::Clipboard::new().ok().and_then(|mut c| c.get_text().ok())
    }

    pub fn collect_media_in_folder(dir: &Path, out: &mut Vec<PathBuf>) {
        let Ok(entries) = std::fs::read_dir(dir) else {
            return;
        };
        for entry in entries.flatten() {
            let p = entry.path();
            if p.is_dir() {
                Self::collect_media_in_folder(&p, out);
            } else if let Some(ext) = p.extension().and_then(|e| e.to_str()) {
                if MEDIA_EXTS.contains(&ext.to_ascii_lowercase().as_str()) && !out.contains(&p) {
                    out.push(p);
                }
            }
        }
    }

    pub fn retest_gpu(&self) {
        let ff = self.task_mgr.ffmpeg.clone();
        let g_slot = self.gpu_info.clone();
        let f_slot = self.ffmpeg_ok.clone();
        let use_gpu = self.cfg.use_gpu_acceleration;
        let backend = self.cfg.gpu_backend.clone();
        if let Ok(mut g) = g_slot.lock() {
            *g = None;
        }
        thread::spawn(move || {
            let ok = ff.is_available();
            if let Ok(mut f) = f_slot.lock() {
                *f = Some(ok);
            }
            let info = ff.detect_gpu_acceleration(use_gpu, &backend);
            if let Ok(mut g) = g_slot.lock() {
                *g = Some(info);
            }
        });
    }

    fn handle_dropped_files(&mut self, ctx: &egui::Context) {
        let dropped = ctx.input(|i| i.raw.dropped_files.clone());
        if dropped.is_empty() {
            return;
        }
        let paths: Vec<PathBuf> = dropped.into_iter().filter_map(|f| f.path).collect();
        if paths.is_empty() {
            return;
        }
        match self.view {
            ActiveView::MmdWav => {
                if let Some(p) = paths.first() {
                    self.mmd_file = p.to_string_lossy().to_string();
                    self.load_preview_audio(p);
                }
            }
            ActiveView::Converter => {
                let mut added = Vec::new();
                for p in paths {
                    if p.is_dir() {
                        let mut found = Vec::new();
                        Self::collect_media_in_folder(&p, &mut found);
                        for fp in found {
                            if !self.conv_files.contains(&fp) {
                                added.push(fp.clone());
                                self.conv_files.push(fp);
                            }
                        }
                    } else if !self.conv_files.contains(&p) {
                        added.push(p.clone());
                        self.conv_files.push(p);
                    }
                }
                if !added.is_empty() {
                    self.probe_conv_files_async(added);
                }
            }
            ActiveView::Compressor => {
                if let Some(p) = paths.first() {
                    self.comp_file = p.to_string_lossy().to_string();
                    self.comp_info = self.task_mgr.ffmpeg.probe_media(p).ok();
                }
            }
            _ => {}
        }
    }
}

impl eframe::App for MmdApp {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        // Apply zoom factor ONCE per preference change (zero oscillation!)
        let pref_changed = self.last_scale_pref != self.cfg.ui_scale;
        let need_auto = self.cfg.ui_scale == "auto" && !self.auto_zoom_resolved;
        if pref_changed || need_auto {
            if let Some(zoom) = theme::resolve_zoom_factor(&self.cfg.ui_scale, ctx) {
                if (ctx.zoom_factor() - zoom).abs() > 0.001 {
                    ctx.set_zoom_factor(zoom);
                }
                self.last_scale_pref = self.cfg.ui_scale.clone();
                if self.cfg.ui_scale == "auto" {
                    self.auto_zoom_resolved = true;
                }
            }
        }

        let dark = resolve_is_dark(&self.cfg.theme_mode);
        if self.last_dark_titlebar != Some(dark) {
            ctx.send_viewport_cmd(egui::ViewportCommand::SetTheme(if dark {
                egui::SystemTheme::Dark
            } else {
                egui::SystemTheme::Light
            }));
            self.last_dark_titlebar = Some(dark);
        }
        let p = theme::palette(dark, &self.cfg.accent_color);
        let style_key = format!("{dark}_{}", self.cfg.accent_color);
        if self.styles_applied_key != style_key {
            apply_visuals(ctx, &p, dark);
            self.styles_applied_key = style_key;
        }

        self.handle_dropped_files(ctx);

        // Keyboard shortcuts: F11 fullscreen toggle, Escape closes modals or exits fullscreen
        if ctx.input(|i| i.key_pressed(egui::Key::F11)) {
            self.is_fullscreen = !self.is_fullscreen;
            ctx.send_viewport_cmd(egui::ViewportCommand::Fullscreen(self.is_fullscreen));
        }
        if ctx.input(|i| i.key_pressed(egui::Key::Escape)) {
            if self.alert_dialog.is_some() {
                self.alert_dialog = None;
            } else if self.detail_task.is_some() {
                self.detail_task = None;
            } else if self.is_fullscreen {
                self.is_fullscreen = false;
                ctx.send_viewport_cmd(egui::ViewportCommand::Fullscreen(false));
            }
        }

        // Auto-load newly finished MMD WAV verification result + audio preview
        if let Some((wav_path, msg, valid)) = self.task_mgr.take_latest_mmd_result() {
            self.mmd_last_result = Some((wav_path.clone(), msg, valid));
            self.load_preview_audio(&wav_path);
            self.show_toast(tr(self.lang, "toast.mmd_ready"), if valid { p.success } else { p.warning });
        }

        // Periodic repaint when tasks run, parsing, or audio is playing
        if self.task_mgr.snapshot().iter().any(|t| matches!(t.status, TaskStatus::Queued | TaskStatus::Running))
            || self.dl_parsing
            || self.audio_player.is_playing()
        {
            ctx.request_repaint_after(std::time::Duration::from_millis(120));
        }

        // Top Header Bar (matching original Python MainWindow 54px header)
        egui::TopBottomPanel::top("header")
            .exact_height(54.0)
            .frame(
                Frame::new()
                    .fill(p.bg_header)
                    .stroke(Stroke::new(1.0_f32, p.border))
                    .inner_margin(egui::Margin::symmetric(20, 8)),
            )
            .show(ctx, |ui| {
                ui.horizontal(|ui| {
                    let (br, _) = ui.allocate_exact_size(Vec2::splat(30.0), egui::Sense::hover());
                    if let Some(tex) = &self.brand_tex {
                        ui.painter().image(
                            tex.id(),
                            br,
                            egui::Rect::from_min_max(Pos2::ZERO, Pos2::new(1.0, 1.0)),
                            Color32::WHITE,
                        );
                    } else {
                        paint_icon(ui.painter(), "brand", br.center(), 26.0, p.accent);
                    }
                    ui.label(
                        RichText::new("MMD AUDIO DOWNLOADER")
                            .font(display_font(20.0))
                            .color(p.text_primary),
                    );
                    ui.label(
                        RichText::new("/")
                            .font(display_font(16.0))
                            .color(p.accent_title),
                    );
                    ui.label(
                        RichText::new(tr(self.lang, "app.subtitle"))
                            .color(p.text_secondary)
                            .size(12.0),
                    );

                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if render_icon_btn(
                            ui,
                            &p,
                            "settings",
                            tr(self.lang, "nav.settings"),
                            Vec2::new(94.0, 34.0),
                            true,
                        ) {
                            self.view = ActiveView::Settings;
                        }

                        let (theme_icon, theme_lbl) = match self.cfg.theme_mode.as_str() {
                            "light" => ("sun", tr(self.lang, "theme.light")),
                            "system" => ("monitor", tr(self.lang, "theme.system")),
                            _ => ("moon", tr(self.lang, "theme.dark")),
                        };
                        if render_icon_btn(
                            ui,
                            &p,
                            theme_icon,
                            theme_lbl,
                            Vec2::new(112.0, 34.0),
                            true,
                        ) {
                            self.cfg.theme_mode = match self.cfg.theme_mode.as_str() {
                                "dark" => "light",
                                "light" => "system",
                                _ => "dark",
                            }
                            .to_string();
                            let _ = save_config(&self.cfg);
                        }

                        let lang_opts: Vec<(Lang, &str)> =
                            Lang::ALL.iter().map(|&l| (l, l.label())).collect();
                        if styled_dropdown(
                            ui,
                            &p,
                            "header_lang",
                            &mut self.lang,
                            &lang_opts,
                            116.0,
                            true,
                        ) {
                            self.cfg.language = self.lang.code().to_string();
                            let _ = save_config(&self.cfg);
                        }
                        let (gr, _) = ui.allocate_exact_size(Vec2::splat(16.0), egui::Sense::hover());
                        paint_icon(ui.painter(), "globe", gr.center(), 15.0, p.text_secondary);
                    });
                });
            });

        // Left Collapsible Sidebar (exact 216px / 68px with OutBack(0.45) 260ms spring!)
        let target_side_w = if self.cfg.sidebar_collapsed {
            68.0
        } else {
            216.0
        };
        if (target_side_w - self.sidebar_anim_target).abs() > 0.5 {
            let cur_t = (self.sidebar_anim_start.elapsed().as_secs_f32() / 0.26).clamp(0.0, 1.0);
            let cur_w = self.sidebar_anim_from
                + (self.sidebar_anim_target - self.sidebar_anim_from)
                    * theme::ease_out_back(cur_t, 0.45);
            self.sidebar_anim_from = cur_w;
            self.sidebar_anim_target = target_side_w;
            self.sidebar_anim_start = Instant::now();
        }
        let sb_t = (self.sidebar_anim_start.elapsed().as_secs_f32() / 0.26).clamp(0.0, 1.0);
        let side_w = (self.sidebar_anim_from
            + (self.sidebar_anim_target - self.sidebar_anim_from)
                * theme::ease_out_back(sb_t, 0.45))
        .clamp(60.0, 232.0);
        if sb_t < 1.0 {
            ctx.request_repaint();
        }
        let draw_collapsed = side_w < 138.0;
        egui::SidePanel::left("sidebar")
            .exact_width(side_w)
            .frame(
                Frame::new()
                    .fill(p.bg_sidebar)
                    .stroke(Stroke::new(1.0_f32, p.border))
                    .inner_margin(egui::Margin::symmetric(12, 16)),
            )
            .show(ctx, |ui| {
                if nav_button(ui, &p, "collapse", tr(self.lang, "nav.collapse"), false, draw_collapsed) {
                    self.cfg.sidebar_collapsed = !self.cfg.sidebar_collapsed;
                    let _ = save_config(&self.cfg);
                }
                ui.add_space(10.0);

                let nav_items = [
                    (ActiveView::MmdWav, "waveform", "nav.mmd"),
                    (ActiveView::Download, "download", "nav.dl"),
                    (ActiveView::Converter, "convert", "nav.conv"),
                    (ActiveView::Compressor, "compress", "nav.comp"),
                    (ActiveView::Tasks, "tasks", "nav.tasks"),
                    (ActiveView::Settings, "settings", "nav.settings"),
                ];
                for (target, icon, key) in nav_items {
                    if nav_button(ui, &p, icon, tr(self.lang, key), self.view == target, draw_collapsed) {
                        self.view = target;
                    }
                    ui.add_space(6.0);
                }

                ui.with_layout(Layout::bottom_up(Align::LEFT), |ui| {
                    if !draw_collapsed {
                        ui.add_space(4.0);
                        ui.label(RichText::new("16-bit PCM WAV Engine").color(p.text_muted).size(11.0));
                        ui.label(
                            RichText::new("MMD STUDIO · v2.5.5")
                                .font(display_font(12.5))
                                .color(p.text_secondary),
                        );
                        ui.add_space(8.0);
                        let (lr, _) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 1.0), egui::Sense::hover());
                        ui.painter().line_segment(
                            [Pos2::new(lr.min.x, lr.center().y), Pos2::new(lr.max.x, lr.center().y)],
                            Stroke::new(1.0_f32, p.border),
                        );
                    }
                });
            });

        // Directional Shared-Axis Y + Fade (OutBack 0.55, 260ms matching AnimatedStackedWidget)
        let view_idx = |v: ActiveView| -> i32 {
            match v {
                ActiveView::MmdWav => 0,
                ActiveView::Download => 1,
                ActiveView::Converter => 2,
                ActiveView::Compressor => 3,
                ActiveView::Tasks => 4,
                ActiveView::Settings => 5,
            }
        };
        if self.view != self.prev_view {
            self.view_dir = if view_idx(self.view) >= view_idx(self.prev_view) {
                1.0
            } else {
                -1.0
            };
            self.prev_view = self.view;
            self.view_anim_start = Instant::now();
        }
        let anim_t = (self.view_anim_start.elapsed().as_secs_f32() / 0.26).clamp(0.0, 1.0);
        let ease_pos = theme::ease_out_back(anim_t, 0.55);
        let fade_ease = theme::ease_out_cubic(anim_t);
        let slide_y = ((1.0 - ease_pos) * 22.0 * self.view_dir).max(-16.0);
        if anim_t < 1.0 {
            ctx.request_repaint();
        }

        // Main Centered Single-Column Content Area
        egui::CentralPanel::default()
            .frame(Frame::new().fill(p.bg_window).inner_margin(egui::Margin::same(24)))
            .show(ctx, |ui| {
                let panel_rect = ui.max_rect();
                egui::ScrollArea::vertical().auto_shrink([false, false]).show(ui, |ui| {
                    let avail = ui.max_rect().width();
                    let cw = avail.min(1040.0).max(400.0);
                    let pad = ((avail - cw) * 0.5).max(0.0);
                    ui.add_space(slide_y.max(0.0));
                    ui.horizontal(|ui| {
                        ui.add_space(pad);
                        ui.vertical(|ui| {
                            ui.set_width(cw);
                            match self.view {
                                ActiveView::MmdWav => views::mmd_wav::render(self, ui, &p, cw),
                                ActiveView::Download => views::download::render(self, ui, &p, cw),
                                ActiveView::Converter => views::converter::render(self, ui, &p, cw),
                                ActiveView::Compressor => views::compressor::render(self, ui, &p, cw),
                                ActiveView::Tasks => views::tasks::render(self, ui, &p, cw),
                                ActiveView::Settings => views::settings::render(self, ui, &p, cw),
                            }
                        });
                    });
                });
                // Smooth fade-in veil over incoming view (matching QGraphicsOpacityEffect)
                if fade_ease < 0.995 {
                    let a = ((1.0 - fade_ease) * 210.0) as u8;
                    ui.painter().rect_filled(
                        panel_rect,
                        CornerRadius::ZERO,
                        Color32::from_rgba_unmultiplied(
                            p.bg_window.r(),
                            p.bg_window.g(),
                            p.bg_window.b(),
                            a,
                        ),
                    );
                }
            });

        // Styled Task Detail Modal Dialog with dimmed backdrop scrim
        if let Some(task) = self.detail_task.clone() {
            let mut close_dlg = false;
            let screen = ctx.screen_rect();
            egui::Area::new(egui::Id::new("modal_scrim"))
                .order(egui::Order::Middle)
                .fixed_pos(screen.min)
                .show(ctx, |ui| {
                    let (_, sr) = ui.allocate_exact_size(screen.size(), egui::Sense::click());
                    ui.painter().rect_filled(
                        screen,
                        CornerRadius::ZERO,
                        Color32::from_rgba_unmultiplied(0, 0, 0, 120),
                    );
                    if sr.clicked() {
                        close_dlg = true;
                    }
                });
            egui::Area::new(egui::Id::new("modal_card"))
                .order(egui::Order::Foreground)
                .anchor(egui::Align2::CENTER_CENTER, Vec2::ZERO)
                .show(ctx, |ui| {
                    Frame::new()
                        .fill(p.bg_card)
                        .stroke(Stroke::new(1.0_f32, p.border_strong))
                        .corner_radius(CornerRadius::same(20))
                        .inner_margin(egui::Margin::same(22))
                        .shadow(egui::Shadow {
                            offset: [0, 10],
                            blur: 28,
                            spread: 0,
                            color: Color32::from_rgba_unmultiplied(0, 0, 0, 110),
                        })
                        .show(ui, |ui| {
                            ui.set_width(500.0);
                            ui.label(
                                RichText::new(format!(
                                    "{} — {}",
                                    tr(self.lang, "tasks.detail"),
                                    task.title
                                ))
                                .color(p.text_primary)
                                .strong()
                                .size(15.5),
                            );
                            ui.add_space(8.0);
                            ui.label(
                                RichText::new(format!(
                                    "{}: {}  |  {}: {}",
                                    tr(self.lang, "modal.type"),
                                    task.kind,
                                    tr(self.lang, "modal.format"),
                                    task.target_format
                                ))
                                .color(p.accent_title)
                                .strong(),
                            );
                            ui.label(format!("{}: {}", tr(self.lang, "modal.source"), task.source));
                            ui.label(format!("{}: {}", tr(self.lang, "modal.created"), task.created_at));
                            if let Some(out) = &task.output_file {
                                ui.label(format!("{}: {}", tr(self.lang, "modal.output"), out.display()));
                            }
                            ui.add_space(6.0);
                            let (lr, _) = ui.allocate_exact_size(
                                Vec2::new(ui.available_width(), 1.0),
                                egui::Sense::hover(),
                            );
                            ui.painter().line_segment(
                                [Pos2::new(lr.min.x, lr.center().y), Pos2::new(lr.max.x, lr.center().y)],
                                Stroke::new(1.0_f32, p.border),
                            );
                            ui.add_space(6.0);
                            ui.label(RichText::new(&task.message).color(p.text_secondary));
                            ui.add_space(12.0);
                            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                if render_icon_btn(
                                    ui,
                                    &p,
                                    "check",
                                    tr(self.lang, "common.close"),
                                    Vec2::new(96.0, 34.0),
                                    true,
                                ) {
                                    close_dlg = true;
                                }
                            });
                        });
                });
            if close_dlg {
                self.detail_task = None;
            }
        }

        // StyledDialog Alert Modal (Error / Warning / Info matching ui/components/styled_dialog.py)
        if let Some(dlg) = self.alert_dialog.clone() {
            let mut close_alert = false;
            let mut mark_copied = false;
            let anim = (dlg.opened_at.elapsed().as_secs_f32() / 0.18).clamp(0.0, 1.0);
            let ease = theme::ease_out_cubic(anim);
            if anim < 1.0 {
                ctx.request_repaint();
            }
            let (badge_col, eyebrow, icon_name) = match dlg.kind {
                AlertKind::Error => (p.danger, "ERROR", "alert"),
                AlertKind::Warning => (p.warning, "WARNING", "alert"),
                AlertKind::Info => (p.accent, "INFO", "info"),
            };
            let is_copied = dlg
                .copied_until
                .map(|t| Instant::now() < t)
                .unwrap_or(false);
            if is_copied {
                ctx.request_repaint_after(Duration::from_millis(120));
            }

            let screen = ctx.screen_rect();
            egui::Area::new(egui::Id::new("alert_scrim"))
                .order(egui::Order::Foreground)
                .fixed_pos(screen.min)
                .show(ctx, |ui| {
                    let (_, sr) = ui.allocate_exact_size(screen.size(), egui::Sense::click());
                    ui.painter().rect_filled(
                        screen,
                        CornerRadius::ZERO,
                        Color32::from_rgba_unmultiplied(0, 0, 0, (135.0 * ease) as u8),
                    );
                    if sr.clicked() {
                        close_alert = true;
                    }
                });

            let y_shift = (1.0 - ease) * 12.0;
            egui::Area::new(egui::Id::new("alert_card"))
                .order(egui::Order::Tooltip)
                .anchor(egui::Align2::CENTER_CENTER, Vec2::new(0.0, y_shift))
                .show(ctx, |ui| {
                    let card_bg = Color32::from_rgba_unmultiplied(
                        p.bg_card.r(),
                        p.bg_card.g(),
                        p.bg_card.b(),
                        (255.0 * ease) as u8,
                    );
                    let card_br = Color32::from_rgba_unmultiplied(
                        p.border_strong.r(),
                        p.border_strong.g(),
                        p.border_strong.b(),
                        (255.0 * ease) as u8,
                    );
                    Frame::new()
                        .fill(card_bg)
                        .stroke(Stroke::new(1.5_f32, card_br))
                        .corner_radius(CornerRadius::same(22))
                        .inner_margin(egui::Margin::same(24))
                        .shadow(egui::Shadow {
                            offset: [0, 12],
                            blur: 32,
                            spread: 0,
                            color: Color32::from_rgba_unmultiplied(0, 0, 0, (130.0 * ease) as u8),
                        })
                        .show(ui, |ui| {
                            ui.set_width(460.0);
                            ui.horizontal(|ui| {
                                ui.spacing_mut().item_spacing.x = 14.0;
                                let (br, _) =
                                    ui.allocate_exact_size(Vec2::splat(44.0), egui::Sense::hover());
                                ui.painter().circle_filled(
                                    br.center(),
                                    22.0,
                                    Color32::from_rgba_unmultiplied(
                                        badge_col.r(),
                                        badge_col.g(),
                                        badge_col.b(),
                                        (38.0 * ease) as u8,
                                    ),
                                );
                                ui.painter().circle_stroke(
                                    br.center(),
                                    22.0,
                                    Stroke::new(
                                        1.0_f32,
                                        Color32::from_rgba_unmultiplied(
                                            badge_col.r(),
                                            badge_col.g(),
                                            badge_col.b(),
                                            (110.0 * ease) as u8,
                                        ),
                                    ),
                                );
                                paint_icon(ui.painter(), icon_name, br.center(), 20.0, badge_col);
                                ui.vertical(|ui| {
                                    ui.label(
                                        RichText::new(eyebrow)
                                            .font(display_font(12.0))
                                            .color(badge_col),
                                    );
                                    ui.label(
                                        RichText::new(&dlg.title)
                                            .color(p.text_primary)
                                            .strong()
                                            .size(16.0),
                                    );
                                });
                            });
                            ui.add_space(12.0);
                            egui::ScrollArea::vertical()
                                .max_height(180.0)
                                .show(ui, |ui| {
                                    ui.add(
                                        egui::Label::new(
                                            RichText::new(&dlg.message)
                                                .color(p.text_secondary)
                                                .size(13.0),
                                        )
                                        .wrap()
                                        .selectable(true),
                                    );
                                });
                            ui.add_space(18.0);
                            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                if render_primary_btn(ui, &p, tr(self.lang, "dlg.ok"), 104.0) {
                                    close_alert = true;
                                }
                                if dlg.kind == AlertKind::Error {
                                    let copy_lbl = tr(
                                        self.lang,
                                        if is_copied {
                                            "dlg.copied"
                                        } else {
                                            "dlg.copy_error"
                                        },
                                    );
                                    if render_icon_btn(
                                        ui,
                                        &p,
                                        if is_copied { "check" } else { "clipboard" },
                                        copy_lbl,
                                        Vec2::new(118.0, 38.0),
                                        true,
                                    ) {
                                        if let Ok(mut cb) = arboard::Clipboard::new() {
                                            let _ = cb.set_text(dlg.message.clone());
                                        }
                                        mark_copied = true;
                                    }
                                }
                            });
                        });
                });

            if mark_copied {
                if let Some(d) = &mut self.alert_dialog {
                    d.copied_until = Some(Instant::now() + Duration::from_millis(1800));
                }
            }
            if close_alert {
                self.alert_dialog = None;
            }
        }

        // Stackable Editorial Toast Queue (matching ui/components/toast.py)
        let dt = ctx.input(|i| i.unstable_dt).min(0.1);
        let mut remove_indices = Vec::new();
        for (idx, toast) in self.toasts.iter_mut().enumerate() {
            toast.ttl -= dt;
            if toast.ttl <= 0.0 {
                remove_indices.push(idx);
            }
        }
        for idx in remove_indices.into_iter().rev() {
            self.toasts.remove(idx);
        }

        if !self.toasts.is_empty() {
            ctx.request_repaint();
            let mut dismiss_idx: Option<usize> = None;
            let mut bottom_offset = -20.0_f32;
            for (idx, toast) in self.toasts.iter().enumerate().rev() {
                let elapsed = (toast.max_ttl - toast.ttl).max(0.0);
                let in_t = (elapsed / 0.20).clamp(0.0, 1.0);
                let out_t = (toast.ttl / 0.16).clamp(0.0, 1.0);
                let ease_in = theme::ease_out_cubic(in_t);
                let ease_out = out_t * out_t * out_t;
                let alpha = ease_in.min(ease_out);
                let y_off = bottom_offset + (1.0 - ease_in) * 14.0;
                let col = toast.color;
                let title = toast.title.clone();
                let msg = toast.message.clone();
                let ic = toast.icon;

                let area_resp = egui::Area::new(egui::Id::new(("toast_item", idx)))
                    .order(egui::Order::Tooltip)
                    .anchor(egui::Align2::RIGHT_BOTTOM, Vec2::new(-20.0, y_off))
                    .show(ctx, |ui| {
                        let bg = Color32::from_rgba_unmultiplied(
                            p.bg_card.r(),
                            p.bg_card.g(),
                            p.bg_card.b(),
                            (255.0 * alpha) as u8,
                        );
                        let br = Color32::from_rgba_unmultiplied(
                            p.border_strong.r(),
                            p.border_strong.g(),
                            p.border_strong.b(),
                            (255.0 * alpha) as u8,
                        );
                        let fr = Frame::new()
                            .fill(bg)
                            .stroke(Stroke::new(1.0_f32, br))
                            .corner_radius(CornerRadius::same(12))
                            .inner_margin(egui::Margin {
                                left: 16,
                                right: 10,
                                top: 10,
                                bottom: 10,
                            })
                            .shadow(egui::Shadow {
                                offset: [0, 6],
                                blur: 18,
                                spread: 0,
                                color: Color32::from_rgba_unmultiplied(
                                    0,
                                    0,
                                    0,
                                    (90.0 * alpha) as u8,
                                ),
                            })
                            .show(ui, |ui| {
                                ui.set_width(304.0);
                                ui.horizontal(|ui| {
                                    ui.spacing_mut().item_spacing.x = 10.0;
                                    let (ir, _) = ui.allocate_exact_size(
                                        Vec2::splat(26.0),
                                        egui::Sense::hover(),
                                    );
                                    ui.painter().circle_filled(
                                        ir.center(),
                                        13.0,
                                        Color32::from_rgba_unmultiplied(
                                            col.r(),
                                            col.g(),
                                            col.b(),
                                            (42.0 * alpha) as u8,
                                        ),
                                    );
                                    paint_icon(
                                        ui.painter(),
                                        ic,
                                        ir.center(),
                                        13.0,
                                        Color32::from_rgba_unmultiplied(
                                            col.r(),
                                            col.g(),
                                            col.b(),
                                            (255.0 * alpha) as u8,
                                        ),
                                    );
                                    ui.vertical(|ui| {
                                        ui.set_max_width(226.0);
                                        if !title.is_empty() {
                                            ui.label(
                                                RichText::new(&title)
                                                    .color(Color32::from_rgba_unmultiplied(
                                                        p.text_primary.r(),
                                                        p.text_primary.g(),
                                                        p.text_primary.b(),
                                                        (255.0 * alpha) as u8,
                                                    ))
                                                    .strong()
                                                    .size(12.5),
                                            );
                                        }
                                        let tc = if title.is_empty() {
                                            p.text_primary
                                        } else {
                                            p.text_secondary
                                        };
                                        ui.add(
                                            egui::Label::new(
                                                RichText::new(&msg)
                                                    .color(Color32::from_rgba_unmultiplied(
                                                        tc.r(),
                                                        tc.g(),
                                                        tc.b(),
                                                        (255.0 * alpha) as u8,
                                                    ))
                                                    .size(12.2),
                                            )
                                            .wrap(),
                                        );
                                    });
                                    ui.with_layout(
                                        Layout::right_to_left(Align::Center),
                                        |ui| {
                                            let (cr, cresp) = ui.allocate_exact_size(
                                                Vec2::splat(22.0),
                                                egui::Sense::click(),
                                            );
                                            paint_icon(
                                                ui.painter(),
                                                "close",
                                                cr.center(),
                                                11.0,
                                                Color32::from_rgba_unmultiplied(
                                                    p.text_muted.r(),
                                                    p.text_muted.g(),
                                                    p.text_muted.b(),
                                                    (255.0 * alpha) as u8,
                                                ),
                                            );
                                            if cresp.clicked() {
                                                dismiss_idx = Some(idx);
                                            }
                                        },
                                    );
                                });
                            });
                        // Crisp 4px left colored accent bar
                        let r = fr.response.rect;
                        let stripe = egui::Rect::from_min_max(
                            Pos2::new(r.min.x + 1.0, r.min.y + 8.0),
                            Pos2::new(r.min.x + 5.0, r.max.y - 8.0),
                        );
                        ui.painter().rect_filled(
                            stripe,
                            CornerRadius::same(2),
                            Color32::from_rgba_unmultiplied(
                                col.r(),
                                col.g(),
                                col.b(),
                                (255.0 * alpha) as u8,
                            ),
                        );
                    });
                bottom_offset -= area_resp.response.rect.height() + 10.0;
            }
            if let Some(i) = dismiss_idx {
                self.toasts.remove(i);
            }
        }
    }
}
