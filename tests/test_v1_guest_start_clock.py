"""Release V1: in a fresh co-op campaign the Guest's World starts at the Host's time (``tools/campaign_guest_start_clock.py``)."""
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_guest_start_clock as layer
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

MANAGER = 0x8bdd2c
DATA = 'manager: .zero 0x260\nworld: .zero 0x800\n'
FIELDS = (0x2fb, 0x2ff, 0x44d, 0x451)
RECORD = [f' mov eax,[world+{field}]' for field in FIELDS]
# The stock copy has written all four fields at COPIED; SKIPPED is where the routine goes on without a copy.
COPIED, SKIPPED = 0x636f73, layer.SKIP


def start(coop, records, time, date=(0, 0, 0, 0)):
    """The routine from the database test on, with ECX = the campaign manager as the two tests before it leave it."""
    fields = ''.join(f' mov dword ptr [world+{field}],{value}\n' for field, value in zip(FIELDS, (*time, 0, 0)))
    campaign = ''.join(f' mov dword ptr [manager+{0x48 + at}],{value}\n' for at, value in zip((0, 4, 8, 12), date))
    return f''' mov dword ptr [{layer.COOP:#x}],{coop}
 mov dword ptr [{layer.WORLD:#x}],offset world
 mov dword ptr [{MANAGER:#x}],offset manager
 mov dword ptr [manager+0x1cd],0x100000
 mov dword ptr [manager+0x1d1],{0x100000 + records * 47}
{campaign}{fields} mov ecx,offset manager
 jmp {layer.SITE:#x}
'''


class GuestStartClock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = release_v1_images('campaign_guest_start_clock')

    def run_cases(self, raw, cases):
        rows = imgemu.run(raw, [start(*case) for case in cases], {'copied': COPIED, 'skipped': SKIPPED}, record=RECORD, data=DATA)
        return [(row['exit'], tuple(row['values'])) for row in rows]

    def test_only_the_database_test_is_replaced(self):
        layer.verify(self.before)
        self.assertEqual(layer.HOOK_SPANS, ((layer.SITE, len(layer.OLD)),))
        at = offset(self.after, layer.SITE, len(layer.OLD))
        self.assertEqual(self.after[at], 0xe9)
        self.assertEqual(self.after[at + 5:at + len(layer.OLD)], b'\x90' * (len(layer.OLD) - 5))
        self.assertGreater(hotfix.jump_target(self.after, layer.SITE), 0x1000000)
        base = offset(self.before, 0x636000, 0x2000)
        changed = {0x636000 + i for i in range(0x2000) if self.before[base + i] != self.after[base + i]}
        self.assertTrue(changed <= {layer.SITE + i for i in range(len(layer.OLD))})
        with self.assertRaises(ValueError):
            layer._append(self.after)

    def test_the_guest_takes_the_hosts_start_time(self):
        guest = (1, 0, (1, 0))
        host = (1, 27, (1, 0))
        self.assertEqual(self.run_cases(self.before, [guest, host]),
                         [('skipped', (1, 0, 0, 0)), ('copied', (0, 0, 0, 0))])     # the defect: 1 against 0
        self.assertEqual(self.run_cases(self.after, [guest, host]),
                         [('copied', (0, 0, 0, 0)), ('copied', (0, 0, 0, 0))])

    def test_everything_else_is_as_before(self):
        cases = [(1, 27, (1, 0), (500, 2, 70, 3)),       # a campaign of its own, any mode: its date and healing stamp
                 (0, 27, (1, 0), (500, 2, 70, 3)),
                 (0, 0, (1, 0)),                         # single player and competitive multiplayer with no campaign
                 (1, 0, (5000, 0)),                      # a World that already has a time
                 (1, 0, (1, 1))]
        expected = [('copied', (500, 2, 70, 3)), ('copied', (500, 2, 70, 3)), ('skipped', (1, 0, 0, 0)),
                    ('skipped', (5000, 0, 0, 0)), ('skipped', (1, 1, 0, 0))]
        self.assertEqual(self.run_cases(self.before, cases), expected)
        self.assertEqual(self.run_cases(self.after, cases), expected)


if __name__ == '__main__':
    unittest.main()
