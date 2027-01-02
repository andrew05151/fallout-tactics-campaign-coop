"""Version 1.4: the installer with the new license recognizes a game folder of the three earlier 1.4 packages, and nothing else."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'packaging/alpha02'), str(ROOT)]
import alpha02_install as install

safe = install.safe
GAME = {'BOS.exe': dict(bytes=4, sha256=safe.sha(b'game'))}
ORIGINAL = b'original'


def manifest(**files):
    return safe.canonical(dict(files={name: dict(bytes=len(raw), sha256=safe.sha(raw)) for name, raw in files.items()}, generated=GAME))


class SameGamePackage(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.target = Path(folder.name).resolve() / 'game'
        self.first, self.current = manifest(notice=b'first'), manifest(notice=b'second')
        for name, value in (('SAME_GAME', (safe.sha(self.first),)), ('ORIGINAL_BYTES', len(ORIGINAL)), ('ORIGINAL_SHA', safe.sha(ORIGINAL)),
                            ('package', lambda root: (safe.document(self.current), {install.MANIFEST: self.current}))):
            patcher = patch.object(install, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        layout = patch.object(install.profile.layout, 'inspect', lambda raw: None)
        layout.start()
        self.addCleanup(layout.stop)

    def made_by(self, raw, notice, generated=GAME):
        for name, data in {install.MANIFEST: raw, 'notice': notice, 'BOS.exe': b'game', install.CONTROL + '/original-BOS.exe': ORIGINAL,
                           install.CONTROL + '/ownership.json': safe.canonical(dict(format=install.FORMAT, state='active',
                               package_sha256=safe.sha(raw), generated=generated))}.items():
            path = self.target / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

    def test_the_release_names_the_first_and_both_published_packages(self):
        source = (ROOT / 'packaging/alpha02/alpha02_install.py').read_text()
        self.assertIn("SAME_GAME=('cebc23c87400538760857fb5d31d0189406d627a019f0279a2ead70b11acbdf4',\n"
                      "           'a1d15dbe1bfa7c745b3de7b92f3128494f6e8c4c533afd93d123498fddb06d30',\n"
                      "           'a4d9fb1d1f7819997dd21cff68b56a0a43acdefe2df8627cbc97d63dfd458f3b')\n", source)

    def test_both_packages_of_the_version_pass(self):
        for raw, notice in ((self.first, b'first'), (self.current, b'second')):
            with self.subTest(notice=notice):
                self.made_by(raw, notice)
                self.assertEqual(install.verify(self.target)['status'], 'verified')

    def test_a_changed_file_is_refused(self):
        self.made_by(self.first, b'other')
        with self.assertRaisesRegex(ValueError, 'Installed runtime/support file differs: notice'):
            install.verify(self.target)

    def test_a_changed_list_of_files_is_refused(self):
        self.made_by(self.first, b'first')
        (self.target / install.MANIFEST).write_bytes(manifest(notice=b'other'))
        with self.assertRaisesRegex(ValueError, 'Owned installation identity differs'):
            install.verify(self.target)

    def test_any_other_package_is_refused(self):
        self.made_by(manifest(notice=b'third'), b'third')
        with self.assertRaisesRegex(ValueError, 'Owned installation identity differs'):
            install.verify(self.target)

    def test_another_game_is_refused(self):
        self.made_by(self.first, b'first', {'BOS.exe': dict(bytes=5, sha256=safe.sha(b'other'))})
        with self.assertRaisesRegex(ValueError, 'Owned installation identity differs'):
            install.verify(self.target)


if __name__ == '__main__':
    unittest.main()
