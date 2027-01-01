use crate::core::ffmpeg::ConvertOptions;
use crate::core::i18n::tr;
use crate::core::task_manager::TaskStatus;
use crate::core::url_utils::{format_bytes, format_time};
use crate::ui::app::{media_exts, AlertKind, MmdApp};
use crate::ui::icons::paint_icon;
use crate::ui::theme::Palette;
use crate::ui::widgets::{
    render_badge_pill, render_card, render_danger_btn, render_dashed_dropzone, render_format_grid,
    render_hero, render_icon_btn, render_primary_btn_with_icon, render_slim_progress_bar,
    styled_checkbox, styled_dropdown, styled_text_input,
};
use eframe::egui::{self, Align, Color32, CornerRadius, Frame, Layout, RichText, Stroke, Vec2};
use std::path::PathBuf;

const AUDIO_ONLY_EXTS: &[&str] = &["mp3", "wav", "flac", "m4a", "ogg", "aac", "opus"];

pub fn render(app: &mut MmdApp, ui: &mut egui::Ui, p: &Palette, cw: f32) {
    render_hero(
        ui,
        p,
        "● 03 / BATCH CONVERTER",
        tr(app.lang, "conv.title"),
        tr(app.lang, "conv.desc"),
    );

    let lang = app.lang;

    // 1. Dashed Dropzone when empty, OR 6-column Media Table when files are loaded
    if app.conv_files.is_empty() {
        if render_dashed_dropzone(ui, p, cw, lang) {
            if let Some(files) = rfd::FileDialog::new()
                .add_filter("Media", media_exts())
                .pick_files()
            {
                let mut added = Vec::new();
                for f in files {
                    if !app.conv_files.contains(&f) {
                        added.push(f.clone());
                        app.conv_files.push(f);
                    }
                }
                if !added.is_empty() {
                    app.probe_conv_files_async(added);
                }
            }
        }
    } else {
        let mut remove_idx: Option<usize> = None;
        let info_snapshot = app
            .conv_file_infos
            .lock()
            .map(|m| m.clone())
            .unwrap_or_default();
        render_card(ui, p, cw, |ui| {
            let tw = ui.available_width();
            let col_w = [
                (tw * 0.34).max(140.0), // name
                (tw * 0.08).max(54.0),  // fmt
                (tw * 0.19).max(110.0), // spec
                (tw * 0.10).max(62.0),  // dur
                (tw * 0.11).max(70.0),  // size
                (tw * 0.10).max(56.0),  // status
            ];
            // Table header row
            Frame::new()
                .fill(p.bg_card_alt)
                .corner_radius(CornerRadius::same(8))
                .inner_margin(egui::Margin::symmetric(10, 6))
                .show(ui, |ui| {
                    ui.horizontal(|ui| {
                        ui.spacing_mut().item_spacing.x = 6.0;
                        for (i, key) in [
                            "conv.col_name",
                            "conv.col_fmt",
                            "conv.col_spec",
                            "conv.col_dur",
                            "conv.col_size",
                            "conv.col_status",
                        ]
                        .iter()
                        .enumerate()
                        {
                            ui.add_sized(
                                [col_w[i], 18.0],
                                egui::Label::new(
                                    RichText::new(tr(lang, key))
                                        .color(p.text_secondary)
                                        .strong()
                                        .size(11.5),
                                )
                                .truncate(),
                            );
                        }
                    });
                });
            ui.add_space(2.0);
            egui::ScrollArea::vertical().max_height(190.0).show(ui, |ui| {
                ui.spacing_mut().item_spacing.y = 2.0;
                for (row_i, f) in app.conv_files.iter().enumerate() {
                    let row_bg = if row_i % 2 == 0 {
                        p.bg_card
                    } else {
                        p.bg_card_alt
                    };
                    let fname = f
                        .file_name()
                        .and_then(|s| s.to_str())
                        .unwrap_or("")
                        .to_string();
                    let ext = f
                        .extension()
                        .and_then(|s| s.to_str())
                        .unwrap_or("")
                        .to_ascii_uppercase();
                    let info_opt = info_snapshot.get(f);
                    let spec = info_opt
                        .map(|inf| {
                            if inf.has_video && inf.width > 0 && inf.height > 0 {
                                format!("{}x{} · {}", inf.width, inf.height, inf.video_codec)
                            } else if inf.has_audio {
                                format!("{} Hz · {}", inf.sample_rate, inf.audio_codec)
                            } else {
                                "—".to_string()
                            }
                        })
                        .unwrap_or_else(|| "...".to_string());
                    let dur = info_opt
                        .map(|inf| format_time(inf.duration))
                        .unwrap_or_else(|| "—".to_string());
                    let sz = info_opt
                        .map(|inf| format_bytes(inf.size_bytes))
                        .or_else(|| std::fs::metadata(f).ok().map(|m| format_bytes(m.len())))
                        .unwrap_or_else(|| "—".to_string());

                    Frame::new()
                        .fill(row_bg)
                        .corner_radius(CornerRadius::same(6))
                        .inner_margin(egui::Margin::symmetric(10, 5))
                        .show(ui, |ui| {
                            ui.horizontal(|ui| {
                                ui.spacing_mut().item_spacing.x = 6.0;
                                ui.add_sized(
                                    [col_w[0], 20.0],
                                    egui::Label::new(
                                        RichText::new(fname).color(p.text_primary).size(12.0),
                                    )
                                    .truncate(),
                                );
                                ui.add_sized(
                                    [col_w[1], 20.0],
                                    egui::Label::new(
                                        RichText::new(ext)
                                            .color(p.accent_title)
                                            .strong()
                                            .size(11.0),
                                    )
                                    .truncate(),
                                );
                                ui.add_sized(
                                    [col_w[2], 20.0],
                                    egui::Label::new(
                                        RichText::new(spec).color(p.text_secondary).size(11.5),
                                    )
                                    .truncate(),
                                );
                                ui.add_sized(
                                    [col_w[3], 20.0],
                                    egui::Label::new(
                                        RichText::new(dur).color(p.text_muted).size(11.5),
                                    )
                                    .truncate(),
                                );
                                ui.add_sized(
                                    [col_w[4], 20.0],
                                    egui::Label::new(
                                        RichText::new(sz).color(p.text_muted).size(11.5),
                                    )
                                    .truncate(),
                                );
                                ui.add_sized(
                                    [col_w[5], 20.0],
                                    egui::Label::new(
                                        RichText::new(tr(lang, "conv.status_ready"))
                                            .color(p.success)
                                            .size(11.5),
                                    )
                                    .truncate(),
                                );
                                let (cr, cresp) = ui.allocate_exact_size(
                                    Vec2::splat(20.0),
                                    egui::Sense::click(),
                                );
                                paint_icon(
                                    ui.painter(),
                                    "close",
                                    cr.center(),
                                    11.0,
                                    if cresp.hovered() {
                                        p.danger
                                    } else {
                                        p.text_muted
                                    },
                                );
                                if cresp.clicked() {
                                    remove_idx = Some(row_i);
                                }
                            });
                        });
                }
            });
        });
        if let Some(i) = remove_idx {
            app.conv_files.remove(i);
        }
    }

    // 2. Action Toolbar + Primary Convert Button
    ui.add_space(10.0);
    ui.horizontal(|ui| {
        if render_icon_btn(ui, p, "folder", tr(lang, "conv.add_files"), Vec2::new(100.0, 32.0), false) {
            if let Some(files) = rfd::FileDialog::new()
                .add_filter("Media", media_exts())
                .pick_files()
            {
                let mut added = Vec::new();
                for f in files {
                    if !app.conv_files.contains(&f) {
                        added.push(f.clone());
                        app.conv_files.push(f);
                    }
                }
                if !added.is_empty() {
                    app.probe_conv_files_async(added);
                }
            }
        }
        if render_icon_btn(ui, p, "folder", tr(lang, "conv.add_folder"), Vec2::new(112.0, 32.0), false) {
            if let Some(dir) = rfd::FileDialog::new().pick_folder() {
                let mut found = Vec::new();
                MmdApp::collect_media_in_folder(&dir, &mut found);
                let mut added = Vec::new();
                for f in found {
                    if !app.conv_files.contains(&f) {
                        added.push(f.clone());
                        app.conv_files.push(f);
                    }
                }
                if !added.is_empty() {
                    app.probe_conv_files_async(added);
                }
            }
        }
        if render_icon_btn(ui, p, "trash", tr(lang, "conv.clear"), Vec2::new(98.0, 32.0), false) {
            app.conv_files.clear();
        }
        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
            if render_primary_btn_with_icon(
                ui,
                p,
                Some("play"),
                &format!("{} ({})", tr(lang, "conv.cta_prefix"), app.conv_format),
                220.0,
            ) {
                if app.conv_files.is_empty() {
                    app.show_dialog(
                        AlertKind::Warning,
                        tr(lang, "dlg.input_needed"),
                        tr(lang, "toast.no_files"),
                    );
                } else {
                    let opts = ConvertOptions {
                        target_format: app.conv_format.clone(),
                        quality: app.conv_quality.clone(),
                        video_codec: app.conv_vcodec.clone(),
                        audio_codec: app.conv_acodec.clone(),
                        resolution: app.conv_res.clone(),
                        export_mmd_wav: app.conv_export_wav,
                        use_gpu: app.cfg.use_gpu_acceleration,
                        gpu_backend: app.cfg.gpu_backend.clone(),
                        ..Default::default()
                    };
                    let count = app.conv_files.len();
                    for f in &app.conv_files {
                        app.task_mgr
                            .submit_convert(f.clone(), PathBuf::from(&app.cfg.output_dir), opts.clone());
                    }
                    app.show_toast(format!("{} ({count})", tr(lang, "toast.conv_queued")), p.success);
                }
            }
        });
    });

    // Inline Live Batch Conversion Progress Card
    let active_conv: Vec<_> = app
        .task_mgr
        .snapshot()
        .into_iter()
        .filter(|t| {
            t.kind == "格式轉換" && matches!(t.status, TaskStatus::Queued | TaskStatus::Running)
        })
        .collect();
    if !active_conv.is_empty() {
        ui.add_space(8.0);
        let avg_prog = active_conv.iter().map(|t| t.progress).sum::<f32>()
            / active_conv.len() as f32;
        let mut cancel_all = false;
        render_card(ui, p, cw, |ui| {
            ui.horizontal(|ui| {
                render_badge_pill(
                    ui,
                    p,
                    &format!("{} ({})", tr(lang, "conv.batch_running"), active_conv.len()),
                    p.accent,
                );
                if let Some(first) = active_conv.first() {
                    ui.label(
                        RichText::new(&first.title)
                            .color(p.text_primary)
                            .strong()
                            .size(12.5),
                    );
                }
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    ui.label(
                        RichText::new(format!("{avg_prog:.0}%"))
                            .color(p.accent_title)
                            .strong()
                            .size(12.5),
                    );
                });
            });
            ui.add_space(6.0);
            let anim_p = ui.ctx().animate_value_with_time(
                egui::Id::new("conv_batch_prog"),
                avg_prog / 100.0,
                0.15,
            );
            render_slim_progress_bar(ui, p, anim_p, p.accent, 8.0);
            ui.add_space(6.0);
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if render_danger_btn(ui, p, "stop", tr(lang, "conv.cancel_batch"), Vec2::new(104.0, 32.0)) {
                    cancel_all = true;
                }
            });
        });
        if cancel_all {
            for t in active_conv {
                app.task_mgr.cancel_task(t.id);
            }
        }
    }

    // 3. 4x3 12-Format Selector Grid
    ui.add_space(10.0);
    ui.label(RichText::new(tr(lang, "conv.target_header")).color(p.text_primary).strong().size(13.5));
    ui.add_space(4.0);
    let mut fmt_sel = app.conv_format.clone();
    render_format_grid(lang, ui, p, cw, &mut fmt_sel);
    if fmt_sel != app.conv_format {
        app.conv_format = fmt_sel;
        let valid_vc: &[&str] = match app.conv_format.as_str() {
            "AVI" => &["utvideo", "rawvideo"],
            "MOV" => &["h264", "prores"],
            "WEBM" => &["vp9", "av1"],
            _ => &["h264", "hevc", "av1"],
        };
        if !valid_vc.contains(&app.conv_vcodec.as_str()) {
            app.conv_vcodec = valid_vc[0].to_string();
        }
    }

    // Audio-Only -> Video/GIF Foolproof Guard Banner
    let is_video_target = matches!(
        app.conv_format.as_str(),
        "MP4" | "MKV" | "AVI" | "MOV" | "WEBM" | "GIF"
    );
    let has_audio_only = app.conv_files.iter().any(|f| {
        f.extension()
            .and_then(|e| e.to_str())
            .map(|e| AUDIO_ONLY_EXTS.contains(&e.to_ascii_lowercase().as_str()))
            .unwrap_or(false)
    });
    if is_video_target && has_audio_only {
        Frame::new()
            .fill(Color32::from_rgba_unmultiplied(
                p.warning.r(),
                p.warning.g(),
                p.warning.b(),
                26,
            ))
            .stroke(Stroke::new(1.0_f32, p.warning))
            .corner_radius(CornerRadius::same(12))
            .inner_margin(egui::Margin::symmetric(14, 10))
            .show(ui, |ui| {
                ui.set_width((cw - 30.0).max(200.0));
                ui.horizontal(|ui| {
                    let (ir, _) = ui.allocate_exact_size(Vec2::splat(16.0), egui::Sense::hover());
                    paint_icon(ui.painter(), "alert", ir.center(), 15.0, p.warning);
                    ui.add(
                        egui::Label::new(
                            RichText::new(tr(lang, "conv.audio_to_video_warn"))
                                .color(p.warning)
                                .size(12.0),
                        )
                        .wrap(),
                    );
                });
            });
        ui.add_space(8.0);
    }

    // 4. Dynamic Format Options + Save To Card
    render_card(ui, p, cw, |ui| {
        ui.label(
            RichText::new(format!("{} {}", app.conv_format, tr(lang, "dl.out_settings")))
                .strong()
                .size(13.0),
        );
        ui.add_space(6.0);
        ui.horizontal(|ui| {
            if matches!(app.conv_format.as_str(), "MP4" | "MKV" | "MOV" | "WEBM" | "AVI") {
                ui.label(RichText::new(tr(lang, "lbl.resolution")).color(p.text_secondary));
                let orig_l = tr(lang, "opt.original");
                let res_opts = [
                    ("original".to_string(), orig_l),
                    ("2160".to_string(), "2160p"),
                    ("1440".to_string(), "1440p"),
                    ("1080".to_string(), "1080p"),
                    ("720".to_string(), "720p"),
                    ("480".to_string(), "480p"),
                ];
                styled_dropdown(ui, p, "conv_res", &mut app.conv_res, &res_opts, 145.0, false);

                ui.label(RichText::new(tr(lang, "lbl.codec")).color(p.text_secondary));
                let vc_opts: Vec<(String, &str)> = match app.conv_format.as_str() {
                    "AVI" => vec![("utvideo".into(), "UtVideo"), ("rawvideo".into(), "Raw RGB24")],
                    "MOV" => vec![("h264".into(), "H.264"), ("prores".into(), "ProRes 422")],
                    "WEBM" => vec![("vp9".into(), "VP9"), ("av1".into(), "AV1")],
                    _ => vec![("h264".into(), "H.264"), ("hevc".into(), "HEVC"), ("av1".into(), "AV1")],
                };
                styled_dropdown(ui, p, "conv_vc", &mut app.conv_vcodec, &vc_opts, 145.0, false);
            } else {
                ui.label(RichText::new(tr(lang, "lbl.quality")).color(p.text_secondary));
                let best_l = tr(lang, "opt.best");
                let q_opts = [
                    ("best".to_string(), best_l),
                    ("320k".to_string(), "320 kbps"),
                    ("256k".to_string(), "256 kbps"),
                    ("192k".to_string(), "192 kbps"),
                    ("128k".to_string(), "128 kbps"),
                ];
                styled_dropdown(ui, p, "conv_q", &mut app.conv_quality, &q_opts, 145.0, false);
            }
            if app.conv_format == "AVI" {
                styled_checkbox(ui, p, &mut app.conv_export_wav, tr(lang, "lbl.mmd_wav_companion"));
            }
        });
    });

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
}
