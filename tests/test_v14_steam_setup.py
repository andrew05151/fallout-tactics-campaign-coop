"""Version 1.4 for Steam: what Setup looks for, and that the package builder takes only the programs its record names."""
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'packaging/alpha02'), str(ROOT)]
from tools import windows_frontend as frontend

SETUP = (ROOT / 'packaging/windows/src/Setup.cs').read_text(encoding='utf-8')
STEAM = SETUP[SETUP.index('internal static class Steam'):SETUP.index('internal static class Shortcut')]


def pattern(start):
    """A regular expression of the Steam class, as the C# compiler reads its string literal."""
    literal = re.search(r'"(' + re.escape(start) + r'(?:[^"\\]|\\.)*)"', STEAM).group(1)
    return re.compile(re.sub(r'\\(.)', r'\1', literal), re.IGNORECASE)


class SteamFiles(unittest.TestCase):
    """The two expressions on what Steam writes; the whole search runs on Windows only."""
    def libraries(self, text):
        return [re.sub(r'\\(.)', r'\1', found) for found in pattern(r'\"(?:path').findall(text)]

    def test_the_library_list_of_today(self):
        text = '''"libraryfolders"\n{\n\t"0"\n\t{\n\t\t"path"\t\t"C:\\\\Program Files (x86)\\\\Steam"\n\t\t"contentid"\t\t"9016952138672014438"
\t\t"apps"\n\t\t{\n\t\t\t"228980"\t\t"159585466"\n\t\t}\n\t}\n\t"1"\n\t{\n\t\t"path"\t\t"D:\\\\Spiele für alle\\\\SteamLibrary"\n\t}\n}\n'''
        self.assertEqual(self.libraries(text), [r'C:\Program Files (x86)\Steam', r'D:\Spiele für alle\SteamLibrary'])

    def test_the_library_list_of_older_steam_versions(self):
        text = '"LibraryFolders"\n{\n\t"TimeNextStatsReport"\t\t"1561832478"\n\t"ContentStatsID"\t\t"-158337411110787451"\n\t"1"\t\t"D:\\\\Games\\\\Steam"\n}\n'
        self.assertEqual(self.libraries(text), [r'D:\Games\Steam'])

    def test_the_game_record(self):
        found = pattern(r'\"installdir').search('"AppState"\n{\n\t"appid"\t\t"38420"\n\t"installdir"\t\t"Fallout Tactics"\n}\n')
        self.assertEqual(found.group(1), 'Fallout Tactics')

    def test_steam_goes_first_and_gog_stays(self):
        defaults = SETUP[SETUP.index('private void Defaults()'):SETUP.index('private static string Beside(')]
        self.assertIn(r'@"C:\GOG Games\Fallout Tactics"', defaults)
        self.assertIn(r'WOW6432Node\GOG.com\Games', defaults)
        self.assertLess(defaults.index('games.OpenSubKey(id)'), defaults.index('guesses.InsertRange(0, Steam.Games(Steam.Roots()));'))

    def test_no_text_asks_for_a_gog_copy_only(self):
        for name in ('packaging/windows/src/Setup.cs', 'packaging/alpha02/alpha02_install.py', 'packaging/alpha02/install.sh', 'packaging/README_PUBLIC.md'):
            for line in (ROOT / name).read_text(encoding='utf-8').splitlines():
                if re.search(r'\bGOG\b', line) and not re.search(r'^\s*(//|#)|GOG Games|GOG\.com|GOG Galaxy', line):
                    self.assertIn('Steam', line, name)


class ColourDepth(unittest.TestCase):
    """The copy of a Steam game starts with 32-bit colour; nothing else in its settings changes."""
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.stage = Path(folder.name).resolve()
        self.config = self.stage / 'core/bos.cfg'
        self.config.parent.mkdir()

    def after(self, raw):
        self.config.write_bytes(raw)
        frontend.install.full_colour(self.stage)
        self.assertEqual([path.name for path in self.config.parent.iterdir()], ['bos.cfg'])
        return self.config.read_bytes()

    def test_sixteen_becomes_thirty_two(self):
        for end in (b'\r\n', b'\n'):
            steam = end.join((b'{display.bpp} = {16}', b'{display.width} = {1024}', b'{game.other} = {16}', b'{x.display.bpp} = {16}', b''))
            self.assertEqual(self.after(steam), steam.replace(b'{display.bpp} = {16}', b'{display.bpp} = {32}', 1))

    def test_every_other_setting_stays(self):
        for raw in (b'{display.bpp} = {32}\r\n', b'{display.bpp} = {0}\r\n', b'{display.bpp} = {160}\r\n', b'', b'\xe9\xff'):
            self.assertEqual(self.after(raw), raw)

    def test_a_protected_file_is_changed_and_stays_protected(self):
        self.config.write_bytes(b'{display.bpp} = {16}\r\n')
        self.config.chmod(0o444)
        real = os.replace

        def windows(source, target):                    # as Windows does: a write-protected file is not replaced
            if not os.stat(target).st_mode & 0o200:
                raise PermissionError(5, 'Access is denied')
            real(source, target)
        with patch('os.replace', windows):
            frontend.install.full_colour(self.stage)
        self.assertEqual(self.config.read_bytes(), b'{display.bpp} = {32}\r\n')
        self.assertEqual(self.config.stat().st_mode & 0o777, 0o444)

    def test_a_huge_file_is_left_alone(self):
        raw = b'{display.bpp} = {16}\n' + b'x' * 1024 * 1024
        self.assertEqual(self.after(raw), raw)

    def test_a_game_without_settings_is_no_problem(self):
        frontend.install.full_colour(self.stage)
        self.assertEqual(list(self.config.parent.iterdir()), [])

    def test_both_kinds_of_installation_do_it_before_the_inventory(self):
        source = (ROOT / 'packaging/alpha02/alpha02_install.py').read_text()
        for name in ('def install(', 'def install_solo('):
            body = source[source.index(name):].split('\ndef ', 1)[0]
            self.assertLess(body.index('full_colour(stage)'), body.index('write_inventory(stage'))


class ReleasedPrograms(unittest.TestCase):
    """--from-installer and --setup accept only the programs that build.json names."""
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / 'packaging/windows/bin').mkdir(parents=True)
        (self.root / 'packaging/windows/src').mkdir()
        for name in frontend.WINDOWS_SOURCES:
            (self.root / 'packaging/windows/src' / name).write_bytes(b'source')
        self.setup_name, self.launcher = frontend.install.WINDOWS_PROGRAMS
        members = patch.object(frontend.install, 'WINDOWS_MEMBERS', frozenset((self.setup_name, self.launcher)))
        members.start()
        self.addCleanup(members.stop)
        self.installer, self.new = self.root / 'released.exe', self.root / 'new-setup.exe'
        with zipfile.ZipFile(self.installer, 'w') as archive:
            archive.writestr(self.setup_name, b'old setup')
            archive.writestr(self.launcher, b'launcher')
        self.new.write_bytes(b'new setup')
        self.record(b'new setup', b'launcher')

    def record(self, setup, launcher, source=b'source'):
        digest = lambda raw: frontend.sha256(raw).hexdigest()
        (self.root / 'packaging/windows/bin/build.json').write_text(json.dumps(dict(
            sources={name: digest(source) for name in frontend.WINDOWS_SOURCES},
            programs={self.setup_name: dict(sha256=digest(setup)), self.launcher: dict(sha256=digest(launcher))})))

    def test_the_new_setup_replaces_the_released_one(self):
        found = frontend.released_members(self.root, self.installer, self.new)
        self.assertEqual(found, {self.setup_name: b'new setup', self.launcher: b'launcher'})

    def test_the_setup_of_another_installer_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'Not the program that build.json names: Fallout Tactics Co-op Setup.exe'):
            frontend.released_members(self.root, self.installer)

    def test_another_launcher_or_changed_source_is_refused(self):
        self.record(b'new setup', b'other')
        with self.assertRaisesRegex(ValueError, 'Not the program that build.json names: Fallout Co-op Launcher.exe'):
            frontend.released_members(self.root, self.installer, self.new)
        self.record(b'new setup', b'launcher', b'changed')
        with self.assertRaisesRegex(ValueError, 'Pinned input differs'):
            frontend.released_members(self.root, self.installer, self.new)

    def test_a_source_that_the_record_does_not_name_is_refused(self):
        (self.root / 'packaging/windows/src/Extra.cs').write_bytes(b'source')
        with self.assertRaisesRegex(ValueError, 'exactly the Windows sources'):
            frontend.released_members(self.root, self.installer, self.new)


if __name__ == '__main__':
    unittest.main()
