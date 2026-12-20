use crate::core::ffmpeg::ConvertOptions;
use crate::core::i18n::tr;
use crate::core::url_utils::format_bytes;
use crate::ui::app::{media_exts, MmdApp};
use crate::ui::theme::Palette;
use crate::ui::widgets::{
    render_card, render_dashed_dropzone, render_format_grid, render_hero, render_icon_btn,
    render_primary_btn_with_icon, styled_text_input,
};
use eframe::egui::{self, Align, Layout, RichText, Vec2};
use std::path::PathBuf;

pub fn render(app: &mut MmdApp, ui: &mut egui::Ui, p: &Palette, cw: f32) {
    render_hero(
        ui,
        p,
        "● 03 / BATCH CONVERTER",
        tr(app.lang, "conv.title"),
        tr(app.lang, "conv.desc"),
    );

    let lang = app.lang;

    // 1. Dashed Dropzone Card matching original Python UI
    if render_dashed_dropzone(ui, p, cw, lang) {
        if let Some(files) = rfd::FileDialog::new()
            .add_filter("Media", media_exts())
            .pick_files()
        {
            for f in files {
                if !app.conv_files.contains(&f) {
                    app.conv_files.push(f);
                }
            }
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
                for f in files {
                    if !app.conv_files.contains(&f) {
                        app.conv_files.push(f);
                    }
                }
            }
        }
        if render_icon_btn(ui, p, "folder", tr(lang, "conv.add_folder"), Vec2::new(112.0, 32.0), false) {
            if let Some(dir) = rfd::FileDialog::new().pick_folder() {
                MmdApp::collect_media_in_folder(&dir, &mut app.conv_files);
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
                    app.show_toast(tr(lang, "toast.no_files"), p.warning);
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

    if !app.conv_files.is_empty() {
        ui.add_space(6.0);
        let mut remove_idx: Option<usize> = None;
        render_card(ui, p, cw, |ui| {
            egui::ScrollArea::vertical().max_height(130.0).show(ui, |ui| {
                for (i, f) in app.conv_files.iter().enumerate() {
                    let sz = std::fs::metadata(f).map(|m| format_bytes(m.len())).unwrap_or_default();
                    ui.horizontal(|ui| {
                        if ui.small_button("x").clicked() {
                            remove_idx = Some(i);
                        }
                        ui.label(RichText::new(f.to_string_lossy().to_string()).size(12.0).color(p.text_primary));
                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                            ui.label(RichText::new(sz).size(11.0).color(p.text_muted));
                        });
                    });
                }
            });
        });
        if let Some(i) = remove_idx {
            app.conv_files.remove(i);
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
                let res_lbl = if app.conv_res == "original" { tr(lang, "opt.original") } else { app.conv_res.as_str() };
                egui::ComboBox::from_id_salt("conv_res")
                    .width(120.0)
                    .selected_text(res_lbl)
                    .show_ui(ui, |ui| {
                        for r in ["original", "2160", "1440", "1080", "720", "480"] {
                            let lbl = if r == "original" { tr(lang, "opt.original") } else { r };
                            ui.selectable_value(&mut app.conv_res, r.to_string(), lbl);
                        }
                    });
                ui.label(RichText::new(tr(lang, "lbl.codec")).color(p.text_secondary));
                let vc_list: &[&str] = match app.conv_format.as_str() {
                    "AVI" => &["utvideo", "rawvideo"],
                    "MOV" => &["h264", "prores"],
                    "WEBM" => &["vp9", "av1"],
                    _ => &["h264", "hevc", "av1"],
                };
                egui::ComboBox::from_id_salt("conv_vc")
                    .width(120.0)
                    .selected_text(&app.conv_vcodec)
                    .show_ui(ui, |ui| {
                        for c in vc_list {
                            ui.selectable_value(&mut app.conv_vcodec, (*c).to_string(), *c);
                        }
                    });
            } else {
                ui.label(RichText::new(tr(lang, "lbl.quality")).color(p.text_secondary));
                let q_lbl = if app.conv_quality == "best" { tr(lang, "opt.best") } else { app.conv_quality.as_str() };
                egui::ComboBox::from_id_salt("conv_q")
                    .width(120.0)
                    .selected_text(q_lbl)
                    .show_ui(ui, |ui| {
                        for q in ["best", "320k", "256k", "192k", "128k"] {
                            let lbl = if q == "best" { tr(lang, "opt.best") } else { q };
                            ui.selectable_value(&mut app.conv_quality, q.to_string(), lbl);
                        }
                    });
            }
            if app.conv_format == "AVI" {
                ui.checkbox(&mut app.conv_export_wav, tr(lang, "lbl.mmd_wav_companion"));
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
