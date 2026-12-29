"""Release V1: Unofficial Patch P-06 (17 misdirected speech lines) and P-07 (the Osceola patrol tag) on the original maps.

Each line is changed exactly once: the node's slot held the sibling's key and holds the written, so far unused one.  The
Z06 line goes through the special encounter's own import.
"""
import unittest

from tests import test_alpha5_authoring_fidelity as fidelity
from tests import test_mission_authoring_fixes as base
from tools import mission_authoring_fixes as fixes
from tools import mission_random_encounter_continuation as encounter

# stem -> {(node, slot): (shipped key, key that belongs there)}, from the Stage 0 evidence
LINES = {
    'mission02': {('nRaider_PrisonGuard', 2): ('M02_Raider_A02', 'M02_Raider_B02')},
    'mission04': {('nBandit_PreAmbush3', 4): ('M04_Bandit_B16', 'M04_Bandit_A16'),
                  ('nBandit_SeePlayer2', 0): ('M04_Bandit_A06', 'M04_Bandit_B06'),
                  ('nJunkie1_Ramble', 0): ('M04_Junkie02_A00', 'M04_Junkie01_A00'),
                  ('nJunkie4_Ramble', 3): ('M04_Junkie03_A03', 'M04_Junkie04_A03'),
                  ('nDest2_Ramble', 1): ('M04_Destitute04_A01', 'M04_Destitute02_A01'),
                  ('nDest1_Angry', 3): ('M04_Destitute02_B03', 'M04_Destitute01_B03')},
    'mission08': {('RWing_A_02_F', 0): ('M08_Rightwing_A02', 'M08_Rightwing_A06')},
    'mission10': {('SMGuard03_SitA', 3): ('M10_Guard01_A03', 'M10_Guard03_A03')},
    'mission15': {('Enforcer03_A', 1): ('M15_Enforcer01_A01', 'M15_Enforcer03_A01')},
    'mission16': {('Jake_E', 1): ('M16_Mike_E01', 'M16_Jake_E01')},
    'mission17': {('Preacher_FL', 3): ('M17_Brad_A03', 'M17_Donald_A03')},
    'bunker04': {('Guard01_B00_F', 4): ('B04_Guard02_B04', 'B04_Guard01_B04'),
                 ('Guard01_B00_F', 5): ('B04_Guard02_B05', 'B04_Guard01_B05'),
                 ('Brother01_C00_F', 5): ('B04_Brother06_A02', 'B04_Brother06_C02'),
                 ('Brother01_D00_F', 2): ('B04_Brother02_D02', 'B04_Brother01_D02')},
    'missionZ06': {('EQ Merchant 3', 2): ('MZ06_EQ02_A02', 'MZ06_EQ03_A02')},
}


class MisdirectedLines(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = {stem: base.original(stem) for stem in LINES}
        cls.after = {stem: base.repacked(world, fixes.apply_payload(world, stem, fresh=True)[0]) for stem, world in cls.before.items()}
        cls.keys = fidelity.locale_keys()

    def test_the_seventeen_lines_and_no_others_change_on_every_map(self):
        self.assertEqual(sum(map(len, LINES.values())), 17)
        for stem, expected in LINES.items():
            old, new = fidelity.speech_nodes(self.before[stem].payload), fidelity.speech_nodes(self.after[stem].payload)
            self.assertEqual(old.keys(), new.keys(), stem)
            changed = {(name, (i - 1) // 2): (old[name][i], new[name][i])
                       for name in old for i in range(len(old[name])) if old[name][i] != new[name][i]}
            self.assertEqual(changed, expected, stem)

    def test_each_corrected_key_has_text_and_was_heard_nowhere(self):
        for stem, expected in LINES.items():
            used = {fields[1 + 2 * slot].casefold() for fields in fidelity.speech_nodes(self.before[stem].payload).values()
                    for slot in range(6)}
            for shipped, belongs in expected.values():
                self.assertIn(belongs.casefold(), self.keys, (stem, belongs))
                self.assertNotIn(belongs.casefold(), used, (stem, belongs))

    def test_a_coop_copy_of_z06_gets_the_line_and_a_second_import_keeps_it(self):
        source = self.before['missionZ06']
        raw = b'<saveh>\x002\0' + source.raw                                    # the World as a mission save holds it
        adapted, report = encounter._authoring_defects(raw, {'saved_sha256': 'x'}, 'campaigns/missions/special/MissionZ06.mis')
        self.assertIn('speech line EQ Merchant 3[2] MZ06_EQ03_A02', report['authoring_fixes']['applied'])
        again, second = encounter._authoring_defects(adapted, report, 'campaigns/missions/special/MissionZ06.mis')
        self.assertEqual((again, second), (adapted, report))
        for path in ('campaigns/missions/special/MissionZ05.mis', 'campaigns/missions/special/MissionZ08.mis'):
            self.assertEqual(encounter._authoring_defects(raw, report, path)[0], raw)

    def test_the_osceola_guard_walks_the_route_that_exists_and_a_load_without_him_is_not_refused(self):
        world = base.original('mission12')
        after = base.repacked(world, fixes.apply_payload(world, 'mission12', fresh=True)[0])
        entities = fixes.native.entity_file(after)
        targets = [s.table.fields['Move Target Tag'].string() for s in entities.slots.values()
                   if s.table is not None and 'Move Target Tag' in s.table.fields]
        self.assertEqual(targets.count('smOilTankWalkway_wp'), 1)
        self.assertNotIn('smoiltankwalkway_wp', targets)
        self.assertEqual(fixes.apply_payload(after, 'mission12', fresh=False)[1], [])
        # a saved World whose walker is gone: kept as it is (a fresh import still requires him)
        gone = fixes._retarget_edits(after, 'mission12', fresh=False)
        self.assertEqual(gone, ([], []))


if __name__ == '__main__':
    unittest.main()
