"""A field barter is refused once the shared session phase banks are used up (shipped bytes under qemu-i386).

Layer 86's admission runs against the composed image, with the stock session reset live, as in its own test.

run (from the repository root):  python3 -m unittest tests.test_alpha4_field_barter_phase_bound
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import before, imgemu, through                      # noqa: E402
from tests import test_alpha4_field_barter as field_test                  # noqa: E402
from tools import campaign_field_barter as field                          # noqa: E402
from tools import campaign_field_barter_phase_bound as L                  # noqa: E402
from tools import campaign_hotfix_layer as hotfix                         # noqa: E402

F, D = field.F, field.D
SLOT = field_test.SLOT
RECORD = tuple(f'mov eax,[{a:#x}]' for a in (F, D, L.EPOCH, L.REFUSED_COUNT, field.BUNKER_WORDS, 0xd02000, F + 48, D + 0x58, 0xf00400 + 64))


class PhaseBound(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = through('campaign_field_barter_phase_bound')
        cls.old = before('campaign_field_barter_phase_bound')
        cls.site, cls.setup = L.setup_call(cls.old)
        cls.labels = field.build(L.FIELD_PAGE)[1]

    def click(self, epoch, record_state=0, context=2):
        return (field_test.world_state(context=context) + f''' mov dword ptr [{D:#x}],{record_state}
 mov dword ptr [{L.EPOCH:#x}],{epoch}
 mov dword ptr [{D + 0x58:#x}],0          # (cases share one process)
 mov dword ptr [{L.REFUSED_COUNT:#x}],0
 mov dword ptr [{0xf00440:#x}],0
 sub esp,0x40
 mov dword ptr [esp+0x14],{field_test.INITIATOR}
 mov dword ptr [esp+0x18],{field_test.MERCHANT}
 mov edi,offset world
 mov esi,offset players+0x15d
 lea ebx,[game+0xfa]
 jmp {self.labels['admit']:#x}
''')

    def run_cases(self, cases):
        patches = [(address, b'\xff\x25' + (SLOT + 4 * n).to_bytes(4, 'little')) for n, address in enumerate(field_test.STUBS)]
        prefix = ''.join(f' mov dword ptr [{SLOT + 4 * n:#x}],offset {name}\n' for n, name in enumerate(field_test.STUBS.values()))
        return imgemu.run(self.image, [prefix + case for case in cases],
                          {'admitted': field.CONTEXT1_GATE, 'refused': field.PREVIOUS[field.GATE]}, RECORD,
                          data=field_test.DATA, helpers=field_test.HELPERS, patches=patches)

    def test_the_last_usable_bank_is_admitted_and_the_next_is_refused_without_a_trace(self):
        cases = {'a fresh World': (0, 0, True), 'the last bank': (24, 0, True), 'the banks are spent': (25, 0, False),
                 'past the wire byte': (26, 0, False), 'a finished record: its reset takes the last bank': (23, 2, True),
                 'a finished record: its reset passes it': (24, 2, False)}
        rows = self.run_cases([self.click(epoch, state) for epoch, state, _ in cases.values()])
        for (name, (epoch, state, admitted)), row in zip(cases.items(), rows):
            with self.subTest(name):
                f, d, after, refused, words, context, aborts, held, armed = row['values']
                self.assertEqual((row['exit'], row['stack']), ('admitted' if admitted else 'refused', 0x40))
                self.assertEqual(after, epoch + bool(state))
                if admitted:
                    self.assertEqual((f, d, held, refused, aborts, armed, context), (1, 2, 1, 0, 0, 1, 1))
                else:
                    self.assertEqual((f, d, held, refused, aborts, armed, context, words), (0, 0, 0, 1, 1, 0, 2, 0x1111),
                                     'nothing is bound, held or armed and the story keeps its context and Client words')

    def test_the_layer_is_one_page_one_patch_and_refuses_reapplication(self):
        machine, patches = L.plan(self.old)
        self.assertEqual(len(machine), hotfix.PAGE)
        self.assertEqual([a for a, _ in patches], [self.site])
        self.assertEqual(hotfix.jump_target(self.old, self.site), self.setup)
        self.assertTrue(L.FIELD_PAGE <= self.site < L.FIELD_PAGE + hotfix.PAGE)
        with self.assertRaises(ValueError):
            L.plan(L._append(self.old))


if __name__ == '__main__':
    unittest.main()
