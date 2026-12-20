use rodio::{Decoder, OutputStream, OutputStreamHandle, Sink};
use std::fs::File;
use std::io::BufReader;
use std::path::{Path, PathBuf};
use std::time::{Duration, Instant};

/// Pure-Rust audio preview player powered by rodio with elapsed timer tracking.
pub struct AudioPreviewPlayer {
    _stream: Option<OutputStream>,
    handle: Option<OutputStreamHandle>,
    sink: Option<Sink>,
    current_path: Option<PathBuf>,
    volume: f32,
    duration_secs: f64,
    accumulated: Duration,
    started_at: Option<Instant>,
}

impl AudioPreviewPlayer {
    pub fn new() -> Self {
        let (stream, handle) = match OutputStream::try_default() {
            Ok((s, h)) => (Some(s), Some(h)),
            Err(_) => (None, None),
        };
        Self {
            _stream: stream,
            handle,
            sink: None,
            current_path: None,
            volume: 0.8,
            duration_secs: 0.0,
            accumulated: Duration::ZERO,
            started_at: None,
        }
    }

    pub fn load_file(&mut self, path: &Path, duration_secs: f64) -> Result<(), String> {
        self.stop();
        self.current_path = Some(path.to_path_buf());
        self.duration_secs = duration_secs.max(0.0);
        Ok(())
    }

    pub fn is_loaded(&self) -> bool {
        self.current_path.as_ref().map(|p| p.is_file()).unwrap_or(false)
    }

    pub fn duration_secs(&self) -> f64 {
        self.duration_secs
    }

    pub fn is_playing(&mut self) -> bool {
        let playing = self
            .sink
            .as_ref()
            .map(|s| !s.is_paused() && !s.empty())
            .unwrap_or(false);
        if !playing && self.started_at.is_some() {
            // Playback finished naturally
            if let Some(s) = &self.sink {
                if s.empty() {
                    self.accumulated = Duration::ZERO;
                    self.started_at = None;
                }
            }
        }
        playing
    }

    pub fn elapsed_secs(&self) -> f64 {
        let mut d = self.accumulated;
        if let Some(st) = self.started_at {
            d += st.elapsed();
        }
        let secs = d.as_secs_f64();
        if self.duration_secs > 0.0 {
            secs.min(self.duration_secs)
        } else {
            secs
        }
    }

    pub fn progress_ratio(&self) -> f32 {
        if self.duration_secs <= 0.0 {
            0.0
        } else {
            (self.elapsed_secs() / self.duration_secs).clamp(0.0, 1.0) as f32
        }
    }

    pub fn set_volume(&mut self, vol: f32) {
        self.volume = vol.clamp(0.0, 1.0);
        if let Some(sink) = &self.sink {
            sink.set_volume(self.volume);
        }
    }

    pub fn volume(&self) -> f32 {
        self.volume
    }

    pub fn toggle_play(&mut self) -> Result<(), String> {
        if let Some(sink) = &self.sink {
            if !sink.empty() {
                if sink.is_paused() {
                    sink.play();
                    self.started_at = Some(Instant::now());
                } else {
                    sink.pause();
                    if let Some(st) = self.started_at.take() {
                        self.accumulated += st.elapsed();
                    }
                }
                return Ok(());
            }
        }

        let Some(path) = self.current_path.clone() else {
            return Err("尚未載入音訊檔案".to_string());
        };
        let Some(handle) = &self.handle else {
            return Err("未偵測到音訊輸出裝置".to_string());
        };

        let file = File::open(&path).map_err(|e| format!("無法開啟音訊檔: {e}"))?;
        let source = Decoder::new(BufReader::new(file))
            .map_err(|e| format!("不支援或無法解碼此音訊格式: {e}"))?;
        let sink = Sink::try_new(handle).map_err(|e| format!("建立音訊播放通道失敗: {e}"))?;
        sink.set_volume(self.volume);
        sink.append(source);
        self.sink = Some(sink);
        self.accumulated = Duration::ZERO;
        self.started_at = Some(Instant::now());
        Ok(())
    }

    pub fn stop(&mut self) {
        if let Some(sink) = self.sink.take() {
            sink.stop();
        }
        self.accumulated = Duration::ZERO;
        self.started_at = None;
    }
}
