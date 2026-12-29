"""Limits the M10-M15 / Bunker Delta preparation hands to Alpha 5 integration, pinned so they cannot drift silently.

* The loading-curtain location table holds 14 pointer slots; the preparation set does not fit beside the existing eight (Hotfix 3) plus
  Springfield (Track A).  The module is an accepted layer and is NOT edited here; this test records the arithmetic and the words other
  layers already claim, so the successor layer picks a verified-free target (not the one an earlier review proposed).
* Newton's Save restriction: the shipped script lets only one Reaver Elder travel with the party at a time, so the six-soldier-plus-Elder
  limit can last for one Elder's escort only, never for several Elders together.
"""
import struct
import unittest

from tools import campaign_curtain_backbuffer as backbuffer
from tools import campaign_curtain_guest_destination as guest
from tools import campaign_curtain_locations as curtain
from tools import campaign_story_m1015_escort as escort
from tools import mission_freeport_continuation as f
from tools import mission_freeport_quests as q
from tools import mission_story_audit as audit

HOTFIX3_LOCATIONS = 8           # bunker02, bunker03, mission04-07, mission09, mission10
TRACK_A_ADDED = 1               # mission08 Springfield
PREPARED_LOCATIONS = ('bunker04', 'mission11', 'mission12', 'mission15', 'mission16', 'mission17', 'mission19')


class CurtainSlots(unittest.TestCase):
    def test_capacity_is_fourteen_and_the_current_table_fits(self):
        capacity = (curtain.GOT - curtain.SLOTS) // 4
        self.assertEqual(capacity, 14)
        self.assertEqual(len(curtain.LOCATIONS), HOTFIX3_LOCATIONS)
        self.assertLessEqual(curtain.SLOTS + len(curtain.LOCATIONS) * 4, curtain.GOT)

    def test_the_prepared_set_does_not_fit_without_a_successor_layer(self):
        needed = HOTFIX3_LOCATIONS + TRACK_A_ADDED + len(PREPARED_LOCATIONS)
        self.assertEqual(needed, 16)
        self.assertGreater(needed, (curtain.GOT - curtain.SLOTS) // 4,
                           'if this fails the curtain table changed: re-read the integration requirement before admitting')
        # slot 15 and 16 would be the bytes-read word and the first remembered coordinate
        self.assertEqual(curtain.SLOTS + 14 * 4, curtain.GOT)
        self.assertEqual(curtain.SLOTS + 15 * 4, curtain.SEEN_X)

    def test_words_other_layers_claim_in_the_same_page(self):
        # An earlier review proposed moving the table to D+0xf80..0xf88; the first of those words is the back-buffer layer's PRESENT
        # (its ZERO_RECT follows at 0xf90) and 0xfa0 belongs to the Guest's destination layer.
        self.assertEqual(backbuffer.PRESENT, curtain.D + 0xf80)
        self.assertEqual(backbuffer.ZERO_RECT, curtain.D + 0xf90)
        self.assertEqual(guest.G_RAISE, curtain.D + 0xfa0)
        self.assertIn(backbuffer.PRESENT, (curtain.D + 0xf80, curtain.D + 0xf84, curtain.D + 0xf88))


class NewtonElders(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw, _ = audit.original_bytes('mission19')
        cls.triggers = {t.name: t for t in q.triggers(f.m.parse(raw), remaining=True)}

    @staticmethod
    def value(operation, key):
        return operation.table.fields[key].raw

    def test_an_elder_joins_only_while_no_other_elder_is_with_the_party(self):
        for letter in 'ABCD':
            join1 = self.triggers['Elder%s_Join_BOS_1' % letter]
            asks = [op for op in join1.conditions if op.name == 'Variable' and self.value(op, 'Variable') == b'\x15\x00\x00\x00M19_ElderInPCGroup_01'
                    or op.name == 'Variable' and self.value(op, 'Variable').endswith(b'ElderInPCGroup_01')]
            self.assertEqual([self.value(op, 'is Value')[4:] for op in asks], [b'F'], letter)

    def test_the_join_marks_the_party_busy_and_the_exit_zone_frees_it(self):
        for letter in 'ABCD':
            join2 = self.triggers['Elder%s_Join_BOS_2' % letter]
            joined = [op for op in join2.actions if op.name == 'Set Variable' and self.value(op, 'Variable').endswith(b'ElderInPCGroup_01')]
            self.assertEqual([self.value(op, 'Value')[4:] for op in joined], [b'T'], letter)
            changed = [self.value(op, 'to Player') for op in join2.actions if op.name == 'Change Player']
            self.assertEqual(changed, [b'\x01\x01'], letter)                      # the Host's controller
            leave = self.triggers['Elder%s_ExitZone' % letter]
            freed = [op for op in leave.actions if op.name == 'Set Variable' and self.value(op, 'Variable').endswith(b'ElderInPCGroup_01')]
            self.assertEqual([self.value(op, 'Value')[4:] for op in freed], [b'F'], letter)
            self.assertNotIn(b'\x01\x01', [self.value(op, 'to Player') for op in leave.actions if op.name == 'Change Player'], letter)

    def test_every_other_elder_answers_busy_while_one_is_with_the_party(self):
        for letter in 'ABCD':
            busy = self.triggers['Elder%s_Busy' % letter]
            self.assertEqual([op.name for op in busy.actions], ['Set Click Speech'], letter)
            held = [op for op in busy.conditions if op.name == 'Variable']
            self.assertEqual([self.value(op, 'is Value')[4:] for op in held], [b'T'], letter)

    def test_the_save_limit_counts_owned_actors_of_both_controllers_and_stays_at_six(self):
        self.assertEqual(escort.SAVE_LIMIT, 6)
        self.assertEqual(escort.LIMIT, 10)
        source = escort.source()
        # every Actor slot owned by controller 1 or 38 counts, alive or dead (no health test), vehicles are another class
        self.assertIn('cmp dword ptr [esi+0x163],1', source)
        self.assertIn('cmp dword ptr [esi+0x163],38', source)
        self.assertNotIn('hitPoints', source)


if __name__ == '__main__':
    unittest.main()
