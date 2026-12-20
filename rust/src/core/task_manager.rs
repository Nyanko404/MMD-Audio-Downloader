use crate::core::compressor::CompressionSpec;
use crate::core::config::config_file_path;
use crate::core::downloader;
use crate::core::ffmpeg::{ConvertOptions, FFmpegEngine, MmdWavOptions};
use crate::core::url_utils::unique_output_path;
use chrono::Local;
use serde::{Deserialize, Serialize};
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::{Arc, Condvar, Mutex};
use std::thread;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum TaskStatus {
    Queued,
    Running,
    Completed,
    Failed,
    Cancelled,
}

#[derive(Debug, Clone)]
pub enum TaskRequest {
    MmdWavLocal {
        input: PathBuf,
        output_dir: PathBuf,
        opts: MmdWavOptions,
    },
    Download {
        url: String,
        output_dir: PathBuf,
        mode: String,
        convert_opts: ConvertOptions,
        mmd_opts: MmdWavOptions,
    },
    Convert {
        input: PathBuf,
        output_dir: PathBuf,
        opts: ConvertOptions,
    },
    Compress {
        input: PathBuf,
        output_dir: PathBuf,
        spec: CompressionSpec,
        use_gpu: bool,
        gpu_backend: String,
    },
}

#[derive(Debug, Clone)]
pub struct TaskItem {
    pub id: u64,
    pub kind: String,
    pub title: String,
    pub source: String,
    pub target_format: String,
    pub status: TaskStatus,
    pub progress: f32,
    pub message: String,
    pub output_file: Option<PathBuf>,
    pub is_mmd_valid: Option<bool>,
    pub created_at: String,
    pub file_size_bytes: u64,
    pub cancel_flag: Arc<AtomicBool>,
    pub request: Option<TaskRequest>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
struct PersistedTask {
    kind: String,
    title: String,
    source: String,
    target_format: String,
    status: TaskStatus,
    message: String,
    output_file: Option<String>,
    is_mmd_valid: Option<bool>,
    created_at: String,
    file_size_bytes: u64,
}

fn history_file_path() -> PathBuf {
    let base = config_file_path();
    base.parent()
        .map(|d| d.join("history.json"))
        .unwrap_or_else(|| PathBuf::from("mmd_rust_history.json"))
}

struct Semaphore {
    active: Mutex<usize>,
    cvar: Condvar,
    max: AtomicUsize,
}

impl Semaphore {
    fn new(max: usize) -> Self {
        Self {
            active: Mutex::new(0),
            cvar: Condvar::new(),
            max: AtomicUsize::new(max.clamp(1, 8)),
        }
    }

    fn set_max(&self, n: usize) {
        self.max.store(n.clamp(1, 8), Ordering::Relaxed);
        self.cvar.notify_all();
    }

    fn acquire(&self, cancel: &Arc<AtomicBool>) -> bool {
        let mut guard = self.active.lock().unwrap();
        while *guard >= self.max.load(Ordering::Relaxed) {
            if cancel.load(Ordering::Relaxed) {
                return false;
            }
            let (g, _) = self
                .cvar
                .wait_timeout(guard, std::time::Duration::from_millis(200))
                .unwrap();
            guard = g;
        }
        if cancel.load(Ordering::Relaxed) {
            return false;
        }
        *guard += 1;
        true
    }

    fn release(&self) {
        let mut guard = self.active.lock().unwrap();
        *guard = guard.saturating_sub(1);
        self.cvar.notify_one();
    }

    fn acquire_guard(self: &Arc<Self>, cancel: &Arc<AtomicBool>) -> Option<SemaphoreGuard> {
        if self.acquire(cancel) {
            Some(SemaphoreGuard { sem: Arc::clone(self) })
        } else {
            None
        }
    }
}

struct SemaphoreGuard {
    sem: Arc<Semaphore>,
}

impl Drop for SemaphoreGuard {
    fn drop(&mut self) {
        self.sem.release();
    }
}

#[derive(Clone)]
pub struct TaskManager {
    tasks: Arc<Mutex<Vec<TaskItem>>>,
    next_id: Arc<Mutex<u64>>,
    semaphore: Arc<Semaphore>,
    latest_mmd_result: Arc<Mutex<Option<(PathBuf, String, bool)>>>,
    pub ffmpeg: FFmpegEngine,
}

impl TaskManager {
    pub fn new(max_workers: usize) -> Self {
        let mut initial = Vec::new();
        let mut next_id: u64 = 1;
        if let Ok(raw) = fs::read_to_string(history_file_path()) {
            if let Ok(saved) = serde_json::from_str::<Vec<PersistedTask>>(&raw) {
                for s in saved.into_iter().take(100) {
                    initial.push(TaskItem {
                        id: next_id,
                        kind: s.kind,
                        title: s.title,
                        source: s.source,
                        target_format: s.target_format,
                        status: if matches!(s.status, TaskStatus::Queued | TaskStatus::Running) {
                            TaskStatus::Cancelled
                        } else {
                            s.status
                        },
                        progress: if s.status == TaskStatus::Completed { 100.0 } else { 0.0 },
                        message: s.message,
                        output_file: s.output_file.map(PathBuf::from),
                        is_mmd_valid: s.is_mmd_valid,
                        created_at: s.created_at,
                        file_size_bytes: s.file_size_bytes,
                        cancel_flag: Arc::new(AtomicBool::new(false)),
                        request: None,
                    });
                    next_id += 1;
                }
            }
        }
        Self {
            tasks: Arc::new(Mutex::new(initial)),
            next_id: Arc::new(Mutex::new(next_id)),
            semaphore: Arc::new(Semaphore::new(max_workers)),
            latest_mmd_result: Arc::new(Mutex::new(None)),
            ffmpeg: FFmpegEngine::new(),
        }
    }

    fn persist_history(tasks: &Arc<Mutex<Vec<TaskItem>>>) {
        let snapshot: Vec<PersistedTask> = tasks
            .lock()
            .map(|list| {
                list.iter()
                    .filter(|t| !matches!(t.status, TaskStatus::Queued | TaskStatus::Running))
                    .take(100)
                    .map(|t| PersistedTask {
                        kind: t.kind.clone(),
                        title: t.title.clone(),
                        source: t.source.clone(),
                        target_format: t.target_format.clone(),
                        status: t.status,
                        message: t.message.clone(),
                        output_file: t.output_file.as_ref().map(|p| p.to_string_lossy().to_string()),
                        is_mmd_valid: t.is_mmd_valid,
                        created_at: t.created_at.clone(),
                        file_size_bytes: t.file_size_bytes,
                    })
                    .collect()
            })
            .unwrap_or_default();

        let path = history_file_path();
        if let Some(parent) = path.parent() {
            let _ = fs::create_dir_all(parent);
        }
        if let Ok(json) = serde_json::to_string_pretty(&snapshot) {
            let _ = fs::write(path, json);
        }
    }

    pub fn export_history_json(&self, path: &Path) -> Result<(), String> {
        let snapshot: Vec<PersistedTask> = self
            .snapshot()
            .into_iter()
            .map(|t| PersistedTask {
                kind: t.kind,
                title: t.title,
                source: t.source,
                target_format: t.target_format,
                status: t.status,
                message: t.message,
                output_file: t.output_file.map(|p| p.to_string_lossy().to_string()),
                is_mmd_valid: t.is_mmd_valid,
                created_at: t.created_at,
                file_size_bytes: t.file_size_bytes,
            })
            .collect();
        let json = serde_json::to_string_pretty(&snapshot).map_err(|e| e.to_string())?;
        fs::write(path, json).map_err(|e| e.to_string())
    }

    pub fn set_max_workers(&self, n: usize) {
        self.semaphore.set_max(n);
    }

    pub fn take_latest_mmd_result(&self) -> Option<(PathBuf, String, bool)> {
        self.latest_mmd_result.lock().ok().and_then(|mut g| g.take())
    }

    pub fn snapshot(&self) -> Vec<TaskItem> {
        self.tasks.lock().map(|v| v.clone()).unwrap_or_default()
    }

    pub fn cancel_task(&self, id: u64) {
        if let Ok(mut list) = self.tasks.lock() {
            if let Some(t) = list.iter_mut().find(|x| x.id == id) {
                t.cancel_flag.store(true, Ordering::Relaxed);
                if matches!(t.status, TaskStatus::Queued | TaskStatus::Running) {
                    t.status = TaskStatus::Cancelled;
                    t.message = "已取消".to_string();
                }
            }
        }
        self.semaphore.cvar.notify_all();
        Self::persist_history(&self.tasks);
    }

    pub fn remove_task(&self, id: u64) {
        if let Ok(mut list) = self.tasks.lock() {
            if let Some(t) = list.iter().find(|x| x.id == id) {
                t.cancel_flag.store(true, Ordering::Relaxed);
            }
            list.retain(|x| x.id != id);
        }
        Self::persist_history(&self.tasks);
    }

    pub fn retry_task(&self, id: u64) {
        let req = self
            .tasks
            .lock()
            .ok()
            .and_then(|list| list.iter().find(|x| x.id == id).and_then(|x| x.request.clone()));
        if let Some(r) = req {
            self.submit_request(r);
        }
    }

    pub fn clear_finished(&self) {
        if let Ok(mut list) = self.tasks.lock() {
            list.retain(|t| matches!(t.status, TaskStatus::Queued | TaskStatus::Running));
        }
        Self::persist_history(&self.tasks);
    }

    fn alloc_task(
        &self,
        kind: &str,
        title: String,
        source: String,
        target_format: String,
        request: TaskRequest,
    ) -> (u64, Arc<AtomicBool>) {
        let id = {
            let mut n = self.next_id.lock().unwrap();
            let cur = *n;
            *n += 1;
            cur
        };
        let cancel = Arc::new(AtomicBool::new(false));
        let item = TaskItem {
            id,
            kind: kind.to_string(),
            title,
            source,
            target_format,
            status: TaskStatus::Queued,
            progress: 0.0,
            message: "排隊等待中...".to_string(),
            output_file: None,
            is_mmd_valid: None,
            created_at: Local::now().format("%Y/%m/%d %H:%M").to_string(),
            file_size_bytes: 0,
            cancel_flag: cancel.clone(),
            request: Some(request),
        };
        self.tasks.lock().unwrap().insert(0, item);
        (id, cancel)
    }

    fn mark_running(tasks: &Arc<Mutex<Vec<TaskItem>>>, id: u64) {
        if let Ok(mut list) = tasks.lock() {
            if let Some(t) = list.iter_mut().find(|x| x.id == id) {
                t.status = TaskStatus::Running;
                t.message = "準備中...".to_string();
            }
        }
    }

    fn update_progress(tasks: &Arc<Mutex<Vec<TaskItem>>>, id: u64, pct: f32, msg: &str) {
        if let Ok(mut list) = tasks.lock() {
            if let Some(t) = list.iter_mut().find(|x| x.id == id) {
                if !t.cancel_flag.load(Ordering::Relaxed) {
                    t.progress = pct.clamp(0.0, 100.0);
                    t.message = msg.to_string();
                }
            }
        }
    }

    fn finish_ok(
        tasks: &Arc<Mutex<Vec<TaskItem>>>,
        latest_mmd: &Arc<Mutex<Option<(PathBuf, String, bool)>>>,
        id: u64,
        out: PathBuf,
        verify: Option<(String, bool)>,
        notify_mmd: bool,
    ) {
        let size = fs::metadata(&out).map(|m| m.len()).unwrap_or(0);
        if notify_mmd {
            if let Ok(mut g) = latest_mmd.lock() {
                let (m, valid) = verify.clone().unwrap_or_else(|| ("MMD 驗證通過".into(), true));
                *g = Some((out.clone(), m, valid));
            }
        }
        if let Ok(mut list) = tasks.lock() {
            if let Some(t) = list.iter_mut().find(|x| x.id == id) {
                t.status = TaskStatus::Completed;
                t.progress = 100.0;
                if t.title.starts_with("http://") || t.title.starts_with("https://") {
                    if let Some(stem) = out.file_stem().and_then(|s| s.to_str()) {
                        if !stem.is_empty() {
                            t.title = stem.to_string();
                        }
                    }
                }
                t.output_file = Some(out);
                t.file_size_bytes = size;
                if let Some((m, valid)) = verify {
                    t.is_mmd_valid = Some(valid);
                    t.message = m;
                } else {
                    t.message = "處理完成".to_string();
                }
            }
        }
        Self::persist_history(tasks);
    }

    fn finish_err(tasks: &Arc<Mutex<Vec<TaskItem>>>, id: u64, err: String) {
        if let Ok(mut list) = tasks.lock() {
            if let Some(t) = list.iter_mut().find(|x| x.id == id) {
                if t.cancel_flag.load(Ordering::Relaxed) {
                    t.status = TaskStatus::Cancelled;
                    t.message = "已取消".to_string();
                } else {
                    t.status = TaskStatus::Failed;
                    t.message = err;
                }
            }
        }
        Self::persist_history(tasks);
    }

    pub fn submit_request(&self, req: TaskRequest) {
        match req {
            TaskRequest::MmdWavLocal { input, output_dir, opts } => {
                self.submit_mmd_wav_local(input, output_dir, opts);
            }
            TaskRequest::Download { url, output_dir, mode, convert_opts, mmd_opts } => {
                self.submit_download(url, output_dir, mode, convert_opts, mmd_opts);
            }
            TaskRequest::Convert { input, output_dir, opts } => {
                self.submit_convert(input, output_dir, opts);
            }
            TaskRequest::Compress { input, output_dir, spec, use_gpu, gpu_backend } => {
                self.submit_compress(input, output_dir, spec, use_gpu, gpu_backend);
            }
        }
    }

    pub fn submit_mmd_wav_local(&self, input: PathBuf, output_dir: PathBuf, opts: MmdWavOptions) {
        let stem = input.file_stem().and_then(|s| s.to_str()).unwrap_or("audio").to_string();
        let src = input.to_string_lossy().to_string();
        let req = TaskRequest::MmdWavLocal {
            input: input.clone(),
            output_dir: output_dir.clone(),
            opts: opts.clone(),
        };
        let (id, cancel) = self.alloc_task("MMD WAV", stem.clone(), src, "WAV".into(), req);
        let tasks = self.tasks.clone();
        let latest_mmd = self.latest_mmd_result.clone();
        let ffmpeg = self.ffmpeg.clone();
        let sem = self.semaphore.clone();
        thread::spawn(move || {
            let _guard = match sem.acquire_guard(&cancel) {
                Some(g) => g,
                None => {
                    Self::finish_err(&tasks, id, "已取消".into());
                    return;
                }
            };
            Self::mark_running(&tasks, id);
            let out = unique_output_path(&output_dir, &format!("{stem}_MMD"), "wav");
            let res = ffmpeg.convert_to_mmd_wav(&input, &out, &opts, &cancel, &|p, m| {
                Self::update_progress(&tasks, id, p, m);
            });
            drop(_guard);
            match res {
                Ok(v) => Self::finish_ok(&tasks, &latest_mmd, id, out, Some((v.message, v.is_valid)), true),
                Err(e) => Self::finish_err(&tasks, id, e),
            }
        });
    }

    pub fn submit_download(
        &self,
        url: String,
        output_dir: PathBuf,
        mode: String,
        convert_opts: ConvertOptions,
        mmd_opts: MmdWavOptions,
    ) {
        let fmt = if mode == "mmd_wav" {
            "WAV".to_string()
        } else {
            convert_opts.target_format.clone()
        };
        let req = TaskRequest::Download {
            url: url.clone(),
            output_dir: output_dir.clone(),
            mode: mode.clone(),
            convert_opts: convert_opts.clone(),
            mmd_opts: mmd_opts.clone(),
        };
        let (id, cancel) = self.alloc_task(
            if mode == "mmd_wav" { "MMD WAV" } else { "影音下載" },
            url.clone(),
            url.clone(),
            fmt,
            req,
        );
        let tasks = self.tasks.clone();
        let latest_mmd = self.latest_mmd_result.clone();
        let ffmpeg = self.ffmpeg.clone();
        let sem = self.semaphore.clone();
        let is_wav = mode == "mmd_wav";
        thread::spawn(move || {
            let _guard = match sem.acquire_guard(&cancel) {
                Some(g) => g,
                None => {
                    Self::finish_err(&tasks, id, "已取消".into());
                    return;
                }
            };
            Self::mark_running(&tasks, id);
            let res = downloader::download_and_convert(
                &ffmpeg,
                &url,
                &output_dir,
                &mode,
                &convert_opts,
                &mmd_opts,
                &cancel,
                &|p, m| Self::update_progress(&tasks, id, p, m),
            );
            drop(_guard);
            match res {
                Ok((out, verify)) => Self::finish_ok(
                    &tasks,
                    &latest_mmd,
                    id,
                    out,
                    verify.map(|m| (m.clone(), !m.contains("警告"))),
                    is_wav,
                ),
                Err(e) => Self::finish_err(&tasks, id, e),
            }
        });
    }

    pub fn submit_convert(&self, input: PathBuf, output_dir: PathBuf, opts: ConvertOptions) {
        let stem = input.file_stem().and_then(|s| s.to_str()).unwrap_or("media").to_string();
        let src = input.to_string_lossy().to_string();
        let ext = opts.target_format.to_ascii_lowercase();
        let req = TaskRequest::Convert {
            input: input.clone(),
            output_dir: output_dir.clone(),
            opts: opts.clone(),
        };
        let (id, cancel) = self.alloc_task("格式轉換", stem.clone(), src, opts.target_format.clone(), req);
        let tasks = self.tasks.clone();
        let latest_mmd = self.latest_mmd_result.clone();
        let ffmpeg = self.ffmpeg.clone();
        let sem = self.semaphore.clone();
        thread::spawn(move || {
            let _guard = match sem.acquire_guard(&cancel) {
                Some(g) => g,
                None => {
                    Self::finish_err(&tasks, id, "已取消".into());
                    return;
                }
            };
            Self::mark_running(&tasks, id);
            let out = unique_output_path(&output_dir, &stem, &ext);
            let res = ffmpeg.convert_media(&input, &out, &opts, &cancel, &|p, m| {
                Self::update_progress(&tasks, id, p, m);
            });
            drop(_guard);
            match res {
                Ok(p) => Self::finish_ok(&tasks, &latest_mmd, id, p, None, ext == "wav"),
                Err(e) => Self::finish_err(&tasks, id, e),
            }
        });
    }

    pub fn submit_compress(
        &self,
        input: PathBuf,
        output_dir: PathBuf,
        spec: CompressionSpec,
        use_gpu: bool,
        gpu_backend: String,
    ) {
        let stem = input.file_stem().and_then(|s| s.to_str()).unwrap_or("media").to_string();
        let src = input.to_string_lossy().to_string();
        let ext = spec.container.to_ascii_lowercase();
        let req = TaskRequest::Compress {
            input: input.clone(),
            output_dir: output_dir.clone(),
            spec: spec.clone(),
            use_gpu,
            gpu_backend: gpu_backend.clone(),
        };
        let (id, cancel) = self.alloc_task("壓縮檔案", stem.clone(), src, spec.container.clone(), req);
        let tasks = self.tasks.clone();
        let latest_mmd = self.latest_mmd_result.clone();
        let ffmpeg = self.ffmpeg.clone();
        let sem = self.semaphore.clone();
        thread::spawn(move || {
            let _guard = match sem.acquire_guard(&cancel) {
                Some(g) => g,
                None => {
                    Self::finish_err(&tasks, id, "已取消".into());
                    return;
                }
            };
            Self::mark_running(&tasks, id);
            let out = unique_output_path(&output_dir, &format!("{stem}_compressed"), &ext);
            let res = ffmpeg.compress_media(
                &input,
                &out,
                &spec,
                use_gpu,
                &gpu_backend,
                &cancel,
                &|p, m| Self::update_progress(&tasks, id, p, m),
            );
            drop(_guard);
            match res {
                Ok(p) => Self::finish_ok(&tasks, &latest_mmd, id, p, None, false),
                Err(e) => Self::finish_err(&tasks, id, e),
            }
        });
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_semaphore_respects_max() {
        let sem = Semaphore::new(2);
        let c = Arc::new(AtomicBool::new(false));
        assert!(sem.acquire(&c));
        assert!(sem.acquire(&c));
        assert_eq!(*sem.active.lock().unwrap(), 2);
        sem.release();
        assert_eq!(*sem.active.lock().unwrap(), 1);
    }

    #[test]
    fn test_semaphore_guard_releases_on_drop() {
        let sem = Arc::new(Semaphore::new(1));
        let c = Arc::new(AtomicBool::new(false));
        {
            let _g = sem.acquire_guard(&c).expect("should acquire");
            assert_eq!(*sem.active.lock().unwrap(), 1);
        }
        assert_eq!(*sem.active.lock().unwrap(), 0);
    }
}
