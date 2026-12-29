"""The Mission 1 saved-party search asks a small non-soldier entity for four bytes only (shipped bytes under qemu-i386; the readability
helper is a recorded stub).

run (from the repository root):  python3 -m unittest tests.test_alpha4_m1_party_probe
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import before, imgemu, through                      # noqa: E402
from tools import campaign_hotfix_layer as hotfix                         # noqa: E402
from tools import campaign_m1_load_party_probe as L                       # noqa: E402

SLOT, SOLDIER, SMALL_SOLDIER, OTHER, SMALL_OTHER, UNREADABLE = 0x3801000, 0x3801100, 0x3801200, 0x3801300, 0x3801400, 0x3801500
LOG = SLOT + 0x40                          # count, then the requested sizes
# readable(EAX, EDX): a "small" entity answers only requests of at most 4 bytes, the unreadable one none; ECX and EDX preserved
HELPERS = f'''
stub_readable:
 push ecx
 mov ecx,[{LOG:#x}]
 mov [{LOG + 4:#x}+ecx*4],edx
 inc dword ptr [{LOG:#x}]
 cmp eax,{UNREADABLE:#x}
 je stub_no
 cmp edx,4
 jbe stub_yes
 cmp eax,{SMALL_OTHER:#x}
 je stub_no
 cmp eax,{SMALL_SOLDIER:#x}
 je stub_no
stub_yes:
 mov eax,1
 pop ecx
 ret
stub_no:
 xor eax,eax
 pop ecx
 ret
'''
RECORD = tuple(f'mov eax,[{LOG + 4 * n:#x}]' for n in range(3)) + ('mov eax,[regs]', 'mov eax,[regs+4]', 'mov eax,[regs+8]', 'mov eax,[regs+24]')
CASES = {'soldier': (SOLDIER, True), 'soldier too small': (SMALL_SOLDIER, True), 'other entity': (OTHER, False),
         'small other entity': (SMALL_OTHER, False), 'unreadable entity': (UNREADABLE, False)}


def case(entity, soldier):
    first = L.ACTOR if soldier else 0x817a2c
    return f''' mov dword ptr [{SLOT:#x}],offset stub_readable
 mov dword ptr [{LOG:#x}],0
 mov dword ptr [{LOG + 4:#x}],0
 mov dword ptr [{LOG + 8:#x}],0
 mov dword ptr [{entity:#x}],{first:#x}
 mov eax,{entity:#x}
 mov ecx,0x11111111
 mov edx,0x300
 mov esi,{entity:#x}
 jmp {L.SITE:#x}
'''


def run(image):
    return imgemu.run(image, [case(*c) for c in CASES.values()], {'back': L.SITE + 5}, RECORD, data=' .zero 0x1000\n', helpers=HELPERS,
                      patches=[(L.READABLE, b'\xff\x25' + SLOT.to_bytes(4, 'little'))])


class PartyProbe(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = through('campaign_m1_load_party_probe')
        cls.old = before('campaign_m1_load_party_probe')

    def answers(self, image):
        out = {}
        for name, row in zip(CASES, run(image)):
            count, first, second, eax, ecx, edx, esi = row['values']
            self.assertEqual((row['exit'], row['stack']), ('back', 0))
            self.assertEqual((ecx, edx, esi), (0x11111111, 0x300, CASES[name][0]), name)
            out[name] = (eax, [first, second][:count])
        return out

    def test_the_accepted_search_refused_a_small_entity_that_is_no_soldier(self):
        self.assertEqual(self.answers(self.old)['small other entity'], (0, [0x300]))

    def test_only_a_soldier_or_an_unreadable_entity_can_refuse(self):
        self.assertEqual(self.answers(self.image), {
            'soldier': (1, [4, 0x300]), 'soldier too small': (0, [4, 0x300]), 'other entity': (1, [4]),
            'small other entity': (1, [4]), 'unreadable entity': (0, [4])})

    def test_the_layer_is_one_page_one_call_and_refuses_reapplication(self):
        machine, patches = L.plan(self.old)
        self.assertEqual(len(machine), hotfix.PAGE)
        self.assertEqual([(a, len(b)) for a, b in patches], [(L.SITE, 5)])
        with self.assertRaises(ValueError):
            L.plan(L._append(self.old))


if __name__ == '__main__':
    unittest.main()
