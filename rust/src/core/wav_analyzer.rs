use std::fs::File;
use std::io::{Read, Seek, SeekFrom};
use std::path::Path;

#[allow(dead_code)]
#[derive(Debug, Clone)]
pub struct WavVerificationResult {
    pub is_valid: bool,
    pub format_tag: u16,
    pub sample_rate: u32,
    pub channels: u16,
    pub bits_per_sample: u16,
    pub duration_secs: f64,
    pub message: String,
}

fn read_u16_le(bytes: &[u8]) -> u16 {
    u16::from_le_bytes([bytes[0], bytes[1]])
}

fn read_u32_le(bytes: &[u8]) -> u32 {
    u32::from_le_bytes([bytes[0], bytes[1], bytes[2], bytes[3]])
}

/// Pure-Rust RIFF/WAVE binary header parser and MMD compatibility verifier (no ffprobe needed).
pub fn verify_mmd_wav_pure_rust(path: &Path) -> Result<WavVerificationResult, String> {
    let mut f = File::open(path).map_err(|e| format!("無法開啟 WAV 檔案: {e}"))?;
    let mut header = [0u8; 12];
    f.read_exact(&mut header)
        .map_err(|_| "檔案過小，非標準 RIFF/WAVE 格式".to_string())?;

    if &header[0..4] != b"RIFF" || &header[8..12] != b"WAVE" {
        return Err("非標準 RIFF/WAVE 容器標頭".to_string());
    }

    let mut fmt_found = false;
    let mut data_size: u64 = 0;
    let mut format_tag: u16 = 0;
    let mut channels: u16 = 0;
    let mut sample_rate: u32 = 0;
    let mut byte_rate: u32 = 0;
    let mut bits_per_sample: u16 = 0;

    let mut chunk_hdr = [0u8; 8];
    while f.read_exact(&mut chunk_hdr).is_ok() {
        let id = &chunk_hdr[0..4];
        let size = read_u32_le(&chunk_hdr[4..8]) as u64;
        if id == b"fmt " && size >= 16 {
            let mut fmt_buf = [0u8; 16];
            f.read_exact(&mut fmt_buf)
                .map_err(|_| "讀取 WAV fmt 區塊失敗".to_string())?;
            format_tag = read_u16_le(&fmt_buf[0..2]);
            channels = read_u16_le(&fmt_buf[2..4]);
            sample_rate = read_u32_le(&fmt_buf[4..8]);
            byte_rate = read_u32_le(&fmt_buf[8..12]);
            bits_per_sample = read_u16_le(&fmt_buf[14..16]);
            fmt_found = true;
            let remaining = (size - 16) as i64 + (size % 2) as i64;
            if remaining > 0 {
                let _ = f.seek(SeekFrom::Current(remaining));
            }
        } else if id == b"data" {
            data_size = size;
            break;
        } else {
            let skip = size as i64 + (size % 2) as i64;
            if f.seek(SeekFrom::Current(skip)).is_err() {
                break;
            }
        }
    }

    if !fmt_found {
        return Err("缺少 WAV fmt 區塊".to_string());
    }

    let duration_secs = if byte_rate > 0 {
        data_size as f64 / byte_rate as f64
    } else {
        0.0
    };

    let mut issues = Vec::new();
    if format_tag != 1 {
        issues.push(format!("非 PCM 格式 (tag={format_tag})"));
    }
    if bits_per_sample != 16 {
        issues.push(format!("位元深度 {bits_per_sample}-bit（MMD 建議 16-bit）"));
    }
    if sample_rate != 44100 && sample_rate != 48000 {
        issues.push(format!("取樣率 {sample_rate} Hz（MMD 建議 44100/48000 Hz）"));
    }
    if channels != 1 && channels != 2 {
        issues.push(format!("聲道數 {channels}（MMD 僅支援 1 或 2 聲道）"));
    }

    let is_valid = issues.is_empty();
    let message = if is_valid {
        format!(
            "MMD 驗證通過：PCM {bits_per_sample}-bit · {sample_rate} Hz · {}ch · {:.1}s",
            channels, duration_secs
        )
    } else {
        format!("MMD 驗證警告：{}", issues.join("；"))
    };

    Ok(WavVerificationResult {
        is_valid,
        format_tag,
        sample_rate,
        channels,
        bits_per_sample,
        duration_secs,
        message,
    })
}

/// Pure-Rust 16-bit PCM WAV peak extractor for interactive waveform visualization.
pub fn extract_wav_peaks_pure_rust(path: &Path, num_bars: usize) -> Vec<f32> {
    if num_bars == 0 {
        return Vec::new();
    }
    let Ok(mut f) = File::open(path) else {
        return Vec::new();
    };
    let mut header = [0u8; 12];
    if f.read_exact(&mut header).is_err() || &header[0..4] != b"RIFF" || &header[8..12] != b"WAVE" {
        return Vec::new();
    }

    let mut bits_per_sample: u16 = 16;
    let mut data_offset: Option<u64> = None;
    let mut data_size: u64 = 0;

    let mut chunk_hdr = [0u8; 8];
    while f.read_exact(&mut chunk_hdr).is_ok() {
        let id = &chunk_hdr[0..4];
        let size = read_u32_le(&chunk_hdr[4..8]) as u64;
        if id == b"fmt " && size >= 16 {
            let mut fmt_buf = [0u8; 16];
            if f.read_exact(&mut fmt_buf).is_err() {
                return Vec::new();
            }
            bits_per_sample = read_u16_le(&fmt_buf[14..16]);
            let remaining = (size - 16) as i64 + (size % 2) as i64;
            if remaining > 0 {
                let _ = f.seek(SeekFrom::Current(remaining));
            }
        } else if id == b"data" {
            data_offset = f.stream_position().ok();
            data_size = size;
            break;
        } else {
            let skip = size as i64 + (size % 2) as i64;
            if f.seek(SeekFrom::Current(skip)).is_err() {
                break;
            }
        }
    }

    let (Some(offset), true) = (data_offset, bits_per_sample == 16 && data_size >= 2) else {
        return Vec::new();
    };

    if f.seek(SeekFrom::Start(offset)).is_err() {
        return Vec::new();
    }

    let total_samples = (data_size / 2) as usize;
    let step = (total_samples / num_bars).max(1);
    let mut peaks = Vec::with_capacity(num_bars);
    let mut buf = vec![0u8; (step * 2).min(65536)];

    for _ in 0..num_bars {
        let mut remaining_bytes = step * 2;
        let mut max_amp: f32 = 0.0;
        while remaining_bytes > 0 {
            let to_read = remaining_bytes.min(buf.len());
            match f.read(&mut buf[..to_read]) {
                Ok(0) => break,
                Ok(n) => {
                    for pair in buf[..n].chunks_exact(2) {
                        let sample = i16::from_le_bytes([pair[0], pair[1]]) as f32 / 32768.0;
                        let a = sample.abs();
                        if a > max_amp {
                            max_amp = a;
                        }
                    }
                    remaining_bytes -= n;
                }
                Err(_) => break,
            }
        }
        peaks.push(max_amp.clamp(0.0, 1.0));
    }

    peaks
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Write;

    fn write_synthetic_wav(path: &Path, sample_rate: u32, channels: u16, num_frames: usize) {
        let bits: u16 = 16;
        let block_align = channels * (bits / 8);
        let byte_rate = sample_rate * block_align as u32;
        let data_size = (num_frames * block_align as usize) as u32;
        let riff_size = 36 + data_size;

        let mut f = File::create(path).unwrap();
        f.write_all(b"RIFF").unwrap();
        f.write_all(&riff_size.to_le_bytes()).unwrap();
        f.write_all(b"WAVE").unwrap();
        f.write_all(b"fmt ").unwrap();
        f.write_all(&16u32.to_le_bytes()).unwrap();
        f.write_all(&1u16.to_le_bytes()).unwrap(); // PCM
        f.write_all(&channels.to_le_bytes()).unwrap();
        f.write_all(&sample_rate.to_le_bytes()).unwrap();
        f.write_all(&byte_rate.to_le_bytes()).unwrap();
        f.write_all(&block_align.to_le_bytes()).unwrap();
        f.write_all(&bits.to_le_bytes()).unwrap();
        f.write_all(b"data").unwrap();
        f.write_all(&data_size.to_le_bytes()).unwrap();
        for i in 0..num_frames {
            let v = ((i as f32 * 0.05).sin() * 16000.0) as i16;
            for _ in 0..channels {
                f.write_all(&v.to_le_bytes()).unwrap();
            }
        }
    }

    #[test]
    fn test_pure_rust_wav_verify_and_peaks() {
        let tmp = std::env::temp_dir().join("mmd_rust_test_verify.wav");
        write_synthetic_wav(&tmp, 44100, 2, 4410);
        let res = verify_mmd_wav_pure_rust(&tmp).unwrap();
        assert!(res.is_valid);
        assert_eq!(res.sample_rate, 44100);
        assert_eq!(res.channels, 2);
        assert_eq!(res.bits_per_sample, 16);
        assert!((res.duration_secs - 0.1).abs() < 0.01);

        let peaks = extract_wav_peaks_pure_rust(&tmp, 24);
        assert_eq!(peaks.len(), 24);
        assert!(peaks.iter().any(|p| *p > 0.2));
        let _ = std::fs::remove_file(&tmp);
    }
}
