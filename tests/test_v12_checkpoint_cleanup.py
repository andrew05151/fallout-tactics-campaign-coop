"""V1.2: the launcher removes copies in the checkpoint folder that nothing reads any more, and nothing else
(``tools/campaign_checkpoint_cleanup.py``)."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from tools import campaign_checkpoint_cleanup as cleanup

BASE = 1_700_000_000


def digest(data):
    return hashlib.sha256(data).hexdigest()


class CheckpointCleanup(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.app = self.root/'game'
        self.app.mkdir()
        self.folder = self.root/'game-checkpoints'
        self.archive = self.folder/cleanup.ARCHIVE
        self.archive.mkdir(parents=True)

    def make(self, path, data, when):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        os.utime(path, (BASE + when, BASE + when))
        return path

    def native(self, number, when=None):
        data = b'map %d ' % number * 20
        return self.make(self.folder/f'map-native-{digest(data)}.sav', data, number if when is None else when)

    def export(self, number, when=None, *, shared=()):
        """One export: its record and its two files (plus ``shared`` ones already there)."""
        when = number if when is None else when
        members = {}
        for name in ('save.cam', 'random.sav'):
            data = f'{name} {number}'.encode() * 10
            self.make(self.archive/f'{digest(data)}.bin', data, when)
            members[name] = digest(data)
        members.update({f'kept{n}.sav': value for n, value in enumerate(shared)})
        frame = f'frame {number}'.encode()
        record = json.dumps(dict(frame=frame.hex(), members=members)).encode()
        return self.make(self.archive/f'export-{digest(frame)}.json', record, when), members

    def files(self):
        return sorted(str(p.relative_to(self.folder)) for p in self.folder.rglob('*') if p.is_file() or p.is_symlink())

    def names(self, paths):
        return sorted(str(p.relative_to(self.folder)) for p in paths)

    def test_only_the_newest_copies_stay(self):
        natives = [self.native(n) for n in range(7)]
        exports = [self.export(n) for n in range(5)]
        kept = natives[3:] + [record for record, _ in exports[3:]] + [self.archive/f'{h}.bin'
                                                                    for _, m in exports[3:] for h in m.values()]
        expected = self.names(kept)
        size = sum(p.stat().st_size for p in self.folder.rglob('*') if p.is_file()) - sum(p.stat().st_size for p in kept)
        result = cleanup.clean(self.app, self.folder)
        self.assertEqual((result['removed'], result['bytes'], result['left']), (3 + 3 + 6, size, 0))
        self.assertEqual(self.files(), expected)
        self.assertIsNone(cleanup.clean(self.app, self.folder))

    def test_a_file_that_an_older_and_a_kept_record_name_stays(self):
        first, members = self.export(0)
        shared = members['save.cam']
        self.export(1)
        self.export(2, shared=[shared])
        cleanup.clean(self.app, self.folder)
        self.assertFalse(first.exists())
        self.assertTrue((self.archive/f'{shared}.bin').exists())
        self.assertFalse((self.archive/f'{members["random.sav"]}.bin').exists())

    def test_everything_else_stays(self):
        for n in range(7):
            self.native(n)
        for n in range(4):
            self.export(n)
        others = [self.make(self.folder/name, data, 0) for name, data in (
            (f'depart-{"a" * 64}.json', b'{}'), (f'arrival-{"b" * 64}.json', b'{}'), (f'map-{"c" * 64}.json', b'{}'),
            (f'authored-{digest(b"x")}.sav', b'x'), ('latest-automatic.json', b'{}'), (f'auto-{"d" * 64}/save.cam', b'c'),
            (f'recoveries/native-cache-{"e" * 64}/save.cam', b'c'), ('My game.sav', b'mine'), ('map-native-notes.txt', b'mine'),
            (f'map-native-{digest(b"old")}.sav.bak', b'old'), (f'{cleanup.ARCHIVE}/readme.txt', b'mine'),
            (f'{cleanup.ARCHIVE}/.coop-0123456789ab.tmp', b'half'))]
        cleanup.clean(self.app, self.folder)
        for path in others:
            self.assertTrue(path.exists(), path)

    def test_a_wrong_hash_stops_only_that_file(self):
        natives = [self.native(n) for n in range(7)]
        natives[0].write_bytes(b'something else')
        os.utime(natives[0], (BASE, BASE))
        exports = [self.export(n) for n in range(4)]
        bad_bin = self.archive/f'{exports[0][1]["save.cam"]}.bin'
        bad_bin.write_bytes(b'something else')
        foreign = self.make(self.archive/f'export-{"f" * 64}.json', b'not json', 0)
        renamed, renamed_members = self.export(9, when=0)
        renamed = renamed.rename(self.archive/f'export-{"9" * 64}.json')       # its name no longer fits its frame
        result = cleanup.clean(self.app, self.folder)
        self.assertTrue(natives[0].exists() and bad_bin.exists() and foreign.exists() and renamed.exists())
        self.assertTrue(all((self.archive/f'{h}.bin').exists() for h in renamed_members.values()))
        self.assertFalse(natives[1].exists() or natives[2].exists() or exports[0][0].exists() or exports[1][0].exists())
        self.assertEqual(result['left'], 4)          # the two wrong contents, the two records that are not judged

    def test_an_unreadable_record_keeps_every_bin(self):
        exports = [self.export(n) for n in range(4)]
        real = cleanup._record

        def record(path, size):
            if path == exports[3][0]:
                raise PermissionError('held')
            return real(path, size)

        with mock.patch.object(cleanup, '_record', record):
            cleanup.clean(self.app, self.folder)
        self.assertEqual(len(list(self.archive.glob('*.bin'))), 8)
        self.assertFalse(exports[0][0].exists())

    def test_equal_dates_keep_all(self):
        for n in range(7):
            self.native(n, when=5)
        for n in range(5):
            self.export(n, when=5)
        before = self.files()
        self.assertIsNone(cleanup.clean(self.app, self.folder))
        self.assertEqual(self.files(), before)

    def test_the_whole_boundary_second_stays(self):
        natives = [self.native(n, when=(0, 1, 2, 2, 3, 4, 5)[n]) for n in range(7)]
        cleanup.clean(self.app, self.folder)
        self.assertEqual([p.exists() for p in natives], [False, False, True, True, True, True, True])

    def test_nothing_while_a_game_runs_or_cannot_be_told(self):
        for n in range(7):
            self.native(n)
        before = self.files()
        for busy, why in ((True, 'a game runs from this folder'), (None, 'whether the game is running cannot be told')):
            with mock.patch.object(cleanup.running, 'game_running', return_value=busy):
                self.assertEqual(cleanup.clean(self.app, self.folder), dict(skipped=why))
            self.assertEqual(self.files(), before)

    def test_links(self):
        outside = self.root/'elsewhere'
        real = [self.make(outside/f'map-native-{digest(bytes([n]))}.sav', bytes([n]), n) for n in range(7)]
        # a linked checkpoint folder, and a linked archive inside an own one
        linked = self.root/'linked-checkpoints'
        linked.symlink_to(outside, target_is_directory=True)
        self.assertEqual(cleanup.clean(self.app, linked), dict(skipped='linked folder'))
        self.assertTrue(all(p.exists() for p in real))
        self.archive.rmdir()
        other = self.root/'other-archive'
        other.mkdir()
        self.archive.symlink_to(other, target_is_directory=True)
        for n in range(7):
            self.native(n)
        before = self.files()
        self.assertEqual(cleanup.clean(self.app, self.folder), dict(skipped='linked folder'))
        self.assertEqual(self.files(), before)
        # a link standing as one of the files is not one of ours
        self.archive.unlink()
        link = self.folder/real[0].name
        link.symlink_to(real[0])
        cleanup.clean(self.app, self.folder)
        self.assertTrue(link.is_symlink() and real[0].exists())

    def test_no_folder_and_errors_never_raise(self):
        self.assertIsNone(cleanup.clean(self.app, self.root/'nowhere'))
        natives = [self.native(n) for n in range(7)]
        with mock.patch.object(cleanup.running, 'game_running', side_effect=RuntimeError('boom')):
            self.assertEqual(cleanup.clean(self.app, self.folder), dict(error='RuntimeError: boom'))
        unlink = os.unlink

        def held(path):
            if Path(path) == natives[0]:
                raise PermissionError('held')
            unlink(path)

        with mock.patch.object(cleanup.os, 'unlink', held):
            result = cleanup.clean(self.app, self.folder)
        self.assertEqual((result['removed'], result['left'], result['names']), (2, 1, [natives[0].name]))


if __name__ == '__main__':
    unittest.main()
