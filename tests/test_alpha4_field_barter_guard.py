"""Outside a Bunker a co-op click opens no one-sided barter: the shipped bytes under qemu-i386.

Native finding (Wine pair, candidate a794c0b4, 2026-12-01): a direct click on Macomb's librarian opened a barter window
on the Host only while the World ran; an accepted offer left the two games with different inventories.

run (from the repository root):  python3 -m unittest tests.test_alpha4_field_barter_guard
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import before, imgemu, through                      # noqa: E402
from tools import campaign_field_barter_guard as layer                    # noqa: E402

REGISTERS = (0x11111111, 0x22222222, 0x33333333, 0x44444444, 0x55555555, 0x66666666)   # eax ecx edx ebx ebp esi


class FieldBarterGuard(unittest.TestCase):
    #        co-op word, multiplayer World, context
    CASES = {'Freeport': (1, 1, 2), 'story mission': (1, 1, 3), 'encounter': (1, 1, 4), 'Mission 1': (1, 1, 0),
             'Bunker': (1, 1, 1), 'single player': (1, 0, 3), 'original multiplayer': (0, 1, 3)}
    REFUSES = {'Freeport', 'story mission', 'encounter', 'Mission 1'}

    def run_cases(self, image):
        cases = []
        for coop, multiplayer, context in self.CASES.values():
            cases.append(f''' mov dword ptr [{layer.COOP:#x}],{coop}
 mov byte ptr [world+{layer.MULTIPLAYER:#x}],{multiplayer}
 mov dword ptr [{layer.CONTEXT:#x}],{context}
 mov eax,{REGISTERS[0]}
 mov ecx,{REGISTERS[1]}
 mov edx,{REGISTERS[2]}
 mov ebx,{REGISTERS[3]}
 mov ebp,{REGISTERS[4]}
 mov esi,{REGISTERS[5]}
 mov edi,offset world
 jmp {layer.SITE:#x}
''')
        record = [f'mov eax,[regs+{4 * i}]' for i in (0, 1, 2, 3, 5, 6)] + ['mov eax,[regs+28]\n sub eax,offset world']
        return imgemu.run(image, cases, {'router': layer.ROUTER, 'refused': layer.REFUSED}, record,
                          data='world: .zero 0x800\n')

    def test_only_co_op_clicks_outside_a_bunker_are_refused(self):
        rows = self.run_cases(through('campaign_field_barter_guard'))
        got = dict(zip(self.CASES, rows))
        self.assertEqual({name for name, row in got.items() if row['exit'] == 'refused'}, self.REFUSES)
        for name, row in got.items():
            self.assertEqual(row['values'], [*REGISTERS, 0], name)          # nothing disturbed, EDI still the World
            self.assertEqual(row['stack'], 0, name)

    def test_before_this_layer_every_case_reached_the_router(self):
        rows = self.run_cases(before('campaign_field_barter_guard'))
        self.assertEqual({row['exit'] for row in rows}, {'router'})

    def test_a_second_application_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'barter owner gate'):
            layer.plan(through('campaign_field_barter_guard'))


if __name__ == '__main__':
    unittest.main()
