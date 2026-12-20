use crate::core::config::save_config;
use crate::core::downloader;
use crate::core::i18n::{tr, Lang, ALL_FORMAT_KEYS};
use crate::ui::app::MmdApp;
use crate::ui::theme::{self, Palette, ACCENT_PRESETS};
use crate::ui::widgets::{
    render_card, render_card_header, render_hero, render_primary_btn, styled_slim_slider,
    styled_text_input,
};
use eframe::egui::{self, Align, Color32, CornerRadius, Layout, RichText, Stroke};
use std::thread;

pub fn render(app: &mut MmdApp, ui: &mut egui::Ui, p: &Palette, cw: f32) {
    render_hero(
        ui,
        p,
        "● 06 / PREFERENCES",
        tr(app.lang, "set.title"),
        tr(app.lang, "set.desc"),
    );

    let lang = app.lang;

    // Card 1: Download & Output Directory
    render_card(ui, p, cw, |ui| {
        render_card_header(ui, p, "folder", tr(lang, "set.card_dir"), None, None);
        ui.add_space(8.0);
        let inner = ui.available_width();
        ui.horizontal(|ui| {
            ui.add_sized([92.0, 36.0], egui::Label::new(RichText::new(tr(lang, "set.lbl_dir")).color(p.text_secondary)));
            styled_text_input(ui, p, &mut app.cfg.output_dir, "", (inner - 328.0).max(140.0));
            if ui.add_sized([104.0, 36.0], egui::Button::new(tr(lang, "common.browse_dir"))).clicked() {
                if let Some(dir) = rfd::FileDialog::new().pick_folder() {
                    app.cfg.output_dir = dir.to_string_lossy().to_string();
                }
            }
            if ui.add_sized([110.0, 36.0], egui::Button::new(tr(lang, "common.open_dir"))).clicked() {
                let _ = open::that(&app.cfg.output_dir);
            }
        });
    });

    // Card 2: Appearance, Language, Accent Palette & UI Scale
    ui.add_space(8.0);
    render_card(ui, p, cw, |ui| {
        render_card_header(ui, p, "palette", tr(lang, "set.card_app"), None, None);
        ui.add_space(8.0);
        egui::Grid::new("set_app_grid")
            .num_columns(4)
            .spacing([14.0, 10.0])
            .show(ui, |ui| {
                ui.label(RichText::new(tr(lang, "set.lbl_theme")).color(p.text_secondary));
                let cur_tm_lbl = match app.cfg.theme_mode.as_str() {
                    "light" => tr(lang, "theme.light"),
                    "system" => tr(lang, "theme.system"),
                    _ => tr(lang, "theme.dark"),
                };
                egui::ComboBox::from_id_salt("set_theme").width(180.0).selected_text(cur_tm_lbl).show_ui(ui, |ui| {
                    ui.selectable_value(&mut app.cfg.theme_mode, "dark".to_string(), tr(lang, "theme.dark"));
                    ui.selectable_value(&mut app.cfg.theme_mode, "light".to_string(), tr(lang, "theme.light"));
                    ui.selectable_value(&mut app.cfg.theme_mode, "system".to_string(), tr(lang, "theme.system"));
                });

                ui.label(RichText::new(tr(lang, "set.lbl_lang")).color(p.text_secondary));
                egui::ComboBox::from_id_salt("set_lang").width(140.0).selected_text(app.lang.label()).show_ui(ui, |ui| {
                    for l in Lang::ALL {
                        if ui.selectable_value(&mut app.lang, l, l.label()).changed() {
                            app.cfg.language = l.code().to_string();
                        }
                    }
                });
                ui.end_row();

                ui.label(RichText::new(tr(lang, "set.lbl_scale")).color(p.text_secondary));
                let scale_lbl = match app.cfg.ui_scale.as_str() {
                    "1.0" => "100% (1080p)",
                    "1.15" => "115% (2K)",
                    "1.25" => "125% (2K)",
                    "1.5" => "150% (4K)",
                    "1.75" => "175% (4K)",
                    _ => tr(lang, "scale.auto"),
                };
                egui::ComboBox::from_id_salt("set_scale").width(180.0).selected_text(scale_lbl).show_ui(ui, |ui| {
                    for (val, lbl) in [
                        ("auto", tr(lang, "scale.auto")),
                        ("1.0", "100% (1080p)"),
                        ("1.15", "115% (2K)"),
                        ("1.25", "125% (2K)"),
                        ("1.5", "150% (4K)"),
                        ("1.75", "175% (4K)"),
                    ] {
                        ui.selectable_value(&mut app.cfg.ui_scale, val.to_string(), lbl);
                    }
                });
                ui.label(RichText::new(tr(lang, "set.lbl_cur_accent")).color(p.text_secondary));
                ui.horizontal(|ui| {
                    let cur_col = theme::parse_hex_color(&app.cfg.accent_color);
                    let mut rgb = [cur_col.r(), cur_col.g(), cur_col.b()];
                    if ui.color_edit_button_srgb(&mut rgb).changed() {
                        app.cfg.accent_color = format!("#{:02X}{:02X}{:02X}", rgb[0], rgb[1], rgb[2]);
                    }
                    ui.label(RichText::new(&app.cfg.accent_color).strong());
                });
                ui.end_row();
            });

        ui.add_space(8.0);
        ui.label(RichText::new(tr(lang, "set.lbl_accent")).color(p.text_secondary).size(12.0));
        let sw = ((ui.available_width() - 20.0) / 3.0).max(110.0);
        egui::Grid::new("accent_grid")
            .num_columns(3)
            .spacing([10.0, 8.0])
            .show(ui, |ui| {
                for (i, (name, hex)) in ACCENT_PRESETS.iter().enumerate() {
                    let col = theme::parse_hex_color(hex);
                    let is_sel = app.cfg.accent_color.eq_ignore_ascii_case(hex);
                    if ui
                        .add_sized(
                            [sw, 32.0],
                            egui::Button::new(RichText::new(*name).color(Color32::WHITE).strong().size(12.0))
                                .fill(col)
                                .stroke(if is_sel { Stroke::new(2.0_f32, p.text_primary) } else { Stroke::NONE })
                                .corner_radius(CornerRadius::same(8)),
                        )
                        .clicked()
                    {
                        app.cfg.accent_color = (*hex).to_string();
                    }
                    if (i + 1) % 3 == 0 {
                        ui.end_row();
                    }
                }
                styled_text_input(ui, p, &mut app.cfg.accent_color, "#AF485B", sw);
                ui.end_row();
            });
    });

    // Card 3: Queue & Hardware Acceleration
    ui.add_space(8.0);
    render_card(ui, p, cw, |ui| {
        render_card_header(ui, p, "sliders", tr(lang, "set.card_queue"), None, None);
        ui.add_space(8.0);
        egui::Grid::new("set_queue_grid")
            .num_columns(4)
            .spacing([14.0, 10.0])
            .show(ui, |ui| {
                ui.label(RichText::new(tr(lang, "set.lbl_workers")).color(p.text_secondary));
                ui.horizontal(|ui| {
                    let mut w = app.cfg.max_concurrent_tasks as f32;
                    if styled_slim_slider(ui, p, &mut w, 1.0..=8.0, 140.0) {
                        let next = w.round().clamp(1.0, 8.0) as usize;
                        if next != app.cfg.max_concurrent_tasks {
                            app.cfg.max_concurrent_tasks = next;
                            app.task_mgr.set_max_workers(app.cfg.max_concurrent_tasks);
                        }
                    }
                    ui.label(RichText::new(format!("{}", app.cfg.max_concurrent_tasks)).strong());
                });
                ui.label(RichText::new(tr(lang, "set.lbl_pref_fmt")).color(p.text_secondary));
                egui::ComboBox::from_id_salt("set_pref_fmt").width(130.0).selected_text(&app.cfg.preferred_format).show_ui(ui, |ui| {
                    for f in ALL_FORMAT_KEYS {
                        ui.selectable_value(&mut app.cfg.preferred_format, f.to_string(), f);
                    }
                });
                ui.end_row();

                ui.label(RichText::new(tr(lang, "set.lbl_gpu")).color(p.text_secondary));
                ui.checkbox(&mut app.cfg.use_gpu_acceleration, tr(lang, "set.chk_gpu"));
                ui.label(RichText::new(tr(lang, "lbl.backend")).color(p.text_secondary));
                egui::ComboBox::from_id_salt("set_gpu").width(130.0).selected_text(&app.cfg.gpu_backend).show_ui(ui, |ui| {
                    for b in ["auto", "nvenc", "qsv", "amf", "cpu"] {
                        ui.selectable_value(&mut app.cfg.gpu_backend, b.to_string(), b);
                    }
                });
                ui.end_row();
            });
        ui.add_space(4.0);
        ui.checkbox(&mut app.cfg.auto_update_ytdlp, tr(lang, "set.chk_autoupd"));
    });

    // Card 4: Core Engine Status
    ui.add_space(8.0);
    let mut do_retest_gpu = false;
    render_card(ui, p, cw, |ui| {
        render_card_header(ui, p, "settings", tr(lang, "set.card_core"), None, None);
        ui.add_space(8.0);

        let ff_txt = match app.ffmpeg_ok.lock().ok().and_then(|g| *g) {
            Some(true) => (tr(lang, "set.ffmpeg_ok"), p.success),
            Some(false) => (tr(lang, "set.ffmpeg_err"), p.danger),
            None => (tr(lang, "set.checking"), p.warning),
        };
        ui.horizontal(|ui| {
            ui.add_sized([120.0, 24.0], egui::Label::new(RichText::new("FFmpeg").color(p.text_secondary)));
            ui.label(RichText::new(ff_txt.0).color(ff_txt.1).strong().size(12.0));
        });

        let gpu_txt = match app.gpu_info.lock().ok().and_then(|g| g.clone()) {
            Some(info) => (info.name, if info.has_gpu { p.success } else { p.text_secondary }),
            None => (tr(lang, "set.checking").to_string(), p.warning),
        };
        ui.horizontal(|ui| {
            ui.add_sized([120.0, 28.0], egui::Label::new(RichText::new("GPU").color(p.text_secondary)));
            ui.label(RichText::new(gpu_txt.0).color(gpu_txt.1).strong().size(12.0));
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if ui.add_sized([104.0, 28.0], egui::Button::new(tr(lang, "set.retest_gpu"))).clicked() {
                    do_retest_gpu = true;
                }
            });
        });

        let (yt_msg, yt_ver) = app.ytdlp_status.lock().map(|g| g.clone()).unwrap_or_default();
        ui.horizontal(|ui| {
            ui.add_sized([120.0, 28.0], egui::Label::new(RichText::new("yt-dlp").color(p.text_secondary)));
            let ver_label = yt_ver
                .map(|v| format!("v{v}"))
                .unwrap_or_else(|| tr(lang, "set.checking").to_string());
            ui.label(RichText::new(ver_label).color(p.success).strong().size(12.0));
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if ui.add_sized([104.0, 28.0], egui::Button::new(tr(lang, "set.check_update"))).clicked() {
                    let y_slot = app.ytdlp_status.clone();
                    let ch = app.cfg.ytdlp_channel.clone();
                    if let Ok(mut s) = y_slot.lock() {
                        s.0 = tr(lang, "set.checking").to_string();
                    }
                    thread::spawn(move || {
                        let (_ok, _upd, ver, msg) = downloader::check_and_update_ytdlp(true, &ch);
                        if let Ok(mut s) = y_slot.lock() {
                            *s = (msg, if ver.is_empty() { None } else { Some(ver) });
                        }
                    });
                }
                let ch_lbl = match app.cfg.ytdlp_channel.as_str() {
                    "nightly" => tr(lang, "set.ytdlp_ch_nightly"),
                    "master" => tr(lang, "set.ytdlp_ch_master"),
                    _ => tr(lang, "set.ytdlp_ch_stable"),
                };
                egui::ComboBox::from_id_salt("set_ytdlp_ch")
                    .width(142.0)
                    .selected_text(ch_lbl)
                    .show_ui(ui, |ui| {
                        for (val, key) in [
                            ("nightly", "set.ytdlp_ch_nightly"),
                            ("stable", "set.ytdlp_ch_stable"),
                            ("master", "set.ytdlp_ch_master"),
                        ] {
                            if ui
                                .selectable_value(&mut app.cfg.ytdlp_channel, val.to_string(), tr(lang, key))
                                .changed()
                            {
                                let _ = save_config(&app.cfg);
                            }
                        }
                    });
            });
        });
        ui.horizontal(|ui| {
            ui.add_space(128.0);
            let sub = if yt_msg.is_empty() {
                tr(lang, "set.ytdlp_ok").to_string()
            } else {
                format!("{} · {yt_msg}", tr(lang, "set.ytdlp_ok"))
            };
            ui.label(RichText::new(sub).color(p.text_muted).size(11.0));
        });
    });
    if do_retest_gpu {
        app.retest_gpu();
    }

    // Card 5: About Card
    ui.add_space(8.0);
    render_card(ui, p, cw, |ui| {
        render_card_header(ui, p, "info", tr(lang, "set.card_about"), None, None);
        ui.add_space(6.0);
        ui.label(RichText::new(tr(lang, "set.about")).color(p.text_secondary).size(12.0));
    });

    ui.add_space(10.0);
    if render_primary_btn(ui, p, tr(lang, "common.save"), cw) {
        app.cfg.language = app.lang.code().to_string();
        app.task_mgr.set_max_workers(app.cfg.max_concurrent_tasks);
        match save_config(&app.cfg) {
            Ok(_) => app.show_toast(tr(lang, "toast.settings_saved"), p.success),
            Err(e) => app.show_toast(e, p.danger),
        }
    }
}
