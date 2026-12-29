"""Release V1: single player may leave a vehicle on a random map again (``tools/campaign_solo_vehicle_leave.py``)."""
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_solo_vehicle_leave as layer
from tools import campaign_vehicle_follows_party as follows
from tools.campaign_session_lifecycle import offset


class SoloVehicleLeave(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = release_v1_images('campaign_solo_vehicle_leave')
        cls.take, cls.save = layer.previous(cls.before)

    def test_the_sites_are_re_pointed_and_a_second_application_is_refused(self):
        for site in (layer.SITE, layer.BRANCH_SITE):
            self.assertNotEqual(self.after[offset(self.after, site + 1, 4):][:4], self.before[offset(self.before, site + 1, 4):][:4])
        with self.assertRaises(ValueError):
            layer._append(self.after)

    def test_coop_takes_the_hotfix4_stubs_and_single_player_the_stock_instructions(self):
        exits = {'coop_take': self.take, 'coop_save': self.save, 'loop': follows.LOOP, 'after': follows.AFTER_LOOP,
                 'branch': follows.BRANCH_NEXT}
        record = [' mov eax,[regs]', ' mov eax,[stack_top-0x2c]']           # EAX, the slot count the stock code stores at [esp+0x14]
        data = 'campaign: .zero 0x40\n'

        def take(coop, count):
            return f''' mov dword ptr [{layer.COOP:#x}],{coop}
 sub esp,0x40
 mov dword ptr [esp+0x14],0x99
 mov ecx,{count}
 xor edi,edi
 jmp {layer.SITE:#x}
'''

        def save(coop, mode):
            return f''' mov dword ptr [{layer.COOP:#x}],{coop}
 mov dword ptr [campaign+0x14],{mode}
 mov esi,offset campaign
 xor eax,eax
 jmp {layer.BRANCH_SITE:#x}
'''

        cases = [take(1, 5), take(0, 5), take(0, 0), save(1, 2), save(0, 2)]
        rows = imgemu.run(self.after, cases, exits, record=record, data=data)
        self.assertEqual([row['exit'] for row in rows], ['coop_take', 'loop', 'after', 'coop_save', 'branch'])
        self.assertEqual([rows[i]['values'][1] for i in (1, 2)], [5, 0])    # the displaced store ran in single player
        self.assertEqual(rows[4]['values'][0], 2)                           # and the displaced mov eax,[esi+0x14]


if __name__ == '__main__':
    unittest.main()
