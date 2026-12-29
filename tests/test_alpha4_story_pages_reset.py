"""Layer campaign_story_pages_reset: the global runtime reset leaves the Mission 1-3 dialogue pages idle
(shipped bytes under qemu-i386).

run (from the repository root):  python3 -m unittest tests.test_alpha4_story_pages_reset
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import imgemu, before, through, unfixed, index     # noqa: E402
from tools import campaign_story_pages_reset as L                        # noqa: E402
from tools import campaign_hotfix_layer as hotfix                        # noqa: E402
from tools import campaign_briefing_present as briefing                  # noqa: E402

M = 'campaign_story_pages_reset'
CTX = 0xd02000
# The state a finished Mission 1 conversation leaves (read from the Wine pair, 2026-11-30): state 2, bound World/Game, phase 1.
WORDS = (0, 4, 8, 0x58, 0xb0, 0x100, 0x104, 0x31c, 0x3fc, 0x400, 0x40c, 0xffc)
STALE = (2, 0x2f97218, 0x6ae0368, 0, 1, 3, 4, 5, 6, 0x1111, 0x2222, 0x3333)


def case(target):
    text = ''.join(f' mov dword ptr [{page + off:#x}],{value}\n'
                   for page in L.PAGES for off, value in zip(WORDS, STALE))
    return (text + f' mov dword ptr [0xa45000],2\n mov dword ptr [{CTX:#x}],3\n mov ebx,0x1234\n mov esi,0x5678\n'
            f' mov edi,0x9abc\n stc\n call {target:#x}\n')


RECORD = tuple(f'mov eax,[{page + off:#x}]' for page in L.PAGES for off in WORDS) + (
    'mov eax,[0xa45000]', f'mov eax,[{CTX:#x}]', 'mov eax,ebx', 'mov eax,esi', 'mov eax,edi')


class StoryPagesReset(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = before(M), through(M)

    def run_image(self, raw):
        return imgemu.run(raw, [case(hotfix.jump_target(raw, L.SITE))], record=RECORD)[0]

    def split(self, row):
        n = len(WORDS)
        pages = [row['values'][i * n:(i + 1) * n] for i in range(len(L.PAGES))]
        return pages, row['values'][n * len(L.PAGES):]

    def test_before_leaves_the_pages_stale(self):
        pages, tail = self.split(self.run_image(self.before))
        self.assertEqual(pages, [list(STALE)] * 3)
        self.assertEqual(tail[:2], [0, 0])                       # the previous chain: Bunker page and context cleared

    def test_after_clears_the_presentation_words_only(self):
        row = self.run_image(self.after)
        pages, tail = self.split(row)
        cleared = [0] * 9 + list(STALE[9:])                      # 0..0x3ff idle; 0x400 and above untouched
        self.assertEqual(pages, [cleared] * 3)
        self.assertEqual(tail, self.split(self.run_image(self.before))[1])   # chain effect and registers unchanged
        self.assertEqual(row['stack'], 0)

    def test_the_briefing_readiness_pages_are_exactly_these(self):
        self.assertEqual(sorted(briefing.STORY.values()), sorted(L.PAGES))

    def test_the_later_guest_join_runs_the_same_chain(self):
        raw = through('campaign_guest_transition_reset')
        from tools import campaign_guest_transition_reset as guest
        self.assertEqual(guest.verify(before('campaign_guest_transition_reset')),
                         hotfix.jump_target(self.after, L.SITE))
        self.assertEqual(hotfix.jump_target(raw, L.SITE), hotfix.jump_target(self.after, L.SITE))

    def test_an_image_without_a_call_at_the_site_is_refused(self):
        raw = bytearray(self.before)
        from tools.campaign_session_lifecycle import offset
        raw[offset(raw, L.SITE, 1)] = 0x90
        with self.assertRaises(ValueError):
            L.verify(bytes(raw))


if __name__ == '__main__':
    unittest.main()
