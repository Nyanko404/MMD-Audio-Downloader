use crate::core::i18n::tr;
use crate::core::task_manager::TaskStatus;
use crate::core::url_utils::format_bytes;
use crate::ui::app::{ActiveView, MmdApp};
use crate::ui::icons::paint_icon;
use crate::ui::theme::Palette;
use crate::ui::widgets::{render_badge_pill, render_card, render_hero};
use eframe::egui::{self, Align, Color32, CornerRadius, Layout, RichText, Stroke, Vec2};
use std::path::PathBuf;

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

    // 1. Stat Badges + Toolbar Actions (matching original Python Task Queue header)
    ui.horizontal(|ui| {
        render_badge_pill(ui, p, &format!("{} {running_n}", tr(lang, "tasks.running")), p.accent);
        render_badge_pill(ui, p, &format!("{} {done_n}", tr(lang, "tasks.done")), p.success);
        render_badge_pill(ui, p, &format!("{} {fail_n}", tr(lang, "tasks.failed")), p.danger);

        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
            if ui.button(tr(lang, "tasks.export")).clicked() {
                if let Some(path) = rfd::FileDialog::new()
                    .set_file_name("mmd_task_history.json")
                    .add_filter("JSON", &["json"])
                    .save_file()
                {
                    match app.task_mgr.export_history_json(&path) {
                        Ok(_) => app.show_toast(tr(lang, "toast.history_exported"), p.success),
                        Err(e) => app.show_toast(e, p.danger),
                    }
                }
            }
            if ui.button(tr(lang, "tasks.clear")).clicked() {
                app.task_mgr.clear_finished();
            }
            if ui.button(tr(lang, "tasks.open_dir")).clicked() {
                let _ = open::that(&app.cfg.output_dir);
            }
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
            let btn = egui::Button::new(
                RichText::new(tr(lang, key))
                    .color(if active { Color32::WHITE } else { p.text_primary })
                    .size(12.0),
            )
            .fill(if active { p.accent } else { p.bg_card })
            .stroke(Stroke::new(1.0_f32, if active { p.accent } else { p.border }))
            .corner_radius(CornerRadius::same(16));
            if ui.add_sized([92.0, 28.0], btn).clicked() {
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
        render_card(ui, p, cw, |ui| {
            ui.label(RichText::new(tr(lang, "tasks.empty")).color(p.text_muted).size(12.5));
        });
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

            ui.add_space(4.0);
            ui.add(
                egui::ProgressBar::new(t.progress / 100.0).fill(match t.status {
                    TaskStatus::Failed => p.danger,
                    TaskStatus::Completed => p.success,
                    TaskStatus::Queued => p.warning,
                    _ => p.accent,
                }),
            );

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
                    if ui.small_button("x").clicked() {
                        app.task_mgr.remove_task(t.id);
                    }
                    if ui.button(tr(lang, "tasks.detail")).clicked() {
                        app.detail_task = Some(t.clone());
                    }
                    if matches!(t.status, TaskStatus::Queued | TaskStatus::Running)
                        && ui.button(tr(lang, "tasks.cancel")).clicked()
                    {
                        app.task_mgr.cancel_task(t.id);
                    }
                    if matches!(t.status, TaskStatus::Failed | TaskStatus::Cancelled)
                        && t.request.is_some()
                        && ui.button(tr(lang, "tasks.retry")).clicked()
                    {
                        app.task_mgr.retry_task(t.id);
                    }
                    if t.status == TaskStatus::Completed {
                        if let Some(out) = &t.output_file {
                            if ui.button(tr(lang, "tasks.open_loc")).clicked() {
                                if let Some(parent) = out.parent() {
                                    let _ = open::that(parent);
                                }
                            }
                            if out
                                .extension()
                                .and_then(|e| e.to_str())
                                .map(|e| matches!(e.to_ascii_lowercase().as_str(), "wav" | "mp3" | "flac" | "ogg" | "m4a"))
                                .unwrap_or(false)
                                && ui.button(tr(lang, "tasks.preview")).clicked()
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
