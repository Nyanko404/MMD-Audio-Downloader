#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod core;
mod ui;

use eframe::egui;
use std::sync::Arc;
use ui::app::MmdApp;

fn load_app_icon() -> Option<egui::IconData> {
    let bytes = include_bytes!("../../assets/app_icon.png");
    let img = image::load_from_memory(bytes).ok()?.to_rgba8();
    let (width, height) = img.dimensions();
    Some(egui::IconData {
        rgba: img.into_raw(),
        width,
        height,
    })
}

fn main() -> eframe::Result<()> {
    core::bundled::ensure_bundled_binaries();

    let mut viewport = egui::ViewportBuilder::default()
        .with_title("MMD Audio Downloader — 多功能影音下載與轉換器")
        .with_inner_size([1280.0, 800.0])
        .with_min_inner_size([980.0, 680.0])
        .with_drag_and_drop(true);
    if let Some(icon) = load_app_icon() {
        viewport = viewport.with_icon(Arc::new(icon));
    }

    let options = eframe::NativeOptions {
        viewport,
        ..Default::default()
    };

    eframe::run_native(
        "MMD Audio Downloader (Rust)",
        options,
        Box::new(|cc| Ok(Box::new(MmdApp::new(cc)))),
    )
}
