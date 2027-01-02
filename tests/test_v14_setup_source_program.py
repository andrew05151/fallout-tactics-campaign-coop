"""Setup's two reported failures of 2027-01-01: a BOS.exe with the high-resolution patch that Steam ships, and a file that a security
program blocks."""
import errno
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'packaging/alpha02'), str(ROOT)]
import alpha02_install as install

sha = install.safe.sha


class HighResolutionPatch(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        raw = bytearray(0x260000)
        for offset, before, _ in install.HIRES_BYTES:
            raw[offset] = before
        self.original = bytes(raw)
        for offset, _, after in install.HIRES_BYTES:
            raw[offset] = after
        self.patched = bytes(raw)
        for name, value in (('ORIGINAL_SHA', sha(self.original)), ('HIRES_SHA', sha(self.patched))):
            change = patch.object(install, name, value)
            change.start()
            self.addCleanup(change.stop)

    def read(self, raw):
        (self.folder / 'BOS.exe').write_bytes(raw)
        result = install.original_program(self.folder)
        self.assertEqual((self.folder / 'BOS.exe').read_bytes(), raw)           # the player's own file stays as it is
        return result

    def test_the_original_is_used_as_it_is(self):
        self.assertEqual(self.read(self.original), self.original)

    def test_the_patch_is_undone(self):
        self.assertEqual(self.read(self.patched), self.original)

    def test_any_other_change_is_refused(self):
        for raw in (self.patched[:-1] + b'x', self.original[:-1] + b'x', self.original[:-1]):
            with self.assertRaisesRegex(ValueError, 'Unsupported original input: BOS.exe.*Verify integrity'):
                self.read(raw)


@unittest.skipUnless((ROOT / 'game/app/BOS.exe').is_file(), 'needs the original game')
class RealProgram(unittest.TestCase):
    def test_the_bytes_of_the_readme_make_exactly_the_pinned_files(self):
        raw = bytearray((ROOT / 'game/app/BOS.exe').read_bytes())
        self.assertEqual(sha(bytes(raw)), install.ORIGINAL_SHA)
        for offset, before, after in install.HIRES_BYTES:
            self.assertEqual(raw[offset], before)
            raw[offset] = after
        self.assertEqual(sha(bytes(raw)), install.HIRES_SHA)
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 'BOS.exe').write_bytes(raw)
            self.assertEqual(sha(install.original_program(Path(folder))), install.ORIGINAL_SHA)


class BlockedFile(unittest.TestCase):
    def say(self, error, windows_error, windows=True):
        with patch.object(install, 'WINDOWS', windows), patch.object(install, 'open_error', lambda path, access: windows_error):
            return install.blocked(error)

    def test_a_reported_file_is_named_with_the_reason(self):
        for code in (225, 226):
            text = self.say(OSError(errno.EINVAL, 'Invalid argument', 'C:\\x\\Setup.exe'), code)
            self.assertIn('C:\\x\\Setup.exe', text)
            self.assertIn('Windows error %d' % code, text)
            self.assertIn('Protection history', text)
            self.assertNotRegex(text.lower(), 'turn off|disable|exclu')

    def test_other_errors_keep_their_own_words(self):
        self.assertIsNone(self.say(OSError(errno.EINVAL, 'Invalid argument', 'C:\\x'), 123))
        self.assertIsNone(self.say(OSError(errno.EINVAL, 'Invalid argument', 'C:\\x'), 0))
        self.assertIsNone(self.say(OSError(errno.EACCES, 'Permission denied', 'C:\\x'), 225))
        self.assertIsNone(self.say(OSError(errno.EINVAL, 'Invalid argument'), 225))
        self.assertIsNone(self.say(ValueError('Package checksum differs'), 225))
        self.assertIsNone(self.say(OSError(errno.EINVAL, 'Invalid argument', '/x'), 225, windows=False))


if __name__ == '__main__':
    unittest.main()
