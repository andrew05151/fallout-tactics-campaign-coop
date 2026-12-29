"""Release V1: ``campaign_special_z18_decline`` on the composed image under qemu-i386.

The two sites run as emitted: the availability call (``0x6bb032``: stock callee ``0x6bac80`` or "not available") and the roll
branch (``0x6bcbe1``: random part, special part or the stock decline at ``0x6bce38``).  A missing toolchain fails the test.
"""
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_special_z18_decline as X
from tools.campaign_session_lifecycle import offset

BACK = X.AVAIL_SITE + 5                        # the replaced call returns here
EXITS = {'stock': X.AVAILABLE, 'back': BACK, 'random': X.ROLL_RANDOM, 'special': X.ROLL_SPECIAL, 'done': X.ROLL_DONE}
PREFIX = 'campaigns\\missions\\Special\\mission'
# name -> (path, authored flag +0x24)
ENTRIES = {'z18': (PREFIX + 'Z18.mis', 1), 'z03': (PREFIX + 'Z03.mis', 1), 'z19': (PREFIX + 'Z19.mis', 1),
           'z8': (PREFIX + 'Z08.mis', 1), 'short': ('Z18', 1), 'landscape': (PREFIX + 'Z18.mis', 0)}
RECORD = (' mov eax,[regs]', ' mov eax,[regs+4]', ' mov eax,[regs+8]', ' mov eax,[regs+12]', ' mov eax,[regs+24]\n sub eax,offset window',
          ' mov eax,[regs+28]', ' mov eax,[window+0x116]', ' movzx eax,byte ptr [window+0x101]', ' mov eax,[window+0x11a]')


def data():
    text = 'window: .zero 0x200\n'
    for name, (path, authored) in ENTRIES.items():
        raw = list((path + '\0').encode('utf-16-le'))
        text += f'.balign 4\n .long {len(path)}\np_{name}: .byte {",".join(map(str, raw))}\n'
        text += f'.balign 4\ne_{name}: .zero 0x20\n .long p_{name}\n .byte {authored},{1 - authored}\n .zero 10\n'
    return text


def case(site, entry, coop):
    lines = [f' mov dword ptr [{X.COOP:#x}],{coop}', ' mov dword ptr [window+0x116],0x1234', ' mov byte ptr [window+0x101],0',
             ' mov dword ptr [window+0x11a],0x55', ' mov ecx,0x33333333', ' mov edx,0x44444444', ' mov ebx,0', ' mov esi,offset window',
             ' mov edi,0x66666666']
    pointer = f'offset e_{entry}' if entry else '0'
    if site == 'available':                       # thiscall: ECX = window, the entry on the stack, the site is the CALL itself
        lines += [' mov ecx,offset window', f' push {pointer}', f' jmp {X.AVAIL_SITE:#x}']
    else:
        lines += [f' mov eax,{pointer}', f' jmp {X.ROLL_SITE:#x}']
    return '\n'.join(lines) + '\n'


def run(image, cases):
    rows = imgemu.run(image, [case(*c) for c in cases], EXITS, RECORD, data=data())
    names = ('eax', 'ecx', 'edx', 'ebx', 'esi', 'edi', 'pending', 'stopped', 'counter')
    return [dict(zip(names, r['values']), exit=r['exit'], stack=r['stack']) for r in rows]


class Z18Decline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base, cls.image = release_v1_images('campaign_special_z18_decline')

    def test_coop_z18_is_not_available_and_a_pending_one_is_declined_without_a_trace(self):
        available, rolled = run(self.image, [('available', 'z18', 1), ('roll', 'z18', 1)])
        self.assertEqual((available['exit'], available['eax'], available['stack']), ('back', 0, 0))        # "not available"
        self.assertEqual((available['edx'], available['ebx'], available['edi']), (0x44444444, 0, 0x66666666))
        # the stock decline: the pick is cleared and travel resumes; the location insert and pool erase are never reached
        self.assertEqual((rolled['exit'], rolled['pending'], rolled['stopped'], rolled['counter']), ('done', 0, 1, 0))
        self.assertEqual((rolled['ecx'], rolled['edx'], rolled['esi'], rolled['edi'], rolled['stack']),
                         (0x33333333, 0x44444444, 0, 0x66666666, 0))

    def test_every_other_special_and_everything_outside_coop_keeps_the_stock_code(self):
        cases = [(entry, 1) for entry in ('z03', 'z19', 'z8', 'short', 'landscape')] + [(entry, coop) for coop in (0, 2) for entry in ('z18', 'z03')]
        rows = run(self.image, [(site, entry, coop) for entry, coop in cases for site in ('available', 'roll')])
        for (entry, coop), available, rolled in zip(cases, rows[::2], rows[1::2]):
            with self.subTest(entry=entry, coop=coop):
                # the stock callee gets its this pointer, its return address and argument
                self.assertEqual((available['exit'], available['stack'], available['edx']), ('stock', 8, 0x44444444))
                self.assertEqual((rolled['exit'], rolled['pending'], rolled['stopped'], rolled['counter']), ('special', 0x1234, 0, 0x55))
                self.assertEqual((rolled['ecx'], rolled['edx'], rolled['edi'], rolled['stack']), (0x33333333, 0x44444444, 0x66666666, 0))

    def test_no_pending_special_still_rolls_the_random_encounter(self):
        for row in run(self.image, [('roll', None, 1), ('roll', None, 0)]):
            self.assertEqual((row['exit'], row['pending']), ('random', 0x1234))

    def test_one_page_two_sites_and_exact_original_bytes(self):
        self.assertEqual(len(self.image) - len(self.base), hotfix.PAGE)
        spans = [(offset(self.base, a, n), n) for a, n in X.HOOK_SPANS]
        changed = [i for i in range(0x1000, len(self.base)) if self.base[i] != self.image[i]]
        self.assertEqual([i for i in changed if not any(a <= i < a + n for a, n in spans)], [])
        with self.assertRaises(ValueError):
            X._append(self.image)


if __name__ == '__main__':
    unittest.main()
