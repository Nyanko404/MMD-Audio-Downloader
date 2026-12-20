use crate::core::i18n::{format_desc, tr, Lang, ALL_FORMAT_KEYS};
use crate::ui::icons::paint_icon;
use crate::ui::theme::{self, display_font, Palette};
use eframe::egui::{
    self, Align, Color32, CornerRadius, Frame, Layout, Pos2, RichText, Stroke, Vec2,
};

pub fn render_card(ui: &mut egui::Ui, p: &Palette, width: f32, add: impl FnOnce(&mut egui::Ui)) {
    Frame::new()
        .fill(p.bg_card)
        .stroke(Stroke::new(1.0_f32, p.border))
        .corner_radius(CornerRadius::same(14))
        .inner_margin(egui::Margin::symmetric(18, 14))
        .show(ui, |ui| {
            ui.set_width((width - 38.0).max(200.0));
            add(ui);
        });
}

pub fn render_card_header(
    ui: &mut egui::Ui,
    p: &Palette,
    icon: &str,
    title: &str,
    subtitle: Option<&str>,
    badge: Option<&str>,
) {
    ui.horizontal(|ui| {
        let (ir, _) = ui.allocate_exact_size(Vec2::splat(16.0), egui::Sense::hover());
        paint_icon(ui.painter(), icon, ir.center(), 15.0, p.accent_title);
        ui.label(RichText::new(title).color(p.text_primary).strong().size(14.0));
        if let Some(sub) = subtitle {
            ui.label(RichText::new(sub).color(p.text_secondary).size(12.0));
        }
        if let Some(b) = badge {
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                render_badge_pill(ui, p, b, p.accent);
            });
        }
    });
}

pub fn render_badge_pill(ui: &mut egui::Ui, p: &Palette, text: &str, col: Color32) {
    let bg = Color32::from_rgba_unmultiplied(col.r(), col.g(), col.b(), 36);
    Frame::new()
        .fill(bg)
        .stroke(Stroke::new(1.0_f32, Color32::from_rgba_unmultiplied(col.r(), col.g(), col.b(), 140)))
        .corner_radius(CornerRadius::same(6))
        .inner_margin(egui::Margin::symmetric(8, 3))
        .show(ui, |ui| {
            ui.label(RichText::new(text).color(theme::blend(col, p.text_primary, 0.3)).strong().size(10.5));
        });
}

pub fn render_primary_btn(ui: &mut egui::Ui, p: &Palette, label: &str, min_w: f32) -> bool {
    ui.add_sized(
        [min_w, 38.0],
        egui::Button::new(RichText::new(label).color(Color32::WHITE).strong().size(13.5))
            .fill(p.accent)
            .stroke(Stroke::NONE)
            .corner_radius(CornerRadius::same(19)),
    )
    .clicked()
}

pub fn render_hero(ui: &mut egui::Ui, p: &Palette, eyebrow: &str, title: &str, desc: &str) {
    ui.label(
        RichText::new(eyebrow)
            .font(display_font(12.5))
            .color(p.accent_title),
    );
    ui.label(RichText::new(title).color(p.text_primary).strong().size(28.0));
    ui.label(RichText::new(desc).color(p.text_secondary).size(13.0));
    ui.add_space(10.0);
}

pub fn render_or_divider(ui: &mut egui::Ui, p: &Palette, label: &str) {
    let w = ui.available_width();
    let (rect, _) = ui.allocate_exact_size(Vec2::new(w, 16.0), egui::Sense::hover());
    let mid_y = rect.center().y;
    let gap = 42.0;
    let cx = rect.center().x;
    let s = Stroke::new(1.0_f32, p.border);
    ui.painter().line_segment([Pos2::new(rect.min.x, mid_y), Pos2::new(cx - gap, mid_y)], s);
    ui.painter().line_segment([Pos2::new(cx + gap, mid_y), Pos2::new(rect.max.x, mid_y)], s);
    ui.painter().text(
        rect.center(),
        egui::Align2::CENTER_CENTER,
        label,
        display_font(11.0),
        p.text_muted,
    );
}

pub fn render_format_grid(
    lang: Lang,
    ui: &mut egui::Ui,
    p: &Palette,
    width: f32,
    selected: &mut String,
) {
    let cols = 4;
    let gap = 10.0;
    let card_w = ((width - gap * (cols - 1) as f32) / cols as f32).max(115.0);

    for row in 0..3 {
        ui.horizontal(|ui| {
            ui.spacing_mut().item_spacing.x = gap;
            for col in 0..cols {
                let key = ALL_FORMAT_KEYS[row * cols + col];
                let is_sel = selected.eq_ignore_ascii_case(key);
                let (sub, detail) = format_desc(lang, key);
                let (rect, resp) = ui.allocate_exact_size(Vec2::new(card_w, 72.0), egui::Sense::click());
                if resp.clicked() {
                    *selected = key.to_string();
                }
                let bg = if is_sel {
                    p.accent_soft
                } else if resp.hovered() {
                    p.bg_sidebar
                } else {
                    p.bg_card
                };
                let border = if is_sel || resp.hovered() { p.accent } else { p.border };
                let painter = ui.painter();
                painter.rect(
                    rect,
                    CornerRadius::same(10),
                    bg,
                    Stroke::new(if is_sel { 1.6_f32 } else { 1.0_f32 }, border),
                    egui::StrokeKind::Inside,
                );
                // Radio circle indicator
                let ind_c = Pos2::new(rect.max.x - 14.0, rect.min.y + 16.0);
                if is_sel {
                    painter.circle_filled(ind_c, 6.0, p.accent);
                    painter.circle_filled(ind_c, 2.4, Color32::WHITE);
                } else {
                    painter.circle_stroke(ind_c, 5.5, Stroke::new(1.2_f32, p.border_strong));
                }
                // Format key in Barlow Condensed display font
                let title_pos = rect.min + Vec2::new(12.0, 9.0);
                let icon_name = if matches!(key, "WAV" | "MP3" | "FLAC" | "M4A" | "OGG" | "AAC") {
                    "waveform"
                } else {
                    "sliders"
                };
                paint_icon(
                    painter,
                    icon_name,
                    title_pos + Vec2::new(6.0, 9.0),
                    13.0,
                    if is_sel { p.accent_title } else { p.text_secondary },
                );
                painter.text(
                    title_pos + Vec2::new(18.0, 0.0),
                    egui::Align2::LEFT_TOP,
                    key,
                    display_font(17.5),
                    if is_sel { p.text_primary } else { p.text_primary },
                );
                if key == "WAV" || key == "AVI" {
                    let badge_rect = egui::Rect::from_min_size(
                        title_pos + Vec2::new(58.0, 2.0),
                        Vec2::new(34.0, 15.0),
                    );
                    painter.rect_filled(badge_rect, CornerRadius::same(4), p.accent);
                    painter.text(
                        badge_rect.center(),
                        egui::Align2::CENTER_CENTER,
                        "MMD",
                        display_font(9.5),
                        Color32::WHITE,
                    );
                }
                painter.text(
                    rect.min + Vec2::new(12.0, 33.0),
                    egui::Align2::LEFT_TOP,
                    sub,
                    egui::FontId::proportional(11.0),
                    p.text_secondary,
                );
                painter.text(
                    rect.min + Vec2::new(12.0, 50.0),
                    egui::Align2::LEFT_TOP,
                    detail,
                    egui::FontId::proportional(10.0),
                    p.text_muted,
                );
            }
        });
        ui.add_space(6.0);
    }
}

pub fn render_dashed_dropzone(
    ui: &mut egui::Ui,
    p: &Palette,
    width: f32,
    lang: Lang,
) -> bool {
    let mut clicked_browse = false;
    let h = 158.0;
    let (outer_rect, _) = ui.allocate_exact_size(Vec2::new(width, h), egui::Sense::hover());
    let painter = ui.painter();
    painter.rect_filled(outer_rect, CornerRadius::same(14), p.bg_card);

    // Draw dashed rounded-looking border segments
    let dash = 8.0_f32;
    let gap = 5.0_f32;
    let st = Stroke::new(1.2_f32, p.accent);
    let mut x = outer_rect.min.x + 10.0;
    while x < outer_rect.max.x - 10.0 {
        let x2 = (x + dash).min(outer_rect.max.x - 10.0);
        painter.line_segment([Pos2::new(x, outer_rect.min.y), Pos2::new(x2, outer_rect.min.y)], st);
        painter.line_segment([Pos2::new(x, outer_rect.max.y), Pos2::new(x2, outer_rect.max.y)], st);
        x += dash + gap;
    }
    let mut y = outer_rect.min.y + 10.0;
    while y < outer_rect.max.y - 10.0 {
        let y2 = (y + dash).min(outer_rect.max.y - 10.0);
        painter.line_segment([Pos2::new(outer_rect.min.x, y), Pos2::new(outer_rect.min.x, y2)], st);
        painter.line_segment([Pos2::new(outer_rect.max.x, y), Pos2::new(outer_rect.max.x, y2)], st);
        y += dash + gap;
    }

    // Center content overlay
    ui.allocate_new_ui(egui::UiBuilder::new().max_rect(outer_rect.shrink(12.0)), |ui| {
        ui.vertical_centered(|ui| {
            ui.add_space(4.0);
            let (ir, _) = ui.allocate_exact_size(Vec2::splat(36.0), egui::Sense::hover());
            ui.painter().circle_filled(ir.center(), 18.0, p.accent_soft);
            paint_icon(ui.painter(), "upload", ir.center(), 18.0, p.accent_title);
            ui.add_space(4.0);
            ui.label(RichText::new(tr(lang, "conv.drop_title")).color(p.text_primary).strong().size(13.5));
            ui.label(RichText::new(tr(lang, "conv.drop_sub")).color(p.text_muted).size(11.0));
            ui.add_space(4.0);
            ui.horizontal(|ui| {
                let total_pill_w = 390.0_f32.min(ui.available_width());
                ui.add_space(((ui.available_width() - total_pill_w) * 0.5).max(0.0));
                render_badge_pill(ui, p, tr(lang, "conv.pill1"), p.accent);
                render_badge_pill(ui, p, tr(lang, "conv.pill2"), p.accent);
                render_badge_pill(ui, p, tr(lang, "conv.pill3"), p.accent);
            });
            ui.add_space(4.0);
            if ui.button(tr(lang, "conv.drop_btn")).clicked() {
                clicked_browse = true;
            }
        });
    });

    clicked_browse
}

pub fn styled_slim_slider(
    ui: &mut egui::Ui,
    p: &Palette,
    value: &mut f32,
    range: std::ops::RangeInclusive<f32>,
    width: f32,
) -> bool {
    let min = *range.start();
    let max = *range.end();
    let span = (max - min).max(f32::EPSILON);
    let desired = Vec2::new(width.max(48.0), 22.0);
    let (rect, resp) = ui.allocate_exact_size(desired, egui::Sense::click_and_drag());
    let mut changed = false;

    let thumb_pad = 8.0_f32;
    let track_x0 = rect.min.x + thumb_pad;
    let track_x1 = (rect.max.x - thumb_pad).max(track_x0 + 1.0);
    let track_w = track_x1 - track_x0;

    if (resp.clicked() || resp.dragged()) && resp.interact_pointer_pos().is_some() {
        if let Some(pos) = resp.interact_pointer_pos() {
            let t = ((pos.x - track_x0) / track_w).clamp(0.0, 1.0);
            let next = min + t * span;
            if (*value - next).abs() > f32::EPSILON {
                *value = next;
                changed = true;
            }
        }
    }

    let t = ((*value - min) / span).clamp(0.0, 1.0);
    let mid_y = rect.center().y;
    let track_rect = egui::Rect::from_min_max(
        Pos2::new(track_x0, mid_y - 2.0),
        Pos2::new(track_x1, mid_y + 2.0),
    );
    let thumb_x = track_x0 + t * track_w;
    let active_rect = egui::Rect::from_min_max(
        Pos2::new(track_x0, mid_y - 2.0),
        Pos2::new(thumb_x, mid_y + 2.0),
    );

    let painter = ui.painter();
    painter.rect_filled(track_rect, CornerRadius::same(2), p.border_strong);
    painter.rect_filled(active_rect, CornerRadius::same(2), p.accent);
    let radius = if resp.hovered() || resp.dragged() {
        7.5_f32
    } else {
        6.0_f32
    };
    if resp.hovered() || resp.dragged() {
        painter.circle_filled(
            Pos2::new(thumb_x, mid_y),
            radius + 4.0,
            Color32::from_rgba_unmultiplied(p.accent.r(), p.accent.g(), p.accent.b(), 42),
        );
    }
    painter.circle_filled(Pos2::new(thumb_x, mid_y), radius, p.accent);
    painter.circle_stroke(
        Pos2::new(thumb_x, mid_y),
        radius,
        Stroke::new(1.5_f32, Color32::WHITE),
    );
    changed
}

pub fn styled_text_input(
    ui: &mut egui::Ui,
    p: &Palette,
    text: &mut String,
    hint: &str,
    width: f32,
) -> egui::Response {
    let w = width.max(60.0);
    let id = ui.next_auto_id();
    let is_focused = ui.memory(|m| m.has_focus(id));
    let border_col = if is_focused { p.accent } else { p.border_strong };
    let border_w = if is_focused { 1.5_f32 } else { 1.0_f32 };

    let inner = Frame::new()
        .fill(p.bg_input)
        .stroke(Stroke::new(border_w, border_col))
        .corner_radius(CornerRadius::same(10))
        .inner_margin(egui::Margin::symmetric(12, 8))
        .show(ui, |ui| {
            ui.set_min_height(18.0);
            let te_w = (w - 26.0).max(32.0);
            ui.add_sized(
                [te_w, 18.0],
                egui::TextEdit::singleline(text)
                    .id(id)
                    .frame(false)
                    .hint_text(RichText::new(hint).color(p.text_muted)),
            )
        });
    inner.inner
}

pub fn nav_button(
    ui: &mut egui::Ui,
    p: &Palette,
    icon_name: &str,
    label: &str,
    active: bool,
    collapsed: bool,
) -> bool {
    let w = ui.available_width();
    let is_collapse = icon_name == "collapse";
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(w, 36.0), egui::Sense::click());
    let bg = if active {
        p.accent_soft
    } else if resp.hovered() {
        p.bg_card
    } else if is_collapse {
        Color32::from_rgba_unmultiplied(p.bg_card.r(), p.bg_card.g(), p.bg_card.b(), 140)
    } else {
        Color32::TRANSPARENT
    };
    let border = if active {
        Stroke::new(1.0_f32, Color32::from_rgba_unmultiplied(p.accent.r(), p.accent.g(), p.accent.b(), 120))
    } else if is_collapse {
        Stroke::new(1.0_f32, if resp.hovered() { p.accent } else { p.border_strong })
    } else {
        Stroke::NONE
    };
    let painter = ui.painter();
    painter.rect(rect, CornerRadius::same(18), bg, border, egui::StrokeKind::Inside);
    let fg = if active { p.accent_title } else { p.text_primary };
    if collapsed {
        paint_icon(painter, icon_name, rect.center(), 16.0, fg);
    } else {
        paint_icon(painter, icon_name, Pos2::new(rect.min.x + 20.0, rect.center().y), 15.0, fg);
        painter.text(
            Pos2::new(rect.min.x + 38.0, rect.center().y),
            egui::Align2::LEFT_CENTER,
            label,
            egui::FontId::proportional(13.0),
            fg,
        );
    }
    resp.clicked()
}
