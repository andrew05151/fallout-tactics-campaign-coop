"""M16-M20 stream C: the film hold's scope compare follows the story width (``campaign_film_width``), on the composed image under qemu-i386."""
import unittest

from tests.layer_base import imgemu, through
from tools import campaign_film_width as F
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_story_width as W
from tools.campaign_session_lifecycle import offset

BASE = 'campaign_skill_check_crit'
RECORD = 349
ZF = 0x40
NEXT = F.SITE + F.SITE_LENGTH
RECORDS = [' mov eax,[kept_flags]', ' mov eax,[regs+0]', ' mov eax,[regs+4]', ' mov eax,[regs+8]', ' mov eax,[regs+12]', ' mov eax,[regs+24]']


def compare(story, size):
    return (f' mov dword ptr [{W.STORY:#x}],{story}\n sub esp,0x40\n mov eax,0x11111111\n mov ecx,0x22222222\n mov edx,{size}\n'
            f' mov ebx,0x33333333\n mov esi,0x44444444\n jmp {F.SITE:#x}')


class FilmWidth(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = through(BASE)
        cls.image = F._append(cls.base)

    def rows(self, cases):
        return imgemu.run(self.image, cases, {'next': NEXT}, RECORDS)

    def test_one_page_one_site_and_a_second_application_is_refused(self):
        self.assertEqual(len(self.image) - len(self.base), hotfix.PAGE)
        with self.assertRaises(ValueError):
            F._append(self.image)
        site = offset(self.base, F.SITE, 6)
        changed = [i for i in range(len(self.base)) if self.base[i] != self.image[i]]
        self.assertEqual([i for i in changed if i >= 0x1000 and not site <= i < site + 6], [])
        self.assertEqual(F.HOOK_SPANS, ((0x1651344, 6),))
        # the branch after the compare is untouched
        self.assertEqual(self.image[site + 6:site + 8], b'\x0f\x85')

    def test_every_story_width_of_the_width_layer_is_accepted_and_every_other_size_is_not(self):
        cases = [compare(0, 39 * RECORD), compare(0, 41 * RECORD), compare(0, 38 * RECORD),
                 compare(5, 49 * RECORD), compare(5, 39 * RECORD), compare(7, 55 * RECORD), compare(7, 49 * RECORD)]
        rows = self.rows(cases)
        want = [True, False, False, True, False, True, False]
        for row, equal in zip(rows, want):
            self.assertEqual(row['exit'], 'next')
            self.assertEqual(bool(row['values'][0] & ZF), equal)

    def test_registers_and_the_stack_are_as_the_stock_compare_leaves_them(self):
        row, = self.rows([compare(0, 39 * RECORD)])
        self.assertEqual(row['stack'], 0x40)
        self.assertEqual(row['values'][1:], [0x11111111, 0x22222222, 39 * RECORD, 0x33333333, 0x44444444])

    def test_the_hook_span_matches_the_original_compare(self):
        raw = self.base
        at = offset(raw, F.SITE, 12)
        self.assertEqual(raw[at:at + 8], F.SITE_BYTES)


class FoundationWidths(FilmWidth):
    """The same page on the foundation's image: the story-width answers of the M16-M20 stories (22: 41, 23: 76, 24: 41, 25/26: 39)."""

    @classmethod
    def setUpClass(cls):
        cls.base = through('campaign_curtain_m1620_guest')
        cls.image = F._append(cls.base)

    def test_mission24_holds_the_film_at_41_controllers_and_missions_25_and_26_at_39(self):
        cases = [compare(24, 41 * RECORD), compare(24, 40 * RECORD), compare(24, 39 * RECORD), compare(25, 39 * RECORD), compare(26, 39 * RECORD),
                 compare(26, 14 * RECORD), compare(23, 76 * RECORD), compare(21, 39 * RECORD)]
        want = [True, False, False, True, True, False, True, True]
        for row, equal in zip(self.rows(cases), want):
            self.assertEqual(row['exit'], 'next')
            self.assertEqual(bool(row['values'][0] & ZF), equal)

    # the generic stories of the base class answer as before on this image
    def test_every_story_width_of_the_width_layer_is_accepted_and_every_other_size_is_not(self):
        super().test_every_story_width_of_the_width_layer_is_accepted_and_every_other_size_is_not()

    def test_the_hook_span_matches_the_original_compare(self):
        self.assertEqual(self.image[offset(self.base, F.SITE, 6) + 6:][:2], b'\x0f\x85')


if __name__ == '__main__':
    unittest.main()
