"""Alpha 5 Neon remediation H6: a OneDrive Desktop (Cloud Files reparse point) must not stop the launcher; links still do.

The rule is the same in every place that guards a game, save or log path (the recorder, the installer, the checkpoint store and the Host
Load worker): refuse a symlink and every reparse point except the Cloud Files family of tags (OneDrive Files On-Demand placeholders,
0x9000001A with the member nibble 0x0000F000), which keeps the data at the same path.  Mount points (junctions), other name surrogates,
other filter tags (deduplication, the Windows Overlay Filter, app execution links, OneDrive's older tag) and a reparse point whose tag is not
reported are refused.  The lstat results are mocked so that both the Windows and the non-Windows code paths run on any machine; one real
symlink checks the POSIX path.
"""
from contextlib import ExitStack
import io
import os
from pathlib import Path
import stat
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'packaging/alpha02'))
sys.path.insert(0, str(ROOT))
import alpha02_profile as profile
import alpha02_launch as launch
from tools import campaign_checkpoint as checkpoint
from tools import campaign_load_host as host

import alpha02_install

record = profile.r
installer = alpha02_install.safe

DIRECTORY, LINK = stat.S_IFDIR | 0o755, stat.S_IFLNK | 0o777
REPARSE = 0x400
SYMLINK, JUNCTION = 0xA000000C, 0xA0000003
CLOUD_TAGS = (0x9000001A, 0x9000101A, 0x9000601A, 0x9000F01A)        # IO_REPARSE_TAG_CLOUD, _CLOUD_1 ... _CLOUD_F
SURROGATES = (SYMLINK, JUNCTION, 0xA0001234, 0x20000005)             # symlink, junction, two other name surrogates
OTHER_TAGS = (0x80000013, 0x80000021, 0x80000017, 0x8000001B,        # deduplication, OneDrive's older tag, WOF, app execution link
              0x9000001B, 0x9000001C, 0x9001001A, 0x1000001A, 0xC0000003, 0x00000001)    # near misses of the Cloud Files tag


def info(mode=DIRECTORY, attributes=None, tag=None):
    value = SimpleNamespace(st_mode=mode)
    if attributes is not None:
        value.st_file_attributes = attributes
    if tag is not None:
        value.st_reparse_tag = tag
    return value


def windows(tag, directory=True):
    return info(DIRECTORY if directory else stat.S_IFREG | 0o644, 0x10 | REPARSE if directory else 0x20 | REPARSE, tag)


class Rules(unittest.TestCase):
    """The per-component decision of the four implementations agrees on every case."""

    def refused(self, value):
        results = {record.redirects(value), installer.redirects(value), checkpoint._redirects(value), not host._plain(value)}
        self.assertEqual(len(results), 1, 'the four implementations disagree on ' + repr(value))
        return results.pop()

    def test_ordinary_paths_are_allowed(self):
        self.assertFalse(self.refused(info()))                                  # non-Windows: no file attributes at all
        self.assertFalse(self.refused(info(attributes=0x10)))                   # Windows directory
        self.assertFalse(self.refused(info(stat.S_IFREG | 0o644, 0x20)))        # Windows file

    def test_onedrive_cloud_files_tags_are_allowed(self):
        for tag in CLOUD_TAGS + tuple(0x9000001A | (member << 12) for member in range(16)):
            for directory in (True, False):
                with self.subTest(tag=hex(tag), directory=directory):
                    self.assertFalse(self.refused(windows(tag, directory)))

    def test_every_other_reported_reparse_tag_is_refused(self):
        """Hardening (Sol, rc1 finding 4): a filter that is not the Cloud Files family may send the I/O elsewhere."""
        for tag in OTHER_TAGS:
            for directory in (True, False):
                with self.subTest(tag=hex(tag), directory=directory):
                    self.assertTrue(self.refused(windows(tag, directory)))

    def test_symlinks_junctions_and_other_name_surrogates_are_refused(self):
        for tag in SURROGATES:
            with self.subTest(tag=hex(tag)):
                self.assertTrue(self.refused(windows(tag)))

    def test_a_reparse_point_without_a_readable_tag_is_refused(self):
        self.assertTrue(self.refused(info(DIRECTORY, 0x10 | REPARSE)))            # Python without st_reparse_tag
        self.assertTrue(self.refused(info(DIRECTORY, 0x10 | REPARSE, 0)))
        self.assertTrue(self.refused(info(DIRECTORY, 0x10 | REPARSE, None)))
        self.assertTrue(self.refused(info(DIRECTORY, 0x10 | REPARSE, '0x9000001A')))   # not an integer

    def test_a_link_by_mode_is_refused_with_or_without_windows_attributes(self):
        self.assertTrue(self.refused(info(LINK)))                               # POSIX symlink
        self.assertTrue(self.refused(info(LINK, 0x400, SYMLINK)))               # Windows symlink as Python reports it
        self.assertTrue(self.refused(info(LINK, 0x400, 0x9000001A)))            # a link is a link whatever its tag says

    def test_a_cloud_files_folder_has_the_reparse_attribute_yet_is_allowed(self):
        """The defect: the old rule refused every entry whose attributes carry 0x400, which OneDrive's Desktop does."""
        onedrive = windows(0x9000001A)
        self.assertTrue(getattr(onedrive, 'st_file_attributes') & 0x400)
        self.assertFalse(self.refused(onedrive))


class PathWalks(unittest.TestCase):
    """The ancestor walk of each guard, with a mocked lstat that makes one folder OneDrive-like or a junction."""

    def patched_lstat(self, special, result):
        original = Path.lstat

        def lstat(path, *args, **kwargs):
            return result if path == special else original(path, *args, **kwargs)
        return patch.object(Path, 'lstat', lstat)

    def test_safe_path_and_checked_path_walk_every_ancestor(self):
        with tempfile.TemporaryDirectory() as temporary:
            desktop = Path(temporary).resolve() / 'OneDrive' / 'Desktop'
            desktop.mkdir(parents=True)
            target = desktop / 'Fallout Tactics Co-op Logs'
            for walk in (record.safe_path, installer.checked_path):
                with self.subTest(walk=walk.__module__, tag='cloud'), self.patched_lstat(desktop.parent, windows(0x9000001A)):
                    self.assertEqual(walk(target), target)
                with self.subTest(walk=walk.__module__, tag='cloud on the folder itself'), self.patched_lstat(desktop, windows(0x9000601A)):
                    self.assertEqual(walk(target), target)
                for tag in (SYMLINK, JUNCTION, 0xA0001234, 0x80000013):
                    with self.subTest(walk=walk.__module__, tag=hex(tag)), self.patched_lstat(desktop.parent, windows(tag)):
                        with self.assertRaisesRegex(ValueError, 'reparse path refused'):
                            walk(target)

    def test_a_real_symlink_is_refused_on_the_non_windows_path(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary).resolve()
            (base / 'real').mkdir()
            (base / 'link').symlink_to(base / 'real', target_is_directory=True)
            for walk in (record.safe_path, installer.checked_path):
                with self.subTest(walk=walk.__module__):
                    self.assertEqual(walk(base / 'real' / 'x'), base / 'real' / 'x')
                    with self.assertRaisesRegex(ValueError, 'reparse path refused'):
                        walk(base / 'link' / 'x')
            with self.assertRaises(ValueError):
                checkpoint._windows_path(base / 'link' / 'x')
            checkpoint._windows_path(base / 'real' / 'x')

    def test_checkpoint_and_host_load_guards(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary).resolve()
            folder = base / 'OneDrive' / 'Games' / 'tactics-v1-checkpoints'
            folder.mkdir(parents=True)
            with self.patched_lstat(folder.parent, windows(0x9000001A)):
                checkpoint._windows_path(folder)                       # allowed: no exception
            for tag in (SYMLINK, JUNCTION, 0x80000013):
                with self.subTest(tag=hex(tag)), self.patched_lstat(folder.parent, windows(tag)):
                    with self.assertRaisesRegex(ValueError, 'symlink/reparse'):
                        checkpoint._windows_path(folder)
            # The Host Load worker walks the owned folders below the game folder with the same rule.
            root = base / 'OneDrive'
            (root / 'Games').mkdir(exist_ok=True)
            for tag, allowed in ((0x9000001A, True), (0x9000F01A, True), (JUNCTION, False), (SYMLINK, False), (0x80000013, False)):
                with self.subTest(load_tag=hex(tag)), self.patched_lstat(root / 'Games', windows(tag)):
                    if allowed:
                        self.assertEqual(host._directory(root, 'Games'), root / 'Games')
                    else:
                        with self.assertRaisesRegex(ValueError, 'Real owned directories'):
                            host._directory(root, 'Games')


class LogFolder(unittest.TestCase):
    """default_logs(): OneDrive's Desktop works; a Desktop that cannot be used falls back instead of stopping the launcher."""

    def places(self, *folders):
        return patch.object(record, 'log_places', lambda: iter(folders))

    def test_a_onedrive_desktop_is_the_log_folder(self):
        with tempfile.TemporaryDirectory() as temporary:
            desktop = Path(temporary).resolve() / 'OneDrive' / 'Desktop'
            desktop.mkdir(parents=True)
            original = Path.lstat

            def lstat(path, *args, **kwargs):
                return windows(0x9000001A) if path in (desktop, desktop.parent) else original(path, *args, **kwargs)
            with self.places(desktop), patch.object(Path, 'lstat', lstat), patch('sys.stderr', io.StringIO()) as said:
                folder = record.default_logs()
            self.assertEqual(folder, desktop / 'Fallout Tactics Co-op Logs')
            self.assertTrue(folder.is_dir())
            self.assertEqual(sorted(p.name for p in folder.iterdir()), [], 'the write probe is removed')
            self.assertEqual(said.getvalue(), '')

    def test_a_desktop_reached_through_a_junction_is_skipped_with_a_notice(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary).resolve()
            desktop, home = base / 'Desktop', base / 'home'
            desktop.mkdir(), home.mkdir()
            original = Path.lstat

            def lstat(path, *args, **kwargs):
                return windows(JUNCTION) if path == desktop else original(path, *args, **kwargs)
            with self.places(desktop, home), patch.object(Path, 'lstat', lstat), patch('sys.stderr', io.StringIO()) as said:
                folder = record.default_logs()
            self.assertEqual(folder, home / 'Fallout Tactics Co-op Logs')
            self.assertIn('Co-op: the usual log folder cannot be used', said.getvalue())
            self.assertIn(str(home / 'Fallout Tactics Co-op Logs'), said.getvalue())

    def test_a_missing_desktop_is_created(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary).resolve()
            with self.places(base / 'nowhere' / 'Desktop'):
                folder = record.default_logs()
            self.assertEqual(folder, base / 'nowhere' / 'Desktop' / 'Fallout Tactics Co-op Logs')
            self.assertTrue(folder.is_dir())

    def test_a_desktop_that_refuses_a_folder_or_a_file_falls_back(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary).resolve()
            no_folder, no_file, home = base / 'no-folder', base / 'no-file', base / 'home'
            for folder in (no_folder, no_file, home):
                folder.mkdir()
            (no_file / 'Fallout Tactics Co-op Logs').mkdir()
            make, opener = Path.mkdir, Path.open

            def mkdir(path, *args, **kwargs):
                if no_folder in (path, *path.parents):
                    raise PermissionError(13, 'Access is denied')
                return make(path, *args, **kwargs)

            def open_(path, *args, **kwargs):
                if no_file in path.parents:
                    raise PermissionError(13, 'Controlled folder access')
                return opener(path, *args, **kwargs)
            with self.places(no_folder, no_file, home), patch.object(Path, 'mkdir', mkdir), patch.object(Path, 'open', open_), \
                    patch('sys.stderr', io.StringIO()) as said:
                folder = record.default_logs()
            self.assertEqual(folder, home / 'Fallout Tactics Co-op Logs')
            self.assertIn('no-folder', said.getvalue())
            self.assertIn('no-file', said.getvalue())

    def test_the_nothing_usable_case_is_an_oserror_that_the_launcher_reports(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary).resolve()
            blocked = base / 'blocked'
            blocked.write_text('a file where a folder is needed')
            with self.places(blocked / 'Desktop', blocked / 'Home'):
                with self.assertRaisesRegex(OSError, 'No folder for the automatic logs'):
                    record.default_logs()

    def test_the_windows_desktop_comes_first_and_the_profile_folders_follow(self):
        desktop = SimpleNamespace(shell32=SimpleNamespace(SHGetFolderPathW=lambda *args: self.fill(args[-1], 'C:\\Users\\x\\OneDrive\\Desktop')))
        stand_in = SimpleNamespace(create_unicode_buffer=lambda size: SimpleNamespace(value=''), windll=desktop)
        with patch.object(record, 'os', SimpleNamespace(name='nt')), patch.object(record, 'ctypes', stand_in):
            places = list(record.log_places())
        self.assertEqual(places[0], Path('C:\\Users\\x\\OneDrive\\Desktop'))
        self.assertEqual(places[1:], [Path.home() / 'Desktop', Path.home(), Path(tempfile.gettempdir())])
        # no shell answer: the profile's Desktop first
        unavailable = SimpleNamespace(create_unicode_buffer=lambda size: SimpleNamespace(value=''),
                                      windll=SimpleNamespace(shell32=SimpleNamespace(SHGetFolderPathW=lambda *args: 1)))
        with patch.object(record, 'os', SimpleNamespace(name='nt')), patch.object(record, 'ctypes', unavailable):
            self.assertEqual(list(record.log_places())[0], Path.home() / 'Desktop')
        with patch.object(record, 'os', SimpleNamespace(name='nt')), patch.object(record, 'ctypes', SimpleNamespace()):
            self.assertEqual(list(record.log_places())[0], Path.home() / 'Desktop')       # no windll: still starts
        with patch.object(record, 'os', SimpleNamespace(name='posix')):
            self.assertEqual(list(record.log_places()), [Path.home() / 'Desktop', Path.home(), Path(tempfile.gettempdir())])

    @staticmethod
    def fill(buffer, text):
        buffer.value = text
        return 0


class LauncherStart(unittest.TestCase):
    """The launcher refuses with a message, never a traceback, and starts when only the Desktop is unusable."""

    def test_a_refused_game_folder_is_reported_not_raised(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary).resolve()
            (base / 'real').mkdir()
            (base / 'link').symlink_to(base / 'real', target_is_directory=True)
            said = io.StringIO()
            with patch('sys.stderr', said):
                code = launch.main(['--app', str(base / 'link' / 'game'), '--role', 'host'])
            self.assertEqual(code, 1)
            self.assertIn('Co-op: launch refused', said.getvalue())

    def test_a_log_folder_that_cannot_be_found_is_reported_not_raised(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(record, 'default_logs', side_effect=OSError('No folder')):
            said = io.StringIO()
            with patch('sys.stderr', said):
                code = launch.main(['--app', str(Path(temporary).resolve() / 'game'), '--role', 'host'])
            self.assertEqual(code, 1)
            self.assertIn('Co-op: launch refused: No folder', said.getvalue())

    def test_the_launcher_runs_with_the_fallback_log_folder(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary).resolve()
            chosen = []
            with ExitStack() as stack:
                stack.enter_context(patch.object(record, 'default_logs', lambda: base / 'fallback'))
                stack.enter_context(patch.object(launch, 'run', lambda app, role, logs, *a, **k: chosen.append(logs) or 0))
                self.assertEqual(launch.main(['--app', str(base / 'game'), '--role', 'guest']), 0)
            self.assertEqual(chosen, [base / 'fallback'])


if __name__ == '__main__':
    unittest.main()
