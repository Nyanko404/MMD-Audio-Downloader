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
        .corner_radius(CornerRadius::same(20))
        .inner_margin(egui::Margin::symmetric(20, 16))
        .show(ui, |ui| {
            ui.set_width((width - 42.0).max(200.0));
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
        ui.label(RichText::new(title).color(p.text_primary).strong().size(14.5));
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
    let bg = Color32::from_rgba_unmultiplied(col.r(), col.g(), col.b(), 34);
    Frame::new()
        .fill(bg)
        .stroke(Stroke::new(
            1.0_f32,
            Color32::from_rgba_unmultiplied(col.r(), col.g(), col.b(), 155),
        ))
        .corner_radius(CornerRadius::same(6))
        .inner_margin(egui::Margin::symmetric(8, 3))
        .show(ui, |ui| {
            ui.label(
                RichText::new(text)
                    .color(theme::blend(col, p.text_primary, 0.25))
                    .strong()
                    .size(11.0),
            );
        });
}

pub fn render_primary_btn(ui: &mut egui::Ui, p: &Palette, label: &str, min_w: f32) -> bool {
    render_primary_btn_with_icon(ui, p, None, label, min_w)
}

pub fn render_primary_btn_with_icon(
    ui: &mut egui::Ui,
    p: &Palette,
    icon: Option<&str>,
    label: &str,
    min_w: f32,
) -> bool {
    let id = ui.make_persistent_id(("prim_btn", label));
    let (rect, resp) =
        ui.allocate_exact_size(Vec2::new(min_w.max(96.0), 44.0), egui::Sense::click());
    let hover_t = ui.ctx().animate_bool_with_time(id, resp.hovered(), 0.14);
    let press_t = ui
        .ctx()
        .animate_bool_with_time(id.with("p"), resp.is_pointer_button_down_on(), 0.09);
    let fill = if press_t > 0.01 {
        theme::blend(theme::blend(p.cta_bg, p.cta_hover, hover_t), p.cta_pressed, press_t)
    } else {
        theme::blend(p.cta_bg, p.cta_hover, hover_t)
    };
    let fg = if hover_t > 0.3 {
        Color32::from_rgb(0xF5, 0xF1, 0xEC)
    } else {
        p.cta_text
    };
    // Material 3 Expressive press morph: 22px pill -> 12px squircle
    let radius = (22.0 - 10.0 * press_t).round() as u8;
    let painter = ui.painter();
    painter.rect(
        rect,
        CornerRadius::same(radius),
        fill,
        Stroke::new(1.0_f32, fill),
        egui::StrokeKind::Inside,
    );
    let font = egui::FontId::proportional(14.0);
    let galley = painter.layout_no_wrap(label.to_string(), font, fg);
    let icon_gap = if icon.is_some() { 21.0 } else { 0.0 };
    let total_w = icon_gap + galley.size().x;
    let start_x = rect.center().x - total_w * 0.5;
    if let Some(ic) = icon {
        paint_icon(
            painter,
            ic,
            Pos2::new(start_x + 7.5, rect.center().y),
            14.5,
            fg,
        );
    }
    painter.galley(
        Pos2::new(start_x + icon_gap, rect.center().y - galley.size().y * 0.5),
        galley,
        fg,
    );
    resp.clicked()
}

pub fn render_icon_btn(
    ui: &mut egui::Ui,
    p: &Palette,
    icon: &str,
    label: &str,
    min_size: Vec2,
    pill: bool,
) -> bool {
    let id = ui.next_auto_id();
    let font = egui::FontId::proportional(12.5);
    let galley = ui
        .painter()
        .layout_no_wrap(label.to_string(), font, p.text_primary);
    let content_w = if label.is_empty() {
        32.0
    } else {
        19.0 + galley.size().x + 26.0
    };
    let desired = Vec2::new(min_size.x.max(content_w), min_size.y.max(32.0));
    let (rect, resp) = ui.allocate_exact_size(desired, egui::Sense::click());
    let hover_t = ui.ctx().animate_bool_with_time(id, resp.hovered(), 0.14);
    let press_t = ui
        .ctx()
        .animate_bool_with_time(id.with("p"), resp.is_pointer_button_down_on(), 0.09);

    let base_bg = if pill { p.bg_card } else { p.bg_card_alt };
    let fill = if press_t > 0.01 {
        theme::blend(p.bg_hover, p.border, press_t)
    } else {
        theme::blend(base_bg, p.bg_hover, hover_t)
    };
    let border_col = theme::blend(p.border, p.border_strong, hover_t);
    let base_r = if pill {
        (desired.y * 0.5).min(18.0)
    } else {
        20.0_f32.min(desired.y * 0.5)
    };
    let radius = (base_r - (base_r - 10.0).max(0.0) * press_t).round() as u8;
    let painter = ui.painter();
    painter.rect(
        rect,
        CornerRadius::same(radius),
        fill,
        Stroke::new(1.0_f32, border_col),
        egui::StrokeKind::Inside,
    );
    let fg = if pill {
        theme::blend(p.text_primary, p.accent_title, hover_t)
    } else {
        p.text_primary
    };
    if label.is_empty() {
        paint_icon(painter, icon, rect.center(), 14.0, fg);
    } else {
        let total_w = 19.0 + galley.size().x;
        let sx = rect.center().x - total_w * 0.5;
        paint_icon(painter, icon, Pos2::new(sx + 6.5, rect.center().y), 13.5, fg);
        painter.galley(
            Pos2::new(sx + 19.0, rect.center().y - galley.size().y * 0.5),
            galley,
            fg,
        );
    }
    resp.clicked()
}

pub fn render_toggle_btn(
    ui: &mut egui::Ui,
    p: &Palette,
    icon: Option<&str>,
    label: &str,
    checked: bool,
    min_size: Vec2,
) -> bool {
    let id = ui.next_auto_id();
    let font = egui::FontId::proportional(12.5);
    let galley = ui
        .painter()
        .layout_no_wrap(label.to_string(), font, p.text_primary);
    let icon_gap = if icon.is_some() { 19.0 } else { 0.0 };
    let desired = Vec2::new(
        min_size.x.max(icon_gap + galley.size().x + 28.0),
        min_size.y.max(32.0),
    );
    let (rect, resp) = ui.allocate_exact_size(desired, egui::Sense::click());
    let chk_t = ui.ctx().animate_bool_with_time(id.with("c"), checked, 0.14);
    let hov_t = ui
        .ctx()
        .animate_bool_with_time(id.with("h"), resp.hovered(), 0.14);
    let press_t = ui
        .ctx()
        .animate_bool_with_time(id.with("p"), resp.is_pointer_button_down_on(), 0.09);

    let bg_un = theme::blend(p.bg_card_alt, p.bg_hover, hov_t);
    let fill = theme::blend(bg_un, p.accent_soft, chk_t);
    let br_un = theme::blend(p.border, p.border_strong, hov_t);
    let border_col = theme::blend(br_un, p.accent, chk_t);
    let stroke_w = 1.0_f32 + 0.5_f32 * chk_t;
    let base_r = 18.0_f32 - 6.0_f32 * chk_t;
    let radius = (base_r - (base_r - 10.0).max(0.0) * press_t).round() as u8;
    let fg = theme::blend(
        theme::blend(p.text_primary, p.accent_title, hov_t * 0.5),
        p.accent_title,
        chk_t,
    );

    let painter = ui.painter();
    painter.rect(
        rect,
        CornerRadius::same(radius),
        fill,
        Stroke::new(stroke_w, border_col),
        egui::StrokeKind::Inside,
    );
    let total_w = icon_gap + galley.size().x;
    let sx = rect.center().x - total_w * 0.5;
    if let Some(ic) = icon {
        paint_icon(painter, ic, Pos2::new(sx + 6.5, rect.center().y), 13.5, fg);
    }
    painter.galley(
        Pos2::new(sx + icon_gap, rect.center().y - galley.size().y * 0.5),
        galley,
        fg,
    );
    resp.clicked()
}

pub fn render_danger_btn(
    ui: &mut egui::Ui,
    p: &Palette,
    icon: &str,
    label: &str,
    min_size: Vec2,
) -> bool {
    let id = ui.next_auto_id();
    let font = egui::FontId::proportional(12.5);
    let galley = ui
        .painter()
        .layout_no_wrap(label.to_string(), font, p.danger);
    let icon_gap = if icon.is_empty() { 0.0 } else { 19.0 };
    let desired = Vec2::new(
        min_size.x.max(icon_gap + galley.size().x + 26.0),
        min_size.y.max(32.0),
    );
    let (rect, resp) = ui.allocate_exact_size(desired, egui::Sense::click());
    let hov_t = ui
        .ctx()
        .animate_bool_with_time(id.with("h"), resp.hovered(), 0.14);
    let press_t = ui
        .ctx()
        .animate_bool_with_time(id.with("p"), resp.is_pointer_button_down_on(), 0.09);

    let alpha = (28.0 + 27.0 * hov_t + 20.0 * press_t).round() as u8;
    let fill = Color32::from_rgba_unmultiplied(p.danger.r(), p.danger.g(), p.danger.b(), alpha);
    let radius = (16.0 - 6.0 * press_t).round() as u8;

    let painter = ui.painter();
    painter.rect(
        rect,
        CornerRadius::same(radius),
        fill,
        Stroke::new(1.0_f32, p.danger),
        egui::StrokeKind::Inside,
    );
    let total_w = icon_gap + galley.size().x;
    let sx = rect.center().x - total_w * 0.5;
    if !icon.is_empty() {
        paint_icon(painter, icon, Pos2::new(sx + 6.5, rect.center().y), 13.0, p.danger);
    }
    painter.galley(
        Pos2::new(sx + icon_gap, rect.center().y - galley.size().y * 0.5),
        galley,
        p.danger,
    );
    resp.clicked()
}

pub fn render_slim_progress_bar(
    ui: &mut egui::Ui,
    p: &Palette,
    progress_0_to_1: f32,
    fill_col: Color32,
    height: f32,
) {
    let w = ui.available_width().max(40.0);
    let h = height.max(6.0);
    let r = (h * 0.5).round() as u8;
    let (rect, _) = ui.allocate_exact_size(Vec2::new(w, h), egui::Sense::hover());
    let painter = ui.painter();
    painter.rect_filled(rect, CornerRadius::same(r), p.accent_soft);
    let clamped = progress_0_to_1.clamp(0.0, 1.0);
    if clamped > 0.005 {
        let fill_w = (rect.width() * clamped).max(h);
        let fill_rect =
            egui::Rect::from_min_size(rect.min, Vec2::new(fill_w.min(rect.width()), h));
        painter.rect_filled(fill_rect, CornerRadius::same(r), fill_col);
    }
}

pub fn render_hero(ui: &mut egui::Ui, p: &Palette, eyebrow: &str, title: &str, desc: &str) {
    let clean_eyebrow = eyebrow.trim_start_matches('●').trim();
    ui.horizontal(|ui| {
        ui.spacing_mut().item_spacing.x = 8.0;
        let (dot_r, _) = ui.allocate_exact_size(Vec2::splat(7.0), egui::Sense::hover());
        ui.painter().circle_filled(dot_r.center(), 3.5, p.accent);
        ui.label(
            RichText::new(clean_eyebrow)
                .font(display_font(12.5))
                .color(p.accent_title),
        );
    });
    ui.add_space(2.0);
    ui.label(
        RichText::new(title)
            .color(p.text_primary)
            .strong()
            .size(28.0),
    );
    ui.label(RichText::new(desc).color(p.text_secondary).size(13.0));
    ui.add_space(10.0);
    // Crisp 1px full-width bottom hairline divider (matching HeroBannerWidget)
    let (div_r, _) =
        ui.allocate_exact_size(Vec2::new(ui.available_width(), 1.0), egui::Sense::hover());
    ui.painter().line_segment(
        [
            Pos2::new(div_r.min.x, div_r.center().y),
            Pos2::new(div_r.max.x, div_r.center().y),
        ],
        Stroke::new(1.0_f32, p.border),
    );
    ui.add_space(14.0);
}

pub fn render_or_divider(ui: &mut egui::Ui, p: &Palette, label: &str) {
    let w = ui.available_width();
    let (rect, _) = ui.allocate_exact_size(Vec2::new(w, 16.0), egui::Sense::hover());
    let mid_y = rect.center().y;
    let gap = 42.0;
    let cx = rect.center().x;
    let s = Stroke::new(1.0_f32, p.border);
    ui.painter()
        .line_segment([Pos2::new(rect.min.x, mid_y), Pos2::new(cx - gap, mid_y)], s);
    ui.painter()
        .line_segment([Pos2::new(cx + gap, mid_y), Pos2::new(rect.max.x, mid_y)], s);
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
                let (rect, resp) =
                    ui.allocate_exact_size(Vec2::new(card_w, 76.0), egui::Sense::click());
                if resp.clicked() {
                    *selected = key.to_string();
                }
                let card_id = ui.make_persistent_id(("fmt_card", key));
                let sel_raw = ui
                    .ctx()
                    .animate_bool_with_time(card_id.with("s"), is_sel, 0.18);
                let sel_spring = if is_sel {
                    theme::ease_out_back(sel_raw, 0.55)
                } else {
                    sel_raw
                };
                let hov_t = ui
                    .ctx()
                    .animate_bool_with_time(card_id.with("h"), resp.hovered(), 0.14);

                let bg_base = theme::blend(p.bg_card, p.bg_hover, hov_t);
                let bg = theme::blend(bg_base, p.accent_soft, sel_raw);
                let border_base = theme::blend(p.border, p.border_strong, hov_t);
                let border = theme::blend(border_base, p.accent, sel_raw);
                let stroke_w = 1.0_f32 + 0.3_f32 * hov_t + 0.8_f32 * sel_raw;
                // Matching FormatCard::paintEvent: radius 14px -> 22px spring morph!
                let radius = (14.0 + 8.0 * sel_spring.clamp(0.0, 1.2)).round() as u8;

                let painter = ui.painter();
                painter.rect(
                    rect,
                    CornerRadius::same(radius),
                    bg,
                    Stroke::new(stroke_w, border),
                    egui::StrokeKind::Inside,
                );

                // Top-right radio / check circle indicator
                let ind_c = Pos2::new(rect.max.x - 15.0, rect.min.y + 15.0);
                if sel_raw > 0.05 {
                    let r = 6.5_f32 * sel_spring.clamp(0.6, 1.15);
                    painter.circle_filled(
                        ind_c,
                        r,
                        Color32::from_rgba_unmultiplied(
                            p.accent.r(),
                            p.accent.g(),
                            p.accent.b(),
                            (255.0 * sel_raw) as u8,
                        ),
                    );
                    let chk = Stroke::new(1.7_f32, p.accent_text);
                    painter.line_segment(
                        [ind_c + Vec2::new(-2.8, 0.2), ind_c + Vec2::new(-0.7, 2.3)],
                        chk,
                    );
                    painter.line_segment(
                        [ind_c + Vec2::new(-0.7, 2.3), ind_c + Vec2::new(3.0, -2.0)],
                        chk,
                    );
                } else {
                    painter.circle_stroke(ind_c, 6.5, Stroke::new(1.3_f32, p.border_strong));
                }

                // Exact format icons matching FORMAT_DEFINITIONS in Python
                let icon_name = match key {
                    "WAV" => "waveform",
                    "MP3" | "M4A" | "OGG" | "AAC" => "music",
                    "FLAC" => "disc",
                    "GIF" => "image",
                    _ => "film",
                };
                let title_pos = rect.min + Vec2::new(12.0, 9.0);
                let icon_col = theme::blend(p.text_muted, p.accent_title, sel_raw);
                paint_icon(painter, icon_name, title_pos + Vec2::new(7.0, 10.0), 15.0, icon_col);
                painter.text(
                    title_pos + Vec2::new(22.0, 0.0),
                    egui::Align2::LEFT_TOP,
                    key,
                    display_font(18.0),
                    if is_sel {
                        p.accent_title
                    } else {
                        p.text_primary
                    },
                );
                if key == "WAV" || key == "AVI" {
                    let badge_bg = if key == "AVI" {
                        Color32::from_rgb(0xC8, 0x37, 0x4A)
                    } else {
                        p.accent
                    };
                    let badge_fg = if key == "AVI" {
                        Color32::WHITE
                    } else {
                        p.accent_text
                    };
                    let badge_rect = egui::Rect::from_min_size(
                        title_pos + Vec2::new(62.0, 3.0),
                        Vec2::new(34.0, 15.0),
                    );
                    painter.rect_filled(badge_rect, CornerRadius::same(3), badge_bg);
                    painter.text(
                        badge_rect.center(),
                        egui::Align2::CENTER_CENTER,
                        "MMD",
                        display_font(9.5),
                        badge_fg,
                    );
                }
                painter.text(
                    rect.min + Vec2::new(12.0, 35.0),
                    egui::Align2::LEFT_TOP,
                    sub,
                    egui::FontId::proportional(11.5),
                    if is_sel {
                        p.text_primary
                    } else {
                        p.text_secondary
                    },
                );
                painter.text(
                    rect.min + Vec2::new(12.0, 52.0),
                    egui::Align2::LEFT_TOP,
                    detail,
                    egui::FontId::proportional(10.5),
                    if is_sel {
                        p.text_secondary
                    } else {
                        p.text_muted
                    },
                );
            }
        });
        ui.add_space(8.0);
    }
}

pub fn render_dashed_dropzone(
    ui: &mut egui::Ui,
    p: &Palette,
    width: f32,
    lang: Lang,
) -> bool {
    let mut clicked_browse = false;
    let h = 166.0;
    let (outer_rect, _) = ui.allocate_exact_size(Vec2::new(width, h), egui::Sense::hover());
    let painter = ui.painter();
    painter.rect_filled(outer_rect, CornerRadius::same(20), p.bg_card);

    let dash = 8.0_f32;
    let gap = 5.0_f32;
    let st = Stroke::new(1.2_f32, p.accent);
    let mut x = outer_rect.min.x + 14.0;
    while x < outer_rect.max.x - 14.0 {
        let x2 = (x + dash).min(outer_rect.max.x - 14.0);
        painter.line_segment(
            [Pos2::new(x, outer_rect.min.y), Pos2::new(x2, outer_rect.min.y)],
            st,
        );
        painter.line_segment(
            [Pos2::new(x, outer_rect.max.y), Pos2::new(x2, outer_rect.max.y)],
            st,
        );
        x += dash + gap;
    }
    let mut y = outer_rect.min.y + 14.0;
    while y < outer_rect.max.y - 14.0 {
        let y2 = (y + dash).min(outer_rect.max.y - 14.0);
        painter.line_segment(
            [Pos2::new(outer_rect.min.x, y), Pos2::new(outer_rect.min.x, y2)],
            st,
        );
        painter.line_segment(
            [Pos2::new(outer_rect.max.x, y), Pos2::new(outer_rect.max.x, y2)],
            st,
        );
        y += dash + gap;
    }

    ui.allocate_new_ui(
        egui::UiBuilder::new().max_rect(outer_rect.shrink(12.0)),
        |ui| {
            ui.vertical_centered(|ui| {
                ui.add_space(4.0);
                let (ir, _) = ui.allocate_exact_size(Vec2::splat(36.0), egui::Sense::hover());
                ui.painter().circle_filled(ir.center(), 18.0, p.accent_soft);
                paint_icon(ui.painter(), "upload", ir.center(), 18.0, p.accent_title);
                ui.add_space(4.0);
                ui.label(
                    RichText::new(tr(lang, "conv.drop_title"))
                        .color(p.text_primary)
                        .strong()
                        .size(13.5),
                );
                ui.label(
                    RichText::new(tr(lang, "conv.drop_sub"))
                        .color(p.text_muted)
                        .size(11.0),
                );
                ui.add_space(4.0);
                ui.horizontal(|ui| {
                    let total_pill_w = 390.0_f32.min(ui.available_width());
                    ui.add_space(((ui.available_width() - total_pill_w) * 0.5).max(0.0));
                    render_badge_pill(ui, p, tr(lang, "conv.pill1"), p.accent);
                    render_badge_pill(ui, p, tr(lang, "conv.pill2"), p.accent);
                    render_badge_pill(ui, p, tr(lang, "conv.pill3"), p.accent);
                });
                ui.add_space(6.0);
                if render_icon_btn(
                    ui,
                    p,
                    "folder",
                    tr(lang, "conv.drop_btn"),
                    Vec2::new(150.0, 32.0),
                    true,
                ) {
                    clicked_browse = true;
                }
            });
        },
    );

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

    let hov_t = ui
        .ctx()
        .animate_bool_with_time(ui.next_auto_id(), resp.hovered() || resp.dragged(), 0.12);
    let painter = ui.painter();
    painter.rect_filled(track_rect, CornerRadius::same(2), p.border);
    painter.rect_filled(active_rect, CornerRadius::same(2), p.accent);
    let radius = 7.0_f32 + 1.0_f32 * hov_t;
    let handle_col = theme::blend(p.accent, p.accent_hover, hov_t);
    painter.circle_filled(Pos2::new(thumb_x, mid_y), radius, handle_col);
    painter.circle_stroke(
        Pos2::new(thumb_x, mid_y),
        radius,
        Stroke::new(2.0_f32, p.bg_card),
    );
    changed
}

pub fn styled_checkbox(
    ui: &mut egui::Ui,
    p: &Palette,
    checked: &mut bool,
    label: &str,
) -> bool {
    let font = egui::FontId::proportional(13.0);
    let galley = ui
        .painter()
        .layout_no_wrap(label.to_string(), font, p.text_primary);
    let box_sz = 17.0_f32;
    let desired = Vec2::new(box_sz + 8.0 + galley.size().x + 4.0, 24.0);
    let (rect, resp) = ui.allocate_exact_size(desired, egui::Sense::click());
    let mut changed = false;
    if resp.clicked() {
        *checked = !*checked;
        changed = true;
    }

    let id = ui.next_auto_id();
    let chk_t = ui.ctx().animate_bool_with_time(id, *checked, 0.14);
    let hov_t = ui
        .ctx()
        .animate_bool_with_time(id.with("h"), resp.hovered(), 0.12);

    let box_rect = egui::Rect::from_center_size(
        Pos2::new(rect.min.x + box_sz * 0.5, rect.center().y),
        Vec2::splat(box_sz),
    );
    let fill = theme::blend(p.bg_input, p.accent, chk_t);
    let border_col = theme::blend(
        theme::blend(p.border_strong, p.accent, hov_t),
        p.accent,
        chk_t,
    );
    let painter = ui.painter();
    painter.rect(
        box_rect,
        CornerRadius::same(4),
        fill,
        Stroke::new(1.5_f32, border_col),
        egui::StrokeKind::Inside,
    );
    if chk_t > 0.1 {
        let c = box_rect.center();
        let ck_col = Color32::from_rgba_unmultiplied(
            p.accent_text.r(),
            p.accent_text.g(),
            p.accent_text.b(),
            (255.0 * chk_t) as u8,
        );
        let st = Stroke::new(2.0_f32, ck_col);
        painter.line_segment([c + Vec2::new(-4.0, 0.3), c + Vec2::new(-1.0, 3.3)], st);
        painter.line_segment([c + Vec2::new(-1.0, 3.3), c + Vec2::new(4.3, -2.8)], st);
    }
    painter.galley(
        Pos2::new(
            box_rect.max.x + 8.0,
            rect.center().y - galley.size().y * 0.5,
        ),
        galley,
        p.text_primary,
    );
    changed
}

/// Custom animated dropdown menu matching Python `QComboBox` + `QAbstractItemView` 1:1.
pub fn styled_dropdown<T: PartialEq + Clone>(
    ui: &mut egui::Ui,
    p: &Palette,
    id_salt: &str,
    current: &mut T,
    options: &[(T, &str)],
    width: f32,
    compact_header: bool,
) -> bool {
    let id = ui.make_persistent_id(("dd", id_salt));
    let open_id = id.with("open");
    let mut is_open = ui
        .ctx()
        .data(|d| d.get_temp::<bool>(open_id).unwrap_or(false));

    let h = 34.0_f32;
    let w = width.max(88.0);
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(w, h), egui::Sense::click());
    let trigger_clicked = resp.clicked();
    if trigger_clicked {
        is_open = !is_open;
    }

    let hov_t = ui
        .ctx()
        .animate_bool_with_time(id.with("h"), resp.hovered(), 0.14);
    let open_t = ui
        .ctx()
        .animate_bool_with_time(id.with("o"), is_open, 0.16);
    let ease = theme::ease_out_cubic(open_t);

    let base_bg = if compact_header { p.bg_card } else { p.bg_input };
    let fill = if compact_header {
        theme::blend(base_bg, p.bg_hover, hov_t.max(open_t * 0.6))
    } else {
        base_bg
    };
    let border_col = if is_open || open_t > 0.1 {
        theme::blend(p.border_strong, p.accent, open_t)
    } else if compact_header {
        theme::blend(p.border, p.accent, hov_t)
    } else {
        theme::blend(p.border_strong, p.text_secondary, hov_t)
    };
    let stroke_w = if is_open { 2.0_f32 } else { 1.0_f32 };
    let radius = if compact_header { 5 } else { 12 };

    let painter = ui.painter();
    painter.rect(
        rect,
        CornerRadius::same(radius),
        fill,
        Stroke::new(stroke_w, border_col),
        egui::StrokeKind::Inside,
    );

    let selected_label = options
        .iter()
        .find(|(v, _)| v == current)
        .map(|(_, l)| *l)
        .unwrap_or("");
    let font = egui::FontId::proportional(if compact_header { 12.5 } else { 13.0 });
    let text_col = p.text_primary;
    let galley = painter.layout_no_wrap(selected_label.to_string(), font.clone(), text_col);
    let clip = egui::Rect::from_min_max(
        Pos2::new(rect.min.x + 12.0, rect.min.y),
        Pos2::new(rect.max.x - 30.0, rect.max.y),
    );
    painter.with_clip_rect(clip).galley(
        Pos2::new(clip.min.x, rect.center().y - galley.size().y * 0.5),
        galley,
        text_col,
    );

    // Right hairline divider + rotating chevron
    let div_x = rect.max.x - 26.0;
    painter.line_segment(
        [Pos2::new(div_x, rect.min.y + 6.0), Pos2::new(div_x, rect.max.y - 6.0)],
        Stroke::new(1.0_f32, p.border_light),
    );
    let chev_c = Pos2::new(rect.max.x - 13.0, rect.center().y);
    let angle = ease * std::f32::consts::PI;
    let rot = |v: Vec2| {
        Vec2::new(
            v.x * angle.cos() - v.y * angle.sin(),
            v.x * angle.sin() + v.y * angle.cos(),
        )
    };
    let cs = Stroke::new(1.5_f32, theme::blend(p.text_secondary, p.accent_title, open_t));
    painter.line_segment([chev_c + rot(Vec2::new(-4.0, -2.0)), chev_c + rot(Vec2::new(0.0, 2.5))], cs);
    painter.line_segment([chev_c + rot(Vec2::new(0.0, 2.5)), chev_c + rot(Vec2::new(4.0, -2.0))], cs);

    let mut changed = false;
    if is_open || open_t > 0.02 {
        let popup_id = id.with("popup");
        let y_off = (1.0 - ease) * -6.0;
        let popup_pos = Pos2::new(rect.min.x, rect.max.y + 4.0 + y_off);
        let alpha = ease.clamp(0.0, 1.0);
        let mut popup_rect = egui::Rect::NOTHING;
        let mut picked = false;

        egui::Area::new(popup_id)
            .order(egui::Order::Foreground)
            .fixed_pos(popup_pos)
            .show(ui.ctx(), |ui| {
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
                    .corner_radius(CornerRadius::same(10))
                    .inner_margin(egui::Margin::same(4))
                    .shadow(egui::Shadow {
                        offset: [0, 6],
                        blur: 16,
                        spread: 0,
                        color: Color32::from_rgba_unmultiplied(0, 0, 0, (90.0 * alpha) as u8),
                    })
                    .show(ui, |ui| {
                        ui.set_min_width((w - 10.0).max(110.0));
                        ui.spacing_mut().item_spacing.y = 2.0;
                        for (idx, (val, label)) in options.iter().enumerate() {
                            let is_sel = val == current;
                            let (ir, iresp) = ui.allocate_exact_size(
                                Vec2::new((w - 10.0).max(110.0), 28.0),
                                egui::Sense::click(),
                            );
                            let ihov = ui.ctx().animate_bool_with_time(
                                popup_id.with(("it", idx)),
                                iresp.hovered(),
                                0.10,
                            );
                            let item_bg = if is_sel {
                                Color32::from_rgba_unmultiplied(
                                    p.accent_soft.r(),
                                    p.accent_soft.g(),
                                    p.accent_soft.b(),
                                    (255.0 * alpha) as u8,
                                )
                            } else if ihov > 0.01 {
                                Color32::from_rgba_unmultiplied(
                                    p.bg_hover.r(),
                                    p.bg_hover.g(),
                                    p.bg_hover.b(),
                                    (255.0 * alpha * ihov) as u8,
                                )
                            } else {
                                Color32::TRANSPARENT
                            };
                            ui.painter().rect_filled(ir, CornerRadius::same(6), item_bg);
                            let item_col = if is_sel {
                                p.accent_title
                            } else {
                                p.text_primary
                            };
                            let item_col_a = Color32::from_rgba_unmultiplied(
                                item_col.r(),
                                item_col.g(),
                                item_col.b(),
                                (255.0 * alpha) as u8,
                            );
                            let ig = ui.painter().layout_no_wrap(
                                (*label).to_string(),
                                font.clone(),
                                item_col_a,
                            );
                            ui.painter().galley(
                                Pos2::new(ir.min.x + 10.0, ir.center().y - ig.size().y * 0.5),
                                ig,
                                item_col_a,
                            );
                            if is_sel {
                                let cc = Pos2::new(ir.max.x - 14.0, ir.center().y);
                                let cst = Stroke::new(1.7_f32, item_col_a);
                                ui.painter().line_segment(
                                    [cc + Vec2::new(-3.2, 0.2), cc + Vec2::new(-0.8, 2.6)],
                                    cst,
                                );
                                ui.painter().line_segment(
                                    [cc + Vec2::new(-0.8, 2.6), cc + Vec2::new(3.5, -2.2)],
                                    cst,
                                );
                            }
                            if iresp.clicked() && is_open {
                                if current != val {
                                    *current = val.clone();
                                    changed = true;
                                }
                                picked = true;
                            }
                        }
                    });
                popup_rect = fr.response.rect;
            });

        if picked {
            is_open = false;
        } else if is_open && !trigger_clicked {
            let esc = ui.input(|i| i.key_pressed(egui::Key::Escape));
            let click_out = ui.input(|i| {
                i.pointer.any_pressed()
                    && i.pointer
                        .interact_pos()
                        .map(|pos| !popup_rect.contains(pos) && !rect.contains(pos))
                        .unwrap_or(false)
            });
            if esc || click_out {
                is_open = false;
            }
        }
    }

    ui.ctx().data_mut(|d| d.insert_temp(open_id, is_open));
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
    let border_w = if is_focused { 2.0_f32 } else { 1.0_f32 };

    let inner = Frame::new()
        .fill(p.bg_input)
        .stroke(Stroke::new(border_w, border_col))
        .corner_radius(CornerRadius::same(12))
        .inner_margin(egui::Margin::symmetric(14, 8))
        .show(ui, |ui| {
            ui.set_min_height(18.0);
            let te_w = (w - 30.0).max(32.0);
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
    let h = if is_collapse { 34.0 } else { 42.0 };
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(w, h), egui::Sense::click());
    let nid = ui.make_persistent_id(("nav_btn", icon_name, label));
    let act_t = ui.ctx().animate_bool_with_time(nid.with("a"), active, 0.16);
    let hov_t = ui
        .ctx()
        .animate_bool_with_time(nid.with("h"), resp.hovered(), 0.14);
    let press_t = ui
        .ctx()
        .animate_bool_with_time(nid.with("p"), resp.is_pointer_button_down_on(), 0.09);

    let bg = if is_collapse {
        if hov_t > 0.01 {
            Color32::from_rgba_unmultiplied(
                p.bg_sidebar_hover.r(),
                p.bg_sidebar_hover.g(),
                p.bg_sidebar_hover.b(),
                (255.0 * hov_t) as u8,
            )
        } else {
            Color32::TRANSPARENT
        }
    } else if active || act_t > 0.01 {
        theme::blend(p.bg_sidebar, p.accent_soft, act_t)
    } else if hov_t > 0.01 {
        theme::blend(p.bg_sidebar, p.bg_sidebar_hover, hov_t)
    } else {
        Color32::TRANSPARENT
    };

    // Matching QPushButton[class="nav_button"]:checked (NO border, solid accent_soft fill!)
    let border = if is_collapse {
        Stroke::new(1.0_f32, theme::blend(p.border, p.border_strong, hov_t))
    } else {
        Stroke::NONE
    };
    let radius = if is_collapse {
        (18.0 - 8.0 * press_t).round() as u8
    } else {
        20
    };

    let painter = ui.painter();
    painter.rect(
        rect,
        CornerRadius::same(radius),
        bg,
        border,
        egui::StrokeKind::Inside,
    );
    let fg = if active || act_t > 0.01 {
        theme::blend(p.text_secondary, p.accent_title, act_t)
    } else {
        theme::blend(p.text_secondary, p.text_primary, hov_t)
    };
    if collapsed {
        paint_icon(painter, icon_name, rect.center(), 17.0, fg);
    } else {
        paint_icon(
            painter,
            icon_name,
            Pos2::new(rect.min.x + 22.0, rect.center().y),
            16.5,
            fg,
        );
        painter.text(
            Pos2::new(rect.min.x + 42.0, rect.center().y),
            egui::Align2::LEFT_CENTER,
            label,
            egui::FontId::proportional(13.5),
            fg,
        );
    }
    resp.clicked()
}
