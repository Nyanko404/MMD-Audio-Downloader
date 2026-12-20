# MMD Audio Downloader (Rust Edition v2.5.5)

完全獨立的純 Rust 原生桌面重寫版，位於 `rust/` 目錄內，**不會修改任何原 Python 專案檔案**。

## 技術架構
- **GUI 框架**：`eframe` / `egui`（原生 Windows 視窗、硬體加速渲染、高 DPI 縮放、拖曳匯入）
- **多執行緒任務佇列**：`std::thread` + `Arc<Mutex<_>>` + `Arc<AtomicBool>` 取消控制
- **媒體解析與下載**：`yt-dlp`（支援 YouTube、X、Facebook、TikTok、Instagram、Bilibili、Niconico、Twitch、SoundCloud 等平台，8 執行緒分段加速與 10MB 分塊）
- **自動更新 `yt-dlp`**：內建 `ureq` 透過 GitHub Releases API 自動抓取並原子替換最新版 `yt-dlp.exe`（每 24 小時自動檢查 + 設定頁手動更新）
- **媒體轉碼與壓縮**：`ffmpeg` / `ffprobe`（自動偵測並重用上層 `../bin/` 或系統 `PATH`），支援 12 種輸出格式、MMD 16-bit PCM WAV 嚴格驗證、NVENC / QSV / AMF 硬體加速與雙通／單通自動安全降級

## 建置與執行
```powershell
cd "e:\MMD Audio Downloader\rust"

# 執行單元測試
cargo test

# 編譯發行版執行檔
cargo build --release

# 直接執行
cargo run --release
```

編譯完成後的原生執行檔位於：
```
e:\MMD Audio Downloader\rust\target\release\mmd-audio-downloader-rs.exe
```

## 貢獻者 (Contributors)
- **Nyanko404** — 專案作者與架構設計
- **Gemini (Google DeepMind / Antigravity)** — Rust 原生重寫協作開發
