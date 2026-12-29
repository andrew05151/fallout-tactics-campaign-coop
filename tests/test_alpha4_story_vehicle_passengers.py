"""Recruits cleanup placement with a soldier inside a vehicle: the shipped bytes under qemu-i386
(``campaign_story_vehicle_passengers``).

run (from the repository root):  python3 -m unittest tests.test_alpha4_story_vehicle_passengers
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import before, imgemu, through                      # noqa: E402
from tools import campaign_story_vehicle_passengers as L                  # noqa: E402

M = 'campaign_story_vehicle_passengers'
PLACED, ROWS, COUNT, IS_BAD_READ_PTR = 0x15f32cb, 0xd13104, 0xd13028, 0x7fc13c
ACTOR = 0x80c1d0
HUMMER = 0x00030001                                   # registry index 3, generation 1
DATA = '''
.balign 16
world: .zero 0x743
 .long registry
 .long registry_end
registry: .zero 8*8
registry_end: .long 0
walker: .zero 0x1100
rider: .zero 0x1100
vehicle: .zero 0x1100
result: .long 0
'''
HELPERS = '''
readable_stub:
 xor eax,eax
 ret 8
'''


def case(coop=1, owner=1, kind=L.VEHICLE, generation=1, ride=HUMMER, walker_box=True):
    box = lambda who: ''.join(f' mov dword ptr [{who}+{0x61 + 4 * k:#x}],{v}\n' for k, v in enumerate((10, 20, 13, 23)))  # noqa: E731
    return (f' mov dword ptr [{L.COOP:#x}],{coop}\n mov dword ptr [{L.WORLD:#x}],offset world\n'
            f' mov dword ptr [{IS_BAD_READ_PTR:#x}],offset readable_stub\n'
            ' mov edi,offset walker\n mov ecx,0x1100*3\n xor eax,eax\n rep stosb\n'
            f' mov dword ptr [walker],{ACTOR:#x}\n mov dword ptr [rider],{ACTOR:#x}\n'
            + (box('walker') if walker_box else '') +
            f' mov dword ptr [rider+0x193],{ride:#x}\n mov dword ptr [vehicle],{kind:#x}\n'
            f' mov dword ptr [vehicle+0x163],{owner}\n mov dword ptr [registry+24],offset vehicle\n'
            f' mov word ptr [registry+30],{generation}\n'
            f' mov dword ptr [{COUNT:#x}],2\n mov dword ptr [{ROWS:#x}],offset walker\n'
            f' mov dword ptr [{ROWS + 64:#x}],offset rider\n call {PLACED:#x}\n mov [result],eax\n jmp {{back}}\n')


CASES = {
    'passenger': case(),
    'passenger_of_guest_vehicle': case(owner=38),
    'npc_vehicle': case(owner=5),
    'not_a_vehicle': case(kind=ACTOR),
    'stale_generation': case(generation=2),
    'index_past_registry': case(ride=0x00400001),
    'outside_coop': case(coop=0),
    'on_foot_without_box': case(ride=0),
    'walker_without_box': case(walker_box=False),
}


class Passengers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        def run(raw):
            rows = imgemu.run(raw, list(CASES.values()), {}, ('mov eax,[result]',), data=DATA, helpers=HELPERS)
            return {name: (row['exit'], row['values'][0] & 0xffffffff) for name, row in zip(CASES, rows)}
        cls.before, cls.after = run(before(M)), run(through(M))

    def test_the_previous_image_refuses_a_passenger(self):
        self.assertEqual(self.before['passenger'], ('returned', 0))

    def test_a_passenger_of_a_human_vehicle_is_placed(self):
        for name in ('passenger', 'passenger_of_guest_vehicle'):
            self.assertEqual(self.after[name], ('returned', 1), name)

    def test_everyone_else_is_judged_as_before(self):
        for name in ('npc_vehicle', 'not_a_vehicle', 'stale_generation', 'index_past_registry', 'outside_coop',
                     'on_foot_without_box', 'walker_without_box'):
            self.assertEqual(self.after[name], ('returned', 0), name)
            self.assertEqual(self.before[name], ('returned', 0), name)


if __name__ == '__main__':
    unittest.main()
