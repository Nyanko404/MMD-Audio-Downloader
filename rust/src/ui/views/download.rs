use crate::core::downloader;
use crate::core::ffmpeg::{ConvertOptions, MmdWavOptions};
use crate::core::i18n::tr;
use crate::core::url_utils::format_time;
use crate::ui::app::MmdApp;
use crate::ui::icons::paint_icon;
use crate::ui::theme::Palette;
use crate::ui::widgets::{
    render_card, render_format_grid, render_hero, render_icon_btn, render_primary_btn_with_icon,
    styled_text_input,
};
use eframe::egui::{self, Color32, CornerRadius, Pos2, RichText, Stroke, Vec2};
use std::path::PathBuf;
use std::thread;

pub fn render(app: &mut MmdApp, ui: &mut egui::Ui, p: &Palette, cw: f32) {
    render_hero(
        ui,
        p,
        "● 02 / MEDIA DOWNLOADER",
        tr(app.lang, "dl.title"),
        tr(app.lang, "dl.desc"),
    );

    // Poll async parse result
    let parsed_opt = app.parse_result.lock().ok().and_then(|mut s| s.take());
    if let Some(res) = parsed_opt {
        app.dl_parsing = false;
        match res {
            Ok(info) => {
                app.show_toast(format!("Parsed: {}", info.title), p.success);
                app.dl_parsed = Some(info);
            }
            Err(e) => app.show_toast(e, p.danger),
        }
    }

    let lang = app.lang;
    let mut start_parse = false;
    let mut paste_dl = false;

    // 1. Single-row URL bar matching original Python app
    render_card(ui, p, cw, |ui| {
        if !app.dl_batch_mode {
            let inner = ui.available_width();
            let input_w = (inner - 24.0 - 74.0 - 112.0 - 104.0 - 32.0).max(140.0);
            ui.horizontal(|ui| {
                let (ir, _) = ui.allocate_exact_size(Vec2::splat(20.0), egui::Sense::hover());
                paint_icon(ui.painter(), "link", ir.center(), 15.0, p.text_secondary);
                styled_text_input(ui, p, &mut app.dl_url, tr(lang, "dl.url_ph"), input_w);
                if render_icon_btn(ui, p, "clipboard", tr(lang, "dl.paste_short"), Vec2::new(76.0, 36.0), false) {
                    paste_dl = true;
                }
                if render_icon_btn(ui, p, "list", tr(lang, "dl.batch"), Vec2::new(112.0, 36.0), false) {
                    app.dl_batch_mode = true;
                }
                let parse_btn = ui.add_enabled(
                    !app.dl_parsing,
                    egui::Button::new(
                        RichText::new(if app.dl_parsing { "   ..." } else { "   " })
                            .color(Color32::WHITE)
                            .strong()
                            .size(12.5),
                    )
                    .fill(p.accent)
                    .stroke(Stroke::NONE)
                    .corner_radius(CornerRadius::same(10))
                    .min_size(Vec2::new(104.0, 36.0)),
                );
                let plbl = if app.dl_parsing { "..." } else { tr(lang, "dl.parse") };
                paint_icon(ui.painter(), "search", Pos2::new(parse_btn.rect.min.x + 18.0, parse_btn.rect.center().y), 13.0, Color32::WHITE);
                ui.painter().text(
                    Pos2::new(parse_btn.rect.min.x + 31.0, parse_btn.rect.center().y),
                    egui::Align2::LEFT_CENTER,
                    plbl,
                    egui::FontId::proportional(12.5),
                    Color32::WHITE,
                );
                if parse_btn.clicked() {
                    start_parse = true;
                }
            });
        } else {
            let batch_count = app.dl_batch_urls.lines().filter(|l| !l.trim().is_empty()).count();
            ui.horizontal(|ui| {
                ui.label(
                    RichText::new(format!("{} ({batch_count})", tr(lang, "dl.batch")))
                        .color(p.accent_title)
                        .strong(),
                );
                if ui.button(tr(lang, "common.close")).clicked() {
                    app.dl_batch_mode = false;
                }
            });
            ui.add_sized(
                [ui.available_width(), 82.0],
                egui::TextEdit::multiline(&mut app.dl_batch_urls).hint_text("https://...\nhttps://..."),
            );
        }

        if let Some(info) = &app.dl_parsed {
            ui.add_space(6.0);
            ui.label(
                RichText::new(format!(
                    "[{}] {} — {} ({})",
                    info.extractor,
                    info.title,
                    info.uploader,
                    format_time(info.duration)
                ))
                .color(p.success)
                .size(12.0),
            );
        }
    });

    if paste_dl {
        if let Some(txt) = MmdApp::paste_clipboard() {
            app.dl_url = txt.trim().to_string();
        }
    }
    if start_parse && !app.dl_url.trim().is_empty() {
        app.dl_parsing = true;
        let url = app.dl_url.trim().to_string();
        let slot = app.parse_result.clone();
        thread::spawn(move || {
            let res = downloader::parse_url(&url);
            if let Ok(mut g) = slot.lock() {
                *g = Some(res);
            }
        });
    }

    // 2. 4x3 12-Format Selector Grid
    ui.add_space(10.0);
    ui.label(RichText::new(tr(lang, "dl.fmt_header")).color(p.text_primary).strong().size(13.5));
    ui.add_space(4.0);
    let mut fmt_sel = app.dl_format.clone();
    render_format_grid(lang, ui, p, cw, &mut fmt_sel);
    if fmt_sel != app.dl_format {
        app.dl_format = fmt_sel;
        let valid_vc: &[&str] = match app.dl_format.as_str() {
            "AVI" => &["utvideo", "rawvideo"],
            "MOV" => &["h264", "prores"],
            "WEBM" => &["vp9", "av1"],
            _ => &["h264", "hevc", "av1"],
        };
        if !valid_vc.contains(&app.dl_vcodec.as_str()) {
            app.dl_vcodec = valid_vc[0].to_string();
        }
        if app.dl_format == "OGG" && !matches!(app.dl_acodec.as_str(), "opus" | "vorbis") {
            app.dl_acodec = "opus".to_string();
        } else if app.dl_format != "OGG" && matches!(app.dl_acodec.as_str(), "opus" | "vorbis") {
            app.dl_acodec = "aac".to_string();
        }
    }

    // 3. Dynamic Output Settings Card
    render_card(ui, p, cw, |ui| {
        ui.label(
            RichText::new(format!("{} {}", app.dl_format, tr(lang, "dl.out_settings")))
                .color(p.text_primary)
                .strong()
                .size(13.0),
        );
        ui.add_space(6.0);
        let is_video = matches!(app.dl_format.as_str(), "MP4" | "MKV" | "AVI" | "MOV" | "WEBM" | "GIF");
        egui::Grid::new("dl_opts_grid")
            .num_columns(4)
            .spacing([14.0, 8.0])
            .show(ui, |ui| {
                if is_video {
                    ui.label(RichText::new(tr(lang, "lbl.resolution")).color(p.text_secondary));
                    let res_lbl = if app.dl_res == "best" { tr(lang, "opt.best") } else { app.dl_res.as_str() };
                    egui::ComboBox::from_id_salt("dl_res")
                        .width(150.0)
                        .selected_text(res_lbl)
                        .show_ui(ui, |ui| {
                            for r in ["best", "2160", "1440", "1080", "720", "480"] {
                                let lbl = if r == "best" { tr(lang, "opt.best") } else { r };
                                ui.selectable_value(&mut app.dl_res, r.to_string(), lbl);
                            }
                        });
                    ui.label(RichText::new(tr(lang, "lbl.codec")).color(p.text_secondary));
                    egui::ComboBox::from_id_salt("dl_vc")
                        .width(150.0)
                        .selected_text(&app.dl_vcodec)
                        .show_ui(ui, |ui| {
                            let list: &[&str] = match app.dl_format.as_str() {
                                "AVI" => &["utvideo", "rawvideo"],
                                "MOV" => &["h264", "prores"],
                                "WEBM" => &["vp9", "av1"],
                                _ => &["h264", "hevc", "av1"],
                            };
                            for c in list {
                                ui.selectable_value(&mut app.dl_vcodec, (*c).to_string(), *c);
                            }
                        });
                    ui.end_row();
                }
                ui.label(RichText::new(tr(lang, if is_video { "lbl.audio_bitrate" } else { "lbl.quality" })).color(p.text_secondary));
                let q_lbl = if app.dl_quality == "best" { tr(lang, "opt.best") } else { app.dl_quality.as_str() };
                egui::ComboBox::from_id_salt("dl_q")
                    .width(150.0)
                    .selected_text(q_lbl)
                    .show_ui(ui, |ui| {
                        for q in ["best", "320k", "256k", "192k", "128k"] {
                            let lbl = if q == "best" { tr(lang, "opt.best") } else { q };
                            ui.selectable_value(&mut app.dl_quality, q.to_string(), lbl);
                        }
                    });
                if app.dl_format == "AVI" {
                    ui.checkbox(&mut app.dl_export_wav, tr(lang, "lbl.mmd_wav_companion"));
                } else if app.dl_format == "OGG" {
                    ui.label(RichText::new(tr(lang, "lbl.codec")).color(p.text_secondary));
                    egui::ComboBox::from_id_salt("dl_ac")
                        .width(150.0)
                        .selected_text(&app.dl_acodec)
                        .show_ui(ui, |ui| {
                            ui.selectable_value(&mut app.dl_acodec, "opus".to_string(), "opus");
                            ui.selectable_value(&mut app.dl_acodec, "vorbis".to_string(), "vorbis");
                        });
                } else if app.dl_format == "WAV" {
                    ui.label(RichText::new(tr(lang, "lbl.spec")).color(p.text_secondary));
                    ui.label(RichText::new("16-bit · 44.1kHz (MMD)").color(p.accent_title));
                }
                ui.end_row();
            });
    });

    // 4. Save Directory Card + Full-Width Primary CTA
    ui.add_space(8.0);
    render_card(ui, p, cw, |ui| {
        let inner = ui.available_width();
        ui.horizontal(|ui| {
            ui.add_sized([76.0, 36.0], egui::Label::new(RichText::new(tr(lang, "common.save_dir")).color(p.text_secondary)));
            styled_text_input(ui, p, &mut app.cfg.output_dir, "", (inner - 194.0).max(160.0));
            if render_icon_btn(ui, p, "folder", tr(lang, "common.browse_dir"), Vec2::new(104.0, 36.0), false) {
                if let Some(dir) = rfd::FileDialog::new().pick_folder() {
                    app.cfg.output_dir = dir.to_string_lossy().to_string();
                }
            }
        });
    });

    ui.add_space(8.0);
    if render_primary_btn_with_icon(ui, p, Some("download"), &format!("{} {}", tr(lang, "dl.cta_prefix"), app.dl_format), cw) {
        let is_audio = matches!(app.dl_format.as_str(), "WAV" | "MP3" | "FLAC" | "M4A" | "OGG" | "AAC");
        let mode = if app.dl_format == "WAV" {
            "mmd_wav"
        } else if is_audio {
            "audio"
        } else {
            "video"
        };
        let c_opts = ConvertOptions {
            target_format: app.dl_format.clone(),
            quality: app.dl_quality.clone(),
            video_codec: app.dl_vcodec.clone(),
            audio_codec: app.dl_acodec.clone(),
            resolution: app.dl_res.clone(),
            export_mmd_wav: app.dl_export_wav,
            use_gpu: app.cfg.use_gpu_acceleration,
            gpu_backend: app.cfg.gpu_backend.clone(),
            ..Default::default()
        };
        let urls: Vec<String> = if app.dl_batch_mode {
            app.dl_batch_urls.lines().map(|l| l.trim().to_string()).filter(|l| !l.is_empty()).collect()
        } else if !app.dl_url.trim().is_empty() {
            vec![app.dl_url.trim().to_string()]
        } else {
            vec![]
        };
        if urls.is_empty() {
            app.show_toast(tr(lang, "toast.need_url"), p.warning);
        } else {
            let count = urls.len();
            for u in urls {
                app.task_mgr.submit_download(
                    u,
                    PathBuf::from(&app.cfg.output_dir),
                    mode.to_string(),
                    c_opts.clone(),
                    MmdWavOptions::default(),
                );
            }
            app.show_toast(format!("{} ({count})", tr(lang, "toast.dl_queued")), p.success);
        }
    }
}
