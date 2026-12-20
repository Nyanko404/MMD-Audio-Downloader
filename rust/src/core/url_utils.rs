use std::path::{Path, PathBuf};

const MIRROR_HOSTS: &[(&str, &str)] = &[
    ("mobile.twitter.com", "x.com"),
    ("www.twitter.com", "x.com"),
    ("twitter.com", "x.com"),
    ("www.vxtwitter.com", "x.com"),
    ("vxtwitter.com", "x.com"),
    ("www.fxtwitter.com", "x.com"),
    ("fxtwitter.com", "x.com"),
    ("fixvx.com", "x.com"),
    ("fixupx.com", "x.com"),
    ("m.facebook.com", "www.facebook.com"),
    ("instagr.am", "www.instagram.com"),
];

/// Trim whitespace and rewrite common social-media share/embed mirror hosts for yt-dlp.
pub fn normalize_media_url(raw: &str) -> String {
    let trimmed = raw.trim();
    if trimmed.is_empty() {
        return String::new();
    }

    if let Some(scheme_pos) = trimmed.find("://") {
        let scheme = &trimmed[..scheme_pos + 3];
        let rest = &trimmed[scheme_pos + 3..];
        let host_end = rest.find(['/', '?', '#']).unwrap_or(rest.len());
        let host_port = &rest[..host_end];
        let suffix = &rest[host_end..];

        let (host, port) = if let Some(colon) = host_port.rfind(':') {
            (&host_port[..colon], &host_port[colon..])
        } else {
            (host_port, "")
        };

        let host_lower = host.to_ascii_lowercase();
        for (from, to) in MIRROR_HOSTS {
            if host_lower == *from {
                return format!("{scheme}{to}{port}{suffix}");
            }
        }
    }

    trimmed.to_string()
}

/// Remove illegal Windows filename characters and truncate to keep paths under MAX_PATH.
pub fn sanitize_filename(name: &str) -> String {
    let cleaned: String = name
        .chars()
        .map(|c| match c {
            '<' | '>' | ':' | '"' | '/' | '\\' | '|' | '?' | '*' => '_',
            c if (c as u32) < 32 => '_',
            c => c,
        })
        .collect();

    let trimmed = cleaned.trim().trim_matches('.').trim();
    let truncated: String = trimmed.chars().take(100).collect();
    if truncated.is_empty() {
        "media".to_string()
    } else {
        truncated
    }
}

/// Return a non-colliding file path in `dir` with `stem` and `ext` (without leading dot).
pub fn unique_output_path(dir: &Path, stem: &str, ext: &str) -> PathBuf {
    let clean_stem = sanitize_filename(stem);
    let clean_ext = ext.trim_start_matches('.');
    let candidate = dir.join(format!("{clean_stem}.{clean_ext}"));
    if !candidate.exists() {
        return candidate;
    }
    for i in 1..=999 {
        let p = dir.join(format!("{clean_stem} ({i}).{clean_ext}"));
        if !p.exists() {
            return p;
        }
    }
    dir.join(format!("{clean_stem}_{}.{}", chrono::Utc::now().timestamp(), clean_ext))
}

/// Parse HH:MM:SS, MM:SS, or raw seconds string into seconds.
pub fn parse_time_to_seconds(input: &str) -> Option<f64> {
    let s = input.trim();
    if s.is_empty() {
        return None;
    }
    let parts: Vec<&str> = s.split(':').collect();
    match parts.len() {
        1 => parts[0].parse::<f64>().ok().filter(|v| *v >= 0.0),
        2 => {
            let m = parts[0].parse::<f64>().ok()?;
            let sec = parts[1].parse::<f64>().ok()?;
            Some(m * 60.0 + sec)
        }
        3 => {
            let h = parts[0].parse::<f64>().ok()?;
            let m = parts[1].parse::<f64>().ok()?;
            let sec = parts[2].parse::<f64>().ok()?;
            Some(h * 3600.0 + m * 60.0 + sec)
        }
        _ => None,
    }
}

pub fn format_time(secs: f64) -> String {
    let total = secs.max(0.0).round() as u64;
    let h = total / 3600;
    let m = (total % 3600) / 60;
    let s = total % 60;
    if h > 0 {
        format!("{h:02}:{m:02}:{s:02}")
    } else {
        format!("{m:02}:{s:02}")
    }
}

pub fn format_bytes(bytes: u64) -> String {
    const KB: f64 = 1024.0;
    const MB: f64 = 1024.0 * 1024.0;
    const GB: f64 = 1024.0 * 1024.0 * 1024.0;
    let b = bytes as f64;
    if b >= GB {
        format!("{:.2} GB", b / GB)
    } else if b >= MB {
        format!("{:.2} MB", b / MB)
    } else if b >= KB {
        format!("{:.1} KB", b / KB)
    } else {
        format!("{bytes} B")
    }
}

/// Translate common yt-dlp/FFmpeg error strings into friendly Traditional Chinese.
pub fn translate_download_error(raw: &str) -> String {
    let lower = raw.to_ascii_lowercase();
    if raw.contains("not a bot") || lower.contains("confirm you") && lower.contains("bot") {
        return "此平台暫時觸發機器人驗證機制，請稍候重試或更新 yt-dlp。".to_string();
    }
    if raw.contains("HTTP Error 429") || lower.contains("too many requests") || lower.contains("rate-limit") {
        return "請求過於頻繁（HTTP 429 限流），請稍候數分鐘後重試。".to_string();
    }
    if lower.contains("login required") || lower.contains("log in") || lower.contains("cookies") {
        return "此平台內容需要登入授權或 Cookies 才能存取，請確認該影片為公開狀態或更新 yt-dlp。".to_string();
    }
    if lower.contains("age-restricted") || lower.contains("nsfw") || lower.contains("inappropriate") {
        return "此內容受年齡或敏感內容限制，無法直接公開擷取。".to_string();
    }
    if lower.contains("private video") {
        return "此影片為私人影片或需要授權存取，無法公開下載。".to_string();
    }
    if lower.contains("video unavailable") || lower.contains("not available") {
        return "此影片已被刪除、設為不公開，或在您所在的地區無法播放。".to_string();
    }
    if raw.contains("HTTP Error 403") || lower.contains("forbidden") {
        return "下載請求被伺服器拒絕 (403 Forbidden)，請嘗試更新 yt-dlp 或稍後重試。".to_string();
    }
    if lower.contains("unsupported url") || lower.contains("is not a valid url") {
        return "無效或不支援的影音網址，請確認網址完整性。".to_string();
    }
    let first_line = raw.lines().find(|l| !l.trim().is_empty()).unwrap_or("未知錯誤");
    format!("下載發生錯誤: {first_line}")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_normalize_media_url() {
        assert_eq!(
            normalize_media_url("  https://vxtwitter.com/user/status/123  "),
            "https://x.com/user/status/123"
        );
        assert_eq!(
            normalize_media_url("https://fxtwitter.com/user/status/456?s=20"),
            "https://x.com/user/status/456?s=20"
        );
        assert_eq!(
            normalize_media_url("https://mobile.twitter.com/u/status/1"),
            "https://x.com/u/status/1"
        );
        assert_eq!(
            normalize_media_url("https://m.facebook.com/watch/?v=999"),
            "https://www.facebook.com/watch/?v=999"
        );
        assert_eq!(
            normalize_media_url("https://instagr.am/reel/abc/"),
            "https://www.instagram.com/reel/abc/"
        );
        assert_eq!(
            normalize_media_url("https://www.tiktok.com/@u/video/123"),
            "https://www.tiktok.com/@u/video/123"
        );
    }

    #[test]
    fn test_sanitize_and_time() {
        assert_eq!(sanitize_filename("a/b:c*d?e\"f<g>h|i"), "a_b_c_d_e_f_g_h_i");
        assert_eq!(sanitize_filename(&"x".repeat(150)).len(), 100);
        assert_eq!(parse_time_to_seconds("02:30"), Some(150.0));
        assert_eq!(parse_time_to_seconds("01:02:03"), Some(3723.0));
        assert_eq!(format_time(150.0), "02:30");
    }

    #[test]
    fn test_translate_download_error() {
        assert!(translate_download_error("HTTP Error 429: Too Many Requests").contains("429"));
        assert!(translate_download_error("Instagram: login required").contains("登入"));
        assert!(translate_download_error("This video is age-restricted").contains("年齡"));
    }
}
