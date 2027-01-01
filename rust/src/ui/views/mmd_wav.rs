use crate::core::ffmpeg::{ConvertOptions, MmdWavOptions};
use crate::core::i18n::tr;
use crate::core::url_utils::{format_time, parse_time_to_seconds};
use crate::ui::app::{media_exts, AlertKind, MmdApp};
use crate::ui::icons::paint_icon;
use crate::ui::theme::{self, display_font, Palette};
use crate::ui::widgets::{
    render_card, render_card_header, render_hero, render_icon_btn, render_or_divider,
    render_primary_btn_with_icon, render_toggle_btn, styled_checkbox, styled_dropdown,
    styled_slim_slider, styled_text_input,
};
use eframe::egui::{self, Align, CornerRadius, Frame, Layout, Pos2, RichText, Stroke, Vec2};
use std::path::PathBuf;

pub fn render(app: &mut MmdApp, ui: &mut egui::Ui, p: &Palette, cw: f32) {
    render_hero(
        ui,
        p,
        "● 01 / MMD WAV STUDIO",
        tr(app.lang, "mmd.title"),
        tr(app.lang, "mmd.desc"),
    );

    // 1. Source Input Card with OR / 或 divider
    let mut pick_file = false;
    let mut paste_url = false;
    let mut clear_file = false;
    let lang = app.lang;
    render_card(ui, p, cw, |ui| {
        render_card_header(
            ui,
            p,
            "link",
            tr(lang, "mmd.src_title"),
            Some(tr(lang, "mmd.src_sub")),
            None,
        );
        ui.add_space(8.0);
        let inner = ui.available_width();
        let input_w = (inner - 84.0 - 112.0 - 16.0).max(160.0);

        ui.horizontal(|ui| {
            ui.add_sized(
                [76.0, 34.0],
                egui::Label::new(RichText::new(tr(lang, "mmd.url_lbl")).color(p.text_secondary).size(12.5)),
            );
            styled_text_input(ui, p, &mut app.mmd_url, tr(lang, "mmd.url_ph"), input_w);
            if render_icon_btn(ui, p, "clipboard", tr(lang, "common.paste"), Vec2::new(104.0, 36.0), false) {
                paste_url = true;
            }
        });

        ui.add_space(4.0);
        render_or_divider(ui, p, tr(lang, "mmd.or"));
        ui.add_space(4.0);

        ui.horizontal(|ui| {
            ui.add_sized(
                [76.0, 36.0],
                egui::Label::new(RichText::new(tr(lang, "mmd.file_lbl")).color(p.text_secondary).size(12.5)),
            );
            let show_clear = !app.mmd_file.is_empty();
            let fw = if show_clear { input_w - 38.0 } else { input_w };
            styled_text_input(ui, p, &mut app.mmd_file, tr(lang, "mmd.file_ph"), fw.max(120.0));
            if show_clear && render_icon_btn(ui, p, "trash", "", Vec2::new(32.0, 36.0), false) {
                clear_file = true;
            }
            if render_icon_btn(ui, p, "folder", tr(lang, "common.browse"), Vec2::new(104.0, 36.0), false) {
                pick_file = true;
            }
        });
    });

    if paste_url {
        if let Some(txt) = MmdApp::paste_clipboard() {
            app.mmd_url = txt.trim().to_string();
            app.show_toast(tr(lang, "toast.url_pasted"), p.success);
        }
    }
    if clear_file {
        app.mmd_file.clear();
    }
    if pick_file {
        if let Some(path) = rfd::FileDialog::new()
            .add_filter("Media", media_exts())
            .pick_file()
        {
            app.mmd_file = path.to_string_lossy().to_string();
            app.load_preview_audio(&path);
        }
    }

    // 2. Collapsible Advanced Params Toggle + Primary CTA
    ui.add_space(10.0);
    let adv_raw = ui
        .ctx()
        .animate_bool_with_time(egui::Id::new("mmd_adv_open"), app.mmd_show_adv, 0.20);
    let adv_t = theme::ease_out_cubic(adv_raw);
    if adv_raw > 0.0 && adv_raw < 1.0 {
        ui.ctx().request_repaint();
    }
    ui.horizontal(|ui| {
        let arrow = if app.mmd_show_adv { "▼" } else { "▶" };
        let lbl = format!(
            "{} ({:.1} kHz · {} · {:+.1} dB)  {arrow}",
            tr(lang, "mmd.adv_btn"),
            app.mmd_sr as f32 / 1000.0,
            if app.mmd_ch == 2 { tr(lang, "opt.stereo") } else { tr(lang, "opt.mono") },
            app.mmd_gain
        );
        if render_toggle_btn(ui, p, Some("sliders"), &lbl, app.mmd_show_adv, Vec2::new(260.0, 38.0)) {
            app.mmd_show_adv = !app.mmd_show_adv;
        }

        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
            if render_primary_btn_with_icon(ui, p, Some("waveform"), tr(lang, "mmd.cta"), 252.0) {
                let raw_start = app.mmd_trim_start.trim();
                let raw_end = app.mmd_trim_end.trim();
                let parsed_start = if raw_start.is_empty() {
                    Ok(None)
                } else {
                    parse_time_to_seconds(raw_start).map(Some).ok_or(())
                };
                let parsed_end = if raw_end.is_empty() {
                    Ok(None)
                } else {
                    parse_time_to_seconds(raw_end).map(Some).ok_or(())
                };

                let trim_res = match (parsed_start, parsed_end) {
                    (Ok(s), Ok(e)) => {
                        if let (Some(sv), Some(ev)) = (s, e) {
                            if ev <= sv {
                                Err(())
                            } else {
                                Ok((s, e))
                            }
                        } else if let Some(ev) = e {
                            if ev <= 0.0 {
                                Err(())
                            } else {
                                Ok((s, e))
                            }
                        } else {
                            Ok((s, e))
                        }
                    }
                    _ => Err(()),
                };

                match trim_res {
                    Err(()) => {
                        app.show_dialog(
                            AlertKind::Warning,
                            tr(lang, "dlg.invalid_trim"),
                            tr(lang, "toast.invalid_trim"),
                        );
                    }
                    Ok((trim_start, trim_end)) => {
                        let opts = MmdWavOptions {
                            sample_rate: app.mmd_sr,
                            channels: app.mmd_ch,
                            volume_gain_db: app.mmd_gain,
                            trim_start,
                            trim_end,
                            remove_silence: app.mmd_remove_silence,
                            normalize: app.mmd_normalize,
                        };
                        let out_dir = PathBuf::from(&app.cfg.output_dir);
                        if !app.mmd_file.trim().is_empty() {
                            app.task_mgr
                                .submit_mmd_wav_local(PathBuf::from(app.mmd_file.trim()), out_dir, opts);
                            app.show_toast(tr(lang, "toast.mmd_queued"), p.success);
                        } else if !app.mmd_url.trim().is_empty() {
                            app.task_mgr.submit_download(
                                app.mmd_url.trim().to_string(),
                                out_dir,
                                "mmd_wav".to_string(),
                                ConvertOptions::default(),
                                opts,
                            );
                            app.show_toast(tr(lang, "toast.mmd_dl_started"), p.success);
                        } else {
                            app.show_dialog(
                                AlertKind::Warning,
                                tr(lang, "dlg.input_needed"),
                                tr(lang, "toast.need_url_or_file"),
                            );
                        }
                    }
                }
            }
        });
    });

    if adv_t > 0.01 {
        ui.add_space(6.0 * adv_t);
        let clip_top = ui.cursor().min;
        let max_h = 166.0 * adv_t;
        let clip_rect = egui::Rect::from_min_size(clip_top, Vec2::new(cw, max_h));
        let mut child_ui = ui.new_child(
            egui::UiBuilder::new()
                .max_rect(egui::Rect::from_min_size(clip_top, Vec2::new(cw, 200.0))),
        );
        child_ui.set_clip_rect(clip_rect);
        child_ui.set_opacity(adv_t.clamp(0.0, 1.0));
        render_card(&mut child_ui, p, cw, |ui| {
            render_card_header(
                ui,
                p,
                "sliders",
                tr(lang, "mmd.adv_btn"),
                None,
                Some(tr(lang, "mmd.bit_badge")),
            );
            ui.add_space(8.0);
            egui::Grid::new("mmd_adv_grid")
                .num_columns(4)
                .spacing([14.0, 8.0])
                .show(ui, |ui| {
                    ui.label(RichText::new(tr(lang, "lbl.sample_rate")).color(p.text_secondary));
                    styled_dropdown(
                        ui,
                        p,
                        "mmd_sr",
                        &mut app.mmd_sr,
                        &[(44100u32, "44,100 Hz (MMD)"), (48000u32, "48,000 Hz")],
                        178.0,
                        false,
                    );
                    ui.label(RichText::new(tr(lang, "lbl.channels")).color(p.text_secondary));
                    let ch_opts = [
                        (2u32, tr(lang, "opt.stereo")),
                        (1u32, tr(lang, "opt.mono")),
                    ];
                    styled_dropdown(ui, p, "mmd_ch", &mut app.mmd_ch, &ch_opts, 160.0, false);
                    ui.end_row();

                    ui.label(RichText::new(tr(lang, "lbl.gain")).color(p.text_secondary));
                    ui.horizontal(|ui| {
                        let mut g = app.mmd_gain;
                        if styled_slim_slider(ui, p, &mut g, -24.0..=24.0, 140.0) {
                            app.mmd_gain = (g * 2.0).round() / 2.0;
                        }
                        ui.label(RichText::new(format!("{:+.1} dB", app.mmd_gain)).color(p.text_secondary).size(11.5));
                    });
                    ui.label(RichText::new(tr(lang, "lbl.trim")).color(p.text_secondary));
                    ui.horizontal(|ui| {
                        styled_text_input(ui, p, &mut app.mmd_trim_start, "00:00", 78.0);
                        ui.label(RichText::new(tr(lang, "lbl.trim_to")).color(p.text_muted));
                        styled_text_input(ui, p, &mut app.mmd_trim_end, "02:30", 78.0);
                    });
                    ui.end_row();
                });
            ui.add_space(6.0);
            ui.horizontal(|ui| {
                styled_checkbox(ui, p, &mut app.mmd_remove_silence, tr(lang, "mmd.chk_silence"));
                ui.add_space(16.0);
                styled_checkbox(ui, p, &mut app.mmd_normalize, tr(lang, "mmd.chk_norm"));
            });
        });
        let full_h = (child_ui.min_rect().height() + 4.0).min(190.0);
        ui.allocate_exact_size(Vec2::new(cw, full_h * adv_t), egui::Sense::hover());
    }

    // 3. MMD Verification Result Banner (appears after completing a WAV task)
    if let Some((path, msg, valid)) = app.mmd_last_result.clone() {
        ui.add_space(8.0);
        let col = if valid { p.success } else { p.warning };
        Frame::new()
            .fill(eframe::egui::Color32::from_rgba_unmultiplied(col.r(), col.g(), col.b(), 26))
            .stroke(Stroke::new(1.0_f32, col))
            .corner_radius(CornerRadius::same(12))
            .inner_margin(egui::Margin::symmetric(16, 10))
            .show(ui, |ui| {
                ui.set_width((cw - 34.0).max(200.0));
                ui.horizontal(|ui| {
                    let (ir, _) = ui.allocate_exact_size(Vec2::splat(16.0), egui::Sense::hover());
                    paint_icon(ui.painter(), "check", ir.center(), 15.0, col);
                    ui.label(RichText::new(&msg).color(col).strong().size(12.5));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if ui.button(tr(lang, "common.open_dir")).clicked() {
                            if let Some(parent) = path.parent() {
                                if parent.exists() {
                                    let _ = open::that(parent);
                                } else {
                                    app.show_dialog(
                                        AlertKind::Warning,
                                        tr(lang, "dlg.dir_missing"),
                                        parent.display().to_string(),
                                    );
                                }
                            }
                        }
                        if ui.button(tr(lang, "mmd.open_file")).clicked() {
                            if path.exists() {
                                let _ = open::that(&path);
                            } else {
                                app.show_dialog(
                                    AlertKind::Warning,
                                    tr(lang, "dlg.dir_missing"),
                                    path.display().to_string(),
                                );
                            }
                        }
                    });
                });
            });
    }

    // 4. Audio Preview & Interactive Waveform Card
    ui.add_space(10.0);
    let is_playing = app.audio_player.is_playing();
    let elapsed = app.audio_player.elapsed_secs();
    let total = app.audio_player.duration_secs();
    let progress = app.audio_player.progress_ratio();
    let loaded = app.audio_player.is_loaded();
    let mut vol = app.audio_player.volume();
    let mut click_play = false;
    let mut click_stop = false;

    render_card(ui, p, cw, |ui| {
        ui.horizontal(|ui| {
            let (ir, _) = ui.allocate_exact_size(Vec2::splat(16.0), egui::Sense::hover());
            paint_icon(ui.painter(), "waveform", ir.center(), 15.0, p.accent_title);
            let title = if app.mmd_loaded_name.is_empty() {
                tr(lang, "mmd.preview").to_string()
            } else {
                format!("{} · {}", tr(lang, "mmd.preview"), app.mmd_loaded_name)
            };
            ui.label(RichText::new(title).color(p.text_primary).strong().size(13.5));
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                ui.label(
                    RichText::new(format!("{} / {}", format_time(elapsed), format_time(total)))
                        .font(display_font(14.0))
                        .color(p.text_secondary),
                );
            });
        });
        ui.add_space(6.0);

        let (rect, _) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 74.0), egui::Sense::hover());
        let painter = ui.painter();
        painter.rect(rect, CornerRadius::same(8), p.bg_input, Stroke::new(1.0_f32, p.border), egui::StrokeKind::Inside);
        let mid_y = rect.center().y;
        if app.mmd_peaks.is_empty() && !loaded {
            let mut x = rect.min.x + 12.0;
            let ds = Stroke::new(1.0_f32, p.border_strong);
            while x < rect.max.x - 12.0 {
                let x2 = (x + 6.0).min(rect.max.x - 12.0);
                painter.line_segment([Pos2::new(x, mid_y), Pos2::new(x2, mid_y)], ds);
                x += 10.0;
            }
        } else {
            painter.line_segment(
                [Pos2::new(rect.min.x + 8.0, mid_y), Pos2::new(rect.max.x - 8.0, mid_y)],
                Stroke::new(1.0_f32, p.border_strong),
            );
        }
        if app.mmd_peaks.is_empty() {
            if loaded {
                let pad = 16.0;
                let bar_rect = egui::Rect::from_min_max(
                    Pos2::new(rect.min.x + pad, mid_y + 10.0),
                    Pos2::new(rect.max.x - pad, mid_y + 16.0),
                );
                painter.rect_filled(bar_rect, CornerRadius::same(3), p.border_strong);
                let fill_w = bar_rect.width() * progress.clamp(0.0, 1.0);
                if fill_w > 0.5 {
                    let fill_rect = egui::Rect::from_min_size(bar_rect.min, Vec2::new(fill_w, bar_rect.height()));
                    painter.rect_filled(fill_rect, CornerRadius::same(3), p.accent);
                }
                painter.text(
                    Pos2::new(rect.center().x, mid_y - 8.0),
                    egui::Align2::CENTER_CENTER,
                    tr(lang, "mmd.audio_loaded"),
                    egui::FontId::proportional(11.5),
                    p.text_secondary,
                );
            } else {
                painter.text(
                    rect.center(),
                    egui::Align2::CENTER_CENTER,
                    tr(lang, "mmd.wave_ph"),
                    egui::FontId::proportional(11.5),
                    p.text_muted,
                );
            }
        } else {
            let n = app.mmd_peaks.len() as f32;
            let bar_w = (rect.width() - 16.0) / n;
            for (i, peak) in app.mmd_peaks.iter().enumerate() {
                let h = (peak * rect.height() * 0.84).max(2.0);
                let x = rect.min.x + 8.0 + i as f32 * bar_w;
                let norm = i as f32 / n;
                let col = if norm <= progress && total > 0.0 {
                    p.accent
                } else {
                    p.text_muted
                };
                let r = egui::Rect::from_center_size(
                    Pos2::new(x + bar_w * 0.5, mid_y),
                    Vec2::new((bar_w * 0.58).max(1.5), h),
                );
                painter.rect_filled(r, CornerRadius::same(2), col);
            }
        }

        ui.add_space(8.0);
        ui.horizontal(|ui| {
            let play_txt = tr(lang, if is_playing { "mmd.pause" } else { "mmd.play" });
            ui.add_enabled_ui(loaded, |ui| {
                if render_icon_btn(
                    ui,
                    p,
                    if is_playing { "pause" } else { "play" },
                    play_txt,
                    Vec2::new(88.0, 34.0),
                    true,
                ) {
                    click_play = true;
                }
                if render_icon_btn(ui, p, "stop", tr(lang, "mmd.stop"), Vec2::new(80.0, 34.0), true) {
                    click_stop = true;
                }
            });
            ui.add_space(14.0);
            let (vr, _) = ui.allocate_exact_size(Vec2::splat(16.0), egui::Sense::hover());
            paint_icon(ui.painter(), "volume", vr.center(), 14.0, p.text_secondary);
            ui.label(RichText::new(tr(lang, "mmd.vol")).color(p.text_secondary).size(12.0));
            if styled_slim_slider(ui, p, &mut vol, 0.0..=1.0, 140.0) {
                app.audio_player.set_volume(vol);
            }
            ui.label(RichText::new(format!("{:.0}%", vol * 100.0)).font(display_font(13.0)).color(p.text_muted));
        });
    });

    if click_play {
        if let Err(e) = app.audio_player.toggle_play() {
            app.show_toast(e, p.warning);
        }
    }
    if click_stop {
        app.audio_player.stop();
    }
}
