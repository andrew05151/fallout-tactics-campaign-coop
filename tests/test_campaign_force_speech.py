"""Original actions use the speech node's modal byte independently of blocking."""
from pathlib import Path
import unittest

from tools.campaign_force_speech import Event, authored_events


ROOT = Path(__file__).resolve().parents[1] / 'game/app/core/campaigns/missions/core'


@unittest.skipUnless((ROOT / 'mission01.mis').exists(), 'Original game missions required')
class ForceSpeech(unittest.TestCase):
    def events(self, mission):
        return set(authored_events((ROOT / f'mission{mission:02}.mis').read_bytes()))

    def test_original_m1_m2_and_m3_selectors(self):
        self.assertEqual(self.events(1), {
            Event('Leader', 'Horus_A00_W', True, False),
            Event('Leader', 'Horus_A01_W', True, False),
        })
        self.assertEqual(self.events(2), {
            Event('Charon', 'nCharon_IsItSafe', False, False),
            Event('Cypher', 'nCypher_Spotted', False, False),
            Event('Cypher', 'nCypher_Warning', False, False),
            Event('Reilly', 'nReilly_MainDialogue', True, True),
        })
        self.assertEqual(self.events(3), {
            Event('raider_B_boss', 'Raider_F', False, False),
            Event('jesse', 'Jesse_C00_W', True, False),
            Event('jesse', 'Jesse_C01_W', True, False),
            Event('daisy', 'Daisy_C', True, False),
            Event('bo', 'Bo_C', True, False),
            Event('luke', 'Luke_C', True, False),
        })

    def test_later_mission_reuses_the_two_original_presentation_types(self):
        events = self.events(9)
        self.assertIn(Event('CS_Interogator', 'Tocca01', True, True), events)
        self.assertIn(Event('SM_Badass', 'Wounded_BOS01_FL', False, False), events)
        self.assertTrue(all(not event.modal for event in self.events(11)))
