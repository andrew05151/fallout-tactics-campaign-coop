"""The Calculator's World Map marker gets its name (``mission_name_21 = {Calculator}``): text only, one added line, installed and rolled back."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'packaging/alpha02'))
from tools import campaign_alpha4_progression as progression
from tools import mission_calculator_name as name
from tools.mission_story_audit import CORE

import alpha02_install as install

sha = lambda raw: hashlib.sha256(raw).hexdigest()


def loose():
    return (CORE / name.MEMBER).read_bytes()


def archived():
    with zipfile.ZipFile(CORE / 'locale_0.bos') as z:
        return z.read(name.MEMBER)


class Text(unittest.TestCase):
    def test_the_pinned_files_are_the_games_loose_file_and_its_archive_member(self):
        self.assertEqual((sha(loose()), sha(archived())), (name.LOOSE_SHA256, name.ARCHIVE_SHA256))
        self.assertEqual((len(loose()), len(archived())), (3089, 2960))
        self.assertNotIn(b'mission_name_21', loose() + archived())
        self.assertIn(b'mission_name_20 = {Vault 0}\r\n', loose())

    def test_only_one_line_is_added_to_either_shipped_file(self):
        for shipped in (loose(), archived()):
            out = name.corrected(shipped)
            self.assertEqual(len(out), len(shipped) + len(name.LINE))
            self.assertEqual(out.replace(name.LINE, b''), shipped)                      # every other byte, line ending and the end of file stay
            self.assertEqual(out.count(b'mission_name_21'), 1)
            self.assertIn(b'mission_name_20 = {Vault 0}\r\nmission_name_21 = {Calculator}\r\nmission_name_00 = {Springfield}\r\n', out)
            self.assertEqual(out.count(b'\r\n'), shipped.count(b'\r\n') + 1)
            self.assertEqual(out.count(b'\n'), out.count(b'\r\n'))                       # no bare line feed
            self.assertEqual(name.original(out), shipped)

    def test_the_archive_route_gives_the_same_line_in_the_archive_member(self):
        self.assertEqual(name.from_archive((CORE / 'locale_0.bos').read_bytes()), name.corrected(archived()))

    def test_another_shipped_file_or_a_changed_one_is_refused(self):
        for other in ('characters.txt', 'items.txt', 'misc.txt'):
            with self.assertRaises(ValueError, msg=other):
                name.corrected((CORE / 'locale/game' / other).read_bytes())
        with self.assertRaises(ValueError):
            name.corrected(loose() + b' ')
        with self.assertRaises(ValueError):
            name.corrected(name.corrected(loose()))                     # a second application: the pinned original is required
        with self.assertRaises(ValueError):
            name.original(loose())                                      # nothing to take out
        with self.assertRaises(ValueError):
            name.original(name.corrected(loose()).replace(b'Vault 0', b'Vault 1'))

    def test_the_marker_is_found_by_its_key_not_its_text(self):
        """``own_marker`` and the direct departure compare the KEY ``mission_name_21`` of the location record; the text only changes what is printed."""
        from tools import campaign_direct_departure as departure
        from tools.mission_preservation import Field
        key = progression.MARKERS['mission26']
        self.assertEqual(key, 'mission_name_21')
        x, y = progression.MARKER_POSITIONS['mission26']
        fields = {'Name': Field(4, len(key).to_bytes(4, 'little') + key.encode(), 0),
                  'Loc x': Field(3, x.to_bytes(4, 'little', signed=True), 0), 'Loc y': Field(3, y.to_bytes(4, 'little', signed=True), 0)}
        self.assertTrue(progression.own_marker('mission26', fields))
        self.assertEqual(departure.PAIRS[-1][1], key)
        self.assertNotIn('Calculator', (ROOT / 'tools/campaign_alpha4_progression.py').read_text().split('def own_marker')[1].split('def completion')[0])


class Install(unittest.TestCase):
    def test_the_install_carries_the_file_replacing_the_source_copy(self):
        self.assertIn(name.PATH, install.OUTPUTS)
        self.assertEqual(install.REPLACED, {name.PATH: name.LOOSE_SHA256})
        self.assertEqual(install.ORIGINALS[name.PATH], name.LOOSE_SHA256)            # the source's own file is pinned
        self.assertIn('tools/mission_calculator_name.py', __import__('tools.build_alpha31_package', fromlist=['x']).ADDED)

    def test_rollback_puts_the_sources_file_back_and_never_deletes_it(self):
        corrected = name.corrected(loose())
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / 'game'
            (target / install.CONTROL).mkdir(parents=True)
            (target / 'BOS.exe').write_bytes(b'original executable')
            path = target / name.PATH
            path.parent.mkdir(parents=True)
            path.write_bytes(corrected)
            ownership = dict(format=install.FORMAT, state='active', package_sha256='0' * 64, generated={})
            (target / install.CONTROL / 'ownership.json').write_bytes(install.safe.canonical(ownership))
            manifest = dict(generated={'BOS.exe': dict(bytes=19, sha256=sha(b'original executable')),
                                       name.PATH: dict(bytes=len(corrected), sha256=sha(corrected))})
            owned = (target, manifest, ownership, b'original executable')
            with mock.patch.object(install, 'owned', return_value=owned), mock.patch.object(install, 'ORIGINAL_SHA', sha(b'original executable')):
                self.assertEqual(install.rollback(target)['status'], 'rolled_back')
                self.assertEqual(path.read_bytes(), loose())                                  # the file is there again, exactly as shipped
                ownership['state'] = 'active'                                                  # an interrupted rollback run again
                self.assertEqual(install.rollback(target)['status'], 'rolled_back')
                self.assertEqual(path.read_bytes(), loose())
            # a file the user changed after the install is not touched
            path.write_bytes(corrected + b'// mine\r\n')
            ownership['state'] = 'active'
            with mock.patch.object(install, 'owned', return_value=owned), mock.patch.object(install, 'ORIGINAL_SHA', sha(b'original executable')):
                with self.assertRaisesRegex(ValueError, 'Modified generated file'):
                    install.rollback(target)
            self.assertEqual(path.read_bytes(), corrected + b'// mine\r\n')

    def test_verify_expects_the_sources_file_after_a_rollback(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp)
            (target / name.PATH).parent.mkdir(parents=True)
            (target / name.PATH).write_bytes(loose())
            (target / 'BOS.exe').write_bytes(b'x')
            ownership = dict(state='rolled_back')
            manifest = dict(files={}, generated={name.PATH: dict(bytes=0, sha256='0' * 64)})
            with mock.patch.object(install, 'owned', return_value=(target, manifest, ownership, b'x')), \
                    mock.patch.object(install.profile.layout, 'inspect'):
                self.assertEqual(install.verify(target)['state'], 'rolled_back')
                (target / name.PATH).write_bytes(name.corrected(loose()))
                with self.assertRaisesRegex(ValueError, 'Replaced file differs'):
                    install.verify(target)


if __name__ == '__main__':
    unittest.main()
