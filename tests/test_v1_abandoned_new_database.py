"""Release V1: an abandoned co-op New Campaign leaves no campaign loaded for the next Load or Join
(``tools/campaign_abandoned_new_database.py``)."""
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_abandoned_new_database as layer
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

DATA = 'manager: .zero 0x260\nverdict: .long 0\ncleared: .long 0, 0, 0\n'
RECORD = [' mov eax,[cleared]', ' mov eax,[cleared+4]', ' mov eax,[cleared+8]', ' mov eax,[regs]']


def action(site, accepted, records, manager=True):
    """A player's Load or Join: the two instructions in the lifecycle page, then back to the test."""
    pointer = 'offset manager' if manager else '0'
    return f''' mov dword ptr [{layer.CAMPAIGN:#x}],{pointer}
 mov dword ptr [manager+0x1cd],0x100000
 mov dword ptr [manager+0x1d1],{0x100000 + records * 47}
 mov dword ptr [verdict],{accepted}
 mov dword ptr [cleared],0
 mov dword ptr [cleared+4],0
 mov dword ptr [cleared+8],0
 mov dword ptr [{layer.RESET + 1:#x}],offset reset_stub
 sub dword ptr [{layer.RESET + 1:#x}],{layer.RESET + 5:#x}
 mov byte ptr [{layer.RESET:#x}],0xe9
 mov dword ptr [{layer.CLEAR + 1:#x}],offset clear_stub
 sub dword ptr [{layer.CLEAR + 1:#x}],{layer.CLEAR + 5:#x}
 mov byte ptr [{layer.CLEAR:#x}],0xe9
 jmp {site - 5:#x}
'''


HELPERS = '''
reset_stub:
 mov [cleared+8],edx
 mov eax,[verdict]
 ret
clear_stub:
 inc dword ptr [cleared]
 mov [cleared+4],ecx
 xor eax,eax
 ret
'''


class AbandonedNew(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = release_v1_images('campaign_abandoned_new_database')

    def test_only_the_player_load_and_join_calls_are_re_pointed(self):
        layer.verify(self.before)
        for site in (layer.JOIN_CALL, layer.LOAD_CALL):
            at = offset(self.after, site, 5)
            self.assertEqual(self.after[at], 0xe8)
            self.assertNotEqual(hotfix.jump_target(self.after, site), layer.RESET)
        start = offset(self.before, 0x1606000, 8192)
        changed = {0x1606000 + i for i in range(8192) if self.before[start + i] != self.after[start + i]}
        self.assertTrue(changed <= {site + i for site in (layer.JOIN_CALL, layer.LOAD_CALL) for i in range(1, 5)})
        with self.assertRaises(ValueError):
            layer._append(self.after)

    def test_a_filled_database_is_emptied_only_after_an_accepted_load_or_join(self):
        # (site, reset accepted, location records, manager present) -> (clears, reset's kind, EAX the caller tests)
        cases = {(layer.LOAD_CALL, 1, 27, True): (1, 2, 1), (layer.JOIN_CALL, 1, 27, True): (1, 3, 1),
                 (layer.LOAD_CALL, 1, 0, True): (0, 2, 1), (layer.JOIN_CALL, 0, 27, True): (0, 3, 0),
                 (layer.LOAD_CALL, 0, 27, True): (0, 2, 0), (layer.LOAD_CALL, 1, 27, False): (0, 2, 1)}
        sources, exits = [], {}
        for site, accepted, records, manager in cases:
            sources.append(action(site, accepted, records, manager))
            exits['load' if site == layer.LOAD_CALL else 'join'] = site + 5
        rows = imgemu.run(self.after, sources, exits, record=RECORD + [' mov eax,offset manager'], data=DATA, helpers=HELPERS)
        for (case, (clears, kind, result)), row in zip(cases.items(), rows):
            with self.subTest(site=hex(case[0]), accepted=case[1], records=case[2], manager=case[3]):
                count, ecx, seen, eax, manager = row['values']
                self.assertEqual((count, seen, eax), (clears, kind, result))
                if clears:
                    self.assertEqual(ecx, manager)


if __name__ == '__main__':
    unittest.main()
