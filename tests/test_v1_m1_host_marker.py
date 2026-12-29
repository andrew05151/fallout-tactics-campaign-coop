"""Release V1: a co-op New Campaign marks the first mission's campaign as present on the Host too (``tools/campaign_m1_host_marker.py``)."""
import struct
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_m1_host_marker as layer
from tools.campaign_session_lifecycle import offset

WORLD, OTHER = 0x1234000, 0x5678000
MISSION = layer.MISSION


def string(label, text):
    units = ','.join(str(v) for v in (text + '\0').encode('utf-16-le'))
    return f' .long {len(text)}\n{label}: .byte {units}\n'


DATA = 'manager: .zero 0x260\n' + string('first', MISSION) + string('second', 'campaigns/missions/core/mission02.mis')


def seed(coop=1, marked=0, state=0, mode=1, records=27, mission='first', loaded=1):
    """The routine at its "database not empty" jump: EDI the manager, EBP the World, the flags of the stock comparison."""
    return f''' mov dword ptr [{layer.COOP:#x}],{coop}
 mov dword ptr [{layer.SEED_WORLD:#x}],{marked}
 mov dword ptr [{layer.SEED_STATE:#x}],{state}
 mov dword ptr [0x7fc13c],offset readable
 mov dword ptr [manager+0x14],{mode}
 mov dword ptr [manager+0x10],offset {mission}
 mov dword ptr [manager+0x1cd],0x100000
 mov dword ptr [manager+0x1d1],{0x100000 + records * 47}
 mov edi,offset manager
 mov ebp,{WORLD:#x}
 mov eax,{loaded}
 test eax,eax
 jmp {layer.SITE:#x}
'''


HELPERS = 'readable:\n xor eax,eax\n ret 8\n'
RECORD = [f' mov eax,[{layer.SEED_WORLD:#x}]', f' mov eax,[{layer.SEED_STATE:#x}]']
# name: (case, (marker World, marker state) afterwards)
CASES = {
    'the Host of a New Campaign': (seed(), (WORLD, 2)),
    'a marker left from an earlier World': (seed(marked=OTHER, state=2), (WORLD, 2)),
    'already marked (a loaded mission)': (seed(marked=WORLD, state=2), (WORLD, 2)),
    'not co-op': (seed(coop=0), (0, 0)),
    'no campaign running': (seed(mode=0), (0, 0)),
    'not the original location table': (seed(records=26), (0, 0)),
    'a campaign past the first mission': (seed(mission='second'), (0, 0)),
}


class M1HostMarker(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = release_v1_images('campaign_m1_host_marker')

    def test_only_the_jump_of_the_not_empty_case_is_re_pointed(self):
        at = offset(self.before, layer.SITE, len(layer.OLD))
        self.assertEqual(self.before[at:at + 6], layer.OLD)
        self.assertEqual(self.after[at:at + 2], b'\x0f\x85')
        self.assertNotEqual(self.after[at + 2:at + 6], layer.OLD[2:])
        start = offset(self.before, 0x920000, 4096)
        changed = [i for i in range(4096) if self.before[start + i] != self.after[start + i]]
        self.assertTrue(set(changed) <= set(range(layer.SITE - 0x920000 + 2, layer.SITE - 0x920000 + 6)))
        with self.assertRaises(ValueError):
            layer._append(self.after)

    def test_the_marker_is_set_only_for_the_first_mission_of_a_co_op_campaign(self):
        rows = imgemu.run(self.after, [case for case, _ in CASES.values()], {'done': layer.DONE}, record=RECORD, data=DATA, helpers=HELPERS)
        for (name, (_, expected)), row in zip(CASES.items(), rows):
            with self.subTest(name):
                self.assertEqual((row['exit'], tuple(row['values'])), ('done', expected))

    def test_an_empty_database_still_goes_to_the_stock_seed(self):
        row, = imgemu.run(self.after, [seed(loaded=0)], {'seed': layer.SITE + 6, 'done': layer.DONE}, record=RECORD, data=DATA, helpers=HELPERS)
        self.assertEqual((row['exit'], tuple(row['values'])), ('seed', (0, 0)))


if __name__ == '__main__':
    unittest.main()
