use crate::core::config::local_data_dir;
use flate2::read::DeflateDecoder;
use std::fs::{self, File};
use std::io::{self, Read, Seek, SeekFrom, Write};
use std::path::Path;

pub const BUNDLE_MAGIC: &[u8; 8] = b"MMDBIN01";
pub const FOOTER_LEN: u64 = 20; // u32 count + u64 offset + 8-byte magic

/// Extract bundled binaries appended as a compressed PE overlay (`MMDBIN01`).
/// No-op for unbundled dev builds or when files are already up-to-date.
pub fn ensure_bundled_binaries() {
    let Ok(exe_path) = std::env::current_exe() else {
        return;
    };
    let dest_dir = local_data_dir().join("bin");
    let _ = extract_bundle_from_file(&exe_path, &dest_dir);
}

pub fn extract_bundle_from_file(archive_path: &Path, dest_dir: &Path) -> io::Result<usize> {
    let mut f = File::open(archive_path)?;
    let total_len = f.metadata()?.len();
    if total_len < FOOTER_LEN {
        return Ok(0);
    }

    f.seek(SeekFrom::End(-(FOOTER_LEN as i64)))?;
    let mut footer = [0u8; 20];
    f.read_exact(&mut footer)?;
    if &footer[12..20] != BUNDLE_MAGIC {
        return Ok(0);
    }

    let entry_count = u32::from_le_bytes([footer[0], footer[1], footer[2], footer[3]]) as usize;
    let start_offset = u64::from_le_bytes([
        footer[4], footer[5], footer[6], footer[7], footer[8], footer[9], footer[10], footer[11],
    ]);
    if start_offset >= total_len - FOOTER_LEN {
        return Ok(0);
    }

    fs::create_dir_all(dest_dir)?;
    f.seek(SeekFrom::Start(start_offset))?;

    let mut extracted = 0usize;
    for _ in 0..entry_count {
        let mut len4 = [0u8; 4];
        if f.read_exact(&mut len4).is_err() {
            break;
        }
        let name_len = u32::from_le_bytes(len4) as usize;
        if name_len == 0 || name_len > 256 {
            break;
        }
        let mut name_buf = vec![0u8; name_len];
        f.read_exact(&mut name_buf)?;
        let name = String::from_utf8(name_buf)
            .map_err(|e| io::Error::new(io::ErrorKind::InvalidData, e))?;

        let mut len8 = [0u8; 8];
        f.read_exact(&mut len8)?;
        let orig_len = u64::from_le_bytes(len8);
        f.read_exact(&mut len8)?;
        let comp_len = u64::from_le_bytes(len8);

        let dest_path = dest_dir.join(&name);
        let is_ytdlp = name.eq_ignore_ascii_case("yt-dlp.exe") || name.eq_ignore_ascii_case("yt-dlp");
        let skip = if is_ytdlp {
            // Preserve user's auto-updated Nightly/Master yt-dlp binary
            dest_path
                .metadata()
                .map(|m| m.is_file() && m.len() > 0)
                .unwrap_or(false)
        } else {
            dest_path
                .metadata()
                .map(|m| m.is_file() && m.len() == orig_len)
                .unwrap_or(false)
        };

        if skip {
            f.seek(SeekFrom::Current(comp_len as i64))?;
            continue;
        }

        let tmp_path = dest_dir.join(format!("{name}.tmp_ext"));
        let res = (|| -> io::Result<()> {
            let limited = (&mut f).take(comp_len);
            let mut decoder = DeflateDecoder::new(limited);
            let mut out = File::create(&tmp_path)?;
            io::copy(&mut decoder, &mut out)?;
            out.flush()?;
            drop(out);
            if dest_path.exists() {
                let _ = fs::remove_file(&dest_path);
            }
            fs::rename(&tmp_path, &dest_path)?;
            Ok(())
        })();

        if res.is_err() {
            let _ = fs::remove_file(&tmp_path);
            return res.map(|_| extracted);
        }
        extracted += 1;
    }

    Ok(extracted)
}

#[cfg(test)]
mod tests {
    use super::*;
    use flate2::write::DeflateEncoder;
    use flate2::Compression;

    #[test]
    fn test_bundle_pack_and_extract_roundtrip() {
        let dir = std::env::temp_dir().join(format!("mmd_bundle_test_{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).unwrap();

        let archive = dir.join("fake.exe");
        let out_dir = dir.join("out");
        let mut f = File::create(&archive).unwrap();
        f.write_all(b"MZ_FAKE_STUB_HEADER").unwrap();
        let start_offset = f.stream_position().unwrap();

        let payload = b"HELLO_BUNDLED_BINARY_PAYLOAD_".repeat(64);
        let mut enc = DeflateEncoder::new(Vec::new(), Compression::fast());
        enc.write_all(&payload).unwrap();
        let compressed = enc.finish().unwrap();

        let name = b"ffmpeg.exe";
        f.write_all(&(name.len() as u32).to_le_bytes()).unwrap();
        f.write_all(name).unwrap();
        f.write_all(&(payload.len() as u64).to_le_bytes()).unwrap();
        f.write_all(&(compressed.len() as u64).to_le_bytes()).unwrap();
        f.write_all(&compressed).unwrap();

        f.write_all(&1u32.to_le_bytes()).unwrap();
        f.write_all(&start_offset.to_le_bytes()).unwrap();
        f.write_all(BUNDLE_MAGIC).unwrap();
        drop(f);

        let n = extract_bundle_from_file(&archive, &out_dir).unwrap();
        assert_eq!(n, 1);
        assert_eq!(fs::read(out_dir.join("ffmpeg.exe")).unwrap(), payload);

        // Second run skips already-extracted matching file
        let n2 = extract_bundle_from_file(&archive, &out_dir).unwrap();
        assert_eq!(n2, 0);

        let _ = fs::remove_dir_all(&dir);
    }
}
