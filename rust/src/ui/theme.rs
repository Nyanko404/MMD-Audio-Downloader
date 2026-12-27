use crate::core::config::detect_windows_system_dark;
use eframe::egui::{self, Color32, CornerRadius, FontData, FontDefinitions, FontFamily, FontId, Stroke, Vec2, Visuals};
use std::fs;
use std::path::Path;

pub const ACCENT_PRESETS: [(&str, &str); 5] = [
    ("緋紅玫瑰 (預設)", "#AF485B"),
    ("櫻霧粉紅", "#E17B93"),
    ("青綠 (初音綠)", "#00B89C"),
    ("典雅靛藍", "#3B7DD8"),
    ("暮光紫藤", "#7E57C2"),
];

#[derive(Debug, Clone, Copy)]
pub struct Palette {
    pub bg_window: Color32,
    pub bg_header: Color32,
    pub bg_sidebar: Color32,
    pub bg_sidebar_hover: Color32,
    pub bg_card: Color32,
    pub bg_card_alt: Color32,
    pub bg_hover: Color32,
    pub bg_input: Color32,
    pub border: Color32,
    pub border_strong: Color32,
    pub border_light: Color32,
    pub text_primary: Color32,
    pub text_secondary: Color32,
    pub text_muted: Color32,
    pub accent: Color32,
    pub accent_title: Color32,
    pub accent_soft: Color32,
    pub accent_hover: Color32,
    #[allow(dead_code)]
    pub accent_pressed: Color32,
    pub accent_text: Color32,
    pub cta_bg: Color32,
    pub cta_hover: Color32,
    pub cta_pressed: Color32,
    pub cta_text: Color32,
    pub success: Color32,
    pub warning: Color32,
    pub danger: Color32,
}

pub fn ease_out_cubic(t: f32) -> f32 {
    let t = t.clamp(0.0, 1.0);
    1.0 - (1.0 - t).powi(3)
}

/// Matches Qt `QEasingCurve::OutBack` (overshoot e.g. 0.45 for sidebar, 0.55 for views/cards).
pub fn ease_out_back(t: f32, overshoot: f32) -> f32 {
    let t = t.clamp(0.0, 1.0);
    let s = overshoot;
    let u = t - 1.0;
    1.0 + u * u * ((s + 1.0) * u + s)
}

pub fn parse_hex_color(hex: &str) -> Color32 {
    let h = hex.trim().trim_start_matches('#');
    if h.len() == 6 {
        if let (Ok(r), Ok(g), Ok(b)) = (
            u8::from_str_radix(&h[0..2], 16),
            u8::from_str_radix(&h[2..4], 16),
            u8::from_str_radix(&h[4..6], 16),
        ) {
            return Color32::from_rgb(r, g, b);
        }
    }
    Color32::from_rgb(0xAF, 0x48, 0x5B)
}

pub fn blend(a: Color32, b: Color32, t: f32) -> Color32 {
    let t = t.clamp(0.0, 1.0);
    let mix = |x: u8, y: u8| ((x as f32) * (1.0 - t) + (y as f32) * t).round() as u8;
    Color32::from_rgb(mix(a.r(), b.r()), mix(a.g(), b.g()), mix(a.b(), b.b()))
}

pub fn resolve_is_dark(theme_mode: &str) -> bool {
    match theme_mode {
        "light" => false,
        "system" => detect_windows_system_dark(),
        _ => true,
    }
}

pub fn palette(dark: bool, accent_hex: &str) -> Palette {
    let accent = parse_hex_color(accent_hex);
    let is_default_rose = accent == Color32::from_rgb(0xAF, 0x48, 0x5B);
    let lum = (0.299 * accent.r() as f32 + 0.587 * accent.g() as f32 + 0.114 * accent.b() as f32) / 255.0;
    let accent_text = if lum > 0.58 {
        Color32::from_rgb(0x18, 0x17, 0x16)
    } else {
        Color32::from_rgb(0xF5, 0xF1, 0xEC)
    };

    if dark {
        let accent_title = if is_default_rose {
            Color32::from_rgb(0xE1, 0xA8, 0xB4)
        } else {
            blend(accent, Color32::from_rgb(0xF5, 0xF1, 0xEC), 0.35)
        };
        let accent_soft = if is_default_rose {
            Color32::from_rgb(0x36, 0x22, 0x27)
        } else {
            blend(Color32::from_rgb(0x23, 0x21, 0x20), accent, 0.20)
        };
        let accent_hover = if is_default_rose {
            Color32::from_rgb(0xC4, 0x59, 0x6D)
        } else {
            blend(accent, Color32::WHITE, 0.10)
        };
        let accent_pressed = if is_default_rose {
            Color32::from_rgb(0x94, 0x3A, 0x4B)
        } else {
            blend(accent, Color32::BLACK, 0.15)
        };
        Palette {
            bg_window: Color32::from_rgb(0x18, 0x17, 0x16),
            bg_header: Color32::from_rgb(0x1D, 0x1B, 0x1A),
            bg_sidebar: Color32::from_rgb(0x1E, 0x1C, 0x1B),
            bg_sidebar_hover: Color32::from_rgb(0x2B, 0x28, 0x26),
            bg_card: Color32::from_rgb(0x23, 0x21, 0x20),
            bg_card_alt: Color32::from_rgb(0x2C, 0x29, 0x27),
            bg_hover: Color32::from_rgb(0x35, 0x31, 0x2F),
            bg_input: Color32::from_rgb(0x16, 0x15, 0x14),
            border: Color32::from_rgb(0x3A, 0x36, 0x33),
            border_strong: Color32::from_rgb(0x4E, 0x48, 0x44),
            border_light: Color32::from_rgb(0x2C, 0x29, 0x27),
            text_primary: Color32::from_rgb(0xF5, 0xF1, 0xEC),
            text_secondary: Color32::from_rgb(0xC4, 0xBC, 0xB4),
            text_muted: Color32::from_rgb(0x8E, 0x86, 0x7F),
            accent,
            accent_title,
            accent_soft,
            accent_hover,
            accent_pressed,
            accent_text,
            cta_bg: accent,
            cta_hover: accent_hover,
            cta_pressed: accent_pressed,
            cta_text: accent_text,
            success: Color32::from_rgb(0x52, 0xC7, 0x88),
            warning: Color32::from_rgb(0xE8, 0xA8, 0x49),
            danger: Color32::from_rgb(0xF0, 0x6A, 0x78),
        }
    } else {
        let accent_soft = if is_default_rose {
            Color32::from_rgb(0xEA, 0xD4, 0xD8)
        } else {
            blend(Color32::from_rgb(0xF5, 0xF1, 0xEC), accent, 0.14)
        };
        let accent_title = if is_default_rose {
            accent
        } else {
            blend(accent, Color32::BLACK, 0.20)
        };
        let accent_hover = if is_default_rose {
            Color32::from_rgb(0x96, 0x3A, 0x4B)
        } else {
            blend(accent, Color32::BLACK, 0.12)
        };
        let accent_pressed = if is_default_rose {
            Color32::from_rgb(0x7F, 0x30, 0x3F)
        } else {
            blend(accent, Color32::BLACK, 0.22)
        };
        let (cta_bg, cta_hover, cta_pressed, cta_text) = if is_default_rose {
            (
                Color32::from_rgb(0x26, 0x25, 0x24),
                Color32::from_rgb(0xAF, 0x48, 0x5B),
                Color32::from_rgb(0x94, 0x3A, 0x4B),
                Color32::from_rgb(0xF5, 0xF1, 0xEC),
            )
        } else {
            (accent, accent_hover, accent_pressed, accent_text)
        };
        Palette {
            bg_window: Color32::from_rgb(0xF5, 0xF1, 0xEC),
            bg_header: Color32::from_rgb(0xF5, 0xF1, 0xEC),
            bg_sidebar: Color32::from_rgb(0xEA, 0xE5, 0xDE),
            bg_sidebar_hover: Color32::from_rgb(0xE2, 0xDB, 0xD2),
            bg_card: Color32::from_rgb(0xFA, 0xF8, 0xF5),
            bg_card_alt: Color32::from_rgb(0xEF, 0xEA, 0xE3),
            bg_hover: Color32::from_rgb(0xEA, 0xDF, 0xD9),
            bg_input: Color32::from_rgb(0xFF, 0xFF, 0xFF),
            border: Color32::from_rgb(0xD4, 0xCD, 0xC5),
            border_strong: Color32::from_rgb(0xC6, 0xBD, 0xB2),
            border_light: Color32::from_rgb(0xE6, 0xE0, 0xD8),
            text_primary: Color32::from_rgb(0x26, 0x25, 0x24),
            text_secondary: Color32::from_rgb(0x65, 0x5F, 0x59),
            text_muted: Color32::from_rgb(0x8C, 0x85, 0x7D),
            accent,
            accent_title,
            accent_soft,
            accent_hover,
            accent_pressed,
            accent_text,
            cta_bg,
            cta_hover,
            cta_pressed,
            cta_text,
            success: Color32::from_rgb(0x2D, 0x7A, 0x54),
            warning: Color32::from_rgb(0xB5, 0x6A, 0x00),
            danger: Color32::from_rgb(0xB9, 0x38, 0x48),
        }
    }
}

pub fn display_font(size: f32) -> FontId {
    FontId::new(size, FontFamily::Name("display".into()))
}

pub fn load_cjk_fonts(ctx: &egui::Context) {
    let mut fonts = FontDefinitions::default();
    let mut loaded_names: Vec<String> = Vec::new();

    // Load ordered multi-script fallback groups so CJK, Japanese, Korean (Hangul),
    // European/Cyrillic/Greek/Vietnamese, Thai/Arabic/Hebrew, Symbols & Emoji all render cleanly.
    let font_groups: &[&[&str]] = &[
        // Primary Traditional/Simplified Chinese
        &[r"C:\Windows\Fonts\msjh.ttc", r"C:\Windows\Fonts\msyh.ttc"],
        // Japanese Kana & Kanji
        &[r"C:\Windows\Fonts\YuGothM.ttc", r"C:\Windows\Fonts\meiryo.ttc"],
        // Korean Hangul
        &[r"C:\Windows\Fonts\malgun.ttf"],
        // Latin Extended / Cyrillic / Greek / Vietnamese
        &[r"C:\Windows\Fonts\segoeui.ttf"],
        // Arabic / Hebrew / Thai
        &[r"C:\Windows\Fonts\tahoma.ttf"],
        &[r"C:\Windows\Fonts\leelawui.ttf"],
        // Unicode Symbols & Emoji
        &[r"C:\Windows\Fonts\seguisym.ttf"],
        &[r"C:\Windows\Fonts\seguiemj.ttf"],
    ];

    for group in font_groups {
        for p in *group {
            if Path::new(p).is_file() {
                if let Ok(bytes) = fs::read(p) {
                    let name = Path::new(p)
                        .file_stem()
                        .and_then(|s| s.to_str())
                        .unwrap_or("sysfont")
                        .to_string();
                    if !loaded_names.contains(&name) {
                        fonts
                            .font_data
                            .insert(name.clone(), FontData::from_owned(bytes).into());
                        loaded_names.push(name);
                    }
                    break;
                }
            }
        }
    }

    // Prepend multi-script chain in priority order to Proportional (keeping egui defaults as tail)
    let prop = fonts.families.entry(FontFamily::Proportional).or_default();
    for (idx, name) in loaded_names.iter().enumerate() {
        prop.insert(idx, name.clone());
    }
    let mono = fonts.families.entry(FontFamily::Monospace).or_default();
    for name in &loaded_names {
        mono.push(name.clone());
    }

    // Load bundled Barlow Condensed display font (matching original Python editorial UI)
    let mut barlow_candidates = vec![
        "assets/fonts/BarlowCondensed-Bold.ttf".to_string(),
        "../assets/fonts/BarlowCondensed-Bold.ttf".to_string(),
        "../assets/fonts/BarlowCondensed-SemiBold.ttf".to_string(),
    ];
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            barlow_candidates.push(
                dir.join("../../../assets/fonts/BarlowCondensed-Bold.ttf")
                    .to_string_lossy()
                    .to_string(),
            );
            barlow_candidates.push(
                dir.join("assets/fonts/BarlowCondensed-Bold.ttf")
                    .to_string_lossy()
                    .to_string(),
            );
        }
    }

    let mut display_chain = Vec::new();
    for bp in barlow_candidates {
        if Path::new(&bp).is_file() {
            if let Ok(bytes) = fs::read(&bp) {
                fonts
                    .font_data
                    .insert("barlow".to_string(), FontData::from_owned(bytes).into());
                display_chain.push("barlow".to_string());
                break;
            }
        }
    }
    for name in &loaded_names {
        display_chain.push(name.clone());
    }
    fonts
        .families
        .insert(FontFamily::Name("display".into()), display_chain);

    ctx.set_fonts(fonts);
}

pub fn apply_visuals(ctx: &egui::Context, p: &Palette, dark: bool) {
    let mut v = if dark { Visuals::dark() } else { Visuals::light() };
    v.panel_fill = p.bg_window;
    v.window_fill = p.bg_card;
    v.extreme_bg_color = p.bg_input;
    v.faint_bg_color = p.bg_sidebar;
    v.selection.bg_fill = p.accent_soft;
    v.selection.stroke = Stroke::new(1.0_f32, p.accent);
    v.widgets.noninteractive.bg_fill = p.bg_card;
    v.widgets.noninteractive.fg_stroke = Stroke::new(1.0_f32, p.text_primary);
    v.widgets.noninteractive.bg_stroke = Stroke::new(1.0_f32, p.border);
    v.widgets.inactive.bg_fill = p.bg_input;
    v.widgets.inactive.weak_bg_fill = p.bg_card;
    v.widgets.inactive.bg_stroke = Stroke::new(1.0_f32, p.border_strong);
    v.widgets.inactive.fg_stroke = Stroke::new(1.0_f32, p.text_primary);
    v.widgets.inactive.corner_radius = CornerRadius::same(10);
    v.widgets.hovered.bg_fill = p.bg_card;
    v.widgets.hovered.weak_bg_fill = p.accent_soft;
    v.widgets.hovered.bg_stroke = Stroke::new(1.0_f32, p.accent);
    v.widgets.hovered.corner_radius = CornerRadius::same(10);
    v.widgets.active.bg_fill = p.accent;
    v.widgets.active.fg_stroke = Stroke::new(1.0_f32, Color32::WHITE);
    v.widgets.active.corner_radius = CornerRadius::same(10);
    ctx.set_visuals(v);

    let mut style = (*ctx.style()).clone();
    style.spacing.item_spacing = Vec2::new(8.0, 8.0);
    style.spacing.button_padding = Vec2::new(12.0, 6.0);
    style.spacing.interact_size.y = 30.0;
    ctx.set_style(style);
}

/// Compute smooth egui zoom factor without feedback oscillation.
pub fn resolve_zoom_factor(pref: &str, ctx: &egui::Context) -> Option<f32> {
    if pref != "auto" {
        if let Ok(v) = pref.parse::<f32>() {
            return Some(v.clamp(0.85, 2.0));
        }
    }
    let width = ctx.input(|i| i.viewport().monitor_size.map(|s| s.x))?;
    let ppp = ctx.pixels_per_point();
    let native = ctx.native_pixels_per_point().unwrap_or(1.0);
    let phys_w = width * ppp;
    let zoom = if phys_w >= 3400.0 && native < 1.5 {
        1.5
    } else if phys_w >= 2400.0 && native < 1.2 {
        1.15
    } else {
        1.0
    };
    Some(zoom)
}
