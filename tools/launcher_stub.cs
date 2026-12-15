using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Win32;

namespace MmdLauncher
{
    internal sealed class SubStream : Stream
    {
        private readonly Stream _baseStream;
        private readonly long _offset;
        private readonly long _length;
        private long _position;

        public SubStream(Stream baseStream, long offset, long length)
        {
            _baseStream = baseStream;
            _offset = offset;
            _length = length;
            _position = 0;
            _baseStream.Seek(_offset, SeekOrigin.Begin);
        }

        public override bool CanRead { get { return true; } }
        public override bool CanSeek { get { return true; } }
        public override bool CanWrite { get { return false; } }
        public override long Length { get { return _length; } }

        public override long Position
        {
            get { return _position; }
            set { Seek(value, SeekOrigin.Begin); }
        }

        public override void Flush() { }

        public override int Read(byte[] buffer, int offset, int count)
        {
            long remaining = _length - _position;
            if (remaining <= 0) return 0;
            if (count > remaining) count = (int)remaining;
            if (_baseStream.Position != _offset + _position)
            {
                _baseStream.Seek(_offset + _position, SeekOrigin.Begin);
            }
            int read = _baseStream.Read(buffer, offset, count);
            _position += read;
            return read;
        }

        public override long Seek(long offset, SeekOrigin origin)
        {
            long target;
            switch (origin)
            {
                case SeekOrigin.Begin:
                    target = offset;
                    break;
                case SeekOrigin.Current:
                    target = _position + offset;
                    break;
                case SeekOrigin.End:
                    target = _length + offset;
                    break;
                default:
                    throw new ArgumentOutOfRangeException("origin");
            }
            if (target < 0) target = 0;
            if (target > _length) target = _length;
            _position = target;
            _baseStream.Seek(_offset + _position, SeekOrigin.Begin);
            return _position;
        }

        public override void SetLength(long value) { throw new NotSupportedException(); }
        public override void Write(byte[] buffer, int offset, int count) { throw new NotSupportedException(); }
    }

    internal sealed class SplashForm : Form
    {
        private readonly bool _isDark;
        private readonly Icon _appIcon;
        private readonly Bitmap _iconBitmap;
        private readonly System.Windows.Forms.Timer _animTimer;
        private float _phase;
        private int _progress = -1; // -1 = indeterminate
        private string _statusText = "正在載入應用程式元件...";
        private bool _fadingOut;

        private readonly Color _bgColor;
        private readonly Color _borderColor;
        private readonly Color _textColor;
        private readonly Color _mutedColor;
        private readonly Color _trackColor;
        private readonly Color _accentColor;
        private readonly Color _fillColor;
        private readonly float _scale;

        public SplashForm(string selfPath)
        {
            _isDark = IsDarkTheme();
            if (_isDark)
            {
                _bgColor = ColorTranslator.FromHtml("#232120");
                _borderColor = ColorTranslator.FromHtml("#3A3633");
                _textColor = ColorTranslator.FromHtml("#F5F1EC");
                _mutedColor = ColorTranslator.FromHtml("#C4BCB4");
                _trackColor = ColorTranslator.FromHtml("#362227");
                _accentColor = ColorTranslator.FromHtml("#E1A8B4");
                _fillColor = ColorTranslator.FromHtml("#AF485B");
            }
            else
            {
                _bgColor = ColorTranslator.FromHtml("#FAF8F5");
                _borderColor = ColorTranslator.FromHtml("#D4CDC5");
                _textColor = ColorTranslator.FromHtml("#262524");
                _mutedColor = ColorTranslator.FromHtml("#655F59");
                _trackColor = ColorTranslator.FromHtml("#EAD4D8");
                _accentColor = ColorTranslator.FromHtml("#AF485B");
                _fillColor = ColorTranslator.FromHtml("#AF485B");
            }

            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.CenterScreen;
            _scale = ComputeUiScale();
            ClientSize = new Size((int)Math.Round(440f * _scale), (int)Math.Round(230f * _scale));
            TopMost = true;
            ShowInTaskbar = true;
            DoubleBuffered = true;
            Text = "MMD Audio Downloader";
            BackColor = _bgColor;

            try
            {
                _appIcon = Icon.ExtractAssociatedIcon(selfPath);
                if (_appIcon != null)
                {
                    Icon = _appIcon;
                    int iconPx = Math.Max(48, (int)Math.Round(48f * _scale));
                    using (var large = new Icon(_appIcon, new Size(iconPx, iconPx)))
                    {
                        _iconBitmap = large.ToBitmap();
                    }
                }
            }
            catch { }

            ApplyRoundedRegion((int)Math.Round(24f * _scale));

            _animTimer = new System.Windows.Forms.Timer();
            _animTimer.Interval = 16;
            _animTimer.Tick += (s, e) =>
            {
                _phase += 0.06f;
                if (_phase > (float)(Math.PI * 200.0)) _phase = 0f;
                Invalidate();
            };
            _animTimer.Start();
        }

        private float ComputeUiScale()
        {
            float dpiScale = 1.0f;
            try
            {
                using (Graphics g = CreateGraphics())
                {
                    dpiScale = Math.Max(1.0f, g.DpiX / 96.0f);
                }
            }
            catch { }

            float extra = 1.0f;
            try
            {
                Rectangle bounds = Screen.PrimaryScreen.Bounds;
                float logicalW = bounds.Width / dpiScale;
                float logicalH = bounds.Height / dpiScale;
                if (logicalW > 2050f || logicalH > 1160f)
                {
                    float ratio = Math.Min(logicalW / 1920f, logicalH / 1080f);
                    extra = Math.Min(2.0f, Math.Max(1.0f, ratio));
                }
            }
            catch { }

            return dpiScale * extra;
        }

        private static bool IsDarkTheme()
        {
            try
            {
                object val = Registry.GetValue(
                    @"HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
                    "AppsUseLightTheme",
                    1
                );
                if (val is int)
                {
                    return ((int)val) == 0;
                }
            }
            catch { }
            return false;
        }

        private void ApplyRoundedRegion(int radius)
        {
            using (GraphicsPath path = CreateRoundedPath(new RectangleF(0, 0, Width, Height), radius))
            {
                Region = new Region(path);
            }
        }

        private static GraphicsPath CreateRoundedPath(RectangleF rect, float radius)
        {
            float d = radius * 2f;
            var path = new GraphicsPath();
            if (d > rect.Width) d = rect.Width;
            if (d > rect.Height) d = rect.Height;
            path.AddArc(rect.X, rect.Y, d, d, 180, 90);
            path.AddArc(rect.Right - d, rect.Y, d, d, 270, 90);
            path.AddArc(rect.Right - d, rect.Bottom - d, d, d, 0, 90);
            path.AddArc(rect.X, rect.Bottom - d, d, d, 90, 90);
            path.CloseFigure();
            return path;
        }

        public void SetState(int progress, string statusText)
        {
            if (IsDisposed || !IsHandleCreated) return;
            try
            {
                BeginInvoke((Action)(() =>
                {
                    if (IsDisposed) return;
                    _progress = progress;
                    if (!string.IsNullOrEmpty(statusText))
                    {
                        _statusText = statusText;
                    }
                    Invalidate();
                }));
            }
            catch { }
        }

        public void FadeOutAndClose()
        {
            if (IsDisposed || _fadingOut) return;
            _fadingOut = true;
            var fadeTimer = new System.Windows.Forms.Timer();
            fadeTimer.Interval = 16;
            fadeTimer.Tick += (s, e) =>
            {
                if (IsDisposed)
                {
                    fadeTimer.Stop();
                    fadeTimer.Dispose();
                    return;
                }
                double next = Opacity - 0.12;
                if (next <= 0.05)
                {
                    fadeTimer.Stop();
                    fadeTimer.Dispose();
                    _animTimer.Stop();
                    Close();
                }
                else
                {
                    Opacity = next;
                }
            };
            fadeTimer.Start();
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            base.OnPaint(e);
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TextRenderingHint = TextRenderingHint.ClearTypeGridFit;

            float s = _scale;
            // Card background & subtle tonal border
            using (GraphicsPath bgPath = CreateRoundedPath(new RectangleF(0.5f, 0.5f, Width - 1f, Height - 1f), 24f * s))
            {
                using (var bgBrush = new SolidBrush(_bgColor))
                {
                    g.FillPath(bgBrush, bgPath);
                }
                using (var borderPen = new Pen(_borderColor, 1.2f * s))
                {
                    g.DrawPath(borderPen, bgPath);
                }
            }

            float cx = Width / 2f;
            float cy = 70f * s;

            // Breathing tonal halo
            float pulse = (float)(0.5 + 0.5 * Math.Sin(_phase * 1.3f));
            float haloR = (34f + pulse * 5f) * s;
            using (var haloBrush = new SolidBrush(Color.FromArgb(34 + (int)(pulse * 18), _accentColor)))
            {
                g.FillEllipse(haloBrush, cx - haloR, cy - haloR, haloR * 2f, haloR * 2f);
            }

            // Rotating M3 progress arc
            float arcR = 33f * s;
            float startAngle = (_phase * 95f) % 360f;
            float sweepAngle = 85f + 45f * (float)(0.5 + 0.5 * Math.Sin(_phase * 1.1f));
            using (var arcPen = new Pen(_accentColor, 3f * s))
            {
                arcPen.StartCap = LineCap.Round;
                arcPen.EndCap = LineCap.Round;
                g.DrawArc(arcPen, cx - arcR, cy - arcR, arcR * 2f, arcR * 2f, startAngle, sweepAngle);
            }

            // App icon centered inside halo
            if (_iconBitmap != null)
            {
                float iconSize = 44f * s;
                g.DrawImage(_iconBitmap, cx - iconSize / 2f, cy - iconSize / 2f, iconSize, iconSize);
            }

            // Title
            using (var titleFont = new Font("Microsoft JhengHei UI", 13.5f * s, FontStyle.Bold, GraphicsUnit.Pixel))
            using (var titleBrush = new SolidBrush(_textColor))
            using (var sf = new StringFormat { Alignment = StringAlignment.Center })
            {
                g.DrawString("MMD Audio Downloader", titleFont, titleBrush, new RectangleF(24f * s, 118f * s, Width - 48f * s, 28f * s), sf);
            }

            // Status text
            using (var statusFont = new Font("Microsoft JhengHei UI", 12.5f * s, FontStyle.Regular, GraphicsUnit.Pixel))
            using (var statusBrush = new SolidBrush(_mutedColor))
            using (var sf = new StringFormat { Alignment = StringAlignment.Center })
            {
                g.DrawString(_statusText, statusFont, statusBrush, new RectangleF(24f * s, 148f * s, Width - 48f * s, 24f * s), sf);
            }

            // M3 pill progress bar
            RectangleF trackRect = new RectangleF(52f * s, 184f * s, Width - 104f * s, 7f * s);
            float trackRadius = 3.5f * s;
            using (GraphicsPath trackPath = CreateRoundedPath(trackRect, trackRadius))
            using (var trackBrush = new SolidBrush(_trackColor))
            {
                g.FillPath(trackBrush, trackPath);
            }

            if (_progress >= 0)
            {
                float ratio = Math.Max(0f, Math.Min(1f, _progress / 100f));
                float fillW = Math.Max(7f * s, trackRect.Width * ratio);
                RectangleF fillRect = new RectangleF(trackRect.X, trackRect.Y, fillW, trackRect.Height);
                using (GraphicsPath fillPath = CreateRoundedPath(fillRect, trackRadius))
                using (var fillBrush = new SolidBrush(_fillColor))
                {
                    g.FillPath(fillBrush, fillPath);
                }
            }
            else
            {
                float segW = trackRect.Width * 0.34f;
                float cycle = (_phase * 0.42f) % 1.0f;
                float x = trackRect.X + (trackRect.Width + segW) * cycle - segW;
                float left = Math.Max(trackRect.X, x);
                float right = Math.Min(trackRect.Right, x + segW);
                if (right > left)
                {
                    RectangleF fillRect = new RectangleF(left, trackRect.Y, right - left, trackRect.Height);
                    using (GraphicsPath fillPath = CreateRoundedPath(fillRect, trackRadius))
                    using (var fillBrush = new SolidBrush(_fillColor))
                    {
                        g.FillPath(fillBrush, fillPath);
                    }
                }
            }
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                if (_animTimer != null) _animTimer.Dispose();
                if (_iconBitmap != null) _iconBitmap.Dispose();
                if (_appIcon != null) _appIcon.Dispose();
            }
            base.Dispose(disposing);
        }
    }

    internal static class Program
    {
        private const int TrailerSize = 48;
        private const string ExpectedMagic = "MMDPACKV1";
        private const string TargetExeName = "MMD_Audio_Downloader.exe";

        [DllImport("user32.dll")]
        private static extern bool SetProcessDpiAwarenessContext(IntPtr dpiContext);

        [DllImport("user32.dll")]
        private static extern bool SetProcessDPIAware();

        private static void EnableDpiAwareness()
        {
            try
            {
                if (SetProcessDpiAwarenessContext(new IntPtr(-4))) return;
            }
            catch { }
            try
            {
                SetProcessDPIAware();
            }
            catch { }
        }

        [STAThread]
        private static int Main(string[] args)
        {
            EnableDpiAwareness();
            string selfPath = Assembly.GetExecutingAssembly().Location;
            long payloadOffset;
            long payloadLength;
            string buildId;

            try
            {
                ReadTrailer(selfPath, out payloadOffset, out payloadLength, out buildId);
            }
            catch (Exception ex)
            {
                MessageBox.Show(
                    "無法讀取程式封裝資訊：\n" + ex.Message,
                    "MMD Audio Downloader",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Error
                );
                return 1;
            }

            string localAppData = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            string runtimeRoot = Path.Combine(localAppData, "MMD_Audio_Downloader", "runtime");
            string cacheDir = Path.Combine(runtimeRoot, buildId);
            string readyMarker = Path.Combine(cacheDir, ".ready");
            string targetExe = Path.Combine(cacheDir, TargetExeName);

            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);

            string eventName = "Local\\MMD_Audio_Downloader_Ready_" + Guid.NewGuid().ToString("N");
            Exception launchError = null;

            using (var readyEvent = new EventWaitHandle(false, EventResetMode.ManualReset, eventName))
            using (var splash = new SplashForm(selfPath))
            {
                splash.Shown += (s, e) =>
                {
                    Task.Run(() =>
                    {
                        try
                        {
                            if (!File.Exists(readyMarker) || !File.Exists(targetExe))
                            {
                                splash.SetState(0, "正在初次初始化執行環境 (僅首次啟動需要)...");
                                ExtractPayload(selfPath, payloadOffset, payloadLength, runtimeRoot, cacheDir, pct =>
                                {
                                    splash.SetState(pct, string.Format("正在初次初始化執行環境... {0}%", pct));
                                });
                            }

                            if (!File.Exists(targetExe))
                            {
                                throw new FileNotFoundException("找不到主程式檔案。", targetExe);
                            }

                            splash.SetState(-1, "正在載入應用程式元件...");

                            Process childProc = LaunchTarget(targetExe, args, eventName);
                            if (childProc != null)
                            {
                                int waitedMs = 0;
                                while (waitedMs < 15000)
                                {
                                    if (readyEvent.WaitOne(50))
                                    {
                                        break;
                                    }
                                    if (childProc.HasExited)
                                    {
                                        break;
                                    }
                                    waitedMs += 50;
                                }
                            }
                        }
                        catch (Exception ex)
                        {
                            launchError = ex;
                        }
                        finally
                        {
                            if (!splash.IsDisposed && splash.IsHandleCreated)
                            {
                                try
                                {
                                    splash.BeginInvoke((Action)(() => splash.FadeOutAndClose()));
                                }
                                catch { }
                            }
                        }
                    });
                };

                Application.Run(splash);
            }

            if (launchError != null)
            {
                MessageBox.Show(
                    "啟動應用程式失敗：\n" + launchError.Message,
                    "MMD Audio Downloader",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Error
                );
                return 1;
            }

            return 0;
        }

        private static void ReadTrailer(string selfPath, out long offset, out long length, out string buildId)
        {
            using (var fs = new FileStream(selfPath, FileMode.Open, FileAccess.Read, FileShare.Read))
            {
                if (fs.Length < TrailerSize)
                {
                    throw new InvalidDataException("檔案過小，缺少封裝標尾。");
                }
                fs.Seek(-TrailerSize, SeekOrigin.End);
                byte[] buf = new byte[TrailerSize];
                int total = 0;
                while (total < TrailerSize)
                {
                    int n = fs.Read(buf, total, TrailerSize - total);
                    if (n <= 0) break;
                    total += n;
                }
                if (total != TrailerSize)
                {
                    throw new InvalidDataException("無法完整讀取封裝標尾。");
                }

                string magic = Encoding.ASCII.GetString(buf, 32, 16).TrimEnd('\0');
                if (magic != ExpectedMagic)
                {
                    throw new InvalidDataException("封裝格式識別碼不符。");
                }

                offset = BitConverter.ToInt64(buf, 0);
                length = BitConverter.ToInt64(buf, 8);
                buildId = Encoding.ASCII.GetString(buf, 16, 16).TrimEnd('\0').Trim();

                if (offset <= 0 || length <= 0 || offset + length + TrailerSize != fs.Length || string.IsNullOrEmpty(buildId))
                {
                    throw new InvalidDataException("封裝偏移或大小無效。");
                }
            }
        }

        private static void ExtractPayload(
            string selfPath,
            long payloadOffset,
            long payloadLength,
            string runtimeRoot,
            string cacheDir,
            Action<int> reportProgress)
        {
            Directory.CreateDirectory(runtimeRoot);
            string tmpDir = cacheDir + ".tmp." + Process.GetCurrentProcess().Id;
            if (Directory.Exists(tmpDir))
            {
                Directory.Delete(tmpDir, true);
            }
            Directory.CreateDirectory(tmpDir);

            string fullTmpRoot = Path.GetFullPath(tmpDir);
            if (!fullTmpRoot.EndsWith(Path.DirectorySeparatorChar.ToString()))
            {
                fullTmpRoot += Path.DirectorySeparatorChar;
            }

            using (var fs = new FileStream(selfPath, FileMode.Open, FileAccess.Read, FileShare.Read))
            using (var sub = new SubStream(fs, payloadOffset, payloadLength))
            using (var archive = new ZipArchive(sub, ZipArchiveMode.Read))
            {
                int totalEntries = archive.Entries.Count;
                int processed = 0;
                int lastPct = -1;

                foreach (ZipArchiveEntry entry in archive.Entries)
                {
                    string relPath = entry.FullName.Replace('/', Path.DirectorySeparatorChar);
                    string destPath = Path.GetFullPath(Path.Combine(tmpDir, relPath));
                    if (!destPath.StartsWith(fullTmpRoot, StringComparison.OrdinalIgnoreCase))
                    {
                        throw new InvalidDataException("偵測到不安全的壓縮路徑: " + entry.FullName);
                    }

                    if (string.IsNullOrEmpty(entry.Name))
                    {
                        Directory.CreateDirectory(destPath);
                    }
                    else
                    {
                        string parent = Path.GetDirectoryName(destPath);
                        if (!string.IsNullOrEmpty(parent))
                        {
                            Directory.CreateDirectory(parent);
                        }
                        using (Stream entryStream = entry.Open())
                        using (var outFile = new FileStream(destPath, FileMode.Create, FileAccess.Write, FileShare.None))
                        {
                            entryStream.CopyTo(outFile, 65536);
                        }
                    }

                    processed++;
                    if (totalEntries > 0)
                    {
                        int pct = (int)((processed * 100L) / totalEntries);
                        if (pct != lastPct)
                        {
                            lastPct = pct;
                            reportProgress(pct);
                        }
                    }
                }
            }

            string tmpExe = Path.Combine(tmpDir, TargetExeName);
            if (!File.Exists(tmpExe))
            {
                throw new FileNotFoundException("解壓縮後找不到主程式。", tmpExe);
            }

            File.WriteAllText(Path.Combine(tmpDir, ".ready"), "ok\n", Encoding.UTF8);

            if (Directory.Exists(cacheDir))
            {
                if (File.Exists(Path.Combine(cacheDir, ".ready")) && File.Exists(Path.Combine(cacheDir, TargetExeName)))
                {
                    try { Directory.Delete(tmpDir, true); } catch { }
                    return;
                }
                Directory.Delete(cacheDir, true);
            }

            Directory.Move(tmpDir, cacheDir);

            // Clean up older buildId directories
            try
            {
                string currentName = Path.GetFileName(cacheDir);
                foreach (string dir in Directory.GetDirectories(runtimeRoot))
                {
                    string name = Path.GetFileName(dir);
                    if (!string.Equals(name, currentName, StringComparison.OrdinalIgnoreCase)
                        && !name.Contains(".tmp."))
                    {
                        try { Directory.Delete(dir, true); } catch { }
                    }
                }
            }
            catch { }
        }

        private static Process LaunchTarget(string targetExe, string[] args, string readyEventName)
        {
            var psi = new ProcessStartInfo
            {
                FileName = targetExe,
                Arguments = BuildArguments(args),
                UseShellExecute = false
            };
            psi.EnvironmentVariables["MMD_SPLASH_READY_EVENT"] = readyEventName;
            return Process.Start(psi);
        }

        private static string BuildArguments(string[] args)
        {
            if (args == null || args.Length == 0) return string.Empty;
            var sb = new StringBuilder();
            for (int i = 0; i < args.Length; i++)
            {
                if (i > 0) sb.Append(' ');
                sb.Append(QuoteArg(args[i]));
            }
            return sb.ToString();
        }

        private static string QuoteArg(string arg)
        {
            if (string.IsNullOrEmpty(arg)) return "\"\"";
            if (arg.IndexOfAny(new[] { ' ', '\t', '\n', '\v', '"' }) < 0) return arg;
            var sb = new StringBuilder();
            sb.Append('"');
            int backslashes = 0;
            for (int i = 0; i < arg.Length; i++)
            {
                char c = arg[i];
                if (c == '\\')
                {
                    backslashes++;
                }
                else if (c == '"')
                {
                    sb.Append('\\', backslashes * 2 + 1);
                    sb.Append('"');
                    backslashes = 0;
                }
                else
                {
                    if (backslashes > 0)
                    {
                        sb.Append('\\', backslashes);
                        backslashes = 0;
                    }
                    sb.Append(c);
                }
            }
            if (backslashes > 0) sb.Append('\\', backslashes * 2);
            sb.Append('"');
            return sb.ToString();
        }
    }
}
