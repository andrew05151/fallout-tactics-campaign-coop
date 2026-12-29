// The co-op launcher window: Host and Guest (the artwork's own panels), and below them Solo Play, the Network Helper, the debug logging
// box and the logs folder.  A game start runs packaging\alpha02\alpha02_launch.py (the program StartHost.cmd and StartGuest.cmd run)
// with the bundled Python, through alpha02_gui_session.py, which only sends what the console window would have shown into a file.  The
// session process owns the game, its workers and its logs; this window can be closed at any time without touching them.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;

[assembly: AssemblyTitle("Fallout Tactics: Co-op 1.4")]
[assembly: AssemblyProduct("Fallout Tactics: Co-op 1.4")]
[assembly: AssemblyVersion("1.4.0.0")]
[assembly: AssemblyFileVersion("1.4.0.0")]

namespace FalloutCoop
{
    internal static class LauncherProgram
    {
        internal const string Title = "Fallout Tactics: Co-op 1.4";

        [STAThread]
        private static void Main()
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            string app = Path.GetDirectoryName(Application.ExecutablePath);      // the installed game folder is the launcher's own folder
            List<string> missing = new List<string>();
            foreach (string name in new string[] { "BOS.exe", @"coop-runtime\python\python.exe", @"packaging\alpha02\alpha02_launch.py",
                     @"packaging\alpha02\alpha02_gui_session.py", @"packaging\windows\Fallout_Coop_Launcher.png" })
                if (!File.Exists(Path.Combine(app, name))) missing.Add(name);
            if (missing.Count > 0)
            {
                MessageBox.Show("Start the launcher from an installed co-op game folder (run Fallout Tactics Co-op Setup.exe first).\n\n" +
                    "Missing in " + app + ":\n" + string.Join("\n", missing.ToArray()), Title,
                    MessageBoxButtons.OK, MessageBoxIcon.Error);
                Environment.Exit(1);
            }
            Application.Run(new LauncherForm(app));
        }
    }

    // A button that is the artwork's own panel: it paints that part of the picture, lit when pointed at or focused.
    internal class ArtButton : Button
    {
        private readonly Bitmap art;
        private bool hot, down;
        internal ArtButton(Bitmap art, Rectangle bounds, string name)
        {
            this.art = art; Bounds = bounds; AccessibleName = name; Text = ""; Cursor = Cursors.Hand;
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer, true);
        }
        protected override void OnMouseEnter(EventArgs e) { hot = true; Invalidate(); base.OnMouseEnter(e); }
        protected override void OnMouseLeave(EventArgs e) { hot = down = false; Invalidate(); base.OnMouseLeave(e); }
        protected override void OnMouseDown(MouseEventArgs e) { down = true; Invalidate(); base.OnMouseDown(e); }
        protected override void OnMouseUp(MouseEventArgs e) { down = false; Invalidate(); base.OnMouseUp(e); }
        protected override void OnGotFocus(EventArgs e) { Invalidate(); base.OnGotFocus(e); }
        protected override void OnLostFocus(EventArgs e) { Invalidate(); base.OnLostFocus(e); }
        protected override void OnEnabledChanged(EventArgs e) { hot = down = false; Cursor = Enabled ? Cursors.Hand : Cursors.Default; Invalidate(); base.OnEnabledChanged(e); }
        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.DrawImage(art, new Rectangle(0, 0, Width, Height), Bounds, GraphicsUnit.Pixel);
            if (!Enabled)
                using (SolidBrush shade = new SolidBrush(Color.FromArgb(135, 0, 8, 0))) g.FillRectangle(shade, ClientRectangle);
            else if (hot || (Focused && ShowFocusCues))
            {
                using (SolidBrush light = new SolidBrush(Color.FromArgb(down ? 70 : 38, 190, 255, 130))) g.FillRectangle(light, ClientRectangle);
                using (Pen edge = new Pen(Color.FromArgb(220, 205, 255, 150), 3)) g.DrawRectangle(edge, 1, 1, Width - 3, Height - 3);
            }
        }
    }

    internal class LauncherForm : Form
    {
        private const int PanelUnits = 240;
        private static readonly Color Ink = Color.FromArgb(158, 255, 105);
        private static readonly Color Dim = Color.FromArgb(104, 178, 76);
        private static readonly Color Back = Color.FromArgb(5, 24, 7);
        private static readonly Color Bad = Color.FromArgb(255, 140, 95);

        private readonly string app;
        private readonly LogNeeds needs;
        private readonly float scale;
        private readonly Bitmap art;
        private readonly ArtButton host, guest;
        private readonly Button solo, helper;
        private readonly CheckBox debug;
        private readonly Label status, detail;
        private readonly Button openLogs;
        private readonly System.Windows.Forms.Timer watch = new System.Windows.Forms.Timer();
        private Process session;
        private string sessionLog, role;
        private DateTime started;
        private readonly HashSet<string> offered = new HashSet<string>(StringComparer.OrdinalIgnoreCase);   // crash reports
        private readonly Size designed;          // the window inside, as laid out

        internal LauncherForm(string app)
        {
            this.app = app; needs = LogNeedsOf(app);
            scale = Common.Scale(PanelUnits);
            Text = LauncherProgram.Title;
            AutoScaleMode = AutoScaleMode.None;
            FormBorderStyle = FormBorderStyle.FixedSingle;
            MaximizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            BackColor = Back; ForeColor = Ink;
            ClientSize = designed = new Size(S(1448), S(1086 + PanelUnits));
            DoubleBuffered = true;
            art = Common.Artwork(Path.Combine(app, @"packaging\windows\Fallout_Coop_Launcher.png"), S(1448), S(1086));
            try { Icon = System.Drawing.Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch (Exception) { }

            host = new ArtButton(art, Box(62, 354, 444, 694), "Launch Co-op as Host");
            guest = new ArtButton(art, Box(993, 354, 1377, 694), "Launch Co-op as Guest");
            Controls.Add(host); Controls.Add(guest);
            status = AddLabel("Choose how to start.", 40, 1094, 1368, 46, 30, FontStyle.Bold, Ink);
            detail = AddLabel("Logs are written to the \"" + Common.LogFolderName + "\" folder on your Desktop.", 40, 1142, 1368, 88, 22, FontStyle.Regular, Dim);
            solo = AddButton("Solo Play", 40, 1240, 270, 1298);
            helper = AddButton("Network Helper", 290, 1240, 610, 1298);
            debug = new CheckBox();                       // off at every start: it is never remembered
            debug.Text = "Debug logging"; debug.Bounds = Box(650, 1240, 1000, 1298); debug.ForeColor = Ink; debug.BackColor = Back;
            debug.Font = Common.TextFont(scale, 23, FontStyle.Regular); Controls.Add(debug);
            openLogs = AddButton("Open logs folder", 1108, 1240, 1408, 1298);

            host.Click += delegate { Launch("host"); };
            guest.Click += delegate { Launch("guest"); };
            solo.Click += delegate { Launch("solo"); };
            helper.Click += delegate { NetworkHelper(); };
            openLogs.Click += delegate { OpenLogs(); };
            // read ahead, so that Host and Guest do not wait for it
            ThreadPool.QueueUserWorkItem(delegate { DirectPlay.Check(); });
            watch.Interval = 500; watch.Tick += delegate { Observe(); };
        }

        private Button AddButton(string text, int left, int top, int right, int bottom)
        {
            ThemeButton button = new ThemeButton(Ink, Back);
            button.Text = text; button.Bounds = Box(left, top, right, bottom); button.Font = Common.TextFont(scale, 23, FontStyle.Regular);
            button.FlatAppearance.BorderSize = 1; Controls.Add(button); return button;
        }

        // The released Network Helper, as its own program: this window starts it and brings it to the front, and never stops it.
        [DllImport("user32.dll")] private static extern bool ShowWindow(IntPtr window, int command);
        [DllImport("user32.dll")] private static extern bool SetForegroundWindow(IntPtr window);
        [DllImport("user32.dll")] private static extern bool IsIconic(IntPtr window);

        private void NetworkHelper()
        {
            const string name = "FalloutTacticsCOOPNetworkHelper";
            try
            {
                Process[] already = Process.GetProcessesByName(name);
                foreach (Process running in already)
                    if (running.MainWindowHandle != IntPtr.Zero)
                    {
                        if (IsIconic(running.MainWindowHandle)) ShowWindow(running.MainWindowHandle, 9);      // restore
                        SetForegroundWindow(running.MainWindowHandle);
                        return;
                    }
                if (already.Length > 0)      // it unpacks itself for a few seconds before its window appears
                {
                    if (session == null) Say("The Network Helper is starting.", "Its window appears in a moment.", Ink);
                    return;
                }
                string program = Path.Combine(app, @"packaging\windows\" + name + ".exe");
                ProcessStartInfo start = new ProcessStartInfo(program);
                start.UseShellExecute = true; start.WorkingDirectory = Path.GetDirectoryName(program);
                Process.Start(start);
                if (session == null) Say("The Network Helper is starting.", "It stays open on its own; close it in its own window.", Ink);
            }
            catch (Exception failure) { Say("The Network Helper could not be started.", failure.Message, Bad); }
        }

        // The log folder of the current run.  What the session needs of it is what alpha02_launch.py requires of the --logs folder it is given
        // and never replaces: a folder of its own that is not redirected, with "sessions" in it that can be written and listed (and the 256 MiB
        // free of create_session), apart from the game folder and from the checkpoint folder it derives from the game folder
        // (app.parent / (app.name + "-checkpoints")).  This program writes its own session logs in "launcher".
        // A launch chooses it once (Common.StartRun tries the earlier choice again and replaces it if it no longer passes) and the run keeps
        // it: the --logs argument, the archive lookup, the report and Open logs folder all read runRoot.  Before the first launch Open logs
        // folder chooses (and checks) a folder for itself; the launch checks it again.
        private string runRoot;
        private string LogRoot() { return runRoot != null ? runRoot : Common.LogRoot(needs); }

        private static LogNeeds LogNeedsOf(string app)
        {
            string parent = Path.GetDirectoryName(app);
            string checkpoints = Path.Combine(parent == null ? app : parent, Path.GetFileName(app) + "-checkpoints");
            return new LogNeeds { Subfolders = new string[] { "launcher", "sessions" }, Apart = new string[] { app, checkpoints, app.TrimEnd('\\') + " Solo" }, FreeBytes = 256L * 1024 * 1024 };
        }

        private int S(int units) { return Common.Px(scale, units); }
        private Rectangle Box(int left, int top, int right, int bottom) { return new Rectangle(S(left), S(top), S(right) - S(left), S(bottom) - S(top)); }

        private Label AddLabel(string text, int x, int y, int w, int h, int size, FontStyle style, Color color)
        {
            Label l = new Label(); l.Text = text; l.Bounds = new Rectangle(S(x), S(y), S(w), S(h)); l.BackColor = Back; l.ForeColor = color;
            l.Font = Common.TextFont(scale, size, style); l.UseMnemonic = false; Controls.Add(l); return l;
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            base.OnPaint(e);
            e.Graphics.DrawImageUnscaled(art, 0, 0);
            using (Pen line = new Pen(Color.FromArgb(55, 120, 45), 1)) e.Graphics.DrawLine(line, 0, S(1086), ClientSize.Width, S(1086));
        }

        private void OpenLogs()
        {
            try { Directory.CreateDirectory(LogRoot()); Process.Start("explorer.exe", Common.Quote(LogRoot())); }
            catch (Exception failure) { Say("The log folder could not be opened.", failure.Message, Bad); }
        }

        private void Launch(string chosen)
        {
            if (session != null) return;
            string game = chosen == "solo" ? app.TrimEnd('\\') + " Solo" : app;
            if (chosen == "solo" && !File.Exists(Path.Combine(game, "coop-solo.json")))
            {
                Say("Solo Play is not set up.", "Run Fallout Tactics Co-op Setup again, choose this game folder and tick Solo Play.", Bad);
                MessageBox.Show(this, "Solo Play is not set up.\n\nRun Fallout Tactics Co-op Setup again (the download), choose this game folder\n" +
                    app + "\nas the co-op game folder and tick \"Also set up Solo Play\".", Text, MessageBoxButtons.OK, MessageBoxIcon.Information);
                return;
            }
            if (chosen == "solo" && !Common.MadeFor(game, app))
            {
                Say("Solo Play is not set up for this game.", game + " belongs to another co-op installation.", Bad);
                MessageBox.Show(this, "The folder\n" + game + "\nbelongs to another co-op installation, so it is not started from here.\n\n" +
                    "For Solo Play with this version, install it in a folder with another name and tick \"Also set up Solo Play\".",
                    Text, MessageBoxButtons.OK, MessageBoxIcon.Information);
                return;
            }
            // Host and Guest need DirectPlay; Solo Play does not.  Only a clear "off" asks; an unknown state starts as always.
            // The first answer of Windows can take 10 s, and the window does not respond meanwhile: say so first.
            string wasHeadline = status.Text, wasDetail = detail.Text; Color wasColor = status.ForeColor;
            if (chosen != "solo" && !DirectPlay.Answered)
            {
                Say("Checking Windows for DirectPlay...", "This can take a few seconds the first time.", Ink);
                status.Update(); detail.Update();
            }
            DirectPlay.State play = chosen == "solo" ? DirectPlay.State.On : DirectPlay.Check();
            Say(wasHeadline, wasDetail, wasColor);
            List<string> directPlay = new List<string>();
            if (play == DirectPlay.State.Off)
                using (DirectPlayOffer offer = new DirectPlayOffer(Text, "Start anyway", delegate(string line) { directPlay.Add(line); }))
                    if (offer.ShowDialog(this) != DialogResult.Ignore) return;
            if (play != DirectPlay.State.On) directPlay.Insert(0, "DirectPlay: " + (play == DirectPlay.State.Off ? "off" : "unknown"));
            try
            {
                runRoot = Common.StartRun(needs);
                string logs = Path.Combine(runRoot, "launcher");
                Directory.CreateDirectory(logs);
                role = chosen; started = DateTime.UtcNow;
                sessionLog = Path.Combine(logs, chosen + "-" + Common.Stamp() + ".log");
                string folder = Path.Combine(app, @"packaging\alpha02");
                ProcessStartInfo start = new ProcessStartInfo();
                start.FileName = Path.Combine(app, @"coop-runtime\python\python.exe");
                // After the log path: the arguments of StartHost.cmd / StartGuest.cmd, the same interpreter options (no bytecode files in the game
                // folder, UTF-8 text files) and the logs folder chosen above, so that the session writes where this program looks for its logs.
                start.Arguments = "-B -X utf8 " + Common.Command(Path.Combine(folder, "alpha02_gui_session.py"), sessionLog, "--app", game, "--role", chosen,
                    "--logs", runRoot) + (debug.Checked ? " --debug" : "");
                start.WorkingDirectory = folder;
                start.UseShellExecute = false; start.CreateNoWindow = true;
                start.EnvironmentVariables["FOT_ALPHA02_APP"] = game;
                File.WriteAllText(sessionLog, LauncherProgram.Title + "  " + started.ToString("u") + "\r\n> " + start.FileName + " " + start.Arguments + "\r\n",
                    new UTF8Encoding(false));
                foreach (string line in directPlay) File.AppendAllText(sessionLog, line + "\r\n", new UTF8Encoding(false));
                session = Process.Start(start);
                Toggle(false);
                Say("Starting as " + Title() + "...", "The game window appears shortly.  Session log: " + sessionLog, Ink);
                watch.Start();
            }
            catch (Exception failure)
            {
                session = null; Toggle(true);
                Say("The game could not be started.", failure.Message, Bad);
                MessageBox.Show(this, "The game could not be started.\n\n" + failure.Message, Text, MessageBoxButtons.OK, MessageBoxIcon.Error);
            }
        }

        private string Title() { return role == "host" ? "Host" : role == "guest" ? "Guest" : "Solo Play"; }

        private void Toggle(bool on) { host.Enabled = guest.Enabled = solo.Enabled = debug.Enabled = on; }

        // Each crash report written since this start is offered once.  This session's own is offered at once.  A start also writes the
        // report of an earlier crash that was left behind (alpha02_crash.py says so in the report): that question waits until no game is
        // running, so that it cannot open behind the full-screen game, and it does not use up the offer for this session's own.
        private const string EarlierCrash = "left behind by an earlier start";

        private static bool Waits(string report)
        {
            try
            {
                string text = File.ReadAllText(report);
                return text.Length == 0 || text.Contains(EarlierCrash);       // empty: still being written
            }
            catch (IOException) { return true; }
            catch (UnauthorizedAccessException) { return true; }
        }

        private bool CrashReports()
        {
            if (runRoot == null) return false;
            string folder = Path.Combine(runRoot, "crashes"), found = null;
            try
            {
                if (Directory.Exists(folder))
                    foreach (string report in Directory.GetFiles(folder, "crash-*.txt"))
                        if (File.GetCreationTimeUtc(report) >= started && !offered.Contains(report) && (session == null || !Waits(report)))
                            found = report;
            }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
            if (found == null) return false;
            offered.Add(found);
            WindowState = FormWindowState.Normal; Activate();
            if (MessageBox.Show(this, "A crash report of the game was written:\n" + found + "\n\nOpen the folder with the report?",
                    Text, MessageBoxButtons.YesNo, MessageBoxIcon.Warning) != DialogResult.Yes) return true;
            try { Process.Start("explorer.exe", "/select," + Common.Quote(found)); }
            catch (Exception failure) { Say("The folder could not be opened.", failure.Message, Bad); }
            return true;
        }

        // The session is over: report how it ended, then ask about every report not offered yet.
        private void Ended(int code, bool closed, string note)
        {
            Report(code, closed, note);
            while (CrashReports()) { }
        }

        private void Observe()
        {
            if (session == null) return;
            CrashReports();
            if (session == null) return;
            List<string> messages = Messages();
            string latest = messages.Count > 0 ? messages[messages.Count - 1] : "";
            if (!session.HasExited)
            {
                string note = latest.Length > 0 && !latest.StartsWith("Co-op: automatic logs") ? latest : (debug.Checked ? "Debug logging is on.  " : "") + "Session log: " + sessionLog;
                if (DateTime.UtcNow - started > TimeSpan.FromSeconds(8)) Say("Running as " + Title() + ".  You can leave this window open.", note, Ink);
                return;
            }
            int code = session.ExitCode;
            watch.Stop(); session.Dispose(); session = null;
            bool closed = HasClosingLine();
            if (code == 0 || closed) { Ended(code, closed, ""); return; }
            // The check starts another process: it runs beside the window, and the buttons stay off until the report is shown.
            Say("The " + Title() + " session ended unexpectedly (code " + code + ").", "Checking the runtime...", Bad);
            Thread check = new Thread(delegate()
            {
                string note = EarlyEnd(code);
                try { if (IsHandleCreated && !IsDisposed) BeginInvoke((MethodInvoker)delegate { Ended(code, false, note); }); }
                catch (InvalidOperationException) { }      // the window was closed while the check ran (ObjectDisposedException included)
            });
            check.IsBackground = true;
            check.Start();
        }

        // The closing line of alpha02_gui_session.py: without it this start's log does not hold the whole session.
        private bool HasClosingLine()
        {
            foreach (string line in Lines()) if (line.StartsWith("Launcher session exit code")) return true;
            return false;
        }

        private void Report(int code, bool closed, string note)
        {
            Toggle(true);
            Refit();
            string archive = Archive();
            string gap = closed ? "" : "The launcher's own log of this start is incomplete.  ";
            if (code == 0)
            {
                Say(Title() + " session ended.", gap + (archive.Length > 0 ? "Session logs: " + archive : "Logs are in " + LogRoot()), Ink);
                return;
            }
            List<string> messages = Messages();
            string said = messages.Count > 0 ? string.Join("\n", messages.GetRange(Math.Max(0, messages.Count - 3), Math.Min(3, messages.Count)).ToArray())
                : note.Length > 0 ? "" : Tail(6);
            if (note.Length > 0) said = (said.Length > 0 ? said + "\n\n" : "") + note;
            Say("The " + Title() + " session reported a problem (code " + code + ").", said.Replace("\n", "  "), Bad);
            WindowState = FormWindowState.Normal; Activate();
            MessageBox.Show(this, "The " + Title() + " session reported a problem (code " + code + ").\n\n" + said + "\n\n" + gap + "Session log:\n" + sessionLog +
                (archive.Length > 0 ? "\n\nSession archive:\n" + archive : "") + "\n\nPlease keep these files.", Text, MessageBoxButtons.OK, MessageBoxIcon.Error);
        }

        private string[] Lines()
        {
            try
            {
                using (FileStream stream = new FileStream(sessionLog, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
                {
                    if (stream.Length > 65536) stream.Seek(-65536, SeekOrigin.End);
                    using (StreamReader reader = new StreamReader(stream, Encoding.UTF8))
                        return reader.ReadToEnd().Split(new char[] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries);
                }
            }
            catch (IOException) { return new string[0]; }
            catch (UnauthorizedAccessException) { return new string[0]; }
        }

        // The lines the existing launcher addresses to the player.
        private List<string> Messages()
        {
            List<string> said = new List<string>();
            foreach (string line in Lines()) if (line.StartsWith("Co-op: ")) said.Add(line);
            return said;
        }

        // A session process that dies before the wrapper can report (a damaged runtime or script) leaves only the header above.  Record
        // the exit code and, in a separate short process whose output can be captured, whether the runtime and the scripts still load.
        // Returns the diagnosis for the error box, whether or not the log can still take it.
        private string EarlyEnd(int code)
        {
            string note = "The session process ended with code " + code + " without its closing line.\r\nRuntime check: " + Probe();
            try { File.AppendAllText(sessionLog, note + "\r\n", new UTF8Encoding(false)); }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
            return note.Replace("\r", "");
        }

        private string Probe()
        {
            try
            {
                string folder = Path.Combine(app, @"packaging\alpha02");
                ProcessStartInfo start = new ProcessStartInfo();
                start.FileName = Path.Combine(app, @"coop-runtime\python\python.exe");
                start.Arguments = Common.Command("-B", "-c", "import alpha02_gui_session, alpha02_launch; print('the runtime and the launcher scripts load')");
                start.WorkingDirectory = folder;
                start.UseShellExecute = false; start.CreateNoWindow = true;
                start.RedirectStandardInput = start.RedirectStandardOutput = start.RedirectStandardError = true;
                StringBuilder said = new StringBuilder();
                using (Process check = new Process())
                {
                    check.StartInfo = start;
                    DataReceivedEventHandler keep = delegate(object s, DataReceivedEventArgs e) { if (e.Data != null) lock (said) said.AppendLine(e.Data); };
                    check.OutputDataReceived += keep; check.ErrorDataReceived += keep;
                    check.Start(); check.StandardInput.Close(); check.BeginOutputReadLine(); check.BeginErrorReadLine();
                    if (!check.WaitForExit(20000)) { check.Kill(); return "no answer within 20 seconds"; }
                    check.WaitForExit();
                    lock (said) return "exit code " + check.ExitCode + "\r\n" + said.ToString().TrimEnd();
                }
            }
            catch (Exception failure) { return "the runtime could not be started: " + failure.Message; }
        }

        private string Tail(int count)
        {
            string[] lines = Lines();
            int from = Math.Max(0, lines.Length - count);
            return string.Join("\n", lines, from, lines.Length - from);
        }

        // The archive of the session this start created, found by the folder name the existing launcher printed into this start's log.
        // "Latest session.json" is not used: another session, or the recovery of an older one, may have written it.
        private string Archive()
        {
            string name = "";
            foreach (string line in Lines())
            {
                Match found = Regex.Match(line, @"^Session folder: ((?:host|guest|solo)-[0-9]{8}T[0-9]{6}Z-[0-9a-f]{12})$");
                if (found.Success) name = found.Groups[1].Value;
            }
            try
            {
                if (name.Length == 0)
                {
                    // The line is near the start; a long session's log tail no longer holds it.
                    using (FileStream stream = new FileStream(sessionLog, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
                    using (StreamReader reader = new StreamReader(stream, Encoding.UTF8))
                    {
                        char[] head = new char[16384]; int got = reader.ReadBlock(head, 0, head.Length);
                        Match found = Regex.Match(new string(head, 0, got), @"(?m)^Session folder: ((?:host|guest|solo)-[0-9]{8}T[0-9]{6}Z-[0-9a-f]{12})\r?$");
                        if (found.Success) name = found.Groups[1].Value;
                    }
                }
                if (name.Length == 0) return "";
                // only a debug session is packed into an archive; otherwise the session folder is what there is
                string newest = ""; DateTime at = DateTime.MinValue;
                foreach (string zip in Directory.GetFiles(LogRoot(), name + "-*.zip"))
                {
                    DateTime written = File.GetLastWriteTimeUtc(zip);
                    if (written >= at) { newest = zip; at = written; }
                }
                if (newest.Length > 0) return newest;
                string folder = Path.Combine(LogRoot(), @"sessions\" + name);
                return Directory.Exists(folder) ? folder : "";
            }
            catch (IOException) { return ""; }
            catch (UnauthorizedAccessException) { return ""; }
        }

        private void Say(string headline, string text, Color color)
        {
            if (status.Text != headline) status.Text = headline;
            status.ForeColor = color;
            if (detail.Text != text) detail.Text = text;
        }

        // The game runs full screen at 800x600.  Windows can fit this window to that screen and leave it so, with the lower buttons
        // cut off (seen on Windows 11 after a game).  Put the layout back once the screen is large enough again.
        private void Refit()
        {
            if (WindowState == FormWindowState.Minimized) return;
            Size outer = SizeFromClientSize(designed);
            Rectangle area = Screen.FromControl(this).WorkingArea;
            if (outer.Width > area.Width || outer.Height > area.Height) return;      // still the game's screen
            if (WindowState == FormWindowState.Maximized) WindowState = FormWindowState.Normal;
            if (ClientSize != designed) { ClientSize = designed; CenterToScreen(); }
        }

        // Checked after the event: a window being restored still counts as minimised while it is activated.
        private void RefitLater() { if (IsHandleCreated && !IsDisposed) BeginInvoke((MethodInvoker)Refit); }

        protected override void WndProc(ref Message m)
        {
            base.WndProc(ref m);
            if (m.Msg == 0x007E) RefitLater();                        // WM_DISPLAYCHANGE
        }

        protected override void OnActivated(EventArgs e) { base.OnActivated(e); RefitLater(); }

        protected override void OnSizeChanged(EventArgs e) { base.OnSizeChanged(e); RefitLater(); }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            if (session != null && !session.HasExited && e.CloseReason == CloseReason.UserClosing)
            {
                DialogResult answer = MessageBox.Show(this, "The game session is still running.  Closing the launcher does not stop the game or " +
                    "its logging.\n\nClose the launcher?", Text, MessageBoxButtons.YesNo, MessageBoxIcon.Question);
                if (answer != DialogResult.Yes) e.Cancel = true;
            }
            base.OnFormClosing(e);
        }
    }
}
