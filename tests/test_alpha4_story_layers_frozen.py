"""Admitting a further story in the table must not change the bytes of the accepted story layers.

run (from the repository root):  python3 -m unittest tests.test_alpha4_story_layers_frozen
"""
from dataclasses import replace
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import campaign_story_departure as departure                  # noqa: E402
from tools import campaign_story_identity as identity                    # noqa: E402
from tools import campaign_story_lobby as lobby                          # noqa: E402
from tools import campaign_story_table as stories                        # noqa: E402


class Frozen(unittest.TestCase):
    def test_admitting_peoria_changes_no_accepted_page(self):
        address = 0x1700000
        pages = lambda: (departure.build(address)[0], identity.build(address, identity.product_admitted())[0],  # noqa: E731
                         lobby.build(address)[0])
        before = pages()
        every = tuple(replace(s, admitted=True) for s in stories.STORIES)
        with mock.patch.object(stories, 'STORIES', every), \
                mock.patch.object(stories, 'BY_STEM', {s.stem: s for s in every}):
            self.assertEqual(pages(), before)
        self.assertEqual([s.stem for s in departure.admitted()], ['mission04'])
        self.assertEqual(identity.product_admitted(), ('03', '04'))


if __name__ == '__main__':
    unittest.main()
