use crate::core::i18n::tr;
use crate::core::task_manager::TaskStatus;
use crate::core::url_utils::format_bytes;
use crate::ui::app::{ActiveView, AlertKind, MmdApp};
use crate::ui::icons::paint_icon;
use crate::ui::theme::Palette;
use crate::ui::widgets::{
    render_badge_pill, render_card, render_hero, render_icon_btn, render_primary_btn_with_icon,
    render_slim_progress_bar,
};
use eframe::egui::{self, Align, CornerRadius, Layout, RichText, Stroke, Vec2};
use std::path::{Path, PathBuf};

pub fn render(app: &mut MmdApp, ui: &mut egui::Ui, p: &Palette, cw: f32) {
    render_hero(
        ui,
        p,
        "● 05 / TASK QUEUE",
        tr(app.lang, "tasks.title"),
        tr(app.lang, "tasks.desc"),
    );

    let lang = app.lang;
    let list = app.task_mgr.snapshot();
    let running_n = list
        .iter()
        .filter(|t| matches!(t.status, TaskStatus::Queued | TaskStatus::Running))
        .count();
    let done_n = list.iter().filter(|t| t.status == TaskStatus::Completed).count();
    let fail_n = list
        .iter()
        .filter(|t| matches!(t.status, TaskStatus::Failed | TaskStatus::Cancelled))
        .count();

    // 1. Stat Badges + Toolbar Actions inside Card (matching original Python Task Queue header)
    render_card(ui, p, cw, |ui| {
        ui.horizontal(|ui| {
            render_badge_pill(ui, p, &format!("{} {running_n}", tr(lang, "tasks.running")), p.accent);
            render_badge_pill(ui, p, &format!("{} {done_n}", tr(lang, "tasks.done")), p.success);
            render_badge_pill(ui, p, &format!("{} {fail_n}", tr(lang, "tasks.failed")), p.danger);

            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if render_icon_btn(ui, p, "export", tr(lang, "tasks.export"), Vec2::new(98.0, 32.0), false) {
                    if let Some(path) = rfd::FileDialog::new()
                        .set_file_name("mmd_task_history.json")
                        .add_filter("JSON", &["json"])
                        .save_file()
                    {
                        match app.task_mgr.export_history_json(&path) {
                            Ok(_) => app.show_toast(tr(lang, "toast.history_exported"), p.success),
                            Err(e) => app.show_dialog(AlertKind::Error, tr(lang, "dlg.export_failed"), e),
                        }
                    }
                }
                if render_icon_btn(ui, p, "trash", tr(lang, "tasks.clear"), Vec2::new(108.0, 32.0), false) {
                    let cleared = done_n + fail_n;
                    app.task_mgr.clear_finished();
                    app.show_toast(format!("{}{cleared}", tr(lang, "tasks.cleared_msg")), p.accent);
                }
                if render_icon_btn(ui, p, "folder", tr(lang, "tasks.open_dir"), Vec2::new(118.0, 32.0), false) {
                    if Path::new(&app.cfg.output_dir).exists() {
                        let _ = open::that(&app.cfg.output_dir);
                    } else {
                        app.show_dialog(
                            AlertKind::Warning,
                            tr(lang, "dlg.dir_missing"),
                            app.cfg.output_dir.clone(),
                        );
                    }
                }
            });
        });
    });

    // 2. Filter Pills
    ui.add_space(8.0);
    ui.horizontal(|ui| {
        for (idx, key) in [
            (0, "tasks.all"),
            (1, "tasks.running"),
            (2, "tasks.done"),
            (3, "tasks.failed"),
        ] {
            let active = app.task_filter == idx;
            let (rect, resp) = ui.allocate_exact_size(Vec2::new(98.0, 30.0), egui::Sense::click());
            let fid = egui::Id::new(("tf_pill", idx));
            let act_t = ui.ctx().animate_bool_with_time(fid.with("a"), active, 0.14);
            let hov_t = ui.ctx().animate_bool_with_time(fid.with("h"), resp.hovered(), 0.12);
            let press_t = ui.ctx().animate_bool_with_time(fid.with("p"), resp.is_pointer_button_down_on(), 0.08);
            let fill = crate::ui::theme::blend(
                crate::ui::theme::blend(p.bg_card, p.bg_hover, hov_t),
                p.accent,
                act_t,
            );
            let border = crate::ui::theme::blend(
                crate::ui::theme::blend(p.border, p.border_strong, hov_t),
                p.accent,
                act_t,
            );
            let radius = (16.0 - 6.0 * press_t).round() as u8;
            ui.painter().rect(
                rect,
                CornerRadius::same(radius),
                fill,
                Stroke::new(1.0_f32, border),
                egui::StrokeKind::Inside,
            );
            let fg = if active || act_t > 0.5 {
                p.accent_text
            } else {
                crate::ui::theme::blend(p.text_secondary, p.text_primary, hov_t)
            };
            ui.painter().text(
                rect.center(),
                egui::Align2::CENTER_CENTER,
                tr(lang, key),
                egui::FontId::proportional(12.5),
                fg,
            );
            if resp.clicked() {
                app.task_filter = idx;
            }
        }
    });

    ui.add_space(10.0);

    let filtered: Vec<_> = list
        .into_iter()
        .filter(|t| match app.task_filter {
            1 => matches!(t.status, TaskStatus::Queued | TaskStatus::Running),
            2 => t.status == TaskStatus::Completed,
            3 => matches!(t.status, TaskStatus::Failed | TaskStatus::Cancelled),
            _ => true,
        })
        .collect();

    if filtered.is_empty() {
        let mut go_dl = false;
        render_card(ui, p, cw, |ui| {
            ui.vertical_centered(|ui| {
                ui.add_space(26.0);
                let (ir, _) = ui.allocate_exact_size(Vec2::splat(56.0), egui::Sense::hover());
                ui.painter().circle_filled(ir.center(), 28.0, p.accent_soft);
                paint_icon(ui.painter(), "tasks", ir.center(), 24.0, p.accent_title);
                ui.add_space(12.0);
                ui.label(
                    RichText::new(tr(lang, "tasks.empty"))
                        .color(p.text_primary)
                        .strong()
                        .size(15.0),
                );
                ui.add_space(4.0);
                ui.add(
                    egui::Label::new(
                        RichText::new(tr(lang, "tasks.empty_sub"))
                            .color(p.text_muted)
                            .size(12.5),
                    )
                    .wrap(),
                );
                ui.add_space(16.0);
                if render_primary_btn_with_icon(
                    ui,
                    p,
                    Some("download"),
                    tr(lang, "tasks.go_dl"),
                    190.0,
                ) {
                    go_dl = true;
                }
                ui.add_space(24.0);
            });
        });
        if go_dl {
            app.view = ActiveView::Download;
        }
        return;
    }

    let mut play_path: Option<PathBuf> = None;
    for t in filtered {
        render_card(ui, p, cw, |ui| {
            ui.horizontal(|ui| {
                // Left icon badge
                let (ir, _) = ui.allocate_exact_size(Vec2::splat(38.0), egui::Sense::hover());
                ui.painter().rect_filled(ir, CornerRadius::same(10), p.accent_soft);
                paint_icon(
                    ui.painter(),
                    match t.kind.as_str() {
                        "MMD WAV" => "waveform",
                        "格式轉換" => "convert",
                        "壓縮檔案" => "compress",
                        _ => "download",
                    },
                    ir.center(),
                    17.0,
                    p.accent_title,
                );

                ui.vertical(|ui| {
                    ui.horizontal(|ui| {
                        render_badge_pill(ui, p, &t.kind, p.text_secondary);
                        render_badge_pill(ui, p, &t.target_format, p.accent);
                        if t.is_mmd_valid == Some(true) {
                            render_badge_pill(ui, p, tr(lang, "tasks.mmd_ok"), p.success);
                        }
                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                            ui.label(RichText::new(format!("{:.0}%", t.progress)).color(p.text_secondary).size(12.0));
                        });
                    });
                    ui.label(RichText::new(&t.title).color(p.text_primary).strong().size(13.0));
                    ui.label(RichText::new(&t.source).color(p.text_muted).size(11.0));
                });
            });

            ui.add_space(6.0);
            let bar_col = match t.status {
                TaskStatus::Failed => p.danger,
                TaskStatus::Completed => p.success,
                TaskStatus::Queued => p.warning,
                _ => p.accent,
            };
            let anim_prog = ui
                .ctx()
                .animate_value_with_time(egui::Id::new(("tp", t.id)), t.progress / 100.0, 0.16);
            render_slim_progress_bar(ui, p, anim_prog, bar_col, 8.0);

            ui.add_space(4.0);
            ui.horizontal(|ui| {
                let meta_col = match t.status {
                    TaskStatus::Failed => p.danger,
                    TaskStatus::Completed => p.success,
                    _ => p.text_secondary,
                };
                let size_str = if t.file_size_bytes > 0 {
                    format!(" · {}", format_bytes(t.file_size_bytes))
                } else {
                    String::new()
                };
                ui.label(
                    RichText::new(format!("{} · {}{size_str}", t.created_at, t.message))
                        .color(meta_col)
                        .size(11.5),
                );
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    if render_icon_btn(ui, p, "trash", "", Vec2::new(32.0, 30.0), false) {
                        app.task_mgr.remove_task(t.id);
                    }
                    if render_icon_btn(ui, p, "info", tr(lang, "tasks.detail"), Vec2::new(66.0, 30.0), false) {
                        app.detail_task = Some(t.clone());
                    }
                    if matches!(t.status, TaskStatus::Queued | TaskStatus::Running)
                        && render_icon_btn(ui, p, "stop", tr(lang, "tasks.cancel"), Vec2::new(66.0, 30.0), false)
                    {
                        app.task_mgr.cancel_task(t.id);
                    }
                    if matches!(t.status, TaskStatus::Failed | TaskStatus::Cancelled)
                        && t.request.is_some()
                        && render_icon_btn(ui, p, "refresh", tr(lang, "tasks.retry"), Vec2::new(66.0, 30.0), false)
                    {
                        app.task_mgr.retry_task(t.id);
                    }
                    if t.status == TaskStatus::Completed {
                        if let Some(out) = &t.output_file {
                            if render_icon_btn(ui, p, "folder", tr(lang, "tasks.open_loc"), Vec2::new(88.0, 30.0), false) {
                                if let Some(parent) = out.parent() {
                                    let _ = open::that(parent);
                                }
                            }
                            if out
                                .extension()
                                .and_then(|e| e.to_str())
                                .map(|e| matches!(e.to_ascii_lowercase().as_str(), "wav" | "mp3" | "flac" | "ogg" | "m4a"))
                                .unwrap_or(false)
                                && render_icon_btn(ui, p, "play", tr(lang, "tasks.preview"), Vec2::new(68.0, 30.0), false)
                            {
                                play_path = Some(out.clone());
                            }
                        }
                    }
                });
            });
        });
        ui.add_space(8.0);
    }

    if let Some(path) = play_path {
        app.load_preview_audio(&path);
        app.view = ActiveView::MmdWav;
    }
}
