"""Completed-set campaign history: Macomb and Peoria in either order, offline.

Peoria is not admitted by the product; these tests admit it at run time to check the launcher's rules.  Original maps and
the preparation fixtures are required.  No native evidence.

run (from the repository root):  python3 -m unittest tests.test_alpha4_story_either_order
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import campaign_alpha4_progression as progression                # noqa: E402


class Sets(unittest.TestCase):
    def test_prerequisites_follow_the_original_triggers(self):
        self.assertEqual(progression.prerequisites(2), {1})
        self.assertEqual(progression.prerequisites(4), {1, 2, 3})
        self.assertEqual(progression.prerequisites(5), {1, 2, 3})
        self.assertEqual(progression.prerequisites(6), {1, 2, 3, 4, 5})
        with self.assertRaises(ValueError):
            progression.prerequisites(18)

    def test_only_closed_sets_are_campaigns(self):
        for good in ({1}, {1, 2}, {1, 2, 3}, {1, 2, 3, 4}, {1, 2, 3, 5}, {1, 2, 3, 4, 5}, {1, 2, 3, 4, 5, 6}):
            self.assertTrue(progression.closed(good), good)
        for bad in ({2}, {1, 3}, {1, 2, 4}, {1, 2, 3, 6}, {1, 2, 3, 4, 6}):
            self.assertFalse(progression.closed(bad), bad)


if __name__ == '__main__':
    unittest.main()
