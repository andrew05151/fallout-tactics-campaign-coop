"""V1.1: the launcher removes old area-change saves, and nothing else (``tools/campaign_load_cleanup.py``)."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from tools import campaign_load_cleanup as cleanup

STAMP = '000c07ea00180004002c000d01160018'


def entry(n, kind='Entry'):
    return f'FOTCoop{kind}-0000014c-{n:08x}-{STAMP}.sav'


class LoadCleanup(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.app = self.root/'game'
        self.folder = self.app/'core/user/alpha02-load'
        self.folder.mkdir(parents=True)

    def make(self, path, age, data=b'x' * 10):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        os.utime(path, (1_700_000_000 - age, 1_700_000_000 - age))
        return path

    def saves(self, count, kind='Entry'):
        return [self.make(self.folder/entry(n, kind), age=1000 - n) for n in range(count)]      # higher n is newer

    def names(self):
        return sorted(p.name for p in self.folder.iterdir())

    def test_only_the_newest_stay_of_both_kinds_together(self):
        self.saves(6)
        self.saves(3, 'Map')
        newest = sorted(self.folder.iterdir(), key=lambda p: (p.stat().st_mtime_ns, p.name), reverse=True)[:cleanup.KEEP]
        result = cleanup.clean(self.app)
        self.assertEqual(result, dict(removed=9 - cleanup.KEEP, bytes=10 * (9 - cleanup.KEEP), left=0))
        self.assertEqual(self.names(), sorted(p.name for p in newest))
        self.assertIsNone(cleanup.clean(self.app))

    def test_few_saves_or_no_folder_is_nothing_to_do(self):
        self.saves(cleanup.KEEP)
        with mock.patch.object(cleanup.running, 'game_running', side_effect=AssertionError('not asked')):
            self.assertIsNone(cleanup.clean(self.app))
        self.assertIsNone(cleanup.clean(self.root/'nowhere'))
        self.assertEqual(len(self.names()), cleanup.KEEP)

    def test_other_names_folders_and_links_are_never_removed(self):
        self.saves(cleanup.KEEP)                                    # newer than everything below
        kept = ['depart-ready.bin', 'host-ready.bin', 'guest-ready.bin', 'send.bin', 'received.bin', 'map-save-request.bin',
                'map-save-published.bin', 'session-export-preserved.bin', '.alpha02-load-abcd1234', 'My game.sav',
                'FOTCoopAuto-M4-0000014c-00000001-' + STAMP + '.sav', entry(1) + '.bak', entry(2) + '.fotold',
                'x' + entry(3), entry(4).replace('.sav', '.SAV')]
        for name in kept:
            self.make(self.folder/name, age=5000)
        (self.folder/entry(100)).mkdir()                             # a folder under a save's name
        outside = self.make(self.root/'elsewhere.sav', age=5000)
        (self.folder/entry(101)).symlink_to(outside)                 # a link under a save's name
        side = self.make(self.folder/(entry(102) + '.coop.json'), age=5000)   # beside no save
        before = self.names()
        self.assertIsNone(cleanup.clean(self.app))
        self.assertEqual(self.names(), before)
        self.make(self.folder/entry(50), age=9000)                   # one old save is removed, with everything else left
        self.assertEqual(cleanup.clean(self.app)['removed'], 1)
        self.assertEqual(self.names(), before)
        self.assertTrue(outside.is_file() and side.is_file())

    def test_a_save_beside_takes_its_record_with_it_and_other_folders_are_not_touched(self):
        old = self.saves(cleanup.KEEP + 1)[0]
        side = self.make(old.with_name(old.name + '.coop.json'), age=1000)
        others = [self.make(self.app/'core/user/save'/entry(0), age=9000),
                  self.make(self.app/'core/user/$$current$$'/entry(0), age=9000),
                  self.make(self.root/'game-checkpoints'/entry(0), age=9000)]
        self.assertEqual(cleanup.clean(self.app)['removed'], 1)
        self.assertFalse(old.exists() or side.exists())
        self.assertTrue(all(p.is_file() for p in others))

    def test_nothing_while_a_game_runs_or_cannot_be_told(self):
        self.saves(cleanup.KEEP + 3)
        before = self.names()
        for answer, why in ((True, 'a game runs from this folder'), (None, 'whether the game is running cannot be told')):
            with mock.patch.object(cleanup.running, 'game_running', return_value=answer):
                self.assertEqual(cleanup.clean(self.app), dict(skipped=why))
            self.assertEqual(self.names(), before)
        with mock.patch.object(cleanup.running, 'game_running', side_effect=PermissionError()):
            self.assertEqual(cleanup.clean(self.app), dict(skipped='PermissionError'))
        self.assertEqual(self.names(), before)

    def test_a_linked_folder_is_another_installations(self):
        other = self.root/'other'
        self.folder.rmdir()
        other.mkdir()
        self.folder.symlink_to(other, target_is_directory=True)
        self.saves(cleanup.KEEP + 3)
        self.assertEqual(cleanup.clean(self.app), dict(skipped='linked folder'))
        self.assertEqual(len(list(other.iterdir())), cleanup.KEEP + 3)

    def test_a_file_that_cannot_be_removed_stays_and_is_counted(self):
        self.saves(cleanup.KEEP + 2)
        real = os.unlink
        with mock.patch.object(cleanup.os, 'unlink', side_effect=lambda p: (_ for _ in ()).throw(PermissionError())
                               if Path(p).name == entry(0) else real(p)):
            self.assertEqual(cleanup.clean(self.app), dict(removed=1, bytes=10, left=1))
        self.assertIn(entry(0), self.names())


if __name__ == '__main__':
    unittest.main()
