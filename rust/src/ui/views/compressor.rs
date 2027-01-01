use crate::core::compressor::{
    build_spec_from_slider, calculate_target_size_bitrates, estimate_output_size,
};
use crate::core::i18n::tr;
use crate::core::task_manager::TaskStatus;
use crate::core::url_utils::{format_bytes, format_time};
use crate::ui::app::{media_exts, AlertKind, MmdApp};
use crate::ui::icons::paint_icon;
use crate::ui::theme::Palette;
use crate::ui::widgets::{
    render_badge_pill, render_card, render_danger_btn, render_hero, render_icon_btn,
    render_primary_btn_with_icon, render_slim_progress_bar, render_toggle_btn, styled_checkbox,
    styled_dropdown, styled_slim_slider, styled_text_input,
};
use eframe::egui::{self, Align, CornerRadius, Frame, Layout, Pos2, RichText, Stroke, Vec2};
use std::path::PathBuf;

pub fn render(app: &mut MmdApp, ui: &mut egui::Ui, p: &Palette, cw: f32) {
    render_hero(
        ui,
        p,
        "● 04 / MEDIA COMPRESSOR",
        tr(app.lang, "comp.title"),
        tr(app.lang, "comp.desc"),
    );

    let lang = app.lang;

    // 1. File Select Card with Rose Pill Button matching original Python UI
    let mut pick_comp = false;
    render_card(ui, p, cw, |ui| {
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.horizontal(|ui| {
                    let (ir, _) = ui.allocate_exact_size(Vec2::splat(16.0), egui::Sense::hover());
                    paint_icon(ui.painter(), "folder", ir.center(), 15.0, p.accent_title);
                    let heading = if app.comp_file.is_empty() {
                        tr(lang, "comp.drop_title").to_string()
                    } else {
                        PathBuf::from(&app.comp_file)
                            .file_name()
                            .and_then(|s| s.to_str())
                            .unwrap_or(&app.comp_file)
                            .to_string()
                    };
                    ui.label(RichText::new(heading).color(p.text_primary).strong().size(13.5));
                });
                let sub = if let Some(info) = &app.comp_info {
                    info.summary()
                } else {
                    tr(lang, "comp.drop_sub").to_string()
                };
                ui.label(RichText::new(sub).color(p.text_muted).size(11.5));
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if render_primary_btn_with_icon(ui, p, Some("folder"), tr(lang, "comp.pick"), 148.0) {
                    pick_comp = true;
                }
            });
        });

        // 2x3 ffprobe 6-Metric Readout Grid (matching compressor_view.py)
        if let Some(info) = &app.comp_info {
            ui.add_space(10.0);
            let cell_w = ((ui.available_width() - 20.0) / 3.0).max(110.0);
            let res_txt = if info.has_video && info.width > 0 && info.height > 0 {
                format!("{} × {}", info.width, info.height)
            } else {
                "—".to_string()
            };
            let fps_txt = if info.has_video && info.fps > 0.0 {
                format!("{:.2} fps", info.fps)
            } else {
                "—".to_string()
            };
            let vbr_txt = if info.video_bit_rate > 0 {
                format!("{} kbps", info.video_bit_rate / 1000)
            } else {
                "—".to_string()
            };
            let abr_txt = if info.audio_bit_rate > 0 {
                format!("{} kbps", info.audio_bit_rate / 1000)
            } else if info.has_audio {
                format!("{} Hz", info.sample_rate)
            } else {
                "—".to_string()
            };
            let metrics = [
                (tr(lang, "comp.m_size"), format_bytes(info.size_bytes)),
                (tr(lang, "comp.m_dur"), format_time(info.duration)),
                (tr(lang, "comp.m_res"), res_txt),
                (tr(lang, "comp.m_fps"), fps_txt),
                (tr(lang, "comp.m_vbr"), vbr_txt),
                (tr(lang, "comp.m_abr"), abr_txt),
            ];
            for row in 0..2 {
                ui.horizontal(|ui| {
                    ui.spacing_mut().item_spacing.x = 10.0;
                    for col in 0..3 {
                        let (lbl, val) = &metrics[row * 3 + col];
                        Frame::new()
                            .fill(p.bg_input)
                            .stroke(Stroke::new(1.0_f32, p.border))
                            .corner_radius(CornerRadius::same(10))
                            .inner_margin(egui::Margin::symmetric(12, 8))
                            .show(ui, |ui| {
                                ui.set_width((cell_w - 26.0).max(80.0));
                                ui.label(RichText::new(*lbl).color(p.text_muted).size(10.8));
                                ui.label(RichText::new(val).color(p.text_primary).strong().size(13.0));
                            });
                    }
                });
                if row == 0 {
                    ui.add_space(6.0);
                }
            }
        }
    });

    if pick_comp {
        if let Some(path) = rfd::FileDialog::new()
            .add_filter("Media", media_exts())
            .pick_file()
        {
            app.comp_info = app.task_mgr.ffmpeg.probe_media(&path).ok();
            app.comp_file = path.to_string_lossy().to_string();
        }
    }

    let has_video = app.comp_info.as_ref().map(|i| i.has_video).unwrap_or(true);
    let active_spec = if app.comp_tab == 0 {
        let mut s = build_spec_from_slider(app.comp_slider_pct, app.comp_preset.as_deref(), has_video);
        if app.comp_use_target_size {
            s.rate_control = "target_size".to_string();
            s.target_size_mb = Some(app.comp_target_mb);
            s.two_pass = true;
        }
        s
    } else {
        let mut s = app.comp_custom.clone();
        if matches!(s.rate_control.as_str(), "abr" | "cbr") {
            s.video_bitrate_kbps = Some(app.comp_custom_vbr);
        }
        s.fps = match app.comp_custom_fps_idx {
            1 => Some(60.0),
            2 => Some(30.0),
            3 => Some(24.0),
            _ => None,
        };
        s
    };

    // 2. Rose-bordered Real-Time Output Size Estimator Banner
    ui.add_space(8.0);
    Frame::new()
        .fill(p.bg_card)
        .stroke(Stroke::new(1.0_f32, p.accent))
        .corner_radius(CornerRadius::same(12))
        .inner_margin(egui::Margin::symmetric(18, 12))
        .show(ui, |ui| {
            ui.set_width((cw - 38.0).max(200.0));
            ui.horizontal(|ui| {
                let (ir, _) = ui.allocate_exact_size(Vec2::splat(18.0), egui::Sense::hover());
                paint_icon(ui.painter(), "gauge", ir.center(), 17.0, p.accent_title);
                ui.vertical(|ui| {
                    ui.label(RichText::new(tr(lang, "comp.est_title")).color(p.text_primary).strong().size(13.0));
                    if let Some(info) = &app.comp_info {
                        let est = estimate_output_size(info, &active_spec);
                        let col = if est.saved_pct >= 0.0 { p.success } else { p.warning };
                        ui.label(
                            RichText::new(format!(
                                "{}  ->  {}   ({:+.1}%)",
                                format_bytes(est.original_bytes),
                                format_bytes(est.estimated_bytes),
                                -est.saved_pct
                            ))
                            .color(col)
                            .strong()
                            .size(13.0),
                        );
                    } else {
                        ui.label(RichText::new(tr(lang, "comp.est_empty")).color(p.text_muted).size(11.5));
                    }
                });
            });
        });

    // 3. Attached QTabBar-style Mode Tabs (Smart Slider / Custom)
    ui.add_space(10.0);
    ui.horizontal(|ui| {
        ui.spacing_mut().item_spacing.x = 4.0;
        for (idx, key) in [(0, "comp.tab_smart"), (1, "comp.tab_custom")] {
            let active = app.comp_tab == idx;
            let (rect, resp) = ui.allocate_exact_size(Vec2::new(194.0, 36.0), egui::Sense::click());
            let hov_t = ui.ctx().animate_bool_with_time(
                egui::Id::new(("comp_tab", idx)),
                resp.hovered(),
                0.12,
            );
            let fill = if active {
                p.bg_card
            } else {
                crate::ui::theme::blend(p.bg_card_alt, p.bg_hover, hov_t)
            };
            let painter = ui.painter();
            painter.rect(
                rect,
                CornerRadius { nw: 6, ne: 6, sw: 0, se: 0 },
                fill,
                Stroke::new(1.0_f32, p.border),
                egui::StrokeKind::Inside,
            );
            if active {
                painter.rect_filled(
                    egui::Rect::from_min_size(rect.min, Vec2::new(rect.width(), 2.5)),
                    CornerRadius { nw: 6, ne: 6, sw: 0, se: 0 },
                    p.accent,
                );
                // Erase bottom border seam to merge seamlessly with card below
                painter.line_segment(
                    [Pos2::new(rect.min.x + 1.0, rect.max.y), Pos2::new(rect.max.x - 1.0, rect.max.y)],
                    Stroke::new(2.0_f32, p.bg_card),
                );
            }
            painter.text(
                rect.center() + Vec2::new(0.0, 1.0),
                egui::Align2::CENTER_CENTER,
                tr(lang, key),
                egui::FontId::proportional(13.0),
                if active { p.accent_title } else { p.text_secondary },
            );
            if resp.clicked() {
                app.comp_tab = idx;
            }
        }
    });

    ui.add_space(-1.0);
    render_card(ui, p, cw, |ui| {
        if app.comp_tab == 0 {
            ui.horizontal(|ui| {
                ui.label(RichText::new(tr(lang, "comp.slider_lbl")).strong().size(13.0));
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    ui.label(
                        RichText::new(format!(
                            "{}%  ({} · CRF {} · {}k)",
                            app.comp_slider_pct,
                            active_spec.video_codec.to_uppercase(),
                            active_spec.crf,
                            active_spec.audio_bitrate_kbps
                        ))
                        .color(p.accent_title)
                        .strong()
                        .size(12.0),
                    );
                });
            });
            ui.add_space(4.0);
            let inner = ui.available_width();
            ui.horizontal(|ui| {
                ui.label(RichText::new(tr(lang, "comp.slider_left")).color(p.text_muted).size(11.0));
                let mut slider_f = app.comp_slider_pct as f32;
                let sw = (inner - 230.0).max(120.0);
                if styled_slim_slider(ui, p, &mut slider_f, 10.0..=90.0, sw) {
                    app.comp_slider_pct = slider_f.round() as u32;
                    app.comp_preset = None;
                }
                ui.label(RichText::new(tr(lang, "comp.slider_right")).color(p.text_muted).size(11.0));
            });

            ui.add_space(6.0);
            let pw = ((ui.available_width() - 96.0 - 20.0) / 3.0).max(120.0);
            ui.horizontal(|ui| {
                ui.add_sized([88.0, 32.0], egui::Label::new(RichText::new(tr(lang, "comp.presets_lbl")).color(p.text_secondary)));
                for (id, pct, key) in [
                    ("light", 25u32, "comp.preset_light"),
                    ("social", 50u32, "comp.preset_social"),
                    ("extreme", 80u32, "comp.preset_extreme"),
                ] {
                    let is_sel = app.comp_preset.as_deref() == Some(id);
                    if render_toggle_btn(ui, p, None, tr(lang, key), is_sel, Vec2::new(pw, 34.0)) {
                        app.comp_slider_pct = pct;
                        app.comp_preset = Some(id.to_string());
                    }
                }
            });

            ui.add_space(8.0);
            styled_checkbox(ui, p, &mut app.comp_use_target_size, tr(lang, "comp.target_chk"));
            ui.horizontal(|ui| {
                ui.add_sized([88.0, 28.0], egui::Label::new(RichText::new(tr(lang, "comp.target_lbl")).color(p.text_secondary)));
                ui.add_enabled(
                    app.comp_use_target_size,
                    egui::DragValue::new(&mut app.comp_target_mb).range(0.5..=10000.0).suffix(" MB"),
                );
                if app.comp_use_target_size {
                    if let Some(info) = &app.comp_info {
                        let (v_kbps, a_kbps) = calculate_target_size_bitrates(
                            app.comp_target_mb,
                            info.duration,
                            info.has_video,
                            info.has_audio,
                            active_spec.audio_bitrate_kbps,
                        );
                        ui.add_space(10.0);
                        ui.label(
                            RichText::new(format!(
                                "{}：{} ~{} kbps · {} {} kbps",
                                tr(lang, "comp.target_calc"),
                                tr(lang, "comp.m_vbr"),
                                v_kbps,
                                tr(lang, "comp.m_abr"),
                                a_kbps
                            ))
                            .color(p.accent_title)
                            .size(11.8),
                        );
                    }
                }
            });
        } else {
            let orig_lbl = tr(lang, "opt.original");
            egui::Grid::new("comp_custom_grid")
                .num_columns(4)
                .spacing([14.0, 10.0])
                .show(ui, |ui| {
                    ui.label(RichText::new(tr(lang, "lbl.container")).color(p.text_secondary));
                    let cont_opts = [
                        ("MP4".to_string(), "MP4"),
                        ("MKV".to_string(), "MKV"),
                        ("WEBM".to_string(), "WEBM"),
                    ];
                    styled_dropdown(ui, p, "cc_cont", &mut app.comp_custom.container, &cont_opts, 160.0, false);

                    ui.label(RichText::new(tr(lang, "lbl.video_codec")).color(p.text_secondary));
                    let vc_opts = [
                        ("h264".to_string(), "H.264"),
                        ("hevc".to_string(), "HEVC (H.265)"),
                        ("av1".to_string(), "AV1"),
                    ];
                    styled_dropdown(ui, p, "cc_vc", &mut app.comp_custom.video_codec, &vc_opts, 160.0, false);
                    ui.end_row();

                    ui.label(RichText::new(tr(lang, "lbl.rate_control")).color(p.text_secondary));
                    let rc_opts = [
                        ("crf".to_string(), "CRF"),
                        ("abr".to_string(), "ABR"),
                        ("cbr".to_string(), "CBR"),
                    ];
                    styled_dropdown(ui, p, "cc_rc", &mut app.comp_custom.rate_control, &rc_opts, 160.0, false);
                    if app.comp_custom.rate_control == "crf" {
                        ui.label(RichText::new(tr(lang, "lbl.crf")).color(p.text_secondary));
                        ui.horizontal(|ui| {
                            let mut cf = app.comp_custom.crf as f32;
                            if styled_slim_slider(ui, p, &mut cf, 0.0..=51.0, 118.0) {
                                app.comp_custom.crf = cf.round() as u32;
                            }
                            ui.label(RichText::new(format!("{}", app.comp_custom.crf)).color(p.text_secondary).size(11.5));
                        });
                    } else {
                        ui.label(RichText::new(tr(lang, "lbl.bitrate")).color(p.text_secondary));
                        ui.add(egui::DragValue::new(&mut app.comp_custom_vbr).range(100..=50000).suffix(" kbps"));
                    }
                    ui.end_row();

                    ui.label(RichText::new(tr(lang, "lbl.resolution")).color(p.text_secondary));
                    let res_opts = [
                        ("original".to_string(), orig_lbl),
                        ("2160".to_string(), "2160p"),
                        ("1440".to_string(), "1440p"),
                        ("1080".to_string(), "1080p"),
                        ("720".to_string(), "720p"),
                        ("480".to_string(), "480p"),
                    ];
                    styled_dropdown(ui, p, "cc_res", &mut app.comp_custom.resolution, &res_opts, 160.0, false);

                    ui.label(RichText::new(tr(lang, "lbl.fps")).color(p.text_secondary));
                    let fps_opts = [(0usize, orig_lbl), (1, "60 fps"), (2, "30 fps"), (3, "24 fps")];
                    styled_dropdown(ui, p, "cc_fps", &mut app.comp_custom_fps_idx, &fps_opts, 160.0, false);
                    ui.end_row();

                    ui.label(RichText::new(tr(lang, "lbl.audio_codec")).color(p.text_secondary));
                    let ac_opts = [
                        ("aac".to_string(), "AAC"),
                        ("opus".to_string(), "Opus"),
                        ("mp3".to_string(), "MP3"),
                        ("copy".to_string(), "Copy"),
                    ];
                    styled_dropdown(ui, p, "cc_ac", &mut app.comp_custom.audio_codec, &ac_opts, 160.0, false);

                    ui.label(RichText::new(tr(lang, "lbl.audio_bitrate")).color(p.text_secondary));
                    let abr_opts = [
                        (64u32, "64 kbps"),
                        (96, "96 kbps"),
                        (128, "128 kbps"),
                        (192, "192 kbps"),
                        (256, "256 kbps"),
                        (320, "320 kbps"),
                    ];
                    styled_dropdown(ui, p, "cc_abr", &mut app.comp_custom.audio_bitrate_kbps, &abr_opts, 160.0, false);
                    ui.end_row();
                });
        }
    });

    // 4. Output Directory Card + Full-Width Primary CTA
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
    if render_primary_btn_with_icon(ui, p, Some("compress"), tr(lang, "comp.cta"), cw) {
        if app.comp_file.trim().is_empty() {
            app.show_dialog(
                AlertKind::Warning,
                tr(lang, "dlg.input_needed"),
                tr(lang, "toast.need_file"),
            );
        } else {
            app.task_mgr.submit_compress(
                PathBuf::from(app.comp_file.trim()),
                PathBuf::from(&app.cfg.output_dir),
                active_spec,
                app.cfg.use_gpu_acceleration,
                app.cfg.gpu_backend.clone(),
            );
            app.show_toast(tr(lang, "toast.comp_queued"), p.success);
        }
    }

    // Inline Live Compression Progress Card
    if let Some(active) = app
        .task_mgr
        .snapshot()
        .into_iter()
        .find(|t| t.kind == "壓縮檔案" && matches!(t.status, TaskStatus::Queued | TaskStatus::Running))
    {
        ui.add_space(10.0);
        let mut cancel_id = None;
        render_card(ui, p, cw, |ui| {
            ui.horizontal(|ui| {
                render_badge_pill(ui, p, tr(lang, "comp.running"), p.accent);
                ui.label(
                    RichText::new(&active.title)
                        .color(p.text_primary)
                        .strong()
                        .size(13.0),
                );
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    ui.label(
                        RichText::new(format!("{:.0}%", active.progress))
                            .color(p.accent_title)
                            .strong()
                            .size(13.0),
                    );
                });
            });
            ui.add_space(6.0);
            let anim_p = ui.ctx().animate_value_with_time(
                egui::Id::new(("comp_inline_p", active.id)),
                active.progress / 100.0,
                0.15,
            );
            render_slim_progress_bar(ui, p, anim_p, p.accent, 8.0);
            ui.add_space(6.0);
            ui.horizontal(|ui| {
                ui.label(
                    RichText::new(&active.message)
                        .color(p.text_secondary)
                        .size(11.8),
                );
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    if render_danger_btn(ui, p, "stop", tr(lang, "dl.cancel"), Vec2::new(82.0, 32.0)) {
                        cancel_id = Some(active.id);
                    }
                });
            });
        });
        if let Some(id) = cancel_id {
            app.task_mgr.cancel_task(id);
        }
    }
}
