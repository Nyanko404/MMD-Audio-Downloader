use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum Lang {
    ZhTw,
    ZhCn,
    En,
    Ja,
}

impl Lang {
    pub fn from_code(code: &str) -> Self {
        match code {
            "zh_CN" => Self::ZhCn,
            "en" => Self::En,
            "ja" => Self::Ja,
            _ => Self::ZhTw,
        }
    }

    pub fn code(self) -> &'static str {
        match self {
            Self::ZhTw => "zh_TW",
            Self::ZhCn => "zh_CN",
            Self::En => "en",
            Self::Ja => "ja",
        }
    }

    pub fn label(self) -> &'static str {
        match self {
            Self::ZhTw => "繁體中文",
            Self::ZhCn => "简体中文",
            Self::En => "English",
            Self::Ja => "日本語",
        }
    }

    pub const ALL: [Lang; 4] = [Lang::ZhTw, Lang::ZhCn, Lang::En, Lang::Ja];
}

pub const ALL_FORMAT_KEYS: [&str; 12] = [
    "WAV", "MP3", "MP4", "FLAC", "M4A", "MKV",
    "AVI", "MOV", "WEBM", "GIF", "OGG", "AAC",
];

pub fn format_desc(lang: Lang, fmt: &str) -> (&'static str, &'static str) {
    match (lang, fmt) {
        (Lang::ZhTw, "WAV") => ("MMD 專用音訊", "PCM 16/24-bit · 44.1/48k"),
        (Lang::ZhTw, "MP3") => ("一般音訊格式", "LAME · 128–320 kbps"),
        (Lang::ZhTw, "MP4") => ("通用高畫質影片", "H.264 / HEVC / AV1"),
        (Lang::ZhTw, "FLAC") => ("無損高解析音訊", "Level 0–8 無損壓縮"),
        (Lang::ZhTw, "M4A") => ("蘋果生態相容", "AAC 高音質 · 體積精簡"),
        (Lang::ZhTw, "MKV") => ("多軌高畫質容器", "無損封裝 · 多音軌"),
        (Lang::ZhTw, "AVI") => ("MMD VFW 專用影片", "UtVideo / RGB24 · CFR"),
        (Lang::ZhTw, "MOV") => ("剪輯工作站格式", "H.264 / ProRes 422"),
        (Lang::ZhTw, "WEBM") => ("網頁串流影片", "VP9 / AV1 / Copy"),
        (Lang::ZhTw, "GIF") => ("高畫質動圖", "雙通道調色盤量化"),
        (Lang::ZhTw, "OGG") => ("開源串流音訊", "Opus / Vorbis"),
        (Lang::ZhTw, "AAC") => ("標準 ADTS 音訊", "128–320k / 無損抽取"),

        (Lang::ZhCn, "WAV") => ("MMD 专用音频", "PCM 16/24-bit · 44.1/48k"),
        (Lang::ZhCn, "MP3") => ("通用音频格式", "LAME · 128–320 kbps"),
        (Lang::ZhCn, "MP4") => ("通用高清视频", "H.264 / HEVC / AV1"),
        (Lang::ZhCn, "FLAC") => ("无损高解析音频", "Level 0–8 无损压缩"),
        (Lang::ZhCn, "M4A") => ("苹果生态兼容", "AAC 高音质 · 体积精简"),
        (Lang::ZhCn, "MKV") => ("多轨高清容器", "无损封装 · 多音轨"),
        (Lang::ZhCn, "AVI") => ("MMD VFW 专用视频", "UtVideo / RGB24 · CFR"),
        (Lang::ZhCn, "MOV") => ("剪辑工作站格式", "H.264 / ProRes 422"),
        (Lang::ZhCn, "WEBM") => ("网页流媒体视频", "VP9 / AV1 / Copy"),
        (Lang::ZhCn, "GIF") => ("高清动图", "双通道调色板量化"),
        (Lang::ZhCn, "OGG") => ("开源流媒体音频", "Opus / Vorbis"),
        (Lang::ZhCn, "AAC") => ("标准 ADTS 音频", "128–320k / 无损抽取"),

        (Lang::En, "WAV") => ("MMD Standard Audio", "PCM 16/24-bit · 44.1/48k"),
        (Lang::En, "MP3") => ("Universal Audio", "LAME · 128–320 kbps"),
        (Lang::En, "MP4") => ("Standard HD Video", "H.264 / HEVC / AV1"),
        (Lang::En, "FLAC") => ("Lossless Hi-Res", "Level 0–8 Compression"),
        (Lang::En, "M4A") => ("Apple Compatible", "AAC Audio · Compact"),
        (Lang::En, "MKV") => ("Multi-Track Video", "Lossless Remux · Multi"),
        (Lang::En, "AVI") => ("MMD VFW Video", "UtVideo / RGB24 · CFR"),
        (Lang::En, "MOV") => ("Editing Workstation", "H.264 / ProRes 422"),
        (Lang::En, "WEBM") => ("Web Streaming", "VP9 / AV1 / Copy"),
        (Lang::En, "GIF") => ("Animated GIF", "2-Pass Palette Quant"),
        (Lang::En, "OGG") => ("Open Stream Audio", "Opus / Vorbis"),
        (Lang::En, "AAC") => ("Standard ADTS Audio", "128–320k / Lossless"),

        (Lang::Ja, "WAV") => ("MMD 標準音声", "PCM 16/24-bit · 44.1/48k"),
        (Lang::Ja, "MP3") => ("汎用音声形式", "LAME · 128–320 kbps"),
        (Lang::Ja, "MP4") => ("標準HD動画", "H.264 / HEVC / AV1"),
        (Lang::Ja, "FLAC") => ("ロスレス高音質", "Level 0–8 可逆圧縮"),
        (Lang::Ja, "M4A") => ("Apple 互換", "AAC 高音質 · 軽量"),
        (Lang::Ja, "MKV") => ("マルチトラック動画", "無劣化格納 · 複数音声"),
        (Lang::Ja, "AVI") => ("MMD VFW 専用動画", "UtVideo / RGB24 · CFR"),
        (Lang::Ja, "MOV") => ("編集ワークステーション", "H.264 / ProRes 422"),
        (Lang::Ja, "WEBM") => ("Web ストリーミング", "VP9 / AV1 / Copy"),
        (Lang::Ja, "GIF") => ("高画質 GIF", "2-Pass パレット量子化"),
        (Lang::Ja, "OGG") => ("オープン音声形式", "Opus / Vorbis"),
        (Lang::Ja, "AAC") => ("標準 ADTS 音声", "128–320k / 無劣化抽出"),
        _ => ("Media Format", ""),
    }
}

pub fn tr(lang: Lang, key: &str) -> &'static str {
    match (lang, key) {
        // Header & Sidebar
        (Lang::ZhTw, "app.subtitle") => "影音下載與轉換工作站",
        (Lang::ZhCn, "app.subtitle") => "影音下载与转换工作站",
        (Lang::En, "app.subtitle") => "Media Studio",
        (Lang::Ja, "app.subtitle") => "メディアスタジオ",

        (Lang::ZhTw, "theme.dark") => "主題：深色",
        (Lang::ZhCn, "theme.dark") => "主题：深色",
        (Lang::En, "theme.dark") => "Theme: Dark",
        (Lang::Ja, "theme.dark") => "テーマ：ダーク",

        (Lang::ZhTw, "theme.light") => "主題：淺色",
        (Lang::ZhCn, "theme.light") => "主题：浅色",
        (Lang::En, "theme.light") => "Theme: Light",
        (Lang::Ja, "theme.light") => "テーマ：ライト",

        (Lang::ZhTw, "theme.system") => "主題：系統",
        (Lang::ZhCn, "theme.system") => "主题：系统",
        (Lang::En, "theme.system") => "Theme: System",
        (Lang::Ja, "theme.system") => "テーマ：システム",

        (Lang::ZhTw, "nav.collapse") => "收合選單",
        (Lang::ZhCn, "nav.collapse") => "收起菜单",
        (Lang::En, "nav.collapse") => "Collapse",
        (Lang::Ja, "nav.collapse") => "折りたたむ",

        (Lang::ZhTw, "nav.mmd") => "MMD WAV 專區",
        (Lang::ZhCn, "nav.mmd") => "MMD WAV 专区",
        (Lang::En, "nav.mmd") => "MMD WAV Studio",
        (Lang::Ja, "nav.mmd") => "MMD WAV 作成",

        (Lang::ZhTw, "nav.dl") => "影音下載",
        (Lang::ZhCn, "nav.dl") => "影音下载",
        (Lang::En, "nav.dl") => "Downloader",
        (Lang::Ja, "nav.dl") => "ダウンロード",

        (Lang::ZhTw, "nav.conv") => "格式轉換",
        (Lang::ZhCn, "nav.conv") => "格式转换",
        (Lang::En, "nav.conv") => "Converter",
        (Lang::Ja, "nav.conv") => "形式変換",

        (Lang::ZhTw, "nav.comp") => "壓縮檔案",
        (Lang::ZhCn, "nav.comp") => "压缩文件",
        (Lang::En, "nav.comp") => "Compressor",
        (Lang::Ja, "nav.comp") => "ファイル圧縮",

        (Lang::ZhTw, "nav.tasks") => "任務管理",
        (Lang::ZhCn, "nav.tasks") => "任务管理",
        (Lang::En, "nav.tasks") => "Task Queue",
        (Lang::Ja, "nav.tasks") => "タスク管理",

        (Lang::ZhTw, "nav.settings") => "軟體設定",
        (Lang::ZhCn, "nav.settings") => "软件设置",
        (Lang::En, "nav.settings") => "Settings",
        (Lang::Ja, "nav.settings") => "設定",

        // View 01: MMD WAV
        (Lang::ZhTw, "mmd.title") => "MMD WAV 專區",
        (Lang::ZhCn, "mmd.title") => "MMD WAV 专区",
        (Lang::En, "mmd.title") => "MMD WAV Studio",
        (Lang::Ja, "mmd.title") => "MMD WAV 作成スタジオ",

        (Lang::ZhTw, "mmd.desc") => "一鍵將網路影音或本機音樂轉換為 MikuMikuDance 完美相容的 16-bit PCM WAV 格式，支援拖放匯入與波形預覽。",
        (Lang::ZhCn, "mmd.desc") => "一键将网络影音或本地音乐转换为 MikuMikuDance 完美兼容的 16-bit PCM WAV 格式，支持拖放导入与波形预览。",
        (Lang::En, "mmd.desc") => "One-click conversion from online media or local files to strict MMD-compliant 16-bit PCM WAV with waveform preview.",
        (Lang::Ja, "mmd.desc") => "動画URLやローカル音声を MikuMikuDance 完全対応の 16-bit PCM WAV へワンクリック変換。波形プレビュー対応。",

        (Lang::ZhTw, "mmd.src_title") => "來源輸入",
        (Lang::ZhCn, "mmd.src_title") => "来源输入",
        (Lang::En, "mmd.src_title") => "Media Source",
        (Lang::Ja, "mmd.src_title") => "ソース入力",

        (Lang::ZhTw, "mmd.src_sub") => "支援貼上 YouTube、X、Facebook、TikTok、Instagram、Bilibili、Niconico 連結，或拖曳本機影音檔案",
        (Lang::ZhCn, "mmd.src_sub") => "支持粘贴 YouTube、X、Facebook、TikTok、Instagram、Bilibili、Niconico 链接，或拖拽本地影音文件",
        (Lang::En, "mmd.src_sub") => "Paste YouTube, X, Facebook, TikTok, Instagram, Bilibili, Niconico URLs or drop local files",
        (Lang::Ja, "mmd.src_sub") => "YouTube・X・Facebook・TikTok・Instagram・Bilibili・ニコニコ動画のURL貼付またはドロップ",

        (Lang::ZhTw, "mmd.url_lbl") => "影音網址",
        (Lang::ZhCn, "mmd.url_lbl") => "影音网址",
        (Lang::En, "mmd.url_lbl") => "Media URL",
        (Lang::Ja, "mmd.url_lbl") => "メディアURL",

        (Lang::ZhTw, "mmd.url_ph") => "貼上 YouTube、X、FB、TikTok、IG、Bilibili、Niconico 等網址...",
        (Lang::ZhCn, "mmd.url_ph") => "粘贴 YouTube、X、FB、TikTok、IG、Bilibili、Niconico 等网址...",
        (Lang::En, "mmd.url_ph") => "Paste YouTube, X, FB, TikTok, IG, Bilibili, Niconico URL...",
        (Lang::Ja, "mmd.url_ph") => "YouTube、X、FB、TikTok、IG、Bilibili、ニコニコ等のURL...",

        (Lang::ZhTw, "mmd.file_lbl") => "本機檔案",
        (Lang::ZhCn, "mmd.file_lbl") => "本地文件",
        (Lang::En, "mmd.file_lbl") => "Local File",
        (Lang::Ja, "mmd.file_lbl") => "ローカル",

        (Lang::ZhTw, "mmd.file_ph") => "尚未選擇檔案（支援直接拖曳 MP3、MP4、FLAC、M4A、WAV 至視窗）",
        (Lang::ZhCn, "mmd.file_ph") => "尚未选择文件（支持直接拖拽 MP3、MP4、FLAC、M4A、WAV 至窗口）",
        (Lang::En, "mmd.file_ph") => "No file selected (drag & drop MP3, MP4, FLAC, M4A, WAV here)",
        (Lang::Ja, "mmd.file_ph") => "未選択（MP3・MP4・FLAC・M4A・WAV をここへドロップ可能）",

        (Lang::ZhTw, "mmd.or") => "OR / 或",
        (Lang::ZhCn, "mmd.or") => "OR / 或",
        (Lang::En, "mmd.or") => "OR",
        (Lang::Ja, "mmd.or") => "OR / または",

        (Lang::ZhTw, "mmd.adv_btn") => "進階音訊參數",
        (Lang::ZhCn, "mmd.adv_btn") => "高级音频参数",
        (Lang::En, "mmd.adv_btn") => "Advanced Audio Parameters",
        (Lang::Ja, "mmd.adv_btn") => "詳細音声パラメータ",

        (Lang::ZhTw, "mmd.bit_badge") => "16-BIT SIGNED PCM · MMD 標準規格",
        (Lang::ZhCn, "mmd.bit_badge") => "16-BIT SIGNED PCM · MMD 标准规格",
        (Lang::En, "mmd.bit_badge") => "16-BIT SIGNED PCM · MMD SPEC",
        (Lang::Ja, "mmd.bit_badge") => "16-BIT SIGNED PCM · MMD 標準仕様",

        (Lang::ZhTw, "mmd.chk_silence") => "移除前後靜音片段",
        (Lang::ZhCn, "mmd.chk_silence") => "移除前后静音片段",
        (Lang::En, "mmd.chk_silence") => "Trim leading/trailing silence",
        (Lang::Ja, "mmd.chk_silence") => "前後の無音区間を自動カット",

        (Lang::ZhTw, "mmd.chk_norm") => "自動音量正規化（響度穩定均衡）",
        (Lang::ZhCn, "mmd.chk_norm") => "自动音量标准化（响度稳定均衡）",
        (Lang::En, "mmd.chk_norm") => "Loudness normalization",
        (Lang::Ja, "mmd.chk_norm") => "ラウドネス正規化（音量均一化）",

        (Lang::ZhTw, "mmd.cta") => "立即下載 / 轉檔為 MMD WAV",
        (Lang::ZhCn, "mmd.cta") => "立即下载 / 转档为 MMD WAV",
        (Lang::En, "mmd.cta") => "Download / Convert to MMD WAV",
        (Lang::Ja, "mmd.cta") => "MMD WAV を今すぐ取得 / 変換",

        (Lang::ZhTw, "mmd.preview") => "預覽音訊",
        (Lang::ZhCn, "mmd.preview") => "预览音频",
        (Lang::En, "mmd.preview") => "Audio Preview",
        (Lang::Ja, "mmd.preview") => "音声プレビュー",

        (Lang::ZhTw, "mmd.wave_ph") => "載入或完成轉檔後將在此顯示波形預覽",
        (Lang::ZhCn, "mmd.wave_ph") => "载入或完成转档后将在此显示波形预览",
        (Lang::En, "mmd.wave_ph") => "Waveform preview will appear after loading or converting audio",
        (Lang::Ja, "mmd.wave_ph") => "読み込み・変換完了後に波形プレビューが表示されます",

        (Lang::ZhTw, "mmd.play") => "播放",
        (Lang::ZhCn, "mmd.play") => "播放",
        (Lang::En, "mmd.play") => "Play",
        (Lang::Ja, "mmd.play") => "再生",

        (Lang::ZhTw, "mmd.pause") => "暫停",
        (Lang::ZhCn, "mmd.pause") => "暂停",
        (Lang::En, "mmd.pause") => "Pause",
        (Lang::Ja, "mmd.pause") => "一時停止",

        (Lang::ZhTw, "mmd.stop") => "停止",
        (Lang::ZhCn, "mmd.stop") => "停止",
        (Lang::En, "mmd.stop") => "Stop",
        (Lang::Ja, "mmd.stop") => "停止",

        (Lang::ZhTw, "mmd.vol") => "音量",
        (Lang::ZhCn, "mmd.vol") => "音量",
        (Lang::En, "mmd.vol") => "Volume",
        (Lang::Ja, "mmd.vol") => "音量",

        (Lang::ZhTw, "mmd.open_file") => "開啟檔案",
        (Lang::ZhCn, "mmd.open_file") => "打开文件",
        (Lang::En, "mmd.open_file") => "Open File",
        (Lang::Ja, "mmd.open_file") => "ファイルを開く",

        // View 02: Download
        (Lang::ZhTw, "dl.title") => "影音下載",
        (Lang::ZhCn, "dl.title") => "影音下载",
        (Lang::En, "dl.title") => "Media Downloader",
        (Lang::Ja, "dl.title") => "メディアダウンローダー",

        (Lang::ZhTw, "dl.desc") => "支援 YouTube、X、Facebook、TikTok、Instagram、Bilibili、Niconico 等平台，提供 12 種格式與 GPU 加速。",
        (Lang::ZhCn, "dl.desc") => "支持 YouTube、X、Facebook、TikTok、Instagram、Bilibili、Niconico 等平台，提供 12 种格式与 GPU 加速。",
        (Lang::En, "dl.desc") => "Download from YouTube, X, Facebook, TikTok, Instagram, Bilibili, Niconico across 12 formats.",
        (Lang::Ja, "dl.desc") => "YouTube・X・Facebook・TikTok・Instagram・Bilibili・ニコニコ動画などに対応。12形式・GPU高速化。",

        (Lang::ZhTw, "dl.url_ph") => "輸入或貼上影音網址（例如：https://www.youtube.com/watch?v=...）",
        (Lang::ZhCn, "dl.url_ph") => "输入或粘贴影音网址（例如：https://www.youtube.com/watch?v=...）",
        (Lang::En, "dl.url_ph") => "Enter or paste media URL (e.g. https://www.youtube.com/watch?v=...)",
        (Lang::Ja, "dl.url_ph") => "動画・音声のURLを入力または貼り付け（例：https://www.youtube.com/watch?v=...）",

        (Lang::ZhTw, "dl.paste_short") => "貼上",
        (Lang::ZhCn, "dl.paste_short") => "粘贴",
        (Lang::En, "dl.paste_short") => "Paste",
        (Lang::Ja, "dl.paste_short") => "貼付",

        (Lang::ZhTw, "dl.batch") => "批次多網址",
        (Lang::ZhCn, "dl.batch") => "批量多网址",
        (Lang::En, "dl.batch") => "Batch URLs",
        (Lang::Ja, "dl.batch") => "複数URL一括",

        (Lang::ZhTw, "dl.parse") => "解析資訊",
        (Lang::ZhCn, "dl.parse") => "解析信息",
        (Lang::En, "dl.parse") => "Parse Info",
        (Lang::Ja, "dl.parse") => "情報解析",

        (Lang::ZhTw, "dl.fmt_header") => "輸出格式（12 種影音規格）",
        (Lang::ZhCn, "dl.fmt_header") => "输出格式（12 种影音规格）",
        (Lang::En, "dl.fmt_header") => "Output Format (12 Formats)",
        (Lang::Ja, "dl.fmt_header") => "出力形式（12形式）",

        (Lang::ZhTw, "dl.cta_prefix") => "立即下載",
        (Lang::ZhCn, "dl.cta_prefix") => "立即下载",
        (Lang::En, "dl.cta_prefix") => "Download",
        (Lang::Ja, "dl.cta_prefix") => "今すぐダウンロード",

        (Lang::ZhTw, "dl.out_settings") => "輸出設定",
        (Lang::ZhCn, "dl.out_settings") => "输出设置",
        (Lang::En, "dl.out_settings") => "Output Settings",
        (Lang::Ja, "dl.out_settings") => "出力設定",

        // View 03: Converter
        (Lang::ZhTw, "conv.title") => "格式轉換",
        (Lang::ZhCn, "conv.title") => "格式转换",
        (Lang::En, "conv.title") => "Batch Converter",
        (Lang::Ja, "conv.title") => "一括フォーマット変換",

        (Lang::ZhTw, "conv.desc") => "支援 12 種音訊、影片與 GIF 格式互轉，提供拖放批次轉檔與 GPU 硬體加速即時監控。",
        (Lang::ZhCn, "conv.desc") => "支持 12 种音频、视频与 GIF 格式互转，提供拖放批量转档与 GPU 硬件加速实时监控。",
        (Lang::En, "conv.desc") => "Convert between 12 audio, video & GIF formats with drag-and-drop batching and GPU acceleration.",
        (Lang::Ja, "conv.desc") => "12種類の音声・動画・GIF相互変換。ドラッグ＆ドロップ一括処理とGPU高速化対応。",

        (Lang::ZhTw, "conv.drop_title") => "拖曳音樂、影片檔案或整個資料夾至此處",
        (Lang::ZhCn, "conv.drop_title") => "拖拽音乐、视频文件或整个文件夹至此处",
        (Lang::En, "conv.drop_title") => "Drag & drop audio, video files, or entire folders here",
        (Lang::Ja, "conv.drop_title") => "音楽・動画ファイルまたはフォルダをここにドロップ",

        (Lang::ZhTw, "conv.drop_sub") => "支援 WAV · MP3 · MP4 · FLAC · M4A · MKV · AVI · MOV · WEBM · GIF · OGG · AAC 等格式",
        (Lang::ZhCn, "conv.drop_sub") => "支持 WAV · MP3 · MP4 · FLAC · M4A · MKV · AVI · MOV · WEBM · GIF · OGG · AAC 等格式",
        (Lang::En, "conv.drop_sub") => "Supports WAV · MP3 · MP4 · FLAC · M4A · MKV · AVI · MOV · WEBM · GIF · OGG · AAC",
        (Lang::Ja, "conv.drop_sub") => "WAV・MP3・MP4・FLAC・M4A・MKV・AVI・MOV・WEBM・GIF・OGG・AAC 等に対応",

        (Lang::ZhTw, "conv.pill1") => "單檔 / 多檔 / 資料夾",
        (Lang::ZhCn, "conv.pill1") => "单档 / 多档 / 文件夹",
        (Lang::En, "conv.pill1") => "Files & Folders",
        (Lang::Ja, "conv.pill1") => "単一 / 複数 / フォルダ",

        (Lang::ZhTw, "conv.pill2") => "GPU 硬體加速",
        (Lang::ZhCn, "conv.pill2") => "GPU 硬件加速",
        (Lang::En, "conv.pill2") => "GPU Accelerated",
        (Lang::Ja, "conv.pill2") => "GPU 高速化",

        (Lang::ZhTw, "conv.pill3") => "MMD AVI / WAV 驗證",
        (Lang::ZhCn, "conv.pill3") => "MMD AVI / WAV 校验",
        (Lang::En, "conv.pill3") => "MMD AVI / WAV Verified",
        (Lang::Ja, "conv.pill3") => "MMD AVI / WAV 検証",

        (Lang::ZhTw, "conv.drop_btn") => "瀏覽並加入檔案",
        (Lang::ZhCn, "conv.drop_btn") => "浏览并加入文件",
        (Lang::En, "conv.drop_btn") => "Browse & Add Files",
        (Lang::Ja, "conv.drop_btn") => "ファイルを選択して追加",

        (Lang::ZhTw, "conv.add_files") => "加入檔案",
        (Lang::ZhCn, "conv.add_files") => "加入文件",
        (Lang::En, "conv.add_files") => "Add Files",
        (Lang::Ja, "conv.add_files") => "ファイル追加",

        (Lang::ZhTw, "conv.add_folder") => "加入資料夾",
        (Lang::ZhCn, "conv.add_folder") => "加入文件夹",
        (Lang::En, "conv.add_folder") => "Add Folder",
        (Lang::Ja, "conv.add_folder") => "フォルダ追加",

        (Lang::ZhTw, "conv.clear") => "清空清單",
        (Lang::ZhCn, "conv.clear") => "清空列表",
        (Lang::En, "conv.clear") => "Clear List",
        (Lang::Ja, "conv.clear") => "クリア",

        (Lang::ZhTw, "conv.target_header") => "目標輸出格式（12 種影音規格）",
        (Lang::ZhCn, "conv.target_header") => "目标输出格式（12 种影音规格）",
        (Lang::En, "conv.target_header") => "Target Output Format (12 Formats)",
        (Lang::Ja, "conv.target_header") => "出力形式（12形式）",

        (Lang::ZhTw, "conv.cta_prefix") => "開始批次轉換",
        (Lang::ZhCn, "conv.cta_prefix") => "开始批量转换",
        (Lang::En, "conv.cta_prefix") => "Convert All",
        (Lang::Ja, "conv.cta_prefix") => "一括変換を開始",

        // View 04: Compressor
        (Lang::ZhTw, "comp.title") => "壓縮檔案",
        (Lang::ZhCn, "comp.title") => "压缩文件",
        (Lang::En, "comp.title") => "Media Compressor",
        (Lang::Ja, "comp.title") => "ファイル圧縮",

        (Lang::ZhTw, "comp.desc") => "智慧影音瘦身引擎：透過 ffprobe 解析媒體資訊，提供懶人模式、目標大小 2-Pass 與進階自訂壓縮，即時預估匯出大小。",
        (Lang::ZhCn, "comp.desc") => "智能影音瘦身引擎：通过 ffprobe 解析媒体信息，提供懒人模式、目标大小 2-Pass 与高级自定义压缩，实时预估导出大小。",
        (Lang::En, "comp.desc") => "Smart compressor powered by ffprobe: Smart Slider, Target Size 2-Pass & Custom encoding with live size estimation.",
        (Lang::Ja, "comp.desc") => "ffprobe 解析によるスマート圧縮：スライダー、目標サイズ 2-Pass、カスタム設定、リアルタイム容量予測。",

        (Lang::ZhTw, "comp.drop_title") => "拖曳影片或音訊檔案至此處，或點擊匯入",
        (Lang::ZhCn, "comp.drop_title") => "拖拽视频或音频文件至此处，或点击导入",
        (Lang::En, "comp.drop_title") => "Drop a video or audio file here, or click to select",
        (Lang::Ja, "comp.drop_title") => "動画・音声ファイルをここにドロップ、または選択",

        (Lang::ZhTw, "comp.drop_sub") => "自動透過 ffprobe 分析原始大小、時長、解析度、FPS 與視訊／音訊位元率",
        (Lang::ZhCn, "comp.drop_sub") => "自动通过 ffprobe 分析原始大小、时长、分辨率、FPS 与视频／音频码率",
        (Lang::En, "comp.drop_sub") => "Automatically inspects size, duration, resolution, FPS & bitrates via ffprobe",
        (Lang::Ja, "comp.drop_sub") => "ffprobe で元サイズ・長さ・解像度・FPS・ビットレートを自動解析",

        (Lang::ZhTw, "comp.pick") => "選擇媒體檔案",
        (Lang::ZhCn, "comp.pick") => "选择媒体文件",
        (Lang::En, "comp.pick") => "Select Media",
        (Lang::Ja, "comp.pick") => "メディア選択",

        (Lang::ZhTw, "comp.est_title") => "即時預估匯出大小",
        (Lang::ZhCn, "comp.est_title") => "实时预估导出大小",
        (Lang::En, "comp.est_title") => "Estimated Output Size",
        (Lang::Ja, "comp.est_title") => "予想出力サイズ",

        (Lang::ZhTw, "comp.est_empty") => "請先匯入影片或音訊檔案以計算即時預估大小",
        (Lang::ZhCn, "comp.est_empty") => "请先导入视频或音频文件以计算实时预估大小",
        (Lang::En, "comp.est_empty") => "Import a media file to calculate real-time size estimate",
        (Lang::Ja, "comp.est_empty") => "ファイルを読み込むと予想出力サイズを計算します",

        (Lang::ZhTw, "comp.tab_smart") => "懶人模式 (Smart Slider)",
        (Lang::ZhCn, "comp.tab_smart") => "懒人模式 (Smart Slider)",
        (Lang::En, "comp.tab_smart") => "Smart Slider",
        (Lang::Ja, "comp.tab_smart") => "スマートモード",

        (Lang::ZhTw, "comp.tab_custom") => "進階自訂 (Custom)",
        (Lang::ZhCn, "comp.tab_custom") => "高级自定义 (Custom)",
        (Lang::En, "comp.tab_custom") => "Custom",
        (Lang::Ja, "comp.tab_custom") => "カスタム",

        (Lang::ZhTw, "comp.slider_lbl") => "壓縮強度滑桿",
        (Lang::ZhCn, "comp.slider_lbl") => "压缩强度滑块",
        (Lang::En, "comp.slider_lbl") => "Compression Ratio",
        (Lang::Ja, "comp.slider_lbl") => "圧縮率スライダー",

        (Lang::ZhTw, "comp.slider_left") => "10% 畫質優先",
        (Lang::ZhCn, "comp.slider_left") => "10% 画质优先",
        (Lang::En, "comp.slider_left") => "10% Quality First",
        (Lang::Ja, "comp.slider_left") => "10% 画質優先",

        (Lang::ZhTw, "comp.slider_right") => "90% 極致瘦身",
        (Lang::ZhCn, "comp.slider_right") => "90% 极致瘦身",
        (Lang::En, "comp.slider_right") => "90% Max Shrink",
        (Lang::Ja, "comp.slider_right") => "90% 最大圧縮",

        (Lang::ZhTw, "comp.presets_lbl") => "快速情境",
        (Lang::ZhCn, "comp.presets_lbl") => "快捷情境",
        (Lang::En, "comp.presets_lbl") => "Quick Presets",
        (Lang::Ja, "comp.presets_lbl") => "プリセット",

        (Lang::ZhTw, "comp.preset_light") => "無感瘦身 (25% / CRF 21)",
        (Lang::ZhCn, "comp.preset_light") => "无感瘦身 (25% / CRF 21)",
        (Lang::En, "comp.preset_light") => "Light (25% / CRF 21)",
        (Lang::Ja, "comp.preset_light") => "軽め (25% / CRF 21)",

        (Lang::ZhTw, "comp.preset_social") => "社群分享 (50% / H.265 / 192k)",
        (Lang::ZhCn, "comp.preset_social") => "社群分享 (50% / H.265 / 192k)",
        (Lang::En, "comp.preset_social") => "Social (50% / H.265 / 192k)",
        (Lang::Ja, "comp.preset_social") => "SNS共有 (50% / H.265 / 192k)",

        (Lang::ZhTw, "comp.preset_extreme") => "極限壓縮 (80% / ≤1080p / 30fps)",
        (Lang::ZhCn, "comp.preset_extreme") => "极限压缩 (80% / ≤1080p / 30fps)",
        (Lang::En, "comp.preset_extreme") => "Extreme (80% / ≤1080p / 30fps)",
        (Lang::Ja, "comp.preset_extreme") => "限界圧縮 (80% / ≤1080p / 30fps)",

        (Lang::ZhTw, "comp.target_chk") => "啟用目標檔案大小上限（自動反推位元率・NVENC Multipass / 2-Pass 精準壓縮）",
        (Lang::ZhCn, "comp.target_chk") => "启用目标文件大小上限（自动反推码率・NVENC Multipass / 2-Pass 精准压缩）",
        (Lang::En, "comp.target_chk") => "Enable Target File Size Limit (Auto bitrate · NVENC Multipass / 2-Pass)",
        (Lang::Ja, "comp.target_chk") => "目標ファイルサイズ上限を有効化（NVENC Multipass / 2-Pass）",

        (Lang::ZhTw, "comp.target_lbl") => "目標大小",
        (Lang::ZhCn, "comp.target_lbl") => "目标大小",
        (Lang::En, "comp.target_lbl") => "Target Size",
        (Lang::Ja, "comp.target_lbl") => "目標サイズ",

        (Lang::ZhTw, "comp.cta") => "開始壓縮匯出",
        (Lang::ZhCn, "comp.cta") => "开始压缩导出",
        (Lang::En, "comp.cta") => "Start Compression",
        (Lang::Ja, "comp.cta") => "圧縮を開始",

        // View 05: Tasks
        (Lang::ZhTw, "tasks.title") => "任務管理",
        (Lang::ZhCn, "tasks.title") => "任务管理",
        (Lang::En, "tasks.title") => "Task Queue",
        (Lang::Ja, "tasks.title") => "タスク管理",

        (Lang::ZhTw, "tasks.desc") => "即時監控背景下載、批次轉檔與媒體壓縮佇列，掌握傳輸進度與 MMD 驗證狀態。",
        (Lang::ZhCn, "tasks.desc") => "实时监控后台下载、批量转档与媒体压缩队列，掌握传输进度与 MMD 校验状态。",
        (Lang::En, "tasks.desc") => "Monitor background downloads, batch conversions, and compression queue with MMD verification status.",
        (Lang::Ja, "tasks.desc") => "ダウンロード・変換・圧縮のキューと MMD 検証状態をリアルタイム監視。",

        (Lang::ZhTw, "tasks.open_dir") => "開啟下載目錄",
        (Lang::ZhCn, "tasks.open_dir") => "打开下载目录",
        (Lang::En, "tasks.open_dir") => "Open Folder",
        (Lang::Ja, "tasks.open_dir") => "出力先を開く",

        (Lang::ZhTw, "tasks.clear") => "清空已結束",
        (Lang::ZhCn, "tasks.clear") => "清空已结束",
        (Lang::En, "tasks.clear") => "Clear Finished",
        (Lang::Ja, "tasks.clear") => "完了をクリア",

        (Lang::ZhTw, "tasks.export") => "匯出紀錄",
        (Lang::ZhCn, "tasks.export") => "导出记录",
        (Lang::En, "tasks.export") => "Export Log",
        (Lang::Ja, "tasks.export") => "履歴を出力",

        (Lang::ZhTw, "tasks.all") => "全部任務",
        (Lang::ZhCn, "tasks.all") => "全部任务",
        (Lang::En, "tasks.all") => "All",
        (Lang::Ja, "tasks.all") => "すべて",

        (Lang::ZhTw, "tasks.running") => "執行中",
        (Lang::ZhCn, "tasks.running") => "执行中",
        (Lang::En, "tasks.running") => "Running",
        (Lang::Ja, "tasks.running") => "実行中",

        (Lang::ZhTw, "tasks.done") => "已完成",
        (Lang::ZhCn, "tasks.done") => "已完成",
        (Lang::En, "tasks.done") => "Completed",
        (Lang::Ja, "tasks.done") => "完了",

        (Lang::ZhTw, "tasks.failed") => "失敗 / 取消",
        (Lang::ZhCn, "tasks.failed") => "失败 / 取消",
        (Lang::En, "tasks.failed") => "Failed / Cancelled",
        (Lang::Ja, "tasks.failed") => "失敗 / 取消",

        (Lang::ZhTw, "tasks.preview") => "試聽",
        (Lang::ZhCn, "tasks.preview") => "试听",
        (Lang::En, "tasks.preview") => "Play",
        (Lang::Ja, "tasks.preview") => "試聴",

        (Lang::ZhTw, "tasks.detail") => "詳細",
        (Lang::ZhCn, "tasks.detail") => "详情",
        (Lang::En, "tasks.detail") => "Details",
        (Lang::Ja, "tasks.detail") => "詳細",

        (Lang::ZhTw, "tasks.retry") => "重試",
        (Lang::ZhCn, "tasks.retry") => "重试",
        (Lang::En, "tasks.retry") => "Retry",
        (Lang::Ja, "tasks.retry") => "再試行",

        (Lang::ZhTw, "tasks.cancel") => "取消",
        (Lang::ZhCn, "tasks.cancel") => "取消",
        (Lang::En, "tasks.cancel") => "Cancel",
        (Lang::Ja, "tasks.cancel") => "キャンセル",

        (Lang::ZhTw, "tasks.open_loc") => "開啟位置",
        (Lang::ZhCn, "tasks.open_loc") => "打开位置",
        (Lang::En, "tasks.open_loc") => "Reveal",
        (Lang::Ja, "tasks.open_loc") => "場所を開く",

        (Lang::ZhTw, "tasks.empty") => "目前沒有符合篩選條件的任務紀錄",
        (Lang::ZhCn, "tasks.empty") => "当前没有符合筛选条件的任务记录",
        (Lang::En, "tasks.empty") => "No tasks match the selected filter",
        (Lang::Ja, "tasks.empty") => "条件に一致するタスクはありません",

        // View 06: Settings
        (Lang::ZhTw, "set.title") => "軟體設定",
        (Lang::ZhCn, "set.title") => "软件设置",
        (Lang::En, "set.title") => "Settings",
        (Lang::Ja, "set.title") => "設定",

        (Lang::ZhTw, "set.desc") => "自訂儲存路徑、外觀主題與強調色、介面語言、縮放倍率、GPU 硬體加速編碼及下載佇列參數。",
        (Lang::ZhCn, "set.desc") => "自定义保存路径、外观主题与强调色、界面语言、缩放倍率、GPU 硬件加速编码及下载队列参数。",
        (Lang::En, "set.desc") => "Configure output directory, theme & accent colors, language, scaling, GPU encoding, and concurrency.",
        (Lang::Ja, "set.desc") => "保存先、テーマ・アクセント色、言語、拡大率、GPU高速化、並列数を設定。",

        (Lang::ZhTw, "set.card_dir") => "下載與輸出目錄",
        (Lang::ZhCn, "set.card_dir") => "下载与输出目录",
        (Lang::En, "set.card_dir") => "Download & Output Directory",
        (Lang::Ja, "set.card_dir") => "保存先ディレクトリ",

        (Lang::ZhTw, "set.card_app") => "介面外觀與主題色彩",
        (Lang::ZhCn, "set.card_app") => "界面外观与主题色彩",
        (Lang::En, "set.card_app") => "Appearance & Theme",
        (Lang::Ja, "set.card_app") => "外観とテーマカラー",

        (Lang::ZhTw, "set.card_queue") => "下載佇列與硬體加速設定",
        (Lang::ZhCn, "set.card_queue") => "下载队列与硬件加速设置",
        (Lang::En, "set.card_queue") => "Queue & Hardware Acceleration",
        (Lang::Ja, "set.card_queue") => "キューとハードウェア加速",

        (Lang::ZhTw, "set.card_core") => "影音核心元件狀態",
        (Lang::ZhCn, "set.card_core") => "影音核心组件状态",
        (Lang::En, "set.card_core") => "Core Engine Status",
        (Lang::Ja, "set.card_core") => "コアエンジン状態",

        (Lang::ZhTw, "set.card_about") => "關於 MMD Audio Downloader",
        (Lang::ZhCn, "set.card_about") => "关于 MMD Audio Downloader",
        (Lang::En, "set.card_about") => "About MMD Audio Downloader",
        (Lang::Ja, "set.card_about") => "MMD Audio Downloader について",

        (Lang::ZhTw, "set.lbl_dir") => "預設儲存路徑",
        (Lang::ZhCn, "set.lbl_dir") => "默认保存路径",
        (Lang::En, "set.lbl_dir") => "Output Folder",
        (Lang::Ja, "set.lbl_dir") => "既定保存先",

        (Lang::ZhTw, "set.lbl_theme") => "主題模式",
        (Lang::ZhCn, "set.lbl_theme") => "主题模式",
        (Lang::En, "set.lbl_theme") => "Theme Mode",
        (Lang::Ja, "set.lbl_theme") => "テーマモード",

        (Lang::ZhTw, "set.lbl_lang") => "介面語言",
        (Lang::ZhCn, "set.lbl_lang") => "界面语言",
        (Lang::En, "set.lbl_lang") => "Language",
        (Lang::Ja, "set.lbl_lang") => "表示言語",

        (Lang::ZhTw, "set.lbl_accent") => "主題強調色",
        (Lang::ZhCn, "set.lbl_accent") => "主题强调色",
        (Lang::En, "set.lbl_accent") => "Accent Color",
        (Lang::Ja, "set.lbl_accent") => "アクセント色",

        (Lang::ZhTw, "set.lbl_cur_accent") => "當前強調色",
        (Lang::ZhCn, "set.lbl_cur_accent") => "当前强调色",
        (Lang::En, "set.lbl_cur_accent") => "Active Accent",
        (Lang::Ja, "set.lbl_cur_accent") => "現在の色",

        (Lang::ZhTw, "set.custom_color") => "自訂色碼",
        (Lang::ZhCn, "set.custom_color") => "自定义色码",
        (Lang::En, "set.custom_color") => "Custom HEX",
        (Lang::Ja, "set.custom_color") => "カスタム色",

        (Lang::ZhTw, "set.lbl_scale") => "介面縮放",
        (Lang::ZhCn, "set.lbl_scale") => "界面缩放",
        (Lang::En, "set.lbl_scale") => "UI Scale",
        (Lang::Ja, "set.lbl_scale") => "表示倍率",

        (Lang::ZhTw, "set.lbl_workers") => "最大並行任務數",
        (Lang::ZhCn, "set.lbl_workers") => "最大并行任务数",
        (Lang::En, "set.lbl_workers") => "Max Workers",
        (Lang::Ja, "set.lbl_workers") => "最大並列数",

        (Lang::ZhTw, "set.lbl_pref_fmt") => "預設轉換格式",
        (Lang::ZhCn, "set.lbl_pref_fmt") => "默认转换格式",
        (Lang::En, "set.lbl_pref_fmt") => "Default Format",
        (Lang::Ja, "set.lbl_pref_fmt") => "既定形式",

        (Lang::ZhTw, "set.lbl_gpu") => "硬體編碼加速",
        (Lang::ZhCn, "set.lbl_gpu") => "硬件编码加速",
        (Lang::En, "set.lbl_gpu") => "GPU Encoding",
        (Lang::Ja, "set.lbl_gpu") => "GPU 加速",

        (Lang::ZhTw, "set.chk_gpu") => "優先啟用 GPU 硬體加速（NVENC / QSV / AMF）",
        (Lang::ZhCn, "set.chk_gpu") => "优先启用 GPU 硬件加速（NVENC / QSV / AMF）",
        (Lang::En, "set.chk_gpu") => "Prefer GPU hardware encoding (NVENC / QSV / AMF)",
        (Lang::Ja, "set.chk_gpu") => "GPU ハードウェア加速を優先（NVENC / QSV / AMF）",

        (Lang::ZhTw, "set.chk_autoupd") => "啟動時自動檢查更新 yt-dlp（每 24 小時）",
        (Lang::ZhCn, "set.chk_autoupd") => "启动时自动检查更新 yt-dlp（每 24 小时）",
        (Lang::En, "set.chk_autoupd") => "Auto-check yt-dlp updates on startup (every 24h)",
        (Lang::Ja, "set.chk_autoupd") => "起動時に yt-dlp を自動更新確認（24時間毎）",

        (Lang::ZhTw, "set.ytdlp_ok") => "就緒（支援 YouTube、X、FB、TikTok、IG、Bilibili、Niconico 等平台）",
        (Lang::ZhCn, "set.ytdlp_ok") => "就绪（支持 YouTube、X、FB、TikTok、IG、Bilibili、Niconico 等平台）",
        (Lang::En, "set.ytdlp_ok") => "Ready (YouTube, X, FB, TikTok, IG, Bilibili, Niconico & more)",
        (Lang::Ja, "set.ytdlp_ok") => "準備完了（YouTube・X・FB・TikTok・IG・Bilibili・ニコニコ等対応）",

        (Lang::ZhTw, "set.ytdlp_ch_stable") => "正式版 (Stable)",
        (Lang::ZhCn, "set.ytdlp_ch_stable") => "正式版 (Stable)",
        (Lang::En, "set.ytdlp_ch_stable") => "Stable",
        (Lang::Ja, "set.ytdlp_ch_stable") => "安定版 (Stable)",

        (Lang::ZhTw, "set.ytdlp_ch_nightly") => "預覽版 (Nightly)",
        (Lang::ZhCn, "set.ytdlp_ch_nightly") => "预览版 (Nightly)",
        (Lang::En, "set.ytdlp_ch_nightly") => "Nightly (Preview)",
        (Lang::Ja, "set.ytdlp_ch_nightly") => "プレビュー版 (Nightly)",

        (Lang::ZhTw, "set.ytdlp_ch_master") => "開發版 (Master)",
        (Lang::ZhCn, "set.ytdlp_ch_master") => "开发版 (Master)",
        (Lang::En, "set.ytdlp_ch_master") => "Master (Dev)",
        (Lang::Ja, "set.ytdlp_ch_master") => "開発版 (Master)",

        (Lang::ZhTw, "set.check_update") => "檢查更新",
        (Lang::ZhCn, "set.check_update") => "检查更新",
        (Lang::En, "set.check_update") => "Check Update",
        (Lang::Ja, "set.check_update") => "更新確認",

        (Lang::ZhTw, "set.retest_gpu") => "重新檢測",
        (Lang::ZhCn, "set.retest_gpu") => "重新检测",
        (Lang::En, "set.retest_gpu") => "Re-Detect",
        (Lang::Ja, "set.retest_gpu") => "再検出",

        (Lang::ZhTw, "set.ffmpeg_ok") => "正常就緒（已偵測 FFmpeg / ffprobe 核心）",
        (Lang::ZhCn, "set.ffmpeg_ok") => "正常就绪（已检测 FFmpeg / ffprobe 核心）",
        (Lang::En, "set.ffmpeg_ok") => "Ready (FFmpeg / ffprobe detected)",
        (Lang::Ja, "set.ffmpeg_ok") => "正常稼働中（FFmpeg / ffprobe 検出済）",

        (Lang::ZhTw, "set.ffmpeg_err") => "異常 — 請確認 bin/ffmpeg.exe 或系統 PATH",
        (Lang::ZhCn, "set.ffmpeg_err") => "异常 — 请确认 bin/ffmpeg.exe 或系统 PATH",
        (Lang::En, "set.ffmpeg_err") => "Missing — check bin/ffmpeg.exe or PATH",
        (Lang::Ja, "set.ffmpeg_err") => "未検出 — bin/ffmpeg.exe または PATH を確認してください",

        (Lang::ZhTw, "set.checking") => "檢測中...",
        (Lang::ZhCn, "set.checking") => "检测中...",
        (Lang::En, "set.checking") => "Checking...",
        (Lang::Ja, "set.checking") => "検出中...",

        (Lang::ZhTw, "set.about") => "MMD Audio Downloader v2.5.5 (Rust 原生版) — 專為 MMD 創作者打造的桌面影音下載、轉換與智慧壓縮工作站。\n授權條款：MIT License · 貢獻者：Nyanko404 & Gemini · 支援 12 種影音格式、MMD AVI/WAV 驗證與 4 國語言。\n專案首頁：https://github.com/Nyanko404/MMD-Audio-Downloader",
        (Lang::ZhCn, "set.about") => "MMD Audio Downloader v2.5.5 (Rust 原生版) — 专为 MMD 创作者打造的桌面影音下载、转换与智能压缩工作站。\n授权协议：MIT License · 贡献者：Nyanko404 & Gemini · 支持 12 种影音格式、MMD AVI/WAV 校验与 4 国语言。\n项目主页：https://github.com/Nyanko404/MMD-Audio-Downloader",
        (Lang::En, "set.about") => "MMD Audio Downloader v2.5.5 (Rust Native) — Desktop media downloader, converter & smart compressor for MMD creators.\nLicense: MIT License · Contributors: Nyanko404 & Gemini · 12 Formats, MMD Verification & 4 Languages.\nGitHub: https://github.com/Nyanko404/MMD-Audio-Downloader",
        (Lang::Ja, "set.about") => "MMD Audio Downloader v2.5.5 (Rust ネイティブ版) — MMD クリエイター向け多機能メディア取得・変換・圧縮ツール。\nライセンス：MIT License · 貢献者：Nyanko404 & Gemini · 12形式・MMD検証・4言語対応。\nGitHub：https://github.com/Nyanko404/MMD-Audio-Downloader",

        // Common
        (Lang::ZhTw, "common.paste") => "貼上網址",
        (Lang::ZhCn, "common.paste") => "粘贴网址",
        (Lang::En, "common.paste") => "Paste URL",
        (Lang::Ja, "common.paste") => "URL貼付",

        (Lang::ZhTw, "common.browse") => "瀏覽檔案",
        (Lang::ZhCn, "common.browse") => "浏览文件",
        (Lang::En, "common.browse") => "Browse File",
        (Lang::Ja, "common.browse") => "ファイル選択",

        (Lang::ZhTw, "common.browse_dir") => "瀏覽目錄",
        (Lang::ZhCn, "common.browse_dir") => "浏览目录",
        (Lang::En, "common.browse_dir") => "Browse",
        (Lang::Ja, "common.browse_dir") => "参照",

        (Lang::ZhTw, "common.open_dir") => "開啟資料夾",
        (Lang::ZhCn, "common.open_dir") => "打开文件夹",
        (Lang::En, "common.open_dir") => "Open Folder",
        (Lang::Ja, "common.open_dir") => "フォルダを開く",

        (Lang::ZhTw, "common.save") => "儲存並套用所有設定",
        (Lang::ZhCn, "common.save") => "保存并应用所有设置",
        (Lang::En, "common.save") => "Save & Apply Settings",
        (Lang::Ja, "common.save") => "設定を保存して適用",

        (Lang::ZhTw, "common.save_dir") => "儲存位置",
        (Lang::ZhCn, "common.save_dir") => "保存位置",
        (Lang::En, "common.save_dir") => "Save To",
        (Lang::Ja, "common.save_dir") => "保存先",

        (Lang::ZhTw, "common.close") => "關閉",
        (Lang::ZhCn, "common.close") => "关闭",
        (Lang::En, "common.close") => "Close",
        (Lang::Ja, "common.close") => "閉じる",

        // Labels & Options
        (Lang::ZhTw, "lbl.sample_rate") => "取樣頻率",
        (Lang::ZhCn, "lbl.sample_rate") => "采样率",
        (Lang::En, "lbl.sample_rate") => "Sample Rate",
        (Lang::Ja, "lbl.sample_rate") => "サンプルレート",

        (Lang::ZhTw, "lbl.channels") => "聲道配置",
        (Lang::ZhCn, "lbl.channels") => "声道配置",
        (Lang::En, "lbl.channels") => "Channels",
        (Lang::Ja, "lbl.channels") => "チャンネル",

        (Lang::ZhTw, "lbl.gain") => "音量增益 (dB)",
        (Lang::ZhCn, "lbl.gain") => "音量增益 (dB)",
        (Lang::En, "lbl.gain") => "Gain (dB)",
        (Lang::Ja, "lbl.gain") => "音量ゲイン (dB)",

        (Lang::ZhTw, "lbl.trim") => "音訊裁切",
        (Lang::ZhCn, "lbl.trim") => "音频裁切",
        (Lang::En, "lbl.trim") => "Trim",
        (Lang::Ja, "lbl.trim") => "トリミング",

        (Lang::ZhTw, "lbl.trim_to") => "至",
        (Lang::ZhCn, "lbl.trim_to") => "至",
        (Lang::En, "lbl.trim_to") => "to",
        (Lang::Ja, "lbl.trim_to") => "〜",

        (Lang::ZhTw, "lbl.resolution") => "解析度",
        (Lang::ZhCn, "lbl.resolution") => "分辨率",
        (Lang::En, "lbl.resolution") => "Resolution",
        (Lang::Ja, "lbl.resolution") => "解像度",

        (Lang::ZhTw, "lbl.codec") => "編碼格式",
        (Lang::ZhCn, "lbl.codec") => "编码格式",
        (Lang::En, "lbl.codec") => "Codec",
        (Lang::Ja, "lbl.codec") => "コーデック",

        (Lang::ZhTw, "lbl.audio_bitrate") => "音訊位元率",
        (Lang::ZhCn, "lbl.audio_bitrate") => "音频码率",
        (Lang::En, "lbl.audio_bitrate") => "Audio Bitrate",
        (Lang::Ja, "lbl.audio_bitrate") => "音声ビットレート",

        (Lang::ZhTw, "lbl.quality") => "音訊品質",
        (Lang::ZhCn, "lbl.quality") => "音频质量",
        (Lang::En, "lbl.quality") => "Quality",
        (Lang::Ja, "lbl.quality") => "音質",

        (Lang::ZhTw, "lbl.spec") => "輸出規格",
        (Lang::ZhCn, "lbl.spec") => "输出规格",
        (Lang::En, "lbl.spec") => "Spec",
        (Lang::Ja, "lbl.spec") => "仕様",

        (Lang::ZhTw, "lbl.container") => "封裝格式",
        (Lang::ZhCn, "lbl.container") => "封装格式",
        (Lang::En, "lbl.container") => "Container",
        (Lang::Ja, "lbl.container") => "コンテナ",

        (Lang::ZhTw, "lbl.video_codec") => "視訊編碼",
        (Lang::ZhCn, "lbl.video_codec") => "视频编码",
        (Lang::En, "lbl.video_codec") => "Video Codec",
        (Lang::Ja, "lbl.video_codec") => "映像コーデック",

        (Lang::ZhTw, "lbl.rate_control") => "碼率控制",
        (Lang::ZhCn, "lbl.rate_control") => "码率控制",
        (Lang::En, "lbl.rate_control") => "Rate Control",
        (Lang::Ja, "lbl.rate_control") => "レート制御",

        (Lang::ZhTw, "lbl.crf") => "CRF 畫質 (0–51)",
        (Lang::ZhCn, "lbl.crf") => "CRF 画质 (0–51)",
        (Lang::En, "lbl.crf") => "CRF (0–51)",
        (Lang::Ja, "lbl.crf") => "CRF 画質 (0–51)",

        (Lang::ZhTw, "lbl.bitrate") => "目標位元率",
        (Lang::ZhCn, "lbl.bitrate") => "目标码率",
        (Lang::En, "lbl.bitrate") => "Bitrate",
        (Lang::Ja, "lbl.bitrate") => "ビットレート",

        (Lang::ZhTw, "lbl.fps") => "影格率 (FPS)",
        (Lang::ZhCn, "lbl.fps") => "帧率 (FPS)",
        (Lang::En, "lbl.fps") => "FPS",
        (Lang::Ja, "lbl.fps") => "フレームレート",

        (Lang::ZhTw, "lbl.audio_codec") => "音訊編碼",
        (Lang::ZhCn, "lbl.audio_codec") => "音频编码",
        (Lang::En, "lbl.audio_codec") => "Audio Codec",
        (Lang::Ja, "lbl.audio_codec") => "音声コーデック",

        (Lang::ZhTw, "lbl.backend") => "加速後端",
        (Lang::ZhCn, "lbl.backend") => "加速后端",
        (Lang::En, "lbl.backend") => "Backend",
        (Lang::Ja, "lbl.backend") => "バックエンド",

        (Lang::ZhTw, "lbl.mmd_wav_companion") => "同時輸出 MMD .wav",
        (Lang::ZhCn, "lbl.mmd_wav_companion") => "同时输出 MMD .wav",
        (Lang::En, "lbl.mmd_wav_companion") => "+ MMD .wav",
        (Lang::Ja, "lbl.mmd_wav_companion") => "MMD .wav を同時出力",

        (Lang::ZhTw, "opt.stereo") => "Stereo 雙聲道",
        (Lang::ZhCn, "opt.stereo") => "Stereo 双声道",
        (Lang::En, "opt.stereo") => "Stereo",
        (Lang::Ja, "opt.stereo") => "ステレオ (2ch)",

        (Lang::ZhTw, "opt.mono") => "Mono 單聲道",
        (Lang::ZhCn, "opt.mono") => "Mono 单声道",
        (Lang::En, "opt.mono") => "Mono",
        (Lang::Ja, "opt.mono") => "モノラル (1ch)",

        (Lang::ZhTw, "opt.original") => "保持原始",
        (Lang::ZhCn, "opt.original") => "保持原始",
        (Lang::En, "opt.original") => "Original",
        (Lang::Ja, "opt.original") => "元のまま",

        (Lang::ZhTw, "opt.best") => "最高品質",
        (Lang::ZhCn, "opt.best") => "最高品质",
        (Lang::En, "opt.best") => "Best",
        (Lang::Ja, "opt.best") => "最高品質",

        // Toasts
        (Lang::ZhTw, "toast.url_pasted") => "已貼上網址",
        (Lang::ZhCn, "toast.url_pasted") => "已粘贴网址",
        (Lang::En, "toast.url_pasted") => "URL pasted",
        (Lang::Ja, "toast.url_pasted") => "URL を貼り付けました",

        (Lang::ZhTw, "toast.mmd_ready") => "MMD WAV 已就緒！",
        (Lang::ZhCn, "toast.mmd_ready") => "MMD WAV 已就绪！",
        (Lang::En, "toast.mmd_ready") => "MMD WAV ready!",
        (Lang::Ja, "toast.mmd_ready") => "MMD WAV の準備ができました！",

        (Lang::ZhTw, "toast.mmd_queued") => "已加入 MMD WAV 轉檔佇列",
        (Lang::ZhCn, "toast.mmd_queued") => "已加入 MMD WAV 转档队列",
        (Lang::En, "toast.mmd_queued") => "MMD WAV conversion queued",
        (Lang::Ja, "toast.mmd_queued") => "MMD WAV 変換をキューに追加しました",

        (Lang::ZhTw, "toast.mmd_dl_started") => "已開始下載 MMD WAV",
        (Lang::ZhCn, "toast.mmd_dl_started") => "已开始下载 MMD WAV",
        (Lang::En, "toast.mmd_dl_started") => "MMD WAV download started",
        (Lang::Ja, "toast.mmd_dl_started") => "MMD WAV ダウンロードを開始しました",

        (Lang::ZhTw, "toast.need_url_or_file") => "請先輸入影音網址或選擇本機檔案",
        (Lang::ZhCn, "toast.need_url_or_file") => "请先输入影音网址或选择本地文件",
        (Lang::En, "toast.need_url_or_file") => "Please enter a URL or select a file",
        (Lang::Ja, "toast.need_url_or_file") => "URL を入力するかファイルを選択してください",

        (Lang::ZhTw, "toast.invalid_trim") => "裁切時間格式無效（結束時間須大於開始時間）",
        (Lang::ZhCn, "toast.invalid_trim") => "裁切时间格式无效（结束时间须大于开始时间）",
        (Lang::En, "toast.invalid_trim") => "Invalid trim range (end must be after start)",
        (Lang::Ja, "toast.invalid_trim") => "トリミング時間が無効です（終了は開始より後）",

        (Lang::ZhTw, "toast.need_url") => "請先輸入影音網址",
        (Lang::ZhCn, "toast.need_url") => "请先输入影音网址",
        (Lang::En, "toast.need_url") => "Please enter a URL",
        (Lang::Ja, "toast.need_url") => "URL を入力してください",

        (Lang::ZhTw, "toast.dl_queued") => "已加入下載佇列",
        (Lang::ZhCn, "toast.dl_queued") => "已加入下载队列",
        (Lang::En, "toast.dl_queued") => "Added to download queue",
        (Lang::Ja, "toast.dl_queued") => "ダウンロードキューに追加しました",

        (Lang::ZhTw, "toast.no_files") => "尚未選擇任何檔案",
        (Lang::ZhCn, "toast.no_files") => "尚未选择任何文件",
        (Lang::En, "toast.no_files") => "No files selected",
        (Lang::Ja, "toast.no_files") => "ファイルが選択されていません",

        (Lang::ZhTw, "toast.conv_queued") => "已加入轉檔佇列",
        (Lang::ZhCn, "toast.conv_queued") => "已加入转档队列",
        (Lang::En, "toast.conv_queued") => "Added to conversion queue",
        (Lang::Ja, "toast.conv_queued") => "変換キューに追加しました",

        (Lang::ZhTw, "toast.need_file") => "請先選擇媒體檔案",
        (Lang::ZhCn, "toast.need_file") => "请先选择媒体文件",
        (Lang::En, "toast.need_file") => "Please select a media file first",
        (Lang::Ja, "toast.need_file") => "先にメディアファイルを選択してください",

        (Lang::ZhTw, "toast.comp_queued") => "已加入壓縮佇列",
        (Lang::ZhCn, "toast.comp_queued") => "已加入压缩队列",
        (Lang::En, "toast.comp_queued") => "Compression task queued",
        (Lang::Ja, "toast.comp_queued") => "圧縮タスクをキューに追加しました",

        (Lang::ZhTw, "toast.history_exported") => "已匯出任務紀錄",
        (Lang::ZhCn, "toast.history_exported") => "已导出任务记录",
        (Lang::En, "toast.history_exported") => "Task history exported",
        (Lang::Ja, "toast.history_exported") => "タスク履歴を出力しました",

        (Lang::ZhTw, "toast.settings_saved") => "設定已儲存並套用",
        (Lang::ZhCn, "toast.settings_saved") => "设置已保存并应用",
        (Lang::En, "toast.settings_saved") => "Settings saved & applied",
        (Lang::Ja, "toast.settings_saved") => "設定を保存して適用しました",

        // Modal & Misc
        (Lang::ZhTw, "modal.type") => "類型",
        (Lang::ZhCn, "modal.type") => "类型",
        (Lang::En, "modal.type") => "Type",
        (Lang::Ja, "modal.type") => "種類",

        (Lang::ZhTw, "modal.format") => "格式",
        (Lang::ZhCn, "modal.format") => "格式",
        (Lang::En, "modal.format") => "Format",
        (Lang::Ja, "modal.format") => "形式",

        (Lang::ZhTw, "modal.source") => "來源",
        (Lang::ZhCn, "modal.source") => "来源",
        (Lang::En, "modal.source") => "Source",
        (Lang::Ja, "modal.source") => "ソース",

        (Lang::ZhTw, "modal.created") => "建立時間",
        (Lang::ZhCn, "modal.created") => "创建时间",
        (Lang::En, "modal.created") => "Created",
        (Lang::Ja, "modal.created") => "作成日時",

        (Lang::ZhTw, "modal.output") => "輸出檔案",
        (Lang::ZhCn, "modal.output") => "输出文件",
        (Lang::En, "modal.output") => "Output",
        (Lang::Ja, "modal.output") => "出力先",

        (Lang::ZhTw, "tasks.mmd_ok") => "MMD 驗證通過",
        (Lang::ZhCn, "tasks.mmd_ok") => "MMD 校验通过",
        (Lang::En, "tasks.mmd_ok") => "MMD OK",
        (Lang::Ja, "tasks.mmd_ok") => "MMD 検証済",

        (Lang::ZhTw, "scale.auto") => "自動 (1080p / 2K / 4K)",
        (Lang::ZhCn, "scale.auto") => "自动 (1080p / 2K / 4K)",
        (Lang::En, "scale.auto") => "Auto (1080p / 2K / 4K)",
        (Lang::Ja, "scale.auto") => "自動 (1080p / 2K / 4K)",

        (Lang::ZhTw, "mmd.audio_loaded") => "音訊已載入（點擊播放試聽）",
        (Lang::ZhCn, "mmd.audio_loaded") => "音频已载入（点击播放试听）",
        (Lang::En, "mmd.audio_loaded") => "Audio loaded — press Play to preview",
        (Lang::Ja, "mmd.audio_loaded") => "音声を読み込みました（再生で試聴）",

        // Dialogs
        (Lang::ZhTw, "dlg.ok") => "確定",
        (Lang::ZhCn, "dlg.ok") => "确定",
        (Lang::En, "dlg.ok") => "OK",
        (Lang::Ja, "dlg.ok") => "OK",

        (Lang::ZhTw, "dlg.copy_error") => "複製錯誤",
        (Lang::ZhCn, "dlg.copy_error") => "复制错误",
        (Lang::En, "dlg.copy_error") => "Copy Error",
        (Lang::Ja, "dlg.copy_error") => "エラーをコピー",

        (Lang::ZhTw, "dlg.copied") => "已複製",
        (Lang::ZhCn, "dlg.copied") => "已复制",
        (Lang::En, "dlg.copied") => "Copied",
        (Lang::Ja, "dlg.copied") => "コピー済み",

        (Lang::ZhTw, "dlg.parse_failed") => "網址解析失敗",
        (Lang::ZhCn, "dlg.parse_failed") => "网址解析失败",
        (Lang::En, "dlg.parse_failed") => "URL Parse Failed",
        (Lang::Ja, "dlg.parse_failed") => "URL 解析エラー",

        (Lang::ZhTw, "dlg.input_needed") => "請先輸入來源",
        (Lang::ZhCn, "dlg.input_needed") => "请先输入来源",
        (Lang::En, "dlg.input_needed") => "Input Required",
        (Lang::Ja, "dlg.input_needed") => "入力が必要です",

        (Lang::ZhTw, "dlg.dir_missing") => "找不到資料夾",
        (Lang::ZhCn, "dlg.dir_missing") => "找不到文件夹",
        (Lang::En, "dlg.dir_missing") => "Folder Not Found",
        (Lang::Ja, "dlg.dir_missing") => "フォルダが見つかりません",

        (Lang::ZhTw, "dlg.export_failed") => "匯出失敗",
        (Lang::ZhCn, "dlg.export_failed") => "导出失败",
        (Lang::En, "dlg.export_failed") => "Export Failed",
        (Lang::Ja, "dlg.export_failed") => "エクスポート失敗",

        (Lang::ZhTw, "dlg.save_failed") => "儲存失敗",
        (Lang::ZhCn, "dlg.save_failed") => "保存失败",
        (Lang::En, "dlg.save_failed") => "Save Failed",
        (Lang::Ja, "dlg.save_failed") => "保存失敗",

        (Lang::ZhTw, "dlg.invalid_trim") => "剪裁時間無效",
        (Lang::ZhCn, "dlg.invalid_trim") => "剪裁时间无效",
        (Lang::En, "dlg.invalid_trim") => "Invalid Trim Range",
        (Lang::Ja, "dlg.invalid_trim") => "トリミング範囲エラー",

        // Download active card
        (Lang::ZhTw, "dl.view_queue") => "查看佇列",
        (Lang::ZhCn, "dl.view_queue") => "查看队列",
        (Lang::En, "dl.view_queue") => "View Queue",
        (Lang::Ja, "dl.view_queue") => "キューを表示",

        (Lang::ZhTw, "dl.cancel") => "取消",
        (Lang::ZhCn, "dl.cancel") => "取消",
        (Lang::En, "dl.cancel") => "Cancel",
        (Lang::Ja, "dl.cancel") => "キャンセル",

        (Lang::ZhTw, "dl.active_title") => "進行中下載",
        (Lang::ZhCn, "dl.active_title") => "进行中下载",
        (Lang::En, "dl.active_title") => "Active Download",
        (Lang::Ja, "dl.active_title") => "ダウンロード進行中",

        // Converter table & guard
        (Lang::ZhTw, "conv.col_name") => "檔名",
        (Lang::ZhCn, "conv.col_name") => "文件名",
        (Lang::En, "conv.col_name") => "File Name",
        (Lang::Ja, "conv.col_name") => "ファイル名",

        (Lang::ZhTw, "conv.col_fmt") => "格式",
        (Lang::ZhCn, "conv.col_fmt") => "格式",
        (Lang::En, "conv.col_fmt") => "Format",
        (Lang::Ja, "conv.col_fmt") => "形式",

        (Lang::ZhTw, "conv.col_spec") => "規格",
        (Lang::ZhCn, "conv.col_spec") => "规格",
        (Lang::En, "conv.col_spec") => "Spec",
        (Lang::Ja, "conv.col_spec") => "スペック",

        (Lang::ZhTw, "conv.col_dur") => "時長",
        (Lang::ZhCn, "conv.col_dur") => "时长",
        (Lang::En, "conv.col_dur") => "Duration",
        (Lang::Ja, "conv.col_dur") => "長さ",

        (Lang::ZhTw, "conv.col_size") => "大小",
        (Lang::ZhCn, "conv.col_size") => "大小",
        (Lang::En, "conv.col_size") => "Size",
        (Lang::Ja, "conv.col_size") => "サイズ",

        (Lang::ZhTw, "conv.col_status") => "狀態",
        (Lang::ZhCn, "conv.col_status") => "状态",
        (Lang::En, "conv.col_status") => "Status",
        (Lang::Ja, "conv.col_status") => "状態",

        (Lang::ZhTw, "conv.status_ready") => "就緒",
        (Lang::ZhCn, "conv.status_ready") => "就绪",
        (Lang::En, "conv.status_ready") => "Ready",
        (Lang::Ja, "conv.status_ready") => "待機中",

        (Lang::ZhTw, "conv.audio_to_video_warn") => "偵測到純音訊檔案：轉換為影片或 GIF 格式時將自動搭配靜態黑畫面或可能無法如預期呈現。",
        (Lang::ZhCn, "conv.audio_to_video_warn") => "检测到纯音频文件：转换为视频或 GIF 格式时将自动搭配静态黑画面或可能无法如预期呈现。",
        (Lang::En, "conv.audio_to_video_warn") => "Audio-only file detected: converting to video or GIF may produce a static black frame or fail.",
        (Lang::Ja, "conv.audio_to_video_warn") => "音声のみファイルを検出しました：動画や GIF への変換では静止黒画面になるか失敗する場合があります。",

        (Lang::ZhTw, "conv.cancel_batch") => "取消批次",
        (Lang::ZhCn, "conv.cancel_batch") => "取消批次",
        (Lang::En, "conv.cancel_batch") => "Cancel Batch",
        (Lang::Ja, "conv.cancel_batch") => "一括キャンセル",

        (Lang::ZhTw, "conv.batch_running") => "批次轉檔進行中",
        (Lang::ZhCn, "conv.batch_running") => "批量转档进行中",
        (Lang::En, "conv.batch_running") => "Batch Conversion Running",
        (Lang::Ja, "conv.batch_running") => "一括変換を実行中",

        // Compressor metrics & calc
        (Lang::ZhTw, "comp.m_size") => "原始大小",
        (Lang::ZhCn, "comp.m_size") => "原始大小",
        (Lang::En, "comp.m_size") => "Original Size",
        (Lang::Ja, "comp.m_size") => "元サイズ",

        (Lang::ZhTw, "comp.m_dur") => "總時長",
        (Lang::ZhCn, "comp.m_dur") => "总时长",
        (Lang::En, "comp.m_dur") => "Duration",
        (Lang::Ja, "comp.m_dur") => "再生時間",

        (Lang::ZhTw, "comp.m_res") => "解析度",
        (Lang::ZhCn, "comp.m_res") => "分辨率",
        (Lang::En, "comp.m_res") => "Resolution",
        (Lang::Ja, "comp.m_res") => "解像度",

        (Lang::ZhTw, "comp.m_fps") => "影格率 (FPS)",
        (Lang::ZhCn, "comp.m_fps") => "帧率 (FPS)",
        (Lang::En, "comp.m_fps") => "Frame Rate",
        (Lang::Ja, "comp.m_fps") => "フレームレート",

        (Lang::ZhTw, "comp.m_vbr") => "視訊位元率",
        (Lang::ZhCn, "comp.m_vbr") => "视频码率",
        (Lang::En, "comp.m_vbr") => "Video Bitrate",
        (Lang::Ja, "comp.m_vbr") => "映像ビットレート",

        (Lang::ZhTw, "comp.m_abr") => "音訊位元率",
        (Lang::ZhCn, "comp.m_abr") => "音频码率",
        (Lang::En, "comp.m_abr") => "Audio Bitrate",
        (Lang::Ja, "comp.m_abr") => "音声ビットレート",

        (Lang::ZhTw, "comp.target_calc") => "自動反推",
        (Lang::ZhCn, "comp.target_calc") => "自动反推",
        (Lang::En, "comp.target_calc") => "Auto calc",
        (Lang::Ja, "comp.target_calc") => "自動計算",

        (Lang::ZhTw, "comp.running") => "壓縮任務進行中",
        (Lang::ZhCn, "comp.running") => "压缩任务进行中",
        (Lang::En, "comp.running") => "Compression Running",
        (Lang::Ja, "comp.running") => "圧縮を実行中",

        // Tasks empty state & toast
        (Lang::ZhTw, "tasks.empty_sub") => "開始下載影音、批次轉檔或壓縮檔案後，所有背景進度與紀錄都會即時顯示在這裡。",
        (Lang::ZhCn, "tasks.empty_sub") => "开始下载影音、批量转档或压缩文件后，所有后台进度与记录都会实时显示在这里。",
        (Lang::En, "tasks.empty_sub") => "Start a download, batch conversion, or compression job to track progress and history here.",
        (Lang::Ja, "tasks.empty_sub") => "ダウンロード・変換・圧縮を開始すると、進捗と履歴がここに表示されます。",

        (Lang::ZhTw, "tasks.go_dl") => "前往影音下載",
        (Lang::ZhCn, "tasks.go_dl") => "前往影音下载",
        (Lang::En, "tasks.go_dl") => "Go to Downloader",
        (Lang::Ja, "tasks.go_dl") => "ダウンロードへ移動",

        (Lang::ZhTw, "tasks.cleared_msg") => "已清除已結束任務：",
        (Lang::ZhCn, "tasks.cleared_msg") => "已清除已结束任务：",
        (Lang::En, "tasks.cleared_msg") => "Cleared finished tasks: ",
        (Lang::Ja, "tasks.cleared_msg") => "完了タスクを削除しました: ",

        _ => "",
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_i18n_core_keys_all_languages() {
        let keys = [
            "app.subtitle", "nav.mmd", "nav.dl", "nav.conv", "nav.comp",
            "nav.tasks", "nav.settings", "set.ytdlp_ok", "set.about", "common.save",
            "mmd.src_title", "conv.drop_title", "comp.est_title", "tasks.open_dir",
            "toast.url_pasted", "toast.mmd_ready", "toast.mmd_queued", "toast.mmd_dl_started",
            "toast.need_url_or_file", "toast.invalid_trim", "toast.need_url", "toast.dl_queued",
            "toast.no_files", "toast.conv_queued", "toast.need_file", "toast.comp_queued",
            "toast.history_exported", "toast.settings_saved",
            "modal.type", "modal.format", "modal.source", "modal.created", "modal.output",
            "tasks.mmd_ok", "scale.auto", "mmd.audio_loaded",
            "set.ytdlp_ch_stable", "set.ytdlp_ch_nightly", "set.ytdlp_ch_master",
            "dlg.ok", "dlg.copy_error", "dlg.copied", "dlg.parse_failed", "dlg.input_needed",
            "dlg.dir_missing", "dlg.export_failed", "dlg.save_failed", "dlg.invalid_trim",
            "dl.view_queue", "dl.cancel", "dl.active_title",
            "conv.col_name", "conv.col_fmt", "conv.col_spec", "conv.col_dur",
            "conv.col_size", "conv.col_status", "conv.status_ready",
            "conv.audio_to_video_warn", "conv.cancel_batch", "conv.batch_running",
            "comp.m_size", "comp.m_dur", "comp.m_res", "comp.m_fps",
            "comp.m_vbr", "comp.m_abr", "comp.target_calc", "comp.running",
            "tasks.empty_sub", "tasks.go_dl", "tasks.cleared_msg",
        ];
        for lang in Lang::ALL {
            for k in keys {
                assert!(!tr(lang, k).is_empty(), "missing {k} for {:?}", lang);
            }
        }
    }
}
