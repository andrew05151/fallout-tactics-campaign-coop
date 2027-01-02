// Fallout Tactics Co-op Setup: a window over the existing installer.  All checking, copying, patching and verification is done by
// packaging\alpha02\alpha02_install.py with the Python runtime in coop-runtime\python; this program only collects the choices, shows the
// installer's own progress lines, keeps a log, and makes the shortcuts and the uninstall entry.
//
// The download for Windows is this program with the package ZIP appended: it checks the ZIP and unpacks it into a new temporary folder of
// the user.  Run beside an extracted package it uses that folder instead.  Run from an installed game folder (the uninstall entry does,
// with --uninstall) it copies itself and the runtime to a temporary folder, which removes the installation.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("Fallout Tactics: Co-op 1.4.1 Setup")]
[assembly: AssemblyProduct("Fallout Tactics: Co-op 1.4")]
[assembly: AssemblyVersion("1.4.1.0")]
[assembly: AssemblyFileVersion("1.4.1.0")]

namespace FalloutCoop
{
    internal static class SetupProgram
    {
        // 1.4.1 is a newer Setup for the same game 1.4: the game, its launcher, the shortcuts and the uninstall entry keep that number.
        internal const string Title = "Fallout Tactics: Co-op 1.4.1 Setup";
        internal const string Program = "Fallout Tactics Co-op Setup.exe";
        internal const string Launcher = "Fallout Co-op Launcher.exe";
        // Version 1.4 is installed beside versions 1.0, 1.1, 1.2 and 1.3 and leaves them alone, their Start menu and desktop shortcuts included.
        internal const string ShortcutName = "Fallout Tactics Co-op 1.4";
        // the package's list of files; every installation records its SHA-256
        internal const string FileList = "packaging/alpha02/package-manifest.json";

        [DllImport("user32.dll")] private static extern bool SetForegroundWindow(IntPtr window);

        [STAThread]
        private static void Main(string[] args)
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            string program = Application.ExecutablePath, own = Path.GetDirectoryName(program);
            bool removing = args.Length == 2 && args[0] == "--remove";
            if (!removing && ((args.Length == 1 && args[0] == "--uninstall") || Installation.Is(own))) { Remover.Restart(program); return; }
            bool first;
            using (Mutex single = new Mutex(true, @"Local\FalloutTacticsCoopSetup", out first))
            {
                if (!first)
                {
                    foreach (Process other in Process.GetProcesses())
                        if (other.MainWindowTitle == Title) SetForegroundWindow(other.MainWindowHandle);
                    MessageBox.Show("Setup is already running.", Title, MessageBoxButtons.OK, MessageBoxIcon.Information);
                    return;
                }
                if (removing)
                {
                    Application.Run(new RemoveForm(own, args[1]));
                    TempFolders.Empty(own);                                  // all but this program, which the next Setup removes
                }
                else Install(program, own);
                GC.KeepAlive(single);
            }
        }

        private static void Install(string program, string own)
        {
            Package package = null;
            try
            {
                package = Package.Open(program);
                if (package != null) package.Check();
            }
            catch (Exception failure)
            {
                Refuse("This download is damaged or incomplete.  Download it again.\n\n" + failure.Message);
                return;
            }
            if (package == null && !(File.Exists(Path.Combine(own, @"coop-runtime\python\python.exe")) &&
                File.Exists(Path.Combine(own, @"packaging\alpha02\alpha02_install.py"))))
            {
                Refuse("Setup cannot find its own files.  Download it again, or extract the whole ZIP to a new folder and run Setup there.");
                return;
            }
            string work = own;
            try
            {
                if (package != null)
                {
                    TempFolders.RemoveOld();
                    work = TempFolders.New("FTCoopSetup-");
                    long needed = package.Size() + 64L * 1024 * 1024, free = (long)Common.FreeAt(work);
                    if (free < needed)
                    {
                        Refuse("There is not enough free space on drive " + Path.GetPathRoot(work) + " to unpack Setup (" + (needed >> 20) +
                            " MB are needed).");
                        return;
                    }
                }
                // The window needs the list of files only when a folder has to be judged: a package without it is refused now.
                Packaged(package, work, FileList).Dispose();
                Application.Run(new SetupForm(package, work));
            }
            catch (IOException failure) { Refuse("Setup could not start.\n\n" + failure.Message); }
            catch (UnauthorizedAccessException failure) { Refuse("Setup could not start.\n\n" + failure.Message); }
            catch (InvalidDataException failure) { Refuse("Setup could not start.\n\n" + failure.Message); }
            finally { if (package != null && work != own) TempFolders.Remove(work); }
        }

        private static void Refuse(string text) { MessageBox.Show(text, Title, MessageBoxButtons.OK, MessageBoxIcon.Error); }

        // A file of the package: from the ZIP inside this program, or from the extracted folder beside it.
        internal static Stream Packaged(Package package, string work, string name)
        {
            return package != null ? package.Member(name) : (Stream)File.OpenRead(Path.Combine(work, name.Replace('/', '\\')));
        }
    }

    // The package ZIP appended to this program.  Its comment holds the SHA-256 of the ZIP up to its end record.
    internal sealed class Package
    {
        private readonly string program, wanted;
        private readonly long start, end, last;          // the ZIP, its end record and the end of its comment

        private Package(string program, long start, long end, long last, string wanted)
        {
            this.program = program; this.start = start; this.end = end; this.last = last; this.wanted = wanted;
        }

        // Null when nothing is appended.  The end record is searched from the end, so a signature added after it does not matter.
        internal static Package Open(string program)
        {
            using (FileStream file = new FileStream(program, FileMode.Open, FileAccess.Read, FileShare.Read))
            {
                byte[] tail = new byte[(int)Math.Min(file.Length, 256 * 1024)];
                long from = file.Length - tail.Length;
                file.Position = from;
                for (int got = 0; got < tail.Length; ) got += file.Read(tail, got, tail.Length - got);
                for (int i = tail.Length - 22 - 64; i >= 0; i--)
                {
                    if (tail[i] != 0x50 || tail[i + 1] != 0x4b || tail[i + 2] != 5 || tail[i + 3] != 6 || BitConverter.ToUInt16(tail, i + 20) != 64)
                        continue;
                    string hash = Encoding.ASCII.GetString(tail, i + 22, 64);
                    if (!Regex.IsMatch(hash, "^[0-9a-f]{64}$")) continue;
                    long record = from + i, begin = record - BitConverter.ToUInt32(tail, i + 12) - BitConverter.ToUInt32(tail, i + 16);
                    if (begin > 0) return new Package(program, begin, record, record + 22 + 64, hash);
                }
            }
            return null;
        }

        internal void Check()
        {
            using (SHA256 sha = SHA256.Create())
            using (Stream body = new Part(File.OpenRead(program), start, end - start))
                if (BitConverter.ToString(sha.ComputeHash(body)).Replace("-", "").ToLowerInvariant() != wanted)
                    throw new InvalidDataException("The package inside Setup is damaged.");
        }

        private ZipArchive Read() { return new ZipArchive(new Part(File.OpenRead(program), start, last - start), ZipArchiveMode.Read); }

        internal long Size()
        {
            long total = 0;
            using (ZipArchive zip = Read()) foreach (ZipArchiveEntry entry in zip.Entries) total += entry.Length;
            return total;
        }

        internal MemoryStream Member(string name)
        {
            using (ZipArchive zip = Read())
            {
                ZipArchiveEntry entry = zip.GetEntry(name);
                if (entry == null) throw new InvalidDataException("The package inside Setup does not hold " + name + ".");
                using (Stream stream = entry.Open())
                {
                    MemoryStream copy = new MemoryStream();
                    stream.CopyTo(copy); copy.Position = 0;
                    return copy;
                }
            }
        }

        internal void Unpack(string folder)
        {
            string root = Path.GetFullPath(folder).TrimEnd('\\') + "\\";
            using (ZipArchive zip = Read())
                foreach (ZipArchiveEntry entry in zip.Entries)
                {
                    string to = Path.GetFullPath(Path.Combine(folder, entry.FullName.Replace('/', '\\')));
                    if (!to.StartsWith(root, StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException("Unsafe path in the package.");
                    if (entry.FullName.EndsWith("/", StringComparison.Ordinal)) { Directory.CreateDirectory(to); continue; }
                    Directory.CreateDirectory(Path.GetDirectoryName(to));
                    using (Stream from = entry.Open()) using (FileStream file = new FileStream(to, FileMode.CreateNew)) from.CopyTo(file);
                }
        }

        // A read-only window on part of a file.
        private sealed class Part : Stream
        {
            private readonly Stream file; private readonly long first, length; private long at;
            internal Part(Stream file, long first, long length) { this.file = file; this.first = first; this.length = length; }
            public override int Read(byte[] buffer, int offset, int count)
            {
                if (at >= length) return 0;
                file.Position = first + at;
                int read = file.Read(buffer, offset, (int)Math.Min(count, length - at));
                at += read; return read;
            }
            public override long Seek(long offset, SeekOrigin origin)
            {
                at = origin == SeekOrigin.Begin ? offset : origin == SeekOrigin.Current ? at + offset : length + offset;
                return at;
            }
            public override bool CanRead { get { return true; } }
            public override bool CanSeek { get { return true; } }
            public override bool CanWrite { get { return false; } }
            public override long Length { get { return length; } }
            public override long Position { get { return at; } set { at = value; } }
            public override void Flush() { }
            public override void SetLength(long value) { throw new NotSupportedException(); }
            public override void Write(byte[] buffer, int offset, int count) { throw new NotSupportedException(); }
            protected override void Dispose(bool disposing) { if (disposing) file.Dispose(); base.Dispose(disposing); }
        }
    }

    // Setup's own temporary folders (FTCoopSetup-..., FTCoopSetup-remove-...).  Only one Setup runs at a time.
    internal static class TempFolders
    {
        internal static string New(string prefix)
        {
            string folder = Path.Combine(Path.GetTempPath(), prefix + Guid.NewGuid().ToString("N").Substring(0, 12));
            Directory.CreateDirectory(folder);
            return folder;
        }

        internal static void RemoveOld()
        {
            try
            {
                foreach (string folder in Directory.GetDirectories(Path.GetTempPath(), "FTCoopSetup-*"))
                    if (Regex.IsMatch(Path.GetFileName(folder), "^FTCoopSetup-(remove-)?[0-9a-f]{12}$")) Remove(folder);
            }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        }

        internal static void Remove(string folder)
        {
            try { Directory.Delete(folder, true); }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        }

        // Everything in the folder of the running uninstaller except the program itself, which Windows keeps while it runs.
        internal static void Empty(string folder)
        {
            foreach (string name in new string[] { "coop-runtime", "packaging", "tools" }) Remove(Path.Combine(folder, name));
        }
    }

    // What an installed folder is, and the shortcuts and uninstall entry that point into it.
    internal static class Installation
    {
        private const string Entries = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\";

        internal static bool Is(string folder)
        {
            return File.Exists(Path.Combine(folder, @".coop-alpha02\ownership.json")) || File.Exists(Path.Combine(folder, "coop-solo.json"));
        }

        // Solo Play as Setup makes it, not a co-op installation that is merely named "... Solo".
        internal static bool IsSolo(string folder)
        {
            return File.Exists(Path.Combine(folder, "coop-solo.json")) && !File.Exists(Path.Combine(folder, @".coop-alpha02\ownership.json"));
        }

        internal static bool HasInventory(string folder) { return File.Exists(Path.Combine(folder, @".coop-alpha02\inventory.json")); }

        internal static string Solo(string game) { return game.TrimEnd('\\') + " Solo"; }

        private static string Key(string folder)
        {
            using (SHA256 sha = SHA256.Create())
                return "FalloutTacticsCoop-" +
                    BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes(folder.ToLowerInvariant())), 0, 4).Replace("-", "");
        }

        private static string Link(Environment.SpecialFolder place)
        {
            return Path.Combine(Environment.GetFolderPath(place), SetupProgram.ShortcutName + ".lnk");
        }

        internal static void Register(string game, bool desktop)
        {
            string launcher = Path.Combine(game, SetupProgram.Launcher), name = Path.GetFileName(game.TrimEnd('\\'));
            long size = 0;
            foreach (FileInfo file in new DirectoryInfo(game).GetFiles("*", SearchOption.AllDirectories)) size += file.Length;
            using (RegistryKey entry = Registry.CurrentUser.CreateSubKey(Entries + Key(game)))
            {
                entry.SetValue("DisplayName", "Fallout Tactics: Co-op 1.4" + (name == "Fallout Tactics Co-op" ? "" : " (" + name + ")"));
                entry.SetValue("DisplayVersion", "1.4");           // tells the entry from an earlier version's where both folders have one name
                entry.SetValue("Publisher", "Fallout Tactics Co-op");
                entry.SetValue("InstallLocation", game);
                entry.SetValue("DisplayIcon", launcher + ",0");
                entry.SetValue("UninstallString", Common.Quote(Path.Combine(game, SetupProgram.Program)) + " --uninstall");
                entry.SetValue("EstimatedSize", (int)Math.Min(int.MaxValue, size >> 10), RegistryValueKind.DWord);
                entry.SetValue("NoModify", 1, RegistryValueKind.DWord);
                entry.SetValue("NoRepair", 1, RegistryValueKind.DWord);
            }
            Shortcut.Create(Link(Environment.SpecialFolder.Programs), launcher);
            if (desktop) Shortcut.Create(Link(Environment.SpecialFolder.DesktopDirectory), launcher);
        }

        // A shortcut that points to another installation stays.
        internal static void Unregister(string game)
        {
            Registry.CurrentUser.DeleteSubKeyTree(Entries + Key(game), false);
            string launcher = Path.Combine(game, SetupProgram.Launcher);
            foreach (Environment.SpecialFolder place in new Environment.SpecialFolder[]
                { Environment.SpecialFolder.Programs, Environment.SpecialFolder.DesktopDirectory })
            {
                string link = Link(place);
                if (File.Exists(link) && string.Equals(Shortcut.Target(link), launcher, StringComparison.OrdinalIgnoreCase)) File.Delete(link);
            }
        }
    }

    // Where Steam has Fallout Tactics.  Everything is only read, and whatever is missing or cannot be read is passed over: the folder can
    // always be chosen by hand.
    internal static class Steam
    {
        private const string App = "38420", Usual = "Fallout Tactics";

        // The Steam folders of this PC: what Steam records for the PC and (in small letters) for the user, then its usual place.
        internal static List<string> Roots()
        {
            List<string> roots = new List<string>();
            Recorded(roots, Registry.LocalMachine, @"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath");
            Recorded(roots, Registry.LocalMachine, @"SOFTWARE\Valve\Steam", "InstallPath");
            Recorded(roots, Registry.CurrentUser, @"Software\Valve\Steam", "SteamPath");
            roots.Add(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86), "Steam"));
            return roots;
        }

        // The game folders in every library of these Steam folders, each once, in that order.
        internal static List<string> Games(IEnumerable<string> roots)
        {
            List<string> libraries = new List<string>(), games = new List<string>();
            foreach (string root in roots)
            {
                Add(libraries, root);
                foreach (string list in new string[] { @"steamapps\libraryfolders.vdf", @"config\libraryfolders.vdf" })
                {
                    string text = Read(root, list);
                    // "path" "D:\\SteamLibrary" today, "1" "D:\\SteamLibrary" in older lists; other numbers there are not paths
                    foreach (Match entry in Regex.Matches(text, "\"(?:path|[0-9]+)\"\\s+\"([A-Za-z]:(?:[^\"\\\\]|\\\\.)*)\"", RegexOptions.IgnoreCase))
                        Add(libraries, Value(entry));
                }
            }
            foreach (string library in libraries)
            {
                Match named = Regex.Match(Read(library, @"steamapps\appmanifest_" + App + ".acf"),
                    "\"installdir\"\\s+\"((?:[^\"\\\\]|\\\\.)*)\"", RegexOptions.IgnoreCase);
                foreach (string name in new string[] { named.Success ? Value(named) : Usual, Usual })
                    try
                    {
                        string game = Path.Combine(library, @"steamapps\common", name);
                        if (File.Exists(Path.Combine(game, "BOS.exe"))) Add(games, game);
                    }
                    catch (ArgumentException) { }
            }
            return games;
        }

        internal static bool InLibrary(string game)
        {
            return game.Replace('/', '\\').IndexOf(@"\steamapps\", StringComparison.OrdinalIgnoreCase) >= 0;
        }

        private static string Value(Match entry) { return Regex.Replace(entry.Groups[1].Value, @"\\(.)", "$1"); }

        private static void Recorded(List<string> found, RegistryKey hive, string key, string name)
        {
            try
            {
                using (RegistryKey steam = hive.OpenSubKey(key))
                {
                    string path = steam == null ? null : steam.GetValue(name) as string;
                    if (!string.IsNullOrEmpty(path)) found.Add(path);
                }
            }
            catch (System.Security.SecurityException) { }
            catch (UnauthorizedAccessException) { }
            catch (IOException) { }
        }

        private static string Read(string folder, string name)
        {
            try { return File.ReadAllText(Path.Combine(folder, name)); }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
            catch (ArgumentException) { }
            catch (NotSupportedException) { }
            return "";
        }

        // Steam writes its own folder with forward slashes and in small letters.
        private static void Add(List<string> folders, string folder)
        {
            try { folder = Path.GetFullPath(folder); }
            catch (ArgumentException) { return; }
            catch (NotSupportedException) { return; }
            catch (PathTooLongException) { return; }
            if (folder.Length > 3) folder = folder.TrimEnd('\\');
            foreach (string known in folders) if (string.Equals(known, folder, StringComparison.OrdinalIgnoreCase)) return;
            folders.Add(folder);
        }
    }

    internal static class Shortcut
    {
        [ComImport, Guid("00021401-0000-0000-C000-000000000046")] private class ShellLinkObject { }

        [ComImport, Guid("000214F9-0000-0000-C000-000000000046"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IShellLink
        {
            void GetPath([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder path, int length, IntPtr data, uint flags);
            void GetIDList(out IntPtr list);
            void SetIDList(IntPtr list);
            void GetDescription([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder text, int length);
            void SetDescription([MarshalAs(UnmanagedType.LPWStr)] string text);
            void GetWorkingDirectory([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder folder, int length);
            void SetWorkingDirectory([MarshalAs(UnmanagedType.LPWStr)] string folder);
            void GetArguments([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder text, int length);
            void SetArguments([MarshalAs(UnmanagedType.LPWStr)] string text);
            void GetHotkey(out short key);
            void SetHotkey(short key);
            void GetShowCmd(out int show);
            void SetShowCmd(int show);
            void GetIconLocation([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder path, int length, out int index);
            void SetIconLocation([MarshalAs(UnmanagedType.LPWStr)] string path, int index);
            void SetRelativePath([MarshalAs(UnmanagedType.LPWStr)] string path, uint reserved);
            void Resolve(IntPtr window, uint flags);
            void SetPath([MarshalAs(UnmanagedType.LPWStr)] string path);
        }

        internal static void Create(string link, string target)
        {
            IShellLink shell = (IShellLink)new ShellLinkObject();
            try
            {
                shell.SetPath(target);
                shell.SetWorkingDirectory(Path.GetDirectoryName(target));
                ((IPersistFile)shell).Save(link, true);
            }
            finally { Marshal.ReleaseComObject(shell); }
        }

        internal static string Target(string link)
        {
            IShellLink shell = (IShellLink)new ShellLinkObject();
            try
            {
                ((IPersistFile)shell).Load(link, 0);
                StringBuilder path = new StringBuilder(1024);
                shell.GetPath(path, path.Capacity, IntPtr.Zero, 0);
                return path.ToString();
            }
            catch (COMException) { return ""; }
            finally { Marshal.ReleaseComObject(shell); }
        }
    }

    // One run of the Python installer, its lines written to the log.
    internal static class Installer
    {
        internal static int Run(string work, string log, Action<string> progress, out string output, out string lastError,
            params string[] arguments)
        {
            ProcessStartInfo start = new ProcessStartInfo();
            start.FileName = Path.Combine(work, @"coop-runtime\python\python.exe");
            // -B keeps the package unchanged; -X utf8 keeps non-English folder names readable in the log.
            start.Arguments = "-B -X utf8 " + Common.Quote(Path.Combine(work, @"packaging\alpha02\alpha02_install.py")) + " " +
                Common.Command(arguments);
            start.WorkingDirectory = work;
            start.UseShellExecute = false; start.CreateNoWindow = true;
            start.RedirectStandardOutput = true; start.RedirectStandardError = true; start.RedirectStandardInput = true;
            start.StandardOutputEncoding = new UTF8Encoding(false); start.StandardErrorEncoding = new UTF8Encoding(false);
            Log(log, "> " + start.FileName + " " + start.Arguments);
            StringBuilder standard = new StringBuilder(); string last = "";
            using (Process process = new Process())
            {
                process.StartInfo = start;
                process.OutputDataReceived += delegate(object s, DataReceivedEventArgs e)
                { if (e.Data != null) { lock (standard) standard.AppendLine(e.Data); Log(log, e.Data); } };
                process.ErrorDataReceived += delegate(object s, DataReceivedEventArgs e)
                {
                    if (e.Data == null) return;
                    Log(log, e.Data);
                    if (e.Data.Trim().Length > 0) { lock (standard) last = e.Data.Trim(); progress(e.Data); }
                };
                process.Start();
                process.StandardInput.Close();
                process.BeginOutputReadLine(); process.BeginErrorReadLine();
                process.WaitForExit();
                Log(log, "exit code " + process.ExitCode);
                lock (standard) { output = standard.ToString(); lastError = last; }
                return process.ExitCode;
            }
        }

        private static readonly object logLock = new object();
        internal static volatile bool LogLost;
        internal static void Log(string log, string line)
        {
            lock (logLock)
            {
                try { File.AppendAllText(log, line + "\r\n", new UTF8Encoding(false)); }
                catch (IOException) { LogLost = true; }
                catch (UnauthorizedAccessException) { LogLost = true; }
            }
        }

        internal static string Said(string problem) { return problem.Replace("Co-op installation refused: ", ""); }

        // A new log file in the "installer" folder of the log folder.  Writing the log must not touch the folders Setup works on, which the
        // installer has not checked yet: the log folder is chosen with all of them kept apart, so no place inside or around them is used.
        internal static string NewLog(string kind, string first, params string[] apart)
        {
            string logs = Path.Combine(Common.StartRun(new LogNeeds { Subfolders = new string[] { "installer" }, Apart = apart }), "installer");
            string writes = Common.RealPath(logs);
            foreach (string folder in apart)
                if (Common.Inside(writes, Common.RealPath(folder)))
                    throw new IOException("Setup writes its log to \"" + writes + "\", which may not lie inside a folder it works on.");
            Directory.CreateDirectory(logs);
            string path = Path.Combine(logs, kind + "-" + Common.Stamp() + ".log");
            File.WriteAllText(path, SetupProgram.Title + "  " + DateTime.UtcNow.ToString("u") + "\r\n" + first, new UTF8Encoding(false));
            return path;
        }
    }

    internal class SetupForm : Form
    {
        private const int PanelUnits = 350;
        private static readonly Color Ink = Color.FromArgb(229, 220, 98);
        private static readonly Color Dim = Color.FromArgb(172, 168, 84);
        private static readonly Color Back = Color.FromArgb(28, 32, 7);
        private static readonly Color Field = Color.FromArgb(48, 55, 14);
        private static readonly Color Good = Color.FromArgb(170, 255, 120);
        private static readonly Color Bad = Color.FromArgb(255, 130, 90);

        private readonly Package package;
        private readonly string work;
        private readonly float scale;
        private readonly Bitmap art;
        private readonly TextBox source, target, earlier;
        private readonly CheckBox solo, desktop, bring;
        private readonly Button browseSource, browseTarget, browseEarlier, install, close, openLog;
        private readonly Label status, detail;
        private readonly ToolTip whole = new ToolTip();
        private double fraction, stepFrom, stepTo = 1;      // the bar, and the part of it that the running step fills
        private bool running, ready, done;
        private bool offerDirectPlay;                        // set only by a successful installation
        private string logPath, cancel;

        internal SetupForm(Package package, string work)
        {
            this.package = package; this.work = work;
            scale = Common.Scale(PanelUnits);
            Text = SetupProgram.Title;
            AutoScaleMode = AutoScaleMode.None;
            FormBorderStyle = FormBorderStyle.FixedSingle;
            MaximizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            BackColor = Back; ForeColor = Ink;
            ClientSize = new Size(S(1448), S(1086 + PanelUnits));
            DoubleBuffered = true;
            const string picture = "packaging/windows/Fallout_Coop_Installer.png";
            using (Stream stream = SetupProgram.Packaged(package, work, picture))
                art = Common.Artwork(stream, S(1448), S(1086));
            try { Icon = System.Drawing.Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch (Exception) { }

            // one row per choice: at 150 % scaling on a 1080-line screen the text is large compared with the artwork
            AddLabel("Original game folder", 40, 1096, 330, 44);
            source = AddField(380, 1100, 840);
            browseSource = AddButton("Browse...", 1236, 1096, 172, 44);
            AddLabel("New co-op game folder", 40, 1146, 330, 44);
            target = AddField(380, 1150, 840);
            browseTarget = AddButton("Browse...", 1236, 1146, 172, 44);
            solo = AddCheck("Also set up Solo Play (a second copy, about 1.7 GB)", 40, 1198, 850);
            desktop = AddCheck("Desktop shortcut", 930, 1198, 450);
            bring = AddCheck("Bring saves from an earlier folder:", 40, 1244, 470);
            earlier = AddField(520, 1246, 700);
            // A folder typed by hand is meant to be used, like one picked with Browse.
            earlier.TextChanged += delegate { bring.Checked = Clean(earlier.Text).Length > 0; };
            browseEarlier = AddButton("Browse...", 1236, 1242, 172, 44);
            status = AddLabel("", 40, 1292, 1010, 40);
            status.Font = Common.TextFont(scale, 27, FontStyle.Bold);
            detail = AddLabel("", 40, 1334, 1010, 98);
            detail.TextAlign = ContentAlignment.TopLeft;
            detail.ForeColor = Dim; detail.Font = Common.TextFont(scale, 21, FontStyle.Regular);
            install = AddButton("Install", 1066, 1298, 168, 62);
            close = AddButton("Close", 1246, 1298, 162, 62);
            install.Font = close.Font = Common.TextFont(scale, 29, FontStyle.Bold);
            openLog = AddButton("Open install log", 1066, 1372, 342, 40);
            openLog.FlatAppearance.BorderSize = 0; openLog.Font = Common.TextFont(scale, 18, FontStyle.Underline); openLog.Visible = false;

            browseSource.Click += delegate { BrowseSource(); };
            browseTarget.Click += delegate { BrowseTarget(); };
            browseEarlier.Click += delegate { BrowseEarlier(); };
            install.Click += delegate { Begin(); };
            close.Click += delegate { if (running) Cancel(); else Close(); };
            openLog.Click += delegate { OpenLog(); };
            AcceptButton = install;

            Defaults();
            Toggle(false); close.Enabled = true;
            Shown += delegate { Prepare(); };
        }

        private void Defaults()
        {
            List<string> guesses = new List<string> { @"C:\GOG Games\Fallout Tactics", @"C:\Program Files (x86)\GOG Galaxy\Games\Fallout Tactics" };
            try
            {
                using (RegistryKey games = Registry.LocalMachine.OpenSubKey(@"SOFTWARE\WOW6432Node\GOG.com\Games"))
                    if (games != null)
                        foreach (string id in games.GetSubKeyNames())
                            using (RegistryKey game = games.OpenSubKey(id))
                            {
                                string path = game == null ? null : game.GetValue("path") as string;
                                if (path != null && path.IndexOf("Tactics", StringComparison.OrdinalIgnoreCase) >= 0) guesses.Insert(0, path);
                            }
            }
            catch (System.Security.SecurityException) { }
            guesses.InsertRange(0, Steam.Games(Steam.Roots()));
            foreach (string guess in guesses)
                if (File.Exists(Path.Combine(guess, "BOS.exe"))) { source.Text = guess; target.Text = Free(Beside(guess)); break; }
            string found = Earlier();
            earlier.Text = found; bring.Checked = found.Length > 0;
        }

        // Not beside a Steam game: that is Steam's own library folder.
        private static string Beside(string game)
        {
            if (Steam.InLibrary(game)) return Path.Combine(Path.GetPathRoot(game), "Games", "Fallout Tactics Co-op");
            string parent = Path.GetDirectoryName(game.TrimEnd('\\'));
            return Path.Combine(parent ?? game, "Fallout Tactics Co-op");
        }

        // Earlier co-op versions and builds used the same default name: theirs stays, and the new game goes beside it.
        private string Free(string folder)
        {
            string name = folder;
            for (int i = 1; Directory.Exists(name) ? !Same(name) : Common.Holds(name + "-checkpoints"); i++)
                name = folder + " 1.4" + (i > 1 ? " (" + i + ")" : "");
            return name;
        }

        private string identity;             // of the package this Setup carries

        // An installation of this very package, which Setup can check and add to.  The installer records the SHA-256 of the
        // package's list of files in every installation and refuses one that records another (alpha02_install.py, owned).
        // Whatever cannot be read makes the folder "not the same": a new folder is suggested, never an error on the window, and the
        // installer's own check reports a broken package.
        private bool Same(string folder)
        {
            try
            {
                if (identity == null)
                {
                    using (SHA256 sha = SHA256.Create())
                    using (Stream stream = SetupProgram.Packaged(package, work, SetupProgram.FileList))
                        identity = BitConverter.ToString(sha.ComputeHash(stream)).Replace("-", "").ToLowerInvariant();
                }
                return File.ReadAllText(Path.Combine(folder, @".coop-alpha02\ownership.json")).Contains("\"package_sha256\":\"" + identity + "\"");
            }
            catch (IOException) { return false; }
            catch (UnauthorizedAccessException) { return false; }
            catch (ArgumentException) { return false; }
            catch (NotSupportedException) { return false; }
            catch (InvalidDataException) { return false; }
        }

        // An installed co-op folder, or one an uninstall left with its saves: the original game has neither mark.
        private static bool CoopFolder(string folder)
        {
            return Directory.Exists(Path.Combine(folder, @"packaging\alpha02")) || Directory.Exists(folder + "-checkpoints") ||
                Directory.Exists(folder + "-alpha02-checkpoints") ||
                (!File.Exists(Path.Combine(folder, "BOS.exe")) && !folder.EndsWith(" Solo", StringComparison.OrdinalIgnoreCase) &&
                 Path.GetFileName(folder).StartsWith("Fallout Tactics Co-op", StringComparison.OrdinalIgnoreCase));
        }

        // The most recently played earlier co-op folder beside the game or the new folder, or at the top of drive C:, or nothing.
        private string Earlier()
        {
            string best = ""; DateTime newest = DateTime.MinValue;
            List<string> places = new List<string> { @"C:\" };
            if (source.Text.Length > 0) places.Add(Path.GetDirectoryName(source.Text));
            if (target.Text.Length > 0) places.Add(Path.GetDirectoryName(target.Text));
            foreach (string place in places)
            {
                string[] folders;
                try { folders = Directory.GetDirectories(place); }
                catch (Exception) { continue; }
                foreach (string folder in folders)
                {
                    try
                    {
                        string saves = Path.Combine(folder, @"core\user\save");
                        if (!Directory.Exists(saves) || !CoopFolder(folder) ||
                            string.Equals(folder, target.Text, StringComparison.OrdinalIgnoreCase)) continue;
                        foreach (string save in Directory.GetFiles(saves, "*.sav", SearchOption.AllDirectories))
                            if (File.GetLastWriteTimeUtc(save) > newest) { newest = File.GetLastWriteTimeUtc(save); best = folder; }
                    }
                    catch (IOException) { }
                    catch (UnauthorizedAccessException) { }
                }
            }
            return best;
        }

        // The one-file Setup unpacks itself after the window is up.
        private void Prepare()
        {
            if (package == null) { Ready(); return; }
            Show("Preparing...", "", Ink); running = true;
            Thread unpack = new Thread(delegate()
            {
                string problem = null;
                try { package.Unpack(work); }
                catch (Exception failure) { problem = failure.Message; }
                Post(delegate
                {
                    running = false;
                    if (problem == null) Ready();
                    else { Show("Setup could not unpack itself.", problem, Bad); close.Enabled = true; }
                });
            });
            unpack.IsBackground = true;
            unpack.Start();
        }

        private void Ready()
        {
            ready = true; Toggle(true);
            Show("Choose the folders, then press Install.", "Your original game folder is only read.  Existing saves are never changed.", Ink);
            ActiveControl = install;
            string to = Clean(target.Text), hint = Refused(Clean(source.Text), to, "") ?? Unwritable(to);
            if (hint != null) Show("Choose another folder.", hint, Bad);
        }

        private int S(int units) { return Common.Px(scale, units); }

        private Label AddLabel(string text, int x, int y, int w, int h)
        {
            Label l = new Label(); l.Text = text; l.Bounds = new Rectangle(S(x), S(y), S(w), S(h)); l.BackColor = Back; l.ForeColor = Ink;
            l.Font = Common.TextFont(scale, 23, FontStyle.Regular); l.TextAlign = ContentAlignment.MiddleLeft; l.UseMnemonic = false;
            l.AutoEllipsis = true; Controls.Add(l); return l;
        }

        private TextBox AddField(int x, int y, int w)
        {
            TextBox t = new TextBox(); t.BorderStyle = BorderStyle.FixedSingle; t.BackColor = Field; t.ForeColor = Color.FromArgb(255, 250, 170);
            t.Font = Common.TextFont(scale, 25, FontStyle.Regular); t.Location = new Point(S(x), S(y)); t.Width = S(w); Controls.Add(t); return t;
        }

        private CheckBox AddCheck(string text, int x, int y, int w)
        {
            CheckBox c = new CheckBox(); c.Text = text; c.Bounds = new Rectangle(S(x), S(y), S(w), S(42)); c.BackColor = Back; c.ForeColor = Ink;
            c.Font = Common.TextFont(scale, 23, FontStyle.Regular); c.UseMnemonic = false; c.AutoEllipsis = true; Controls.Add(c); return c;
        }

        private Button AddButton(string text, int x, int y, int w, int h)
        {
            ThemeButton b = new ThemeButton(Ink, Back); b.Text = text; b.Bounds = new Rectangle(S(x), S(y), S(w), S(h));
            b.Font = Common.TextFont(scale, 23, FontStyle.Bold); Controls.Add(b); return b;
        }

        // The artwork, with its painted (decorative) progress slot redrawn as the real progress control.
        protected override void OnPaint(PaintEventArgs e)
        {
            base.OnPaint(e);
            Graphics g = e.Graphics;
            g.DrawImageUnscaled(art, 0, 0);
            Rectangle slot = new Rectangle(S(480), S(896), S(1187) - S(480), S(930) - S(896));
            using (SolidBrush empty = new SolidBrush(Color.FromArgb(52, 59, 13))) g.FillRectangle(empty, slot);
            int filled = (int)Math.Round(slot.Width * Math.Max(0.0, Math.Min(1.0, fraction)));
            if (filled > 0)
            {
                GraphicsState saved = g.Save();
                g.SetClip(new Rectangle(slot.X, slot.Y + 1, filled, slot.Height - 2));
                g.SmoothingMode = SmoothingMode.AntiAlias;
                int stripe = S(46), width = S(32), lean = slot.Height;
                using (SolidBrush bar = new SolidBrush(Color.FromArgb(222, 213, 84)))
                    for (int x = slot.X - lean; x < slot.X + filled + stripe; x += stripe)
                        g.FillPolygon(bar, new Point[] { new Point(x, slot.Bottom), new Point(x + lean, slot.Y),
                            new Point(x + lean + width, slot.Y), new Point(x + width, slot.Bottom) });
                g.Restore(saved);
            }
            using (Pen line = new Pen(Color.FromArgb(120, 118, 48), 1)) g.DrawLine(line, 0, S(1086), ClientSize.Width, S(1086));
        }

        private void BrowseSource()
        {
            string chosen = Choose("Select your original Fallout Tactics folder (the one with BOS.exe)", source.Text);
            if (chosen == null) return;
            source.Text = chosen;
            try { if (target.Text.Trim().Length == 0) target.Text = Free(Beside(chosen)); }
            catch (PathTooLongException) { }                 // no suggestion beside such a folder: the new one is chosen by hand
        }

        private void BrowseTarget()
        {
            string chosen = Choose("Select where the new co-op game folder should go (Setup adds a new folder inside it)", target.Text);
            if (chosen == null) return;
            // The installer needs a folder that does not exist yet: an existing selection receives a new folder inside it, unless it
            // is this installation already (Setup then adds Solo Play or brings saves).
            if (Directory.Exists(chosen) && !Installation.HasInventory(chosen)) chosen = Free(Path.Combine(chosen, "Fallout Tactics Co-op"));
            target.Text = chosen;
            string hint = Refused(Clean(source.Text), chosen, "") ?? Unwritable(chosen);
            if (hint != null) Show("Choose another folder.", hint, Bad);
        }

        private void BrowseEarlier()
        {
            string chosen = Choose("Select an earlier co-op game folder (its saves are copied, nothing in it is changed)", earlier.Text);
            if (chosen == null) return;
            earlier.Text = chosen; bring.Checked = true;
        }

        private string Choose(string title, string current)
        {
            string at = "";
            try
            {
                at = Clean(current);
                while (!string.IsNullOrEmpty(at) && !Directory.Exists(at)) at = Path.GetDirectoryName(at);
            }
            catch (ArgumentException) { at = ""; }
            catch (PathTooLongException) { at = ""; }        // typed by hand
            try { return FolderPicker.Choose(this, title, at); }
            catch (Exception failure) { Show("The folder picker could not be opened.  Type the folder path instead.", failure.Message, Bad); return null; }
        }

        private static string Clean(string text) { return text.Trim().Trim('"').Trim(); }

        // Room below the game folder for what is written there: campaign checkpoint files reach 92 characters, automatic saves 88,
        // package files 65, and a Guest's copy of a Host save with a long name about 122.  Solo Play adds " Solo" to the folder.
        private const int PathRoom = 128, LongestFolder = 259 - 1 - PathRoom - 5;

        private const string UseFullPaths = "Use full folder paths, such as C:\\Games\\Fallout Tactics Co-op.";

        // "C:" and "C:folder" mean the current folder of drive C, "\folder" the current drive, "folder" the current folder: none of
        // them says which folder is meant.  (A network path does; it has its own answer.)  Asked before the text is made absolute.
        private static bool Partial(string path)
        {
            if (path.Length == 0 || path.StartsWith(@"\\") || path.StartsWith("//")) return false;
            return !(path.Length >= 3 && path[1] == ':' && (path[2] == '\\' || path[2] == '/'));
        }

        // Why the chosen folders cannot be used, as a plain sentence, or null.  Only reads: Setup creates nothing, not even its test
        // file, before this has nothing to say.
        private static string Refused(string from, string to, string earlier)
        {
            if (Partial(from) || Partial(to) || Partial(earlier)) return UseFullPaths;
            if (to.Length == 0) return null;
            try
            {
                string full = Full(to);
                if (full.StartsWith(@"\\") || OnNetwork(full))
                    return "The game cannot be installed on a network path.  Choose a folder on this PC.";
                if (full.TrimEnd('\\') == (Path.GetPathRoot(full) ?? "").TrimEnd('\\'))
                    return "Choose a folder, not a whole drive, such as C:\\Games\\Fallout Tactics Co-op.";
                if (!InWindowsCharacters(full))
                    return "The game cannot start from a folder whose name has letters outside this PC's Windows character set.  Choose " +
                        "a folder such as C:\\Games\\Fallout Tactics Co-op.";
                if (full.Length > LongestFolder)
                    return "That folder path is too long for the game (" + full.Length + " characters, at most " + LongestFolder +
                        ").  Choose a shorter one.";
                // every earlier build kept a game's campaign files in <game>-alpha02-checkpoints; this one in <game>-checkpoints
                string leaf = Path.GetFileName(full).TrimEnd('.', ' ');
                if (leaf.EndsWith("-alpha02", StringComparison.OrdinalIgnoreCase) || leaf.EndsWith("-checkpoints", StringComparison.OrdinalIgnoreCase))
                    return "Choose another folder name.  A game folder whose name ends in \"-alpha02\" or \"-checkpoints\" would share " +
                        "the campaign files of another installation.";
                string solo = Installation.Solo(full), beside = full + "-checkpoints";     // the game writes its campaign files there
                if (from.Length > 0 && (Common.Entangled(full, Full(from)) || Common.Entangled(solo, Full(from)) ||
                    Common.Entangled(beside, Full(from))))
                    return "The new folder must be outside your original game folder, and must not hold it.  Choose another folder.";
                if (earlier.Length > 0 && (Common.Entangled(full, Full(earlier)) || Common.Entangled(solo, Full(earlier)) ||
                    Common.Entangled(beside, Full(earlier)) || Common.Entangled(full, Full(earlier) + "-checkpoints") ||
                    Common.Entangled(full, Full(earlier) + "-alpha02-checkpoints")))
                    return "The new folder and the earlier co-op folder must be separate.  Choose another folder.";
                if (!Installation.Is(full) && Common.Holds(beside))
                    return "Choose another folder name; \"Bring saves\" takes your games along.  The folder " + beside + " already holds " +
                        "files, and the new game would keep its campaign files there.";
            }
            catch (ArgumentException) { return "That is not a usable folder path."; }
            catch (NotSupportedException) { return "That is not a usable folder path."; }
            catch (PathTooLongException) { return "That folder path is too long.  Choose a shorter one."; }
            return null;
        }

        private static bool OnNetwork(string full)
        {
            try { return new DriveInfo(Path.GetPathRoot(full)).DriveType == DriveType.Network; }
            catch (ArgumentException) { return false; }
        }

        // The game opens its files with the ANSI code page; a letter outside it (or one Windows would replace by a look-alike) is
        // one it cannot find its files by.
        private static bool InWindowsCharacters(string path)
        {
            Encoding ansi = Encoding.GetEncoding(Encoding.Default.CodePage, new EncoderExceptionFallback(), new DecoderExceptionFallback());
            try { ansi.GetBytes(path); return true; }
            catch (EncoderFallbackException) { return false; }
        }

        // Why the game cannot go where the new folder should be, or null: Windows does not let a program write there (Program Files without
        // administrator rights), or the drive cannot keep a campaign.
        // Setup never asks for elevation.
        private static string Unwritable(string folder)
        {
            try
            {
                string at = Path.GetDirectoryName(Path.GetFullPath(folder));
                while (!string.IsNullOrEmpty(at) && !Directory.Exists(at)) at = Path.GetDirectoryName(at);
                if (string.IsNullOrEmpty(at)) return null;
                string probe = Path.Combine(at, ".coop-write-test-" + Guid.NewGuid().ToString("N"));
                Directory.CreateDirectory(probe);
                bool linkless;
                try { linkless = Common.NoHardLinks(probe); }
                finally { Common.DiscardTree(probe); }
                return !linkless ? null : "Drive " + Path.GetPathRoot(at) + " cannot keep a co-op campaign: it is formatted as exFAT or FAT32, and " +
                    "the automatic saves need NTFS.  Choose a folder on another drive, such as C:\\Games\\Fallout Tactics Co-op.";
            }
            catch (UnauthorizedAccessException)
            {
                return "Windows does not let programs write in \"" + Path.GetDirectoryName(folder) + "\" without administrator rights.  " +
                    "Choose a folder such as C:\\Games\\Fallout Tactics Co-op.";
            }
            catch (Exception) { return null; }        // the installer reports anything else
        }

        private static long TreeSize(string folder)
        {
            long total = 0;
            foreach (FileInfo file in new DirectoryInfo(folder).GetFiles("*", SearchOption.AllDirectories)) total += file.Length;
            return total;
        }

        private sealed class Choices
        {
            internal string Source, Target, Earlier;
            internal bool Solo, Desktop;
        }

        private static string Full(string path)
        {
            path = Path.GetFullPath(path);
            return path.Length > 3 ? path.TrimEnd('\\') : path;
        }

        private void Begin()
        {
            if (running || !ready || done) return;
            Choices choices = new Choices();
            string from = Clean(source.Text), to = Clean(target.Text), old = bring.Checked ? Clean(earlier.Text) : "";
            if (from.Length == 0 || to.Length == 0) { Show("Choose both folders first.", "", Bad); return; }
            if (bring.Checked && old.Length == 0) { Show("Choose the earlier co-op folder, or clear the box.", "", Bad); return; }
            try
            {
                // Full() below would turn "C:" into some folder, so the text as typed is looked at here
                if (Partial(from) || Partial(to) || Partial(old)) { Show("Choose another folder.", UseFullPaths, Bad); return; }
                choices.Source = Full(from); choices.Target = Full(to); choices.Earlier = old.Length > 0 ? Full(old) : "";
                choices.Solo = solo.Checked; choices.Desktop = desktop.Checked;
                if (!File.Exists(Path.Combine(choices.Source, "BOS.exe")))
                { Show("That is not a Fallout Tactics folder.", "BOS.exe is not in " + choices.Source, Bad); return; }
                bool there = Installation.Is(choices.Target);
                string hint = Refused(choices.Source, choices.Target, choices.Earlier) ?? (there ? null : Unwritable(choices.Target));
                if (hint != null) { Show("Choose another folder.", hint, Bad); return; }
                long game = TreeSize(choices.Source) + 200L * 1024 * 1024,
                    needed = (there ? 0 : game) + (choices.Solo && !Installation.IsSolo(Installation.Solo(choices.Target)) ? game : 0),
                    free = (long)Common.FreeAt(choices.Target);
                if (free < needed)
                {
                    Show("There is not enough free disk space.", "Drive " + Path.GetPathRoot(choices.Target) + " has " + (free >> 20) +
                        " MB free and about " + (needed >> 20) + " MB are needed.", Bad);
                    return;
                }
                Installer.LogLost = false;
                List<string> apart = new List<string> { choices.Source, choices.Target, Installation.Solo(choices.Target),
                    choices.Target + "-checkpoints" };
                if (choices.Earlier.Length > 0)
                    apart.AddRange(new string[] { choices.Earlier, Installation.Solo(choices.Earlier), choices.Earlier + "-checkpoints",
                        choices.Earlier + "-alpha02-checkpoints" });
                logPath = Installer.NewLog("setup", "setup folder: " + work + "\r\nsource: " + choices.Source + "\r\ntarget: " + choices.Target +
                    "\r\nsolo: " + choices.Solo + "\r\nsaves from: " + choices.Earlier + "\r\n",
                    apart.ToArray());
                if (!there) Directory.CreateDirectory(Path.GetDirectoryName(choices.Target));
                cancel = Path.Combine(Path.GetTempPath(), "coop-cancel-" + Guid.NewGuid().ToString("N"));
            }
            catch (Exception failure) { Show("Setup could not start.", failure.Message, Bad); return; }
            running = true; fraction = 0.02; Toggle(false); close.Text = "Cancel"; close.Enabled = true; openLog.Visible = true;
            Show("Starting...", "", Ink); Invalidate();
            Thread worker = new Thread(delegate() { Work(choices); });
            worker.IsBackground = false;
            worker.Start();
        }

        // The installer stops at its next step when this file appears, and removes what it had copied.
        private void Cancel()
        {
            if (cancel == null || !close.Enabled) return;       // past the point where anything can be taken back
            try { File.WriteAllText(cancel, ""); close.Enabled = false; Show("Cancelling...", "Setup removes what it has copied.", Ink); }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        }

        // The steps: install and verify (or verify what is already there), Solo Play, saves from an earlier folder, shortcuts.
        private void Work(Choices choices)
        {
            bool installed = false; List<string> notes = new List<string>();
            List<string> made = new List<string>();      // the folders this run installed: what Cancel takes back
            try
            {
                string result, problem;
                // everything the import needs is looked at before a file is written
                if (choices.Earlier.Length > 0)
                {
                    Say("Checking the earlier co-op folder...");
                    if (Run(out result, out problem, "check-import", "--from", choices.Earlier, "--target", choices.Target) != 0)
                    {
                        Fail("Your saves cannot be brought over.", Installer.Said(problem) +
                            "  Or clear \"Bring saves\", install, and bring the saves later.  Nothing was installed or changed.");
                        return;
                    }
                    if (File.Exists(cancel)) { Fail("Installation cancelled.", "Nothing was installed."); return; }
                }
                if (Installation.Is(choices.Target))
                {
                    Step(0.02, 0.4);
                    Say("Checking the installed game...");
                    if (Run(out result, out problem, "verify", "--target", choices.Target) != 0 || !result.Contains("\"status\": \"verified\""))
                    {
                        Fail("The game in that folder did not pass the check.",
                            "Another co-op version is installed there, or one of its installed files was changed.  Choose a new folder; " +
                            "\"Bring saves\" takes your games along.  Installer message: " + Installer.Said(problem));
                        return;
                    }
                    notes.Add("The game was already installed there.");
                }
                else
                {
                    Step(0.02, choices.Solo ? 0.55 : 0.9);
                    if (Run(out result, out problem, "install", "--source", choices.Source, "--target", choices.Target, "--cancel-file", cancel) != 0)
                    {
                        if (File.Exists(cancel)) Fail("Installation cancelled.", "Nothing was installed.");
                        else Fail("Installation failed.", Explain(problem, choices.Target) + "  Nothing in the original folder was changed.");
                        return;
                    }
                    made.Add(choices.Target);
                    Say("Verifying the installed game...");
                    if (Run(out result, out problem, "verify", "--target", choices.Target) != 0 || !result.Contains("\"status\": \"verified\""))
                    {
                        if (File.Exists(cancel)) TakeBack(made);
                        else Fail("Installed, but verification FAILED.", Explain(problem, choices.Target));
                        return;
                    }
                }
                installed = true;
                if (choices.Solo && !File.Exists(cancel))
                {
                    string folder = Installation.Solo(choices.Target);
                    if (Installation.IsSolo(folder) && Common.MadeFor(folder, choices.Target)) notes.Add("Solo Play was already there.");
                    else if (Installation.Is(folder))
                        notes.Add("Solo Play was NOT set up: " + folder + " belongs to another co-op installation and stays as it is.  " +
                            "For Solo Play, install the game in a folder with another name.");
                    else
                    {
                        Step(0.55, 0.92);
                        if (Run(out result, out problem, "install", "--source", choices.Source, "--solo", folder, "--for", choices.Target,
                            "--cancel-file", cancel) == 0)
                        {
                            made.Add(folder);
                            notes.Add("Solo Play is set up.");
                        }
                        else notes.Add(File.Exists(cancel) ? "Solo Play was not set up (cancelled)."
                            : "Solo Play was NOT set up: " + Explain(problem, folder));
                    }
                }
                // A Cancel pressed until now is honoured here: nothing is brought over or registered, and what this run installed goes.
                // From here on there is nothing left to cancel, so the button goes first (on the window's own thread).
                Invoke((MethodInvoker)delegate { close.Enabled = false; });
                if (File.Exists(cancel)) { TakeBack(made); return; }
                string unfinished = null;            // why the saves of the earlier folder are not all here
                if (choices.Earlier.Length > 0)
                {
                    Step(0.93, 0.97);
                    Say("Bringing over your saves...");
                    if (Run(out result, out problem, "import-saves", "--from", choices.Earlier, "--target", choices.Target) == 0)
                    {
                        // the installer says how much it brought, and names what it kept because a different file was there
                        notes.Add(Note(problem) ?? "Your saves were brought over from " + choices.Earlier + ".");
                        if (choices.Solo && Count(result, "solo_saves_left") > 0)
                            unfinished = "Its Solo Play saves were left there, because Solo Play was not set up.";
                    }
                    else unfinished = "Installer message: " + Installer.Said(problem);
                }
                try { Installation.Register(choices.Target, choices.Desktop); }
                catch (Exception failure) { notes.Add("The shortcuts could not be made: " + failure.Message); Installer.Log(logPath, "shortcuts: " + failure); }
                // The installation stands either way: Host and Guest need DirectPlay, which Setup offers to turn on afterwards.
                DirectPlay.State play = DirectPlay.Check();
                Installer.Log(logPath, "DirectPlay: " + play);
                if (play == DirectPlay.State.Off) notes.Add(DirectPlay.Needed);
                offerDirectPlay = play == DirectPlay.State.Off;
                string said = "Start it from the Start Menu: " + SetupProgram.ShortcutName + ".  " + string.Join("  ", notes.ToArray());
                string headline = "Installed and verified.";
                if (unfinished != null)
                {
                    headline = SavesUnfinished;
                    said = "Keep the earlier folder " + choices.Earlier + ": not all saves were brought over, and it is unchanged.  If a " +
                        "file could not be read, close what uses it; if the drive is full, " +
                        "free some space.  Then press Install again, or run Setup again with the same folders.  " + unfinished + "  " + said;
                }
                Installer.Log(logPath, "RESULT: " + headline + "\r\n" + (unfinished == null ? "" : unfinished + "\r\n") +
                    string.Join("\r\n", notes.ToArray()));
                bool complete = unfinished == null;
                Post(delegate { Finish(complete, headline, said); });
            }
            catch (Exception failure)
            {
                Installer.Log(logPath, "RESULT: setup error " + failure);
                Fail(installed ? "Installed, but Setup could not finish." : "Setup could not run the installer.", failure.Message);
            }
            finally
            {
                try { File.Delete(cancel); }
                catch (IOException) { }
                catch (UnauthorizedAccessException) { }
            }
        }

        private int Run(out string output, out string problem, params string[] arguments)
        {
            return Installer.Run(work, logPath, Progress, out output, out problem, arguments);
        }

        private void TakeBack(List<string> made)
        {
            Say("Cancelling: removing what Setup has copied...");
            List<string> left = new List<string>();
            for (int i = made.Count - 1; i >= 0; i--)
            {
                string result, problem;
                if (Run(out result, out problem, "discard", "--target", made[i]) != 0 || Directory.Exists(made[i])) left.Add(made[i]);
            }
            Fail("Installation cancelled.", left.Count > 0 ? "These folders could not be removed completely: " + string.Join(", ", left.ToArray())
                : made.Count > 0 ? "What Setup had copied is removed.  Your saves were not touched."
                : "Nothing was added.  The game that was already installed stays.");
        }

        // the installer's closing remark on a run that succeeded, or null
        internal static string Note(string last)
        {
            return last.StartsWith("Note: ", StringComparison.Ordinal) ? last.Substring(6) : null;
        }

        internal static int Count(string result, string name)
        {
            Match found = Regex.Match(result, "\"" + name + "\": ([0-9]+)");
            return found.Success ? int.Parse(found.Groups[1].Value) : 0;
        }

        private void Fail(string headline, string text)
        {
            Installer.Log(logPath, "RESULT: failed: " + headline + " " + text);
            Post(delegate { Finish(false, headline, text); });
        }

        private void Step(double begin, double end)
        {
            Post(delegate { stepFrom = begin; stepTo = end; fraction = Math.Max(fraction, begin); Invalidate(); });
        }

        private void Say(string headline) { Post(delegate { Show(headline, "", Ink); }); }

        // The installer's own progress lines, placed on the part of the bar of the running step.
        private void Progress(string line)
        {
            double at = -1;
            Match copy = Regex.Match(line, @"^Copying original game files: (\d+)%");
            if (line.StartsWith("Checking original files")) at = 0.04;
            else if (line.StartsWith("Building")) at = 0.10;
            else if (copy.Success) at = 0.20 + 0.60 * int.Parse(copy.Groups[1].Value) / 100.0;
            else if (line.StartsWith("Installing")) at = 0.84;
            else if (line.StartsWith("Verifying installed")) at = 0.90;
            if (at < 0) return;
            Post(delegate { fraction = Math.Max(fraction, stepFrom + (stepTo - stepFrom) * at); Show(line, "", Ink); Invalidate(); });
        }

        private static string Explain(string problem, string target)
        {
            string said = Installer.Said(problem), help = "";
            if (said.Contains("BOS.exe") && (said.Contains("WinError 2") || said.Contains("WinError 3")))
                help = "That is not a Fallout Tactics folder: BOS.exe is not in it.  ";
            else if (said.Contains("Fresh target and existing parent required"))
                help = Directory.Exists(target) || File.Exists(target)
                    ? "The destination already exists.  Choose a folder name that does not exist yet.  "
                    : "The folder that should contain the destination does not exist.  ";
            else if (said.Contains("Unsupported original input"))
                help = "That is not an unmodified, supported Fallout Tactics folder (Steam or GOG).  ";
            else if (said.Contains("Source contains Python files"))
                help = "The source folder holds Python files that the co-op game could run instead of its own.  Select an unmodified game folder.  ";
            else if (said.Contains("Source contains existing"))
                help = "The source folder already contains a co-op installation.  Select the original game folder.  ";
            else if (said.Contains("Insufficient independent-copy space") || said.Contains("Errno 28"))
                help = "There is not enough free disk space for the copy.  ";
            else if (said.Contains("WinError 5") || said.Contains("Errno 13"))
                help = "Windows refused access.  Choose a folder outside Program Files, and close any program using it.  ";
            return help + "Installer message: " + (said.Length > 0 ? said : "none (see the log)");
        }

        private const string SavesUnfinished = "Installed, but not all saves were brought over.";

        private void Finish(bool success, string headline, string text)
        {
            running = false; done = success; if (success) fraction = 1.0;
            if (Installer.LogLost) text += "  The install log could not be written completely.";
            bool cancelled = headline == "Installation cancelled.";          // asked for, so not shown as an error
            Show(headline, text + (success ? "" : "  Log: " + logPath), success ? Good : cancelled ? Ink : Bad);
            Toggle(!success); close.Text = "Close"; close.Enabled = true; Invalidate();
            if (!success)
                MessageBox.Show(this, headline + "\n\n" + text + "\n\nLog:\n" + logPath, Text, MessageBoxButtons.OK,
                    cancelled ? MessageBoxIcon.Information : headline == SavesUnfinished ? MessageBoxIcon.Warning : MessageBoxIcon.Error);
            if (offerDirectPlay) { offerDirectPlay = false; OfferDirectPlay(); }
        }

        private void OfferDirectPlay()
        {
            using (DirectPlayOffer offer = new DirectPlayOffer(Text, null, delegate(string line) { Installer.Log(logPath, line); }))
            {
                offer.ShowDialog(this);
                if (offer.Outcome == null) return;
                string said = detail.Text.Replace(DirectPlay.Needed, offer.Outcome);
                Show(status.Text, said, status.ForeColor);
            }
        }

        // Notepad can be missing or blocked by policy; that must not end Setup with an unhandled exception.
        private void OpenLog()
        {
            if (logPath == null || !File.Exists(logPath)) return;
            try { Process.Start("notepad.exe", Common.Quote(logPath)); }
            catch (Exception failure) { Show("The install log could not be opened.", failure.Message + "\nLog: " + logPath, Bad); }
        }

        // The tooltip holds the whole text where the label cannot.
        private void Show(string headline, string text, Color color)
        {
            status.Text = headline; status.ForeColor = color; detail.Text = text; whole.SetToolTip(detail, text);
        }

        private void Toggle(bool on)
        {
            source.Enabled = target.Enabled = earlier.Enabled = browseSource.Enabled = browseTarget.Enabled = browseEarlier.Enabled =
                solo.Enabled = desktop.Enabled = bring.Enabled = install.Enabled = on;
            close.Enabled = on;
        }

        private void Post(MethodInvoker action) { if (IsHandleCreated && !IsDisposed) BeginInvoke(action); }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            if (running && e.CloseReason == CloseReason.UserClosing)
            {
                e.Cancel = true;
                if (cancel != null && close.Enabled && !File.Exists(cancel) && MessageBox.Show(this, "Stop the installation?", Text,
                    MessageBoxButtons.YesNo, MessageBoxIcon.Question) == DialogResult.Yes) Cancel();
            }
            base.OnFormClosing(e);
        }
    }

    // Uninstalling runs from a temporary copy: Windows cannot remove a program while it runs.
    internal static class Remover
    {
        internal static void Restart(string program)
        {
            string game = Path.GetDirectoryName(program);
            if (!Installation.Is(game))
            {
                MessageBox.Show("This is not an installed co-op game folder.", SetupProgram.Title, MessageBoxButtons.OK, MessageBoxIcon.Error);
                return;
            }
            try
            {
                string temp = TempFolders.New("FTCoopSetup-remove-");
                foreach (string name in new string[] { "coop-runtime", "packaging", "tools" }) Copy(Path.Combine(game, name), Path.Combine(temp, name));
                string copy = Path.Combine(temp, SetupProgram.Program);
                File.Copy(program, copy);
                ProcessStartInfo start = new ProcessStartInfo(copy, "--remove " + Common.Quote(game));
                start.UseShellExecute = false; start.WorkingDirectory = temp;
                Process.Start(start);
            }
            catch (Exception failure)
            {
                MessageBox.Show("The uninstaller could not start.\n\n" + failure.Message, SetupProgram.Title, MessageBoxButtons.OK,
                    MessageBoxIcon.Error);
            }
        }

        private static void Copy(string from, string to)
        {
            Directory.CreateDirectory(to);
            foreach (string file in Directory.GetFiles(from)) File.Copy(file, Path.Combine(to, Path.GetFileName(file)));
            foreach (string folder in Directory.GetDirectories(from)) Copy(folder, Path.Combine(to, Path.GetFileName(folder)));
        }
    }

    internal class RemoveForm : Form
    {
        private readonly string work, game;
        private readonly CheckBox saves;
        private readonly Label status;
        private readonly Button remove, close;
        private readonly float dpi;
        private bool running;

        internal RemoveForm(string work, string game)
        {
            this.work = work; this.game = game.Length > 3 ? game.TrimEnd('\\') : game;
            dpi = Common.Dpi();
            Text = "Remove Fallout Tactics: Co-op 1.4";
            AutoScaleMode = AutoScaleMode.None;
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false; MinimizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            Font = new Font("Segoe UI", 13f * dpi, FontStyle.Regular, GraphicsUnit.Pixel);
            ClientSize = new Size((int)(560 * dpi), (int)(300 * dpi));
            try { Icon = System.Drawing.Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch (Exception) { }
            string solo = Installation.Solo(this.game);
            bool withSolo = Installation.IsSolo(solo) && Common.MadeFor(solo, this.game);
            Label what = new Label { UseMnemonic = false, Bounds = Box(16, 14, 528, 96),
                Text = "Remove Fallout Tactics: Co-op 1.4 from\n" + this.game +
                    (withSolo ? "\nand its Solo Play folder\n" + solo
                        : Installation.Is(solo) ? "\n(" + solo + " was not set up for this game and stays.)" : "") +
                    "\nYour original game is not touched." };
            saves = new CheckBox { Text = "Also delete saved games", Bounds = Box(16, 116, 528, 28) };
            const string kept = "Without that box your saves stay where they are.";
            status = new Label { UseMnemonic = false, Bounds = Box(16, 150, 528, 96), Text = kept };
            saves.CheckedChanged += delegate
            {
                status.Text = !saves.Checked ? kept : "Deletes the saved games in the folder" + (withSolo ? "s" : "") +
                    " above, and the game's settings (cannot be undone).\nThe campaign files in\n" + this.game + "-checkpoints\nstay.";
            };
            remove = new Button { Text = "Uninstall", Bounds = Box(330, 256, 100, 30) };
            close = new Button { Text = "Cancel", Bounds = Box(444, 256, 100, 30) };
            Controls.AddRange(new Control[] { what, saves, status, remove, close });
            CancelButton = close;
            remove.Click += delegate { Begin(); };
            close.Click += delegate { Close(); };
        }

        private Rectangle Box(int x, int y, int w, int h) { return new Rectangle((int)(x * dpi), (int)(y * dpi), (int)(w * dpi), (int)(h * dpi)); }

        private void Begin()
        {
            running = true; remove.Enabled = close.Enabled = saves.Enabled = false; status.Text = "Removing...";
            bool delete = saves.Checked;
            Thread worker = new Thread(delegate()
            {
                string solo = Installation.Solo(game), said = null, note = null; bool removed = false;
                try
                {
                    string log = Installer.NewLog("uninstall", "game: " + game + "\r\ndelete saves: " + delete + "\r\n",
                        game, solo, game + "-checkpoints");
                    // one call: the installer finds both folders free before it removes anything from either
                    string output, problem;
                    List<string> arguments = new List<string> { "uninstall", "--target", game };
                    bool withSolo = Installation.IsSolo(solo) && Common.MadeFor(solo, game);
                    if (withSolo) { arguments.Add("--solo"); arguments.Add(solo); }
                    if (delete) arguments.Add("--delete-saves");
                    if (Installer.Run(work, log, delegate { }, out output, out problem, arguments.ToArray()) != 0)
                        said = Installer.Said(problem) + "\nLog: " + log;
                    if (said == null)
                    {
                        removed = true;
                        note = SetupForm.Note(problem);             // what stayed, and why
                        Installation.Unregister(game);
                        // Solo Play keeps its saves in its own folder, also when an earlier try already removed Solo Play
                        string soloSaves = solo + @"\core\user\save";
                        said = "Fallout Tactics: Co-op 1.4 has been removed." + (delete || !Directory.Exists(game + @"\core\user\save")
                            ? "" : "\nYour saves are still in " + game + "\\core\\user\\save.")
                            + (Common.Holds(game + "-checkpoints") ? "\nThe campaign files stay in " + game + "-checkpoints." : "")
                            + (delete || Installation.Is(solo) || !withSolo && Directory.Exists(solo + "-checkpoints") || !Directory.Exists(soloSaves)
                                ? "" : "\nYour Solo Play saves are still in " + soloSaves + ".");
                        if (note != null) Installer.Log(log, note);
                        Installer.Log(log, said);
                    }
                }
                catch (Exception failure) { said = "The uninstaller failed: " + failure.Message; }
                try
                {
                    BeginInvoke((MethodInvoker)delegate
                    {
                        running = false; status.Text = said; close.Enabled = true; close.Text = "Close";
                        remove.Enabled = saves.Enabled = !removed;
                        if (!removed) MessageBox.Show(this, said, Text, MessageBoxButtons.OK, MessageBoxIcon.Warning);
                        else if (note != null) MessageBox.Show(this, note, Text, MessageBoxButtons.OK, MessageBoxIcon.Information);
                    });
                }
                catch (InvalidOperationException) { }
            });
            worker.IsBackground = false;
            worker.Start();
        }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            if (running && e.CloseReason == CloseReason.UserClosing) e.Cancel = true;
            base.OnFormClosing(e);
        }
    }
}
