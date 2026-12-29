// Shared by the Setup and Launcher front ends.  C# 5 (the in-box .NET Framework 4.x compiler).
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Management;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;
using Microsoft.Win32.SafeHandles;

namespace FalloutCoop
{
    internal static class Common
    {
        internal const string LogFolderName = "Fallout Tactics Co-op Logs";   // the existing launcher's log folder

        private static string logRoot, logKey;

        // The folder for the logs of the current run.  LogRoot() returns the one already chosen for these needs (the Open-logs button, the archive
        // lookup, the report), and chooses only when nothing has been chosen yet.  StartRun() is what a run (a launch, an installation) calls first:
        // the chosen folder is tried again as a whole (free space, access, a listing, redirects: Refusal), and a place that no longer passes is
        // replaced by the next one that does.  The choice then stays for the whole run and its archive lookup; nothing else chooses again.
        internal static string LogRoot(LogNeeds needs)
        {
            string key = needs.Key();
            if (logRoot != null && logKey == key) return logRoot;
            return Choose(needs, key);
        }

        internal static string StartRun(LogNeeds needs)
        {
            string key = needs.Key();
            if (logRoot != null && logKey == key && Refusal(logRoot, needs) == null) return logRoot;
            return Choose(needs, key);
        }

        // The places in the order alpha_record.log_places() uses for the launcher's own logs: the shell Desktop (a OneDrive-redirected one
        // included), the Desktop folder of the user profile, the profile folder, the temporary folder.  A place is used only if everything the
        // program writes there can be used (Refusal); a place that fails is skipped and named, with the reason, if no place is left.  Both
        // programs write their log headers under this folder and the launcher hands the same folder to the session (--logs), so nothing looks
        // for the logs anywhere else.
        private static string Choose(LogNeeds needs, string key)
        {
            logRoot = null;
            string profile = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
            string[] places = new string[] { Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),
                profile.Length > 0 ? Path.Combine(profile, "Desktop") : "", profile, Path.GetTempPath() };
            List<string> skipped = new List<string>(), seen = new List<string>();
            foreach (string place in places)
            {
                if (place.Length == 0) continue;
                // The temporary folder is often given by its short (8.3) name: the long name is the one the redirect check compares with.
                string folder = Path.Combine(LongName(place), LogFolderName);
                if (seen.Contains(folder.ToLowerInvariant())) continue;               // the shell Desktop is usually the profile's Desktop
                seen.Add(folder.ToLowerInvariant());
                string why = Refusal(folder, needs);
                if (why == null) { logRoot = Path.GetFullPath(folder); logKey = key; return logRoot; }
                skipped.Add(place.TrimEnd('\\') + " (" + why + ")");
            }
            throw new IOException("No folder can be used for the logs.  The \"" + LogFolderName + "\" folder was tried in: " + string.Join("; ", skipped.ToArray()));
        }

        // Why the log folder cannot be used, or null.  The checks that only read come first, so that nothing is created, or written inside a
        // protected folder, for a place that fails them: the place must not lie in, around or at a protected folder (the source and target
        // of an installation, the game and its checkpoint folder) and no part of its path may be a link, a junction or another redirection
        // (every place is checked, the temporary folder too).  Then the folder is created and everything the program writes in it is probed:
        // the root, and each of its subfolders (a file, and a folder with a file in it).  What a place needs from its drive is checked
        // last.  A place that fails after something was created has what this call created removed again.
        private static string Refusal(string folder, LogNeeds needs)
        {
            string full;
            try
            {
                full = Path.GetFullPath(folder);
                foreach (string other in needs.Apart)
                    if (other.Length > 0 && Entangled(full, other)) return "it would lie in, around or at \"" + other + "\"";
                string moved = Redirected(full);
                if (moved != null) return moved;
            }
            catch (Exception failure) { return "its location cannot be examined: " + failure.Message; }
            List<string> made = new List<string>();
            try
            {
                for (string at = full; !string.IsNullOrEmpty(at) && !Directory.Exists(at); at = Path.GetDirectoryName(at)) made.Add(at);
                Directory.CreateDirectory(full);
                Probe(full);
                foreach (string name in needs.Subfolders)
                {
                    string sub = Path.Combine(full, name);
                    if (!Directory.Exists(sub)) made.Insert(0, sub);
                    Directory.CreateDirectory(sub);
                    string moved = Redirected(sub);                    // before anything is written in it
                    if (moved != null) throw new IOException(moved);
                    Probe(sub);
                }
                if (needs.FreeBytes > 0)
                {
                    ulong free = FreeSpace(full);
                    if (free < (ulong)needs.FreeBytes)
                        throw new IOException("only " + (free / 1048576UL) + " MB are free on its drive and " + (needs.FreeBytes / 1048576) + " MB are needed");
                }
                return null;
            }
            catch (Exception failure)
            {
                Remove(made);
                return failure.Message;
            }
        }

        // What a failed place had created: the empty folders, the deepest first.  A folder that cannot be removed is left.
        private static void Remove(List<string> made)
        {
            foreach (string leftover in made) Discard(leftover, true);
        }

        // What the programs do in a folder, tried, in the order Python does it (alpha_record, alpha02_launch):
        //   in the folder   the archive: a ".zip.part" is created, written, flushed, opened again and flushed, and RENAMED to its name;
        //                   Latest session.json: atomic_json writes a temporary file and os.replace()s it over the name (made, then replaced);
        //   in a run folder (the session makes one for each run, in sessions): its console file is created and kept; a recording segment
        //                   is written as ".part" and renamed; manifest.json is written by atomic_json at once and again at the end:
        //                   a temporary file created, written and flushed in the RUN folder, and replaced over the name there, which is
        //                   an operation on the run folder, not on its parent: permissions that allow it in the parent only fail here;
        //   then the folder and the run folder are LISTED, as recover_previous and archive list them, and what was written is read back.
        // A folder that lets files be created and refuses a rename inside its subfolders, a replace or a listing fails here, before a game is
        // started.  Not tried: deleting (the session never deletes in the log folder, only default_logs removes its own test file and ignores
        // a failure).  The traces are removed whatever happens; a failure to remove them is not a failure of the folder.
        private static void Probe(string folder)
        {
            string name = ".write-test-" + Guid.NewGuid().ToString("N"), made = Path.Combine(folder, name + ".d");
            string zip = Path.Combine(folder, name + ".zip"), latest = Path.Combine(folder, name + ".json");
            string console = Path.Combine(made, "console.log"), segment = Path.Combine(made, "events-000001.jsonl.gz"), manifest = Path.Combine(made, "manifest.json");
            try
            {
                Part(folder, name + ".zip");
                Publish(folder, name + ".json");
                Publish(folder, name + ".json");
                Directory.CreateDirectory(made);
                using (FileStream stream = new FileStream(console, FileMode.CreateNew, FileAccess.Write, FileShare.None)) stream.WriteByte(48);
                Part(made, "events-000001.jsonl.gz");
                Publish(made, "manifest.json");
                Publish(made, "manifest.json");
                Lists(folder, name + ".zip", name + ".json", name + ".d");
                Lists(made, "console.log", "events-000001.jsonl.gz", "manifest.json");
                foreach (string path in new string[] { console, segment, manifest, zip, latest })
                    using (FileStream stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read)) stream.ReadByte();
            }
            finally
            {
                foreach (string path in new string[] { console, segment, manifest, zip, latest }) Discard(path, false);
                Discard(made, true);
            }
        }

        // A file as the recorder writes it first and renames after: name + ".part" is created (exclusively), written, flushed to disk, opened
        // again for writing and flushed (the archive does), and renamed to name (os.rename: an existing name is refused).
        private static void Part(string folder, string name)
        {
            string part = Path.Combine(folder, name + ".part");
            try
            {
                using (FileStream stream = new FileStream(part, FileMode.CreateNew, FileAccess.Write, FileShare.None)) { stream.WriteByte(48); stream.Flush(true); }
                using (FileStream stream = new FileStream(part, FileMode.Open, FileAccess.ReadWrite, FileShare.None)) stream.Flush(true);
                Move(part, Path.Combine(folder, name), 0u);
            }
            finally { Discard(part, false); }
        }

        // alpha_record.atomic_json: a temporary file "." + name + "-" + random is created (exclusively) next to the name, written, flushed to
        // disk and moved over the name with os.replace, which is MoveFileEx with MOVEFILE_REPLACE_EXISTING (a name that exists is replaced).
        private static void Publish(string folder, string name)
        {
            string temporary = Path.Combine(folder, "." + name + "-" + Guid.NewGuid().ToString("N"));
            try
            {
                using (FileStream stream = new FileStream(temporary, FileMode.CreateNew, FileAccess.Write, FileShare.None)) { stream.WriteByte(48); stream.Flush(true); }
                Move(temporary, Path.Combine(folder, name), 1u);
            }
            finally { Discard(temporary, false); }
        }

        // os.rename (flags 0: an existing name is refused) and os.replace (flags 1, MOVEFILE_REPLACE_EXISTING: it is replaced), both MoveFileEx.
        // A refusal names the folder, which the exception of File.Move does not.
        private static void Move(string from, string to, uint flags)
        {
            if (MoveFileExW(from, to, flags)) return;
            int error = Marshal.GetLastWin32Error();
            throw new IOException("A file cannot be " + (flags == 0 ? "renamed" : "replaced") + " in \"" + Path.GetDirectoryName(to) + "\": " +
                                  new System.ComponentModel.Win32Exception(error).Message);
        }

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern bool CreateHardLinkW(string name, string existing, IntPtr security);

        // Setup's own test folder.  A scanner may hold a new file for a moment; that says nothing about the drive.
        internal static void DiscardTree(string folder)
        {
            for (int attempt = 0; attempt < 5; attempt++)
            {
                try { Directory.Delete(folder, true); return; }
                catch (IOException) { }
                catch (UnauthorizedAccessException) { }
                Thread.Sleep(100);
            }
        }

        // True on a drive without hard links (exFAT, FAT32), where a Host's automatic saves cannot be written.  "folder" is a folder of
        // Setup's own; the file made in it stays for the caller to remove with it.
        internal static bool NoHardLinks(string folder)
        {
            string first = Path.Combine(folder, "first");
            File.WriteAllText(first, "co-op");
            if (CreateHardLinkW(Path.Combine(folder, "second"), first, IntPtr.Zero)) return false;
            int error = Marshal.GetLastWin32Error();
            return error == 1 || error == 50;        // ERROR_INVALID_FUNCTION, ERROR_NOT_SUPPORTED
        }

        // Solo Play belongs to one installation by the random id that installation was given, never by a name or a path.
        internal static bool MadeFor(string solo, string game)
        {
            string wanted = Recorded(game, "id");
            return wanted != null && wanted == Recorded(solo, "made_for");
        }

        // a 32-digit hexadecimal entry of the folder's list of installed files, or null
        private static string Recorded(string folder, string name)
        {
            try
            {
                Match found = Regex.Match(File.ReadAllText(Path.Combine(folder, @".coop-alpha02\inventory.json")),
                    "\"" + name + "\":\"([0-9a-f]{32})\"");
                return found.Success ? found.Groups[1].Value : null;
            }
            catch (IOException) { return null; }
            catch (UnauthorizedAccessException) { return null; }
            catch (ArgumentException) { return null; }
            catch (NotSupportedException) { return null; }
        }

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern bool MoveFileExW(string from, string to, uint flags);

        // The folder lists what was just created in it (an enumeration that is refused throws; one that leaves the entries out is refused too).
        private static void Lists(string folder, params string[] expected)
        {
            List<string> seen = new List<string>();
            foreach (string entry in Directory.GetFileSystemEntries(folder)) seen.Add(Path.GetFileName(entry));
            foreach (string name in expected)
                if (!seen.Contains(name)) throw new IOException("The folder \"" + folder + "\" does not list what was just created in it.");
        }

        private static void Discard(string path, bool folder)
        {
            try { if (folder) Directory.Delete(path, false); else File.Delete(path); }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        }

        // What create_session reads with shutil.disk_usage(logs).free: on Windows nt._getdiskusage, GetDiskFreeSpaceExW on THE FOLDER (so a volume
        // mounted in a folder, or a share, is asked for itself and not for the drive letter of its path), and its third result, the total number of
        // free bytes.  The session does not catch a failure of that call: the launch is refused, so a place whose free space cannot be read is not used.
        private static ulong FreeSpace(string folder)
        {
            ulong caller, total, free;
            if (!GetDiskFreeSpaceExW(folder, out caller, out total, out free))
            {
                int error = Marshal.GetLastWin32Error();
                throw new IOException("the free space of its drive cannot be read: " + new System.ComponentModel.Win32Exception(error).Message);
            }
            return free;
        }

        // The same for a folder that may not exist yet: the deepest one that does is asked, so a volume mounted on the way counts.
        internal static ulong FreeAt(string folder)
        {
            string at = Path.GetFullPath(folder);
            while (!Directory.Exists(at) && !string.IsNullOrEmpty(Path.GetDirectoryName(at))) at = Path.GetDirectoryName(at);
            return FreeSpace(at);
        }

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern bool GetDiskFreeSpaceExW(string folder, out ulong callerAvailable, out ulong total, out ulong free);

        // inner is the same folder as outer or lies inside it (a closing backslash is not part of the name).
        internal static bool Inside(string inner, string outer)
        {
            return (inner.TrimEnd('\\') + "\\").StartsWith(outer.TrimEnd('\\') + "\\", StringComparison.OrdinalIgnoreCase);
        }

        // One folder is, or lies in, or contains the other, as typed and as it really is (links, junctions and short names resolved in the part
        // that exists).  Nothing is created or written to ask.
        internal static bool Entangled(string one, string other)
        {
            foreach (string a in Views(one))
                foreach (string b in Views(other))
                    if (Inside(a, b) || Inside(b, a)) return true;
            return false;
        }

        private static List<string> Views(string path)
        {
            List<string> views = new List<string>();
            string full = Path.GetFullPath(path);
            views.Add(full);
            try { string real = RealPath(full); if (!views.Contains(real)) views.Add(real); }
            catch (IOException) { }
            return views;
        }

        // The rule of alpha_record.safe_path / redirects, which the session applies to the folder it is given with --logs and does not fall
        // back from: a local path (not \\server or \\?\) in which no part, the folder and each folder above it that exists, is a symlink or a
        // reparse point other than the Cloud Files family (IO_REPARSE_TAG_CLOUD .. _CLOUD_F, 0x9000?01A: a OneDrive Desktop carries one).
        // Stricter in one respect: the folder must also be where the system says it is (a substituted drive or a mapped one is refused).
        // Returns why the folder is refused, or null.
        private static string Redirected(string full)
        {
            if (full.StartsWith(@"\\")) return "it is not a local drive path";
            for (string at = full; !string.IsNullOrEmpty(at); at = Path.GetDirectoryName(at))
            {
                uint tag; bool reparse = ReparsePoint(at, out tag);
                if (reparse && (tag & 0xFFFF0FFFu) != 0x9000001Au)
                    return "\"" + at + "\" is a link or junction (reparse tag 0x" + tag.ToString("X8") + ")";
            }
            string real = RealPath(full);
            if (!string.Equals(real, full, StringComparison.OrdinalIgnoreCase))
                return "it is reached through a link, a junction or a substituted drive (it is really \"" + real + "\")";
            return null;
        }

        // True unless there is nothing there, or an empty folder: a new game is not installed beside campaign files.
        internal static bool Holds(string folder)
        {
            try
            {
                if (!Directory.Exists(folder)) return File.Exists(folder);
                return Link(folder) || Directory.GetFileSystemEntries(folder).Length > 0;
            }
            catch (IOException) { return true; }
            catch (UnauthorizedAccessException) { return true; }
        }

        private static bool Link(string path)
        {
            uint tag;
            return ReparsePoint(path, out tag) && (tag & 0xFFFF0FFFu) != 0x9000001Au;       // OneDrive's own reparse points are not links
        }

        // Whether this path, not its target, is a reparse point, and which.  A missing path, a drive root and anything that cannot be read say no.
        private static bool ReparsePoint(string path, out uint tag)
        {
            tag = 0;
            byte[] data = new byte[592];                                              // WIN32_FIND_DATAW
            IntPtr handle = FindFirstFileW(path, data);
            if (handle == new IntPtr(-1)) return false;
            FindClose(handle);
            if ((BitConverter.ToUInt32(data, 0) & 0x400u) == 0) return false;          // dwFileAttributes: FILE_ATTRIBUTE_REPARSE_POINT
            tag = BitConverter.ToUInt32(data, 36);                                      // dwReserved0 holds the tag of a reparse point
            return true;
        }

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern IntPtr FindFirstFileW(string path, byte[] data);

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern bool FindClose(IntPtr handle);

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern uint GetLongPathNameW(string path, StringBuilder longPath, uint length);

        // A path with its short (8.3) names spelled out; the path as given when it cannot be (it does not exist).
        private static string LongName(string path)
        {
            StringBuilder found = new StringBuilder(32768);
            uint length = GetLongPathNameW(path, found, (uint)found.Capacity);
            return length > 0 && length < found.Capacity ? found.ToString() : path;
        }

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern SafeFileHandle CreateFileW(string path, uint access, uint share, IntPtr security, uint disposition, uint flags, IntPtr template);

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern uint GetFinalPathNameByHandleW(SafeFileHandle file, StringBuilder path, uint length, uint flags);

        // Where a folder really is: junctions, links, short names and substituted drives are followed in the part that already exists.
        internal static string RealPath(string path)
        {
            string existing = Path.GetFullPath(path), rest = "";
            while (!Directory.Exists(existing) && !File.Exists(existing))
            {
                string parent = Path.GetDirectoryName(existing);
                if (string.IsNullOrEmpty(parent)) return Path.GetFullPath(path);
                rest = Path.Combine(Path.GetFileName(existing), rest);
                existing = parent;
            }
            using (SafeFileHandle handle = CreateFileW(existing, 0, 7, IntPtr.Zero, 3, 0x02000000, IntPtr.Zero))
            {
                StringBuilder found = new StringBuilder(32768);
                uint length = handle.IsInvalid ? 0 : GetFinalPathNameByHandleW(handle, found, (uint)found.Capacity, 0);
                if (length == 0 || length >= found.Capacity) throw new IOException("The folder cannot be examined: " + existing);
                string real = found.ToString();
                if (real.StartsWith(@"\\?\UNC\")) real = @"\\" + real.Substring(8);
                else if (real.StartsWith(@"\\?\")) real = real.Substring(4);
                return rest.Length > 0 ? Path.Combine(real, rest) : real;
            }
        }

        internal static string Stamp()
        {
            return DateTime.UtcNow.ToString("yyyyMMdd'T'HHmmss'Z'") + "-" + Guid.NewGuid().ToString("N").Substring(0, 6);
        }

        // One argument quoted for the Microsoft C runtime: a closing backslash or an embedded quote cannot swallow the next argument.
        internal static string Quote(string argument)
        {
            StringBuilder text = new StringBuilder("\"");
            int slashes = 0;
            foreach (char c in argument)
            {
                if (c == '\\') { slashes++; continue; }
                if (c == '"') { text.Append('\\', slashes * 2 + 1); text.Append('"'); slashes = 0; continue; }
                text.Append('\\', slashes); slashes = 0; text.Append(c);
            }
            text.Append('\\', slashes * 2); text.Append('"');
            return text.ToString();
        }

        internal static string Command(params string[] arguments)
        {
            List<string> quoted = new List<string>();
            foreach (string a in arguments) quoted.Add(Quote(a));
            return string.Join(" ", quoted.ToArray());
        }

        // The artwork is loaded from the folder beside the program (or from the package) and drawn at its own aspect ratio.
        internal static Bitmap Artwork(string path, int width, int height)
        {
            using (Stream stream = File.OpenRead(path)) return Artwork(stream, width, height);
        }

        internal static Bitmap Artwork(Stream stream, int width, int height)
        {
            Bitmap scaled = new Bitmap(width, height);
            using (Image source = Image.FromStream(stream))
            using (Graphics g = Graphics.FromImage(scaled))
            {
                g.InterpolationMode = InterpolationMode.HighQualityBicubic;
                g.PixelOffsetMode = PixelOffsetMode.HighQuality;
                g.DrawImage(source, new Rectangle(0, 0, width, height));
            }
            return scaled;
        }

        // The display scaling of Windows (1.5 at 150 %).  The programs are DPI aware, so they enlarge themselves.
        internal static float Dpi()
        {
            using (Graphics screen = Graphics.FromHwnd(IntPtr.Zero)) return screen.DpiX / 96f;
        }

        // Image units (the artwork is 1448 x 1086) to window pixels: the largest scale that fits the screen's working area.
        internal static float Scale(int panelUnits)
        {
            Rectangle area = Screen.PrimaryScreen.WorkingArea;
            float byHeight = (area.Height - 48) / (float)(1086 + panelUnits);
            float byWidth = (area.Width - 32) / 1448f;
            return Math.Max(0.40f, Math.Min(0.75f * Dpi(), Math.Min(byHeight, byWidth)));
        }

        internal static int Px(float scale, int units) { return (int)Math.Round(units * scale); }

        internal static Font TextFont(float scale, int units, FontStyle style)
        {
            return new Font("Segoe UI", Math.Max(11f * Dpi(), units * scale), style, GraphicsUnit.Pixel);
        }
    }

    // DirectPlay is an optional Windows feature that is normally off on Windows 10 and 11.  The game creates it through COM (dplayx.dll,
    // 32 bit), so Host and Guest need it.  Two answers are read, without administrator rights: Windows' own list of optional features and
    // the 32-bit COM registration the game uses.  Nothing is downloaded, and nothing is changed without the player's click.
    internal static class DirectPlay
    {
        internal enum State { On, Off, Unknown }

        private const string Query = "SELECT InstallState FROM Win32_OptionalFeature WHERE Name='DirectPlay'";
        private const int QueryMilliseconds = 30000;          // seen on Windows 11: the first query of a session takes 8 to 10 s
        internal const string DismArguments = "/Online /Enable-Feature /FeatureName:DirectPlay /All /NoRestart";
        internal const int Done = 0, DoneRestart = 3010, Declined = 1223;      // 1223: the player said no to the Windows prompt
        internal const string Needed = "DirectPlay is turned off in Windows.  Host and Guest need it.";
        internal const string ByHand = "To turn it on yourself: press the Windows key, type \"Turn Windows features on or off\" and open it, " +
            "open Legacy Components, tick DirectPlay, then press OK.";
        internal const string Restart = "DirectPlay is turned on.  Restart Windows before you play.";

        private static readonly object gate = new object();
        private static State? known;
        internal static bool RestartPending;

        private static volatile bool answered;
        // True once Check() answers at once; reading it never waits for a check that is running.
        internal static bool Answered { get { return answered; } }

        // Read once per program start; Forget() makes the next call read again.
        internal static State Check()
        {
            lock (gate)
            {
                if (known == null) known = Judge(FeatureState());
                answered = true;
                return known.Value;
            }
        }

        internal static void Forget() { lock (gate) { known = null; answered = false; } }

        // installState is Win32_OptionalFeature.InstallState (1 enabled, 2 disabled, 3 absent, 4 unknown), 0 if Windows gave no answer.
        // The feature list alone decides: Windows 11 keeps DirectPlay's class registered and dplayx.dll in place while the feature is off.
        internal static State Judge(int installState)
        {
            if (installState == 1) return State.On;
            return installState == 2 || installState == 3 ? State.Off : State.Unknown;
        }

        private static int FeatureState()
        {
            int state = 0;
            Thread query = new Thread(delegate()
            {
                try
                {
                    using (ManagementObjectSearcher search = new ManagementObjectSearcher(Query))
                        foreach (ManagementBaseObject found in search.Get()) state = Convert.ToInt32(found["InstallState"]);
                }
                catch (Exception) { }
            });
            query.IsBackground = true;
            query.Start();
            return query.Join(QueryMilliseconds) ? state : 0;
        }

        // dism.exe of the real System32: a 32-bit process on 64-bit Windows would be sent to SysWOW64.
        internal static string Dism()
        {
            string system = Environment.Is64BitOperatingSystem && !Environment.Is64BitProcess ? "Sysnative" : "System32";
            return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Windows), system + @"\dism.exe");
        }

        // Turns the feature on, through the Windows prompt.  Returns the exit code of dism, or Declined.
        internal static int Enable()
        {
            ProcessStartInfo start = new ProcessStartInfo(Dism(), DismArguments);
            start.UseShellExecute = true; start.Verb = "runas";
            try
            {
                using (Process dism = Process.Start(start)) { dism.WaitForExit(); return dism.ExitCode; }
            }
            catch (Win32Exception failure)
            {
                if (failure.NativeErrorCode == Declined) return Declined;
                throw;
            }
        }

        // What the player is told afterwards.
        internal static string Outcome(int code)
        {
            if (code == Done) return "DirectPlay is turned on.";
            if (code == DoneRestart) return Restart;
            if (code == Declined) return "DirectPlay was not turned on.  " + ByHand;
            return "DirectPlay could not be turned on (code " + code + ").  " + ByHand;
        }
    }

    // The offer of Setup and the Launcher while DirectPlay is off.  The result is Ignore if the player wants to start the game anyway.
    internal class DirectPlayOffer : Form
    {
        private readonly Label text;
        private readonly Button turnOn, goOn, close;
        private readonly Action<string> log;
        private bool working;
        internal string Outcome;             // what came of "Turn on DirectPlay", or null if it was not pressed

        // start: the label of the button that starts the game, or null where there is nothing to start (Setup).
        internal DirectPlayOffer(string title, string start, Action<string> log)
        {
            this.log = log;
            Text = title; Font = SystemFonts.MessageBoxFont;
            FormBorderStyle = FormBorderStyle.FixedDialog; MaximizeBox = MinimizeBox = false; ShowInTaskbar = false;
            StartPosition = FormStartPosition.CenterParent;
            AutoSize = true; AutoSizeMode = AutoSizeMode.GrowAndShrink;
            TableLayoutPanel rows = new TableLayoutPanel();
            rows.AutoSize = true; rows.AutoSizeMode = AutoSizeMode.GrowAndShrink; rows.ColumnCount = 1; rows.Padding = new Padding(12);
            text = new Label(); text.AutoSize = true; text.UseMnemonic = false; text.MaximumSize = new Size((int)(460 * Common.Dpi()), 0);
            text.Text = DirectPlay.RestartPending ? DirectPlay.Restart : DirectPlay.Needed + "\n\n" + DirectPlay.ByHand;
            FlowLayoutPanel buttons = new FlowLayoutPanel();
            buttons.AutoSize = true; buttons.AutoSizeMode = AutoSizeMode.GrowAndShrink; buttons.Anchor = AnchorStyles.Right;
            buttons.Margin = new Padding(0, 12, 0, 0);
            turnOn = Add(buttons, "Turn on DirectPlay", DialogResult.None);
            goOn = Add(buttons, start ?? "", DialogResult.Ignore);
            close = Add(buttons, "Not now", DialogResult.Cancel);
            turnOn.Visible = !DirectPlay.RestartPending; goOn.Visible = start != null;
            turnOn.Click += delegate { TurnOn(); };
            rows.Controls.Add(text); rows.Controls.Add(buttons); Controls.Add(rows);
            CancelButton = close;
        }

        private static Button Add(Control row, string label, DialogResult result)
        {
            Button button = new Button(); button.Text = label; button.AutoSize = true; button.DialogResult = result;
            button.UseVisualStyleBackColor = true; row.Controls.Add(button); return button;
        }

        private void TurnOn()
        {
            working = true; turnOn.Enabled = goOn.Enabled = close.Enabled = false;
            text.Text = "Turning on DirectPlay.  This can take a few minutes.";
            Thread worker = new Thread(delegate()
            {
                string said; int code = -1;
                try
                {
                    code = DirectPlay.Enable();
                    said = DirectPlay.Outcome(code);
                    log("DirectPlay: dism exit code " + code);
                }
                catch (Exception failure)
                {
                    said = "DirectPlay could not be turned on: " + failure.Message + "  " + DirectPlay.ByHand;
                    log("DirectPlay: " + failure.Message);
                }
                if (code == DirectPlay.DoneRestart) DirectPlay.RestartPending = true;
                if (code == DirectPlay.Done) DirectPlay.Forget();
                BeginInvoke((MethodInvoker)delegate
                {
                    working = false; Outcome = said; text.Text = said;
                    turnOn.Visible = false; goOn.Enabled = close.Enabled = true; close.Text = "Close";
                    if (code == DirectPlay.Done && goOn.Visible) goOn.Text = "Start the game";
                });
            });
            worker.IsBackground = true;
            worker.Start();
        }

        // Windows is changing its features: the window stays until that is done.
        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            if (working && e.CloseReason == CloseReason.UserClosing) e.Cancel = true;
            base.OnFormClosing(e);
        }
    }

    // What a program needs from the log folder (Common.LogRoot).
    internal sealed class LogNeeds
    {
        internal string[] Subfolders = new string[0];        // the folders under the root that the program writes in
        internal string[] Apart = new string[0];             // folders the root may not lie in, around or at; nothing is created or probed for a place that does
        internal long FreeBytes = 0;                          // the free space the session needs on the root's drive (0: none)

        internal string Key() { return string.Join("|", Subfolders) + "#" + string.Join("|", Apart) + "#" + FreeBytes; }
    }

    // The Explorer folder picker (address bar, opens in the given folder).  Returns null when cancelled.
    internal static class FolderPicker
    {
        [ComImport, Guid("DC1C5A9C-E88A-4dde-A5A1-60F82A20AEF7")] private class Dialog { }

        [ComImport, Guid("43826d1e-e718-42ee-bc55-a1e261c37bfe"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IShellItem
        {
            void BindToHandler(IntPtr context, ref Guid handler, ref Guid kind, out IntPtr result);
            void GetParent(out IShellItem parent);
            void GetDisplayName(uint form, [MarshalAs(UnmanagedType.LPWStr)] out string name);
            void GetAttributes(uint mask, out uint attributes);
            void Compare(IShellItem other, uint hint, out int order);
        }

        [ComImport, Guid("d57c7288-d4ad-4768-be02-9d969532d960"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IFileDialog
        {
            [PreserveSig] int Show(IntPtr owner);
            void SetFileTypes(uint count, IntPtr types);
            void SetFileTypeIndex(uint index);
            void GetFileTypeIndex(out uint index);
            void Advise(IntPtr events, out uint cookie);
            void Unadvise(uint cookie);
            void SetOptions(uint options);
            void GetOptions(out uint options);
            void SetDefaultFolder(IShellItem folder);
            void SetFolder(IShellItem folder);
            void GetFolder(out IShellItem folder);
            void GetCurrentSelection(out IShellItem item);
            void SetFileName([MarshalAs(UnmanagedType.LPWStr)] string name);
            void GetFileName([MarshalAs(UnmanagedType.LPWStr)] out string name);
            void SetTitle([MarshalAs(UnmanagedType.LPWStr)] string title);
            void SetOkButtonLabel([MarshalAs(UnmanagedType.LPWStr)] string text);
            void SetFileNameLabel([MarshalAs(UnmanagedType.LPWStr)] string text);
            void GetResult(out IShellItem item);
        }

        [DllImport("shell32.dll", CharSet = CharSet.Unicode, PreserveSig = false)]
        private static extern void SHCreateItemFromParsingName(string path, IntPtr context, ref Guid kind, [MarshalAs(UnmanagedType.Interface)] out IShellItem item);

        internal static string Choose(IWin32Window owner, string title, string start)
        {
            IFileDialog dialog = (IFileDialog)new Dialog();
            try
            {
                uint options; dialog.GetOptions(out options);
                dialog.SetOptions(options | 0x20u | 0x40u | 0x800u);       // pick folders, file system only, path must exist
                dialog.SetTitle(title);
                dialog.SetOkButtonLabel("Select this folder");
                if (!string.IsNullOrEmpty(start))
                {
                    try
                    {
                        Guid kind = typeof(IShellItem).GUID; IShellItem folder;
                        SHCreateItemFromParsingName(start, IntPtr.Zero, ref kind, out folder);
                        dialog.SetFolder(folder);
                    }
                    catch (Exception) { }                                    // an unusable start folder just opens the default one
                }
                if (dialog.Show(owner.Handle) != 0) return null;
                IShellItem chosen; dialog.GetResult(out chosen);
                string path; chosen.GetDisplayName(0x80058000u, out path);      // file system path
                return path;
            }
            finally { Marshal.ReleaseComObject(dialog); }
        }
    }

    internal class ThemeButton : Button
    {
        internal ThemeButton(Color ink, Color back)
        {
            FlatStyle = FlatStyle.Flat; ForeColor = ink; BackColor = back; Cursor = Cursors.Hand; UseVisualStyleBackColor = false;
            FlatAppearance.BorderColor = ink; FlatAppearance.BorderSize = 2;
            FlatAppearance.MouseOverBackColor = ControlPaint.Light(back, 0.35f);
            FlatAppearance.MouseDownBackColor = ControlPaint.Light(back, 0.6f);
        }
        protected override void OnEnabledChanged(EventArgs e) { Cursor = Enabled ? Cursors.Hand : Cursors.Default; base.OnEnabledChanged(e); }
    }
}
