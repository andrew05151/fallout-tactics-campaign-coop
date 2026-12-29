"""The launcher verifies the story map the engine would open: a loose copy before the archive (Sol, Peoria finding 3).

run (from the repository root):  python3 -m unittest tests.test_alpha4_story_original
"""
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'packaging/alpha02'))
import alpha02_profile as profile                                   # noqa: E402

NAME = 'mission05.mis'


class Original(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.app = Path(self.temporary.name).resolve() / 'app'
        self.loose = self.app / 'core/campaigns/missions/core'
        self.loose.mkdir(parents=True)
        with zipfile.ZipFile(self.app / profile.STORY_ARCHIVES[NAME], 'w') as archive:
            archive.writestr('campaigns/missions/core/' + NAME, b'archived')

    def tearDown(self):
        self.temporary.cleanup()

    def test_without_a_loose_copy_the_archive_is_read(self):
        self.assertEqual(profile.story_original(self.app, self.loose, NAME), b'archived')

    def test_a_loose_copy_in_any_case_is_the_map_to_verify(self):
        for spelled in (NAME, 'Mission05.MIS'):
            path = self.loose / spelled
            path.write_bytes(b'loose')
            self.assertEqual(profile.story_original(self.app, self.loose, NAME), b'loose', spelled)
            path.unlink()

    def test_two_spellings_are_refused(self):
        for spelled in (NAME, 'MISSION05.mis'):
            (self.loose / spelled).write_bytes(b'x')
        with self.assertRaises(ValueError):
            profile.story_original(self.app, self.loose, NAME)


if __name__ == '__main__':
    unittest.main()
