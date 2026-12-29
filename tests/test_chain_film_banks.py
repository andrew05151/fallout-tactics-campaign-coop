"""M16-M20 stream C: the shared film hold has no film limit per session (``campaign_film_banks``), on the composed image under qemu-i386."""
import struct
import unittest

from tests.layer_base import before, imgemu
from tools import campaign_film_banks as B
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

NEXT = B.SITE + B.SITE_LENGTH
RECORDS = [f' mov eax,[{B.GENERATION:#x}]', ' mov eax,[regs+4]', ' mov eax,[regs+8]', ' mov eax,[regs+12]', ' mov eax,[regs+24]']


def start(generation):
    return (f' mov dword ptr [{B.GENERATION:#x}],{generation}\n sub esp,0x40\n mov eax,0x11111111\n mov ecx,0x22222222\n mov edx,0x55555555\n'
            f' mov ebx,0x33333333\n mov esi,0x44444444\n jmp {B.SITE:#x}')


class FilmBanks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = before('campaign_film_banks')
        cls.image = B._append(cls.base)

    def test_one_page_one_site_and_a_second_application_is_refused(self):
        self.assertEqual(len(self.image) - len(self.base), hotfix.PAGE)
        with self.assertRaises(ValueError):
            B._append(self.image)
        site = offset(self.base, B.SITE, B.SITE_LENGTH)
        changed = [i for i in range(len(self.base)) if self.base[i] != self.image[i]]
        self.assertEqual([i for i in changed if i >= 0x1000 and not site <= i < site + B.SITE_LENGTH], [])
        self.assertEqual(B.HOOK_SPANS, ((0x15e9147, 13),))

    def test_the_replaced_branch_led_to_the_refusal_and_the_next_instruction_is_the_window_check(self):
        at = offset(self.base, B.SITE, 32)
        target = NEXT + struct.unpack_from('<i', self.base, at + 9)[0]
        refusal = offset(self.base, target, 10)
        self.assertEqual(self.base[refusal:refusal + 10], b'\xc7\x05' + struct.pack('<II', B.film.DATA + 60, 2))       # fault 2
        self.assertEqual(self.base[at + 13:at + 18], b'\xa1' + struct.pack('<I', B.film.DATA + 8))                      # mov eax,[D+8]

    def test_the_first_three_films_keep_their_bank_and_the_fourth_starts_again_at_the_first(self):
        rows = imgemu.run(self.image, [start(g) for g in (0, 1, 2, 3, 4)], {'next': NEXT}, RECORDS)
        self.assertEqual([r['exit'] for r in rows], ['next'] * 5)
        self.assertEqual([r['values'][0] for r in rows], [0, 1, 2, 0, 0])
        for row in rows:
            self.assertEqual(row['stack'], 0x40)
            self.assertEqual(row['values'][1:], [0x22222222, 0x55555555, 0x33333333, 0x44444444])


if __name__ == '__main__':
    unittest.main()
