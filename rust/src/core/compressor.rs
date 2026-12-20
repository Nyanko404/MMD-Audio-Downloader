use crate::core::ffmpeg::MediaInfo;

const BASE_CRF: f64 = 23.0;

#[derive(Debug, Clone)]
pub struct CompressionSpec {
    pub container: String,
    pub video_codec: String,
    pub rate_control: String, // "crf", "abr", "cbr", "target_size"
    pub crf: u32,
    pub video_bitrate_kbps: Option<u32>,
    pub target_size_mb: Option<f64>,
    pub resolution: String,
    pub fps: Option<f64>,
    pub audio_codec: String,
    pub audio_bitrate_kbps: u32,
    pub two_pass: bool,
    pub max_height_only: bool,
    pub max_fps_only: bool,
}

impl Default for CompressionSpec {
    fn default() -> Self {
        Self {
            container: "MP4".to_string(),
            video_codec: "hevc".to_string(),
            rate_control: "crf".to_string(),
            crf: 25,
            video_bitrate_kbps: None,
            target_size_mb: None,
            resolution: "original".to_string(),
            fps: None,
            audio_codec: "aac".to_string(),
            audio_bitrate_kbps: 192,
            two_pass: false,
            max_height_only: false,
            max_fps_only: false,
        }
    }
}

#[allow(dead_code)]
#[derive(Debug, Clone)]
pub struct SizeEstimate {
    pub original_bytes: u64,
    pub estimated_bytes: u64,
    pub saved_bytes: i64,
    pub saved_pct: f64,
    pub estimated_video_kbps: f64,
    pub estimated_audio_kbps: f64,
}

fn codec_efficiency(codec: &str) -> f64 {
    match codec.to_ascii_lowercase().as_str() {
        "hevc" => 0.65,
        "av1" => 0.50,
        "vp9" => 0.70,
        _ => 1.0,
    }
}

pub fn build_spec_from_slider(pct: u32, preset_id: Option<&str>, has_video: bool) -> CompressionSpec {
    let pct = pct.clamp(10, 90);
    if !has_video {
        let abr = if pct <= 25 {
            256
        } else if pct <= 50 {
            192
        } else if pct <= 75 {
            128
        } else {
            96
        };
        return CompressionSpec {
            container: "M4A".to_string(),
            video_codec: "h264".to_string(),
            rate_control: "abr".to_string(),
            crf: 23,
            audio_codec: "aac".to_string(),
            audio_bitrate_kbps: abr,
            ..Default::default()
        };
    }

    match preset_id {
        Some("light") => {
            return CompressionSpec {
                container: "MP4".to_string(),
                video_codec: "h264".to_string(),
                rate_control: "crf".to_string(),
                crf: 21,
                audio_bitrate_kbps: 256,
                ..Default::default()
            };
        }
        Some("social") => {
            return CompressionSpec {
                container: "MP4".to_string(),
                video_codec: "hevc".to_string(),
                rate_control: "crf".to_string(),
                crf: 25,
                audio_bitrate_kbps: 192,
                ..Default::default()
            };
        }
        Some("extreme") => {
            return CompressionSpec {
                container: "MP4".to_string(),
                video_codec: "hevc".to_string(),
                rate_control: "crf".to_string(),
                crf: 29,
                resolution: "1080".to_string(),
                fps: Some(30.0),
                audio_bitrate_kbps: 128,
                max_height_only: true,
                max_fps_only: true,
                ..Default::default()
            };
        }
        _ => {}
    }

    let (crf, vcodec, abr, res, fps) = if pct <= 25 {
        (
            (18.0 + (pct as f64 - 10.0) * (3.0 / 15.0)).round() as u32,
            "h264",
            256,
            "original",
            None,
        )
    } else if pct <= 50 {
        (
            (21.0 + (pct as f64 - 25.0) * (4.0 / 25.0)).round() as u32,
            if pct >= 40 { "hevc" } else { "h264" },
            192,
            "original",
            None,
        )
    } else if pct <= 80 {
        (
            (25.0 + (pct as f64 - 50.0) * (4.0 / 30.0)).round() as u32,
            "hevc",
            if pct >= 70 { 128 } else { 192 },
            if pct >= 75 { "1080" } else { "original" },
            if pct >= 75 { Some(30.0) } else { None },
        )
    } else {
        (
            (29.0 + (pct as f64 - 80.0) * (4.0 / 10.0)).round() as u32,
            "hevc",
            128,
            if pct >= 88 { "720" } else { "1080" },
            Some(30.0),
        )
    };

    CompressionSpec {
        container: "MP4".to_string(),
        video_codec: vcodec.to_string(),
        rate_control: "crf".to_string(),
        crf: crf.clamp(0, 51),
        resolution: res.to_string(),
        fps,
        audio_codec: "aac".to_string(),
        audio_bitrate_kbps: abr,
        max_height_only: res != "original",
        max_fps_only: fps.is_some(),
        ..Default::default()
    }
}

pub fn calculate_target_size_bitrates(
    target_size_mb: f64,
    duration_secs: f64,
    has_video: bool,
    has_audio: bool,
    preferred_audio_kbps: u32,
) -> (u32, u32) {
    if duration_secs <= 0.0 || target_size_mb <= 0.0 {
        return (
            if has_video { 1000 } else { 0 },
            if has_audio { preferred_audio_kbps } else { 0 },
        );
    }

    let target_bytes = target_size_mb * 1024.0 * 1024.0;
    // Windows displays MiB (1024^2) as "MB", while FFmpeg -b:v {n}k uses 1000 bits/s.
    let total_kbps = (target_bytes * 8.0 * 0.975) / (duration_secs * 1000.0);
    if !has_video {
        return (0, (total_kbps.round() as u32).clamp(32, 320));
    }
    if !has_audio {
        return ((total_kbps.round() as u32).max(100), 0);
    }

    // Reserve at least 75% of total budget for video when target size is tight
    let mut a_kbps = preferred_audio_kbps;
    let max_audio_budget = total_kbps * 0.25;
    if (a_kbps as f64) > max_audio_budget {
        a_kbps = [128u32, 96, 64, 32]
            .into_iter()
            .find(|&b| (b as f64) <= max_audio_budget)
            .unwrap_or(32);
    }

    let v_kbps = (total_kbps - a_kbps as f64).round().max(100.0) as u32;
    (v_kbps, a_kbps)
}

pub fn estimate_output_size(info: &MediaInfo, spec: &CompressionSpec) -> SizeEstimate {
    let orig_bytes = info.size_bytes;
    let duration = info.duration.max(0.0);
    if duration <= 0.0 || orig_bytes == 0 {
        return SizeEstimate {
            original_bytes: orig_bytes,
            estimated_bytes: orig_bytes,
            saved_bytes: 0,
            saved_pct: 0.0,
            estimated_video_kbps: 0.0,
            estimated_audio_kbps: 0.0,
        };
    }

    let total_kbps = (info.bit_rate as f64 / 1000.0).max(
        ((orig_bytes as f64 * 8.0) / duration / 1000.0).max(64.0),
    );
    let orig_a_kbps = if info.has_audio {
        let ab = info.audio_bit_rate as f64 / 1000.0;
        if ab > 0.0 { ab } else { 192.0 }
    } else {
        0.0
    };
    let orig_v_kbps = if info.has_video {
        let vb = info.video_bit_rate as f64 / 1000.0;
        if vb > 0.0 { vb } else { (total_kbps - orig_a_kbps).max(100.0) }
    } else {
        0.0
    };

    if !info.has_video {
        let est_a = if spec.rate_control == "target_size" {
            if let Some(mb) = spec.target_size_mb {
                calculate_target_size_bitrates(mb, duration, false, true, spec.audio_bitrate_kbps).1 as f64
            } else {
                spec.audio_bitrate_kbps as f64
            }
        } else if spec.audio_codec == "copy" {
            orig_a_kbps
        } else {
            spec.audio_bitrate_kbps as f64
        };
        let est_bytes = (((est_a * 1000.0 * duration) / 8.0) / 0.975).max(1024.0) as u64;
        let saved = orig_bytes as i64 - est_bytes as i64;
        return SizeEstimate {
            original_bytes: orig_bytes,
            estimated_bytes: est_bytes,
            saved_bytes: saved,
            saved_pct: (saved as f64 / orig_bytes as f64) * 100.0,
            estimated_video_kbps: 0.0,
            estimated_audio_kbps: est_a,
        };
    }

    let mut est_a = if !info.has_audio {
        0.0
    } else if spec.audio_codec == "copy" {
        orig_a_kbps
    } else {
        spec.audio_bitrate_kbps as f64
    };

    let est_v = if spec.rate_control == "target_size" {
        if let Some(mb) = spec.target_size_mb {
            let (v, a) = calculate_target_size_bitrates(mb, duration, true, info.has_audio, spec.audio_bitrate_kbps);
            est_a = a as f64;
            v as f64
        } else {
            orig_v_kbps
        }
    } else if (spec.rate_control == "abr" || spec.rate_control == "cbr") && spec.video_bitrate_kbps.unwrap_or(0) > 0 {
        spec.video_bitrate_kbps.unwrap() as f64
    } else {
        let orig_h = if info.height > 0 { info.height as f64 } else { 1080.0 };
        let orig_fps = if info.fps > 0.0 { info.fps } else { 30.0 };
        let res_ratio = if spec.resolution != "original" {
            if let Ok(th) = spec.resolution.parse::<f64>() {
                if spec.max_height_only && orig_h <= th { 1.0 } else { (th / orig_h).powi(2).min(1.0) }
            } else { 1.0 }
        } else { 1.0 };
        let fps_ratio = if let Some(tf) = spec.fps {
            if spec.max_fps_only && orig_fps <= tf { 1.0 } else { (tf / orig_fps).min(1.0) }
        } else { 1.0 };
        let crf_factor = 2.0_f64.powf((BASE_CRF - spec.crf as f64) / 6.0);
        (orig_v_kbps * res_ratio * fps_ratio * codec_efficiency(&spec.video_codec) * crf_factor).max(50.0)
    };

    let est_bytes = ((((est_v + est_a) * 1000.0 * duration) / 8.0) / 0.975).max(1024.0) as u64;
    let saved = orig_bytes as i64 - est_bytes as i64;
    SizeEstimate {
        original_bytes: orig_bytes,
        estimated_bytes: est_bytes,
        saved_bytes: saved,
        saved_pct: (saved as f64 / orig_bytes as f64) * 100.0,
        estimated_video_kbps: est_v,
        estimated_audio_kbps: est_a,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_target_size_bitrate_calculation() {
        let (v, a) = calculate_target_size_bitrates(25.0, 120.0, true, true, 128);
        assert!(v > 1000 && a == 128);
        let (v2, a2) = calculate_target_size_bitrates(5.0, 180.0, false, true, 128);
        assert_eq!(v2, 0);
        assert!((32..=320).contains(&a2));
    }

    #[test]
    fn test_slider_presets() {
        let light = build_spec_from_slider(25, Some("light"), true);
        let extreme = build_spec_from_slider(80, Some("extreme"), true);
        assert_eq!(light.crf, 21);
        assert_eq!(extreme.crf, 29);
        assert_eq!(extreme.resolution, "1080");
    }
}
