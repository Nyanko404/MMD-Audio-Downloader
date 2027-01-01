use eframe::egui::{self, Color32, CornerRadius, Painter, Pos2, Rect, Stroke, Vec2};

/// Pure-Rust crisp vector icon renderer (zero missing-glyph tofu boxes).
pub fn paint_icon(painter: &Painter, name: &str, center: Pos2, size: f32, color: Color32) {
    let r = size * 0.42;
    let s = Stroke::new((size * 0.11).max(1.25_f32), color);

    match name {
        "waveform" => {
            let heights = [0.35_f32, 0.72, 1.0, 0.58, 0.85, 0.42];
            let step = (r * 2.0) / (heights.len() - 1) as f32;
            for (i, h) in heights.iter().enumerate() {
                let x = center.x - r + i as f32 * step;
                let dy = r * h;
                painter.line_segment([Pos2::new(x, center.y - dy), Pos2::new(x, center.y + dy)], s);
            }
        }
        "download" => {
            painter.line_segment([Pos2::new(center.x, center.y - r), Pos2::new(center.x, center.y + r * 0.45)], s);
            painter.line_segment([Pos2::new(center.x - r * 0.55, center.y - r * 0.05), Pos2::new(center.x, center.y + r * 0.5)], s);
            painter.line_segment([Pos2::new(center.x + r * 0.55, center.y - r * 0.05), Pos2::new(center.x, center.y + r * 0.5)], s);
            painter.line_segment([Pos2::new(center.x - r * 0.85, center.y + r * 0.9), Pos2::new(center.x + r * 0.85, center.y + r * 0.9)], s);
        }
        "upload" => {
            painter.line_segment([Pos2::new(center.x, center.y + r * 0.45), Pos2::new(center.x, center.y - r * 0.75)], s);
            painter.line_segment([Pos2::new(center.x - r * 0.5, center.y - r * 0.2), Pos2::new(center.x, center.y - r * 0.75)], s);
            painter.line_segment([Pos2::new(center.x + r * 0.5, center.y - r * 0.2), Pos2::new(center.x, center.y - r * 0.75)], s);
            painter.line_segment([Pos2::new(center.x - r * 0.85, center.y + r * 0.85), Pos2::new(center.x + r * 0.85, center.y + r * 0.85)], s);
        }
        "convert" => {
            let y1 = center.y - r * 0.42;
            let y2 = center.y + r * 0.42;
            painter.line_segment([Pos2::new(center.x - r * 0.85, y1), Pos2::new(center.x + r * 0.85, y1)], s);
            painter.line_segment([Pos2::new(center.x + r * 0.45, y1 - r * 0.35), Pos2::new(center.x + r * 0.85, y1)], s);
            painter.line_segment([Pos2::new(center.x - r * 0.85, y2), Pos2::new(center.x + r * 0.85, y2)], s);
            painter.line_segment([Pos2::new(center.x - r * 0.45, y2 + r * 0.35), Pos2::new(center.x - r * 0.85, y2)], s);
        }
        "compress" => {
            painter.line_segment([Pos2::new(center.x - r * 0.9, center.y - r * 0.9), Pos2::new(center.x - r * 0.2, center.y - r * 0.2)], s);
            painter.line_segment([Pos2::new(center.x - r * 0.65, center.y - r * 0.2), Pos2::new(center.x - r * 0.2, center.y - r * 0.2)], s);
            painter.line_segment([Pos2::new(center.x - r * 0.2, center.y - r * 0.65), Pos2::new(center.x - r * 0.2, center.y - r * 0.2)], s);
            painter.line_segment([Pos2::new(center.x + r * 0.9, center.y + r * 0.9), Pos2::new(center.x + r * 0.2, center.y + r * 0.2)], s);
            painter.line_segment([Pos2::new(center.x + r * 0.65, center.y + r * 0.2), Pos2::new(center.x + r * 0.2, center.y + r * 0.2)], s);
            painter.line_segment([Pos2::new(center.x + r * 0.2, center.y + r * 0.65), Pos2::new(center.x + r * 0.2, center.y + r * 0.2)], s);
        }
        "tasks" => {
            for dy in [-r * 0.58, 0.0, r * 0.58] {
                painter.circle_filled(Pos2::new(center.x - r * 0.72, center.y + dy), (size * 0.075).max(1.2), color);
                painter.line_segment([Pos2::new(center.x - r * 0.28, center.y + dy), Pos2::new(center.x + r * 0.9, center.y + dy)], s);
            }
        }
        "settings" => {
            painter.circle_stroke(center, r * 0.48, s);
            for i in 0..6 {
                let a = (i as f32) * std::f32::consts::TAU / 6.0;
                painter.line_segment(
                    [
                        Pos2::new(center.x + a.cos() * r * 0.62, center.y + a.sin() * r * 0.62),
                        Pos2::new(center.x + a.cos() * r * 0.98, center.y + a.sin() * r * 0.98),
                    ],
                    s,
                );
            }
        }
        "collapse" => {
            let rect = Rect::from_center_size(center, Vec2::new(r * 1.8, r * 1.5));
            painter.rect_stroke(rect, CornerRadius::same(2), s, egui::StrokeKind::Inside);
            painter.line_segment([Pos2::new(rect.min.x + r * 0.6, rect.min.y), Pos2::new(rect.min.x + r * 0.6, rect.max.y)], s);
        }
        "link" => {
            let r1 = Rect::from_center_size(center + Vec2::new(-r * 0.28, r * 0.2), Vec2::new(r * 1.05, r * 0.62));
            let r2 = Rect::from_center_size(center + Vec2::new(r * 0.28, -r * 0.2), Vec2::new(r * 1.05, r * 0.62));
            painter.rect_stroke(r1, CornerRadius::same(4), s, egui::StrokeKind::Inside);
            painter.rect_stroke(r2, CornerRadius::same(4), s, egui::StrokeKind::Inside);
        }
        "sliders" => {
            for (dy, tx) in [(-r * 0.55, -0.25_f32), (0.0, 0.35), (r * 0.55, -0.1)] {
                painter.line_segment([Pos2::new(center.x - r * 0.85, center.y + dy), Pos2::new(center.x + r * 0.85, center.y + dy)], s);
                painter.circle_filled(Pos2::new(center.x + r * tx, center.y + dy), (size * 0.13).max(2.0), color);
            }
        }
        "gauge" => {
            painter.circle_stroke(center + Vec2::new(0.0, r * 0.1), r * 0.82, s);
            painter.line_segment([center + Vec2::new(0.0, r * 0.15), Pos2::new(center.x + r * 0.45, center.y - r * 0.35)], s);
        }
        "folder" => {
            let body = Rect::from_min_max(
                Pos2::new(center.x - r * 0.9, center.y - r * 0.4),
                Pos2::new(center.x + r * 0.9, center.y + r * 0.72),
            );
            painter.rect_stroke(body, CornerRadius::same(2), s, egui::StrokeKind::Inside);
            painter.line_segment([Pos2::new(center.x - r * 0.9, center.y - r * 0.4), Pos2::new(center.x - r * 0.7, center.y - r * 0.72)], s);
            painter.line_segment([Pos2::new(center.x - r * 0.7, center.y - r * 0.72), Pos2::new(center.x - r * 0.15, center.y - r * 0.72)], s);
            painter.line_segment([Pos2::new(center.x - r * 0.15, center.y - r * 0.72), Pos2::new(center.x + r * 0.05, center.y - r * 0.4)], s);
        }
        "palette" => {
            painter.circle_stroke(center, r * 0.85, s);
            for (dx, dy) in [(-0.35_f32, -0.25_f32), (0.3, -0.28), (-0.28, 0.32), (0.32, 0.25)] {
                painter.circle_filled(center + Vec2::new(dx * r, dy * r), (size * 0.09).max(1.5), color);
            }
        }
        "info" => {
            painter.circle_stroke(center, r * 0.85, s);
            painter.circle_filled(center + Vec2::new(0.0, -r * 0.38), (size * 0.08).max(1.2), color);
            painter.line_segment([center + Vec2::new(0.0, -r * 0.05), center + Vec2::new(0.0, r * 0.48)], s);
        }
        "check" => {
            painter.line_segment([Pos2::new(center.x - r * 0.7, center.y + r * 0.05), Pos2::new(center.x - r * 0.15, center.y + r * 0.6)], s);
            painter.line_segment([Pos2::new(center.x - r * 0.15, center.y + r * 0.6), Pos2::new(center.x + r * 0.75, center.y - r * 0.55)], s);
        }
        "trash" => {
            let body = Rect::from_min_max(
                Pos2::new(center.x - r * 0.58, center.y - r * 0.35),
                Pos2::new(center.x + r * 0.58, center.y + r * 0.8),
            );
            painter.rect_stroke(body, CornerRadius::same(1), s, egui::StrokeKind::Inside);
            painter.line_segment([Pos2::new(center.x - r * 0.82, center.y - r * 0.35), Pos2::new(center.x + r * 0.82, center.y - r * 0.35)], s);
            painter.line_segment([Pos2::new(center.x - r * 0.3, center.y - r * 0.68), Pos2::new(center.x + r * 0.3, center.y - r * 0.68)], s);
        }
        "refresh" => {
            painter.circle_stroke(center, r * 0.72, s);
            painter.line_segment([Pos2::new(center.x + r * 0.3, center.y - r * 0.75), Pos2::new(center.x + r * 0.75, center.y - r * 0.25)], s);
        }
        "sun" => {
            painter.circle_stroke(center, r * 0.46, s);
            for i in 0..8 {
                let a = (i as f32) * std::f32::consts::TAU / 8.0;
                painter.line_segment(
                    [
                        Pos2::new(center.x + a.cos() * r * 0.72, center.y + a.sin() * r * 0.72),
                        Pos2::new(center.x + a.cos() * r * 1.0, center.y + a.sin() * r * 1.0),
                    ],
                    s,
                );
            }
        }
        "moon" => {
            painter.circle_stroke(center, r * 0.72, s);
        }
        "play" => {
            let pts = vec![
                Pos2::new(center.x - r * 0.55, center.y - r * 0.72),
                Pos2::new(center.x + r * 0.78, center.y),
                Pos2::new(center.x - r * 0.55, center.y + r * 0.72),
            ];
            painter.add(egui::Shape::convex_polygon(pts, color, Stroke::NONE));
        }
        "pause" => {
            let w = r * 0.36;
            painter.rect_filled(Rect::from_center_size(Pos2::new(center.x - r * 0.42, center.y), Vec2::new(w, r * 1.45)), CornerRadius::same(1), color);
            painter.rect_filled(Rect::from_center_size(Pos2::new(center.x + r * 0.42, center.y), Vec2::new(w, r * 1.45)), CornerRadius::same(1), color);
        }
        "stop" => {
            painter.rect_filled(Rect::from_center_size(center, Vec2::splat(r * 1.25)), CornerRadius::same(2), color);
        }
        "volume" => {
            let pts = vec![
                Pos2::new(center.x - r * 0.85, center.y - r * 0.3),
                Pos2::new(center.x - r * 0.42, center.y - r * 0.3),
                Pos2::new(center.x + r * 0.05, center.y - r * 0.72),
                Pos2::new(center.x + r * 0.05, center.y + r * 0.72),
                Pos2::new(center.x - r * 0.42, center.y + r * 0.3),
                Pos2::new(center.x - r * 0.85, center.y + r * 0.3),
            ];
            painter.add(egui::Shape::convex_polygon(pts, color, Stroke::NONE));
            painter.line_segment([Pos2::new(center.x + r * 0.42, center.y - r * 0.32), Pos2::new(center.x + r * 0.42, center.y + r * 0.32)], s);
            painter.line_segment([Pos2::new(center.x + r * 0.78, center.y - r * 0.56), Pos2::new(center.x + r * 0.78, center.y + r * 0.56)], s);
        }
        "clipboard" => {
            let body = Rect::from_min_max(
                Pos2::new(center.x - r * 0.68, center.y - r * 0.58),
                Pos2::new(center.x + r * 0.68, center.y + r * 0.85),
            );
            painter.rect_stroke(body, CornerRadius::same(2), s, egui::StrokeKind::Inside);
            let clip = Rect::from_center_size(
                Pos2::new(center.x, center.y - r * 0.62),
                Vec2::new(r * 0.72, r * 0.34),
            );
            painter.rect_stroke(clip, CornerRadius::same(2), s, egui::StrokeKind::Inside);
        }
        "export" => {
            let tray = Rect::from_min_max(
                Pos2::new(center.x - r * 0.78, center.y - r * 0.05),
                Pos2::new(center.x + r * 0.78, center.y + r * 0.82),
            );
            painter.line_segment([tray.left_top(), tray.left_bottom()], s);
            painter.line_segment([tray.left_bottom(), tray.right_bottom()], s);
            painter.line_segment([tray.right_bottom(), tray.right_top()], s);
            painter.line_segment([Pos2::new(center.x, center.y + r * 0.35), Pos2::new(center.x, center.y - r * 0.78)], s);
            painter.line_segment([Pos2::new(center.x - r * 0.42, center.y - r * 0.35), Pos2::new(center.x, center.y - r * 0.78)], s);
            painter.line_segment([Pos2::new(center.x + r * 0.42, center.y - r * 0.35), Pos2::new(center.x, center.y - r * 0.78)], s);
        }
        "search" => {
            let c = center + Vec2::new(-r * 0.14, -r * 0.14);
            painter.circle_stroke(c, r * 0.56, s);
            painter.line_segment([c + Vec2::new(r * 0.4, r * 0.4), center + Vec2::new(r * 0.85, r * 0.85)], s);
        }
        "list" => {
            for dy in [-r * 0.55, 0.0, r * 0.55] {
                painter.circle_filled(Pos2::new(center.x - r * 0.68, center.y + dy), (size * 0.08).max(1.3), color);
                painter.line_segment([Pos2::new(center.x - r * 0.28, center.y + dy), Pos2::new(center.x + r * 0.82, center.y + dy)], s);
            }
        }
        "globe" => {
            painter.circle_stroke(center, r * 0.85, s);
            painter.line_segment([Pos2::new(center.x - r * 0.82, center.y), Pos2::new(center.x + r * 0.82, center.y)], s);
            let rx = r * 0.42;
            let ry = r * 0.84;
            let pts_l: Vec<Pos2> = (0..=10)
                .map(|i| {
                    let a = -std::f32::consts::FRAC_PI_2 + (i as f32 / 10.0) * std::f32::consts::PI;
                    Pos2::new(center.x - a.cos() * rx, center.y + a.sin() * ry)
                })
                .collect();
            let pts_r: Vec<Pos2> = (0..=10)
                .map(|i| {
                    let a = -std::f32::consts::FRAC_PI_2 + (i as f32 / 10.0) * std::f32::consts::PI;
                    Pos2::new(center.x + a.cos() * rx, center.y + a.sin() * ry)
                })
                .collect();
            painter.add(egui::Shape::line(pts_l, s));
            painter.add(egui::Shape::line(pts_r, s));
        }
        "music" => {
            painter.circle_filled(Pos2::new(center.x - r * 0.35, center.y + r * 0.55), r * 0.28, color);
            painter.circle_filled(Pos2::new(center.x + r * 0.48, center.y + r * 0.38), r * 0.28, color);
            painter.line_segment([Pos2::new(center.x - r * 0.12, center.y + r * 0.5), Pos2::new(center.x - r * 0.12, center.y - r * 0.65)], s);
            painter.line_segment([Pos2::new(center.x + r * 0.71, center.y + r * 0.34), Pos2::new(center.x + r * 0.71, center.y - r * 0.82)], s);
            painter.line_segment([Pos2::new(center.x - r * 0.12, center.y - r * 0.65), Pos2::new(center.x + r * 0.71, center.y - r * 0.82)], s);
        }
        "film" => {
            let body = Rect::from_center_size(center, Vec2::new(r * 1.72, r * 1.38));
            painter.rect_stroke(body, CornerRadius::same(2), s, egui::StrokeKind::Inside);
            painter.line_segment([Pos2::new(body.min.x + r * 0.44, body.min.y), Pos2::new(body.min.x + r * 0.44, body.max.y)], s);
            painter.line_segment([Pos2::new(body.max.x - r * 0.44, body.min.y), Pos2::new(body.max.x - r * 0.44, body.max.y)], s);
            painter.line_segment([Pos2::new(body.min.x, center.y), Pos2::new(body.max.x, center.y)], s);
        }
        "disc" => {
            painter.circle_stroke(center, r * 0.86, s);
            painter.circle_stroke(center, r * 0.28, s);
        }
        "image" => {
            let body = Rect::from_center_size(center, Vec2::new(r * 1.72, r * 1.42));
            painter.rect_stroke(body, CornerRadius::same(2), s, egui::StrokeKind::Inside);
            painter.circle_filled(Pos2::new(body.min.x + r * 0.48, body.min.y + r * 0.44), r * 0.14, color);
            let m1 = Pos2::new(body.min.x + r * 0.2, body.max.y - r * 0.2);
            let m2 = Pos2::new(center.x - r * 0.08, center.y + r * 0.06);
            let m3 = Pos2::new(center.x + r * 0.18, center.y + r * 0.28);
            let m4 = Pos2::new(center.x + r * 0.48, center.y - r * 0.05);
            let m5 = Pos2::new(body.max.x - r * 0.16, body.max.y - r * 0.2);
            painter.add(egui::Shape::line(vec![m1, m2, m3, m4, m5], s));
        }
        "monitor" => {
            let scr = Rect::from_center_size(center + Vec2::new(0.0, -r * 0.15), Vec2::new(r * 1.65, r * 1.12));
            painter.rect_stroke(scr, CornerRadius::same(2), s, egui::StrokeKind::Inside);
            painter.line_segment([Pos2::new(center.x, scr.max.y), Pos2::new(center.x, center.y + r * 0.8)], s);
            painter.line_segment([Pos2::new(center.x - r * 0.42, center.y + r * 0.8), Pos2::new(center.x + r * 0.42, center.y + r * 0.8)], s);
        }
        "chevron" => {
            painter.line_segment([Pos2::new(center.x - r * 0.55, center.y - r * 0.22), Pos2::new(center.x, center.y + r * 0.34)], s);
            painter.line_segment([Pos2::new(center.x, center.y + r * 0.34), Pos2::new(center.x + r * 0.55, center.y - r * 0.22)], s);
        }
        "close" => {
            let d = r * 0.68;
            painter.line_segment([center + Vec2::new(-d, -d), center + Vec2::new(d, d)], s);
            painter.line_segment([center + Vec2::new(-d, d), center + Vec2::new(d, -d)], s);
        }
        "alert" => {
            painter.circle_stroke(center, r * 0.88, s);
            painter.line_segment([center + Vec2::new(0.0, -r * 0.45), center + Vec2::new(0.0, r * 0.14)], s);
            painter.circle_filled(center + Vec2::new(0.0, r * 0.44), (size * 0.08).max(1.2), color);
        }
        "brand" => {
            painter.circle_filled(center, r * 1.05, color);
            let ear_l = vec![
                Pos2::new(center.x - r * 0.55, center.y - r * 0.1),
                Pos2::new(center.x - r * 0.48, center.y - r * 0.65),
                Pos2::new(center.x - r * 0.1, center.y - r * 0.28),
            ];
            let ear_r = vec![
                Pos2::new(center.x + r * 0.55, center.y - r * 0.1),
                Pos2::new(center.x + r * 0.48, center.y - r * 0.65),
                Pos2::new(center.x + r * 0.1, center.y - r * 0.28),
            ];
            painter.add(egui::Shape::convex_polygon(ear_l, Color32::WHITE, Stroke::NONE));
            painter.add(egui::Shape::convex_polygon(ear_r, Color32::WHITE, Stroke::NONE));
            painter.circle_filled(center + Vec2::new(0.0, r * 0.12), r * 0.46, Color32::WHITE);
        }
        _ => {
            painter.circle_stroke(center, r * 0.6, s);
        }
    }
}
