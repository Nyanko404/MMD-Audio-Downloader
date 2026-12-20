use flate2::write::DeflateEncoder;
use flate2::Compression;
use std::env;
use std::fs::{self, File};
use std::io::{self, Seek, SeekFrom, Write};
use std::path::Path;

const BUNDLE_MAGIC: &[u8; 8] = b"MMDBIN01";

fn main() -> Result<(), String> {
    let args: Vec<String> = env::args().collect();
    if args.len() < 4 {
        return Err(
            "Usage: pack_bundle <input_exe> <output_exe> <name1=path1> [<name2=path2> ...]"
                .to_string(),
        );
    }

    let input_exe = Path::new(&args[1]);
    let output_exe = Path::new(&args[2]);
    let entries: Vec<(&str, &str)> = args[3..]
        .iter()
        .map(|s| {
            s.split_once('=')
                .ok_or_else(|| format!("Invalid entry (expected name=path): {s}"))
        })
        .collect::<Result<_, _>>()?;

    if let Some(parent) = output_exe.parent() {
        fs::create_dir_all(parent).map_err(|e| format!("create output dir failed: {e}"))?;
    }
    fs::copy(input_exe, output_exe).map_err(|e| format!("copy stub exe failed: {e}"))?;

    let mut out = fs::OpenOptions::new()
        .read(true)
        .write(true)
        .open(output_exe)
        .map_err(|e| format!("open output exe failed: {e}"))?;
    let archive_start = out
        .seek(SeekFrom::End(0))
        .map_err(|e| format!("seek end failed: {e}"))?;

    for (name, src_path) in &entries {
        let mut src = File::open(src_path)
            .map_err(|e| format!("open {src_path} failed: {e}"))?;
        let orig_len = src
            .metadata()
            .map_err(|e| format!("stat {src_path} failed: {e}"))?
            .len();

        let name_bytes = name.as_bytes();
        out.write_all(&(name_bytes.len() as u32).to_le_bytes())
            .map_err(|e| e.to_string())?;
        out.write_all(name_bytes).map_err(|e| e.to_string())?;
        out.write_all(&orig_len.to_le_bytes())
            .map_err(|e| e.to_string())?;

        // Reserve space for compressed length, patch after streaming compression
        let comp_len_pos = out.stream_position().map_err(|e| e.to_string())?;
        out.write_all(&0u64.to_le_bytes())
            .map_err(|e| e.to_string())?;

        let data_start = out.stream_position().map_err(|e| e.to_string())?;
        let level = if name.eq_ignore_ascii_case("yt-dlp.exe") {
            Compression::none()
        } else {
            Compression::fast()
        };
        let mut encoder = DeflateEncoder::new(&mut out, level);
        io::copy(&mut src, &mut encoder).map_err(|e| format!("compress {name} failed: {e}"))?;
        encoder.finish().map_err(|e| format!("finish {name} failed: {e}"))?;
        let data_end = out.stream_position().map_err(|e| e.to_string())?;
        let comp_len = data_end - data_start;

        out.seek(SeekFrom::Start(comp_len_pos))
            .map_err(|e| e.to_string())?;
        out.write_all(&comp_len.to_le_bytes())
            .map_err(|e| e.to_string())?;
        out.seek(SeekFrom::Start(data_end))
            .map_err(|e| e.to_string())?;

        println!(
            "Packed {name}: {:.2} MB -> {:.2} MB",
            orig_len as f64 / 1_048_576.0,
            comp_len as f64 / 1_048_576.0
        );
    }

    out.write_all(&(entries.len() as u32).to_le_bytes())
        .map_err(|e| e.to_string())?;
    out.write_all(&archive_start.to_le_bytes())
        .map_err(|e| e.to_string())?;
    out.write_all(BUNDLE_MAGIC).map_err(|e| e.to_string())?;
    out.flush().map_err(|e| e.to_string())?;

    let final_size = out.metadata().map_err(|e| e.to_string())?.len();
    println!(
        "Done! Bundled exe: {} ({:.2} MB / {} bytes)",
        output_exe.display(),
        final_size as f64 / 1_048_576.0,
        final_size
    );
    Ok(())
}
