"""Release V1: ``campaign_special_pipboy_pool`` on the composed image under qemu-i386.

It runs from the evaluator's loop exit like ``campaign_special_party_count`` (whose page it stands in front of; the case
set-up and the stubbed per-player count are that layer's).  A missing toolchain fails the test (never skipped).
"""
import struct
import unittest
import zipfile

from tests import test_final_special_party_count as party_case
from tests.layer_base import imgemu, release_v1_images
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_special_party_count as party
from tools import campaign_special_pipboy_pool as X
from tools import mission_campaign_audit as campaign_audit
from tools import mission_preservation as mission
from tools import mission_story_audit as audit
from tools.campaign_session_lifecycle import offset

SUM, GUEST_COUNT = party_case.SUM, party_case.GUEST_COUNT
Z01 = X.Z01


class PipboyPool(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base, cls.image = release_v1_images('campaign_special_pipboy_pool')
        cls.patches = [(party.COUNT, b'\xff\x25' + struct.pack('<I', party_case.SLOT))]

    def run_cases(self, *cases):
        rows = imgemu.run(self.image, [party_case.setup(listed, **change) for listed, change in cases], party_case.EXITS,
                          party_case.RECORD, data=party_case.DATA, helpers=party_case.HELPERS, patches=self.patches)
        return [dict(zip(party_case.NAMES, r['values']), exit=r['exit'], stack=r['stack']) for r in rows]

    def assertKept(self, row):
        party_case.SpecialPartyCount.assertKept(self, row)

    def test_in_coop_z01_player_one_counts_as_a_full_squad(self):
        rows = self.run_cases(((1,), dict(authored=Z01)), ((2, 1, 3), dict(authored=Z01)), ((1, party.GUEST), dict(authored=Z01)))
        for row in rows:
            self.assertKept(row)
            self.assertEqual((row['sum'], row['calls']), (6, 0))

    def test_every_other_case_continues_at_the_party_count_page(self):
        cases = [((1,), dict(authored=code)) for code in (0x5a03, 0x5a08, 0x5401)]                       # another special: whole party
        rows = self.run_cases(*cases)
        for row in rows:
            self.assertKept(row)
            self.assertEqual((row['sum'], row['calls']), (SUM + GUEST_COUNT, 1))
        stock = [((2,), dict(authored=Z01)), ((), dict(authored=Z01))] + [((1,), dict(dict(authored=Z01), **change)) for change in (
            dict(coop=0), dict(coop=2), dict(context=3), dict(context=1), dict(mp=0), dict(world=False), dict(players=False))]
        for row in self.run_cases(*stock):
            self.assertKept(row)
            self.assertEqual((row['sum'], row['calls']), (SUM, 0))

    def test_one_page_and_only_the_party_count_site(self):
        self.assertEqual(len(self.image) - len(self.base), hotfix.PAGE)
        at = offset(self.base, X.SITE, len(party.OLD))
        changed = [i for i in range(0x1000, len(self.base)) if self.base[i] != self.image[i]]
        self.assertTrue(changed)
        self.assertEqual([i for i in changed if not at <= i < at + len(party.OLD)], [])
        with self.assertRaises(ValueError):
            X._append(self.image)

    def test_z01_asks_for_the_squad_size_only_in_its_two_pipboy_triggers(self):
        with zipfile.ZipFile(audit.CORE / 'Mis-Main_0.bos') as archive:
            world = mission.parse(archive.read('campaigns/missions/special/MissionZ01.mis'))
        found = {t['name']: table.fields['has'].raw for t in campaign_audit.triggers(world)
                 for kind, table in t['conditions'] if kind == 'Quantity - Player'}
        self.assertEqual(found, {'Player has talked to Pipboy - Max Squad': b'\x02\x06\x00\x06\x00',     # exactly 6
                                 'Player has talked to Pipboy - Join Squad': b'\x00\x06\x00\x06\x00'})   # fewer than 6


if __name__ == '__main__':
    unittest.main()
