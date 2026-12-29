"""M18 Scott City (``mission23``, the loose copy): the party rows and the Unofficial Patch corrections on the genuine original script.

* every trigger that names Player 1 is classified (award copy, exit copy, party presence or guarded twin); none is left to the Host alone;
* the adapted World asks the whole party where the original asked Player 1 (zone presence), twins the two sight-and-presence triggers, gives
  the Guest every award and exit, and a reload of it is byte-identical;
* the corrections of UP-18a (route), UP-18b (crate), UP-18c (Kerr) and UR-18 (freed villagers) apply to a fresh import and to a reload, are
  idempotent, fail closed, never touch a spent one-shot, and change nothing else.
"""
import struct
import unittest

from tests import test_alpha5_authoring_fidelity as fid
from tests import test_mission_authoring_fixes as base
from tools import mission_authoring_fixes as authoring
from tools import mission_freeport_continuation as f
from tools import mission_freeport_quests as q
from tools import mission_m1015_fixes as engine
from tools import mission_m18_scott_city as rows
from tools import mission_original_squad as native
from tools import mission_story_quests as sq

STEM = 'mission23'
HOST, GUEST = b'\x01\x01', b'\x01\x26'
KERR = 'SPEECH - Kerr spoken to'
SEBASTION, DERRY = 'SPEECH - Sebastion sees the player', 'SPEECH - Derry sees the player'


def by_name(world, name):
    found = [t for t in q.triggers(world, remaining=True) if t.name == name]
    assert len(found) == 1, (name, len(found))
    return found[0]


def player_one(trigger):
    return [op for group in (trigger.conditions, trigger.actions) for op in group
            if any(v.kind == 17 and v.raw == HOST for v in op.table.fields.values())]


def at(op):
    return op.table.fields['at'].raw[4:].decode('latin1')


def shape(trigger):
    return [(op.name, tuple((k, v.kind, v.raw) for k, v in op.table.fields.items())) for op in (*trigger.conditions, *trigger.actions)]


class Adapted(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = base.original(STEM)
        cls.script = sq.SCRIPTS[STEM]
        payload, cls.report = sq.adapt_payload(cls.original, cls.script, fresh=True)
        cls.adapted = base.repacked(cls.original, payload)

    def test_every_trigger_naming_player_one_is_classified(self):
        asked = {t.name for t in q.triggers(self.original, remaining=True) if player_one(t)}
        classified = (set(self.script.awards) | set(self.script.exits) | {n for n, _ in self.script.party_presence}
                      | {n for n, _ in self.script.guarded})
        self.assertEqual(asked, classified)
        self.assertEqual(len(asked), 26)

    def test_the_file_row_equals_the_derived_awards_and_exits(self):
        derived = sq.derive_script(STEM)
        self.assertEqual((self.script.awards, self.script.exits), (derived.awards, derived.exits))
        self.assertEqual(sorted(rows.SPEECH[STEM]), sorted((('Derry', 'Derry_CW_A00', 1), ('Sebastion', 'Seb_CW_A00', 1))))

    def test_zone_presence_asks_the_whole_party_and_keeps_every_other_property(self):
        for name in dict(self.script.party_presence):
            before, after = by_name(self.original, name), by_name(self.adapted, name)
            old = [op for op in before.conditions if op.name == 'Quantity - Player' and op.table.fields['Player'].raw == HOST]
            new = [op for op in after.conditions if op.name == 'Quantity - Team']
            with self.subTest(name):
                self.assertEqual(len(old), len(new))
                self.assertEqual(len(old), sum(1 for n, _ in self.script.party_presence if n == name))
                for was, now in zip(old, new):
                    self.assertEqual(now.table.fields['Team'].string(), 'BOS')
                    self.assertEqual({k: v.raw for k, v in was.table.fields.items() if k != 'Player'},
                                     {k: v.raw for k, v in now.table.fields.items() if k != 'Team'})
                self.assertFalse([op for op in after.conditions if op.name == 'Quantity - Player' and op.table.fields['Player'].raw == HOST])
                self.assertEqual(len(before.conditions), len(after.conditions))
                self.assertEqual([op.name for op in before.actions],
                                 [op.name for n, op in enumerate(after.actions) if op.name != 'Add Experience To Player'
                                  or op.table.fields['Player'].raw == HOST])

    def test_derrys_release_needs_nobody_of_either_player_in_his_zone(self):
        trigger = by_name(self.adapted, 'SPEECH - Derry Freed, door closed -2')
        zones = {at(op): op.table.fields['has'].raw.hex() for op in trigger.conditions if op.name == 'Quantity - Team'}
        self.assertEqual(zones, {'Prisoner_Barracks': '0100000000', 'Derry_Zone': '0200000000'})        # > 0 in the barracks, == 0 in his zone

    def test_the_ambush_waits_for_nobody_of_the_party_in_the_hide_zone_and_keeps_the_guards_death_count(self):
        trigger = by_name(self.adapted, 'EVENT - Tower 4 ambush')
        team = [op for op in trigger.conditions if op.name == 'Quantity - Team']
        self.assertEqual([(at(op), 'has' in op.table.fields) for op in team], [('Scurry Hide Zone1', False)])
        guards = [op for op in trigger.conditions if op.name == 'Quantity - Player']
        self.assertEqual([op.table.fields['Player'].raw for op in guards], [b'\x01\x0c'])

    def test_sebastion_and_derry_are_twinned_for_every_mix_of_players(self):
        for name in (SEBASTION, DERRY):
            copies = {n: by_name(self.adapted, n) for n in (sq.COPY_PREFIX + name, sq.COPY_PREFIX + name + ' [split 1]', sq.COPY_PREFIX + name + ' [split 2]')}
            asked = {}
            for n, t in copies.items():
                seen = [op.table.fields['Player2'].raw for op in t.conditions if op.name == 'Can See']
                zone = [op.table.fields['Player'].raw for op in t.conditions if op.name == 'Quantity - Player']
                asked[n] = (seen[0][1], zone[0][1])
            with self.subTest(name):
                self.assertEqual(sorted(asked.values()), [(1, 38), (38, 1), (38, 38)])
                original = by_name(self.adapted, name)
                self.assertEqual([op.table.fields['Player2'].raw for op in original.conditions if op.name == 'Can See'], [HOST])
                for t in (original, *copies.values()):
                    flags = [op for op in t.conditions if op.name == 'Variable']
                    self.assertEqual([op.table.fields['is Value'].string() for op in flags], ['False'])
                    self.assertEqual(t.actions[0].name, 'Set Variable')
                    self.assertEqual(t.actions[0].table.fields['Value'].string().lower(), 'true')
                    self.assertEqual([op.name for op in t.actions[1:]], [op.name for op in by_name(self.original, name).actions])

    def test_the_guest_has_every_award_and_every_exit(self):
        for name, amount in self.script.awards.items():
            t = by_name(self.adapted, name)
            xp = [op.table.fields['Player'].raw for op in t.actions if op.name == 'Add Experience To Player']
            with self.subTest(name):
                self.assertEqual(sorted(xp), [HOST, GUEST])
        for name in self.script.exits:
            t = by_name(self.adapted, name)
            self.assertEqual(sorted(op.table.fields['Players at Exit Grid'].raw for op in t.conditions if op.name == 'All Alive at Exit Grid'),
                             [HOST, GUEST], name)

    def test_nothing_else_changed_and_a_reload_is_byte_identical(self):
        changed = set(dict(self.script.party_presence)) | set(self.script.awards) | set(self.script.exits) | {n for n, _ in self.script.guarded}
        for t in q.triggers(self.original, remaining=True):
            if t.name not in changed:
                self.assertEqual(shape(t), shape(by_name(self.adapted, t.name)), t.name)
        self.assertEqual(sq.adapt_payload(self.adapted, self.script, fresh=False)[0], self.adapted.payload)
        self.assertEqual(len(q.triggers(self.adapted, remaining=True)), 53 + 6)

    def test_a_reload_refuses_a_presence_query_that_is_not_the_declared_one(self):
        wrong = [(n, 'Other') if n == 'SPEECH - Elaine Freed' else (n, t) for n, t in self.script.party_presence]
        import dataclasses
        with self.assertRaises(ValueError):
            sq.adapt_payload(self.adapted, dataclasses.replace(self.script, party_presence=tuple(wrong)), fresh=False)


class Corrections(unittest.TestCase):
    """The Unofficial Patch rows, applied in the launcher's order (party adapter, then ``m1015`` rules, then ``authoring`` rules)."""

    @classmethod
    def setUpClass(cls):
        cls.original = base.original(STEM)
        payload, _ = sq.adapt_payload(cls.original, sq.SCRIPTS[STEM], fresh=True)
        cls.adapted = base.repacked(cls.original, payload)
        payload, cls.applied_a = engine.apply_payload(cls.adapted, STEM)
        cls.step = base.repacked(cls.adapted, payload)
        payload, cls.applied_b = authoring.apply_payload(cls.step, STEM, fresh=True)
        cls.corrected = base.repacked(cls.adapted, payload)

    def entities(self, world):
        return native.entity_file(world).slots

    def test_exactly_the_mission_rows_and_the_shared_ammo_row_apply(self):
        self.assertEqual(sorted(self.applied_a), sorted(['appended %s: 1' % KERR, 'value bos_crate2se.ent Maximum Weight',
                                                         'entity ammo2mmEC.ent Ammo Variant',
                                                         'nested crowbar.ent Mode[1] Impact Sound FX']))      # the last two: shared UP-6a and UP-6b rows
        self.assertEqual(len(self.applied_b), 15)
        self.assertIn('route HumanoidSquad_WP point 1', self.applied_b)
        self.assertEqual(sum(a.startswith('speech line Fooder-B0') for a in self.applied_b), 14)

    def test_up18a_the_front_patrol_becomes_a_two_point_loop(self):
        def route(world):
            slots = self.entities(world)
            return sorted((i, slots[i].table.fields.get('Waypoint Index'), slots[i].table.fields['Next Waypoint List'].string())
                          for i in (938, 1073))
        was = [(i, idx and struct.unpack('<i', idx.raw)[0], nxt) for i, idx, nxt in route(self.original)]
        now = [(i, idx and struct.unpack('<i', idx.raw)[0], nxt) for i, idx, nxt in route(self.corrected)]
        self.assertEqual(was, [(938, None, '1'), (1073, None, '1')])     # both points read index 0 (none stored) and lead to a point 1 that does not exist
        self.assertEqual(now, [(938, None, '1'), (1073, 1, '0')])      # the first point keeps its stored (absent = 0) index

    def test_up18b_the_crate_can_take_its_rockets_back(self):
        crate = self.entities(self.corrected)[496].table
        self.assertEqual(struct.unpack('<i', crate.fields['Maximum Weight'].raw)[0], 60)
        slots = self.entities(self.original)
        inventory = slots[0x2a5].table
        self.assertEqual(slots[496].table.fields['Inventory'].raw, struct.pack('<I', 0x1c02a5))
        self.assertEqual(struct.unpack('<i', inventory.fields['IListSz'].raw)[0], 1)
        rockets = slots[struct.unpack('<I', inventory.fields['ILink0'].raw)[0] & 0xffff].table
        count, weight = struct.unpack('<i', rockets.fields['Count'].raw)[0], struct.unpack('<f', rockets.fields['Weight'].raw)[0]
        self.assertEqual((count, weight, count * weight), (20, 3.0, 60.0))      # more than the shipped 50
        self.assertEqual(struct.unpack('<i', slots[496].table.fields['Maximum Weight'].raw)[0], 50)

    def test_up18c_kerr_turns_hostile_to_the_party_after_his_plea_and_not_before(self):
        before, after = by_name(self.original, KERR), by_name(self.corrected, KERR)
        self.assertEqual([op.name for op in before.actions], ['Set Click Speech', 'Set Random Speech'])
        self.assertEqual([op.name for op in after.actions], ['Set Click Speech', 'Set Random Speech', 'Set Team Alignment Matrix'])
        row = after.actions[2].table.fields
        self.assertEqual((row['Change'].string(), row['Alignment towards'].string(), struct.unpack('<i', row['to (-10enemy..0neutral..10friend)'].raw)[0]),
                         ('Kerr', 'BOS', -1))
        self.assertEqual([c.name for c in before.conditions], [c.name for c in after.conditions])
        self.assertEqual(shape(before)[:3], shape(after)[:3])
        # nothing else sets Kerr's alignment, so before the plea he is the neutral he was and can be spoken to
        for t in q.triggers(self.corrected, remaining=True):
            if t.name != KERR:
                self.assertFalse([op for op in t.actions if op.name == 'Set Team Alignment Matrix' and op.table.fields['Change'].string() == 'Kerr'], t.name)

    def test_ur18_the_freed_villagers_say_the_lines_that_are_written(self):
        keys = fid.locale_keys()
        old, new = fid.speech_nodes(self.original.payload), fid.speech_nodes(self.corrected.payload)
        changed = sorted(n for n in old if old[n] != new[n])
        self.assertEqual(changed, ['Fooder-B0%d_F' % n for n in range(1, 7)])
        self.assertEqual([new['Fooder-B01_F'][1 + 2 * s] for s in range(3)], ['M23_Fodder01_B00', 'M23_Fodder01_B01', 'M23_Fodder01_B02'])
        for n in range(3, 7):
            self.assertEqual([old['Fooder-B0%d_F' % n][1 + 2 * s] for s in range(6)], ['None'] * 6)
            self.assertEqual([new['Fooder-B0%d_F' % n][1 + 2 * s] for s in range(6)],
                             ['M23_Fodder0%d_B0%d' % (n, s) for s in range(3)] + ['None'] * 3)
        for name in changed:
            for s in range(6):
                key = new[name][1 + 2 * s]
                if key != 'None':
                    self.assertIn(key.lower(), keys, key)
            for s in range(6):                                            # every event and every other slot is as shipped
                self.assertEqual(old[name][2 + 2 * s], new[name][2 + 2 * s])

    def test_nothing_else_of_the_world_changed(self):
        before, after = self.entities(self.adapted), self.entities(self.corrected)
        self.assertEqual(sorted(before), sorted(after))
        different = sorted(i for i in before if (before[i].table is None) != (after[i].table is None)
                           or (before[i].table is not None and before[i].table.properties() != after[i].table.properties()))
        self.assertEqual(different, [372, 425, 496, 1073])      # 372: the shared UP-6a Ammo Variant row; 425: UP-6b, the crowbar's second sound
        for t in q.triggers(self.adapted, remaining=True):
            if t.name != KERR:
                self.assertEqual(shape(t), shape(by_name(self.corrected, t.name)), t.name)
        old, new = fid.speech_nodes(self.adapted.payload), fid.speech_nodes(self.corrected.payload)
        self.assertEqual(sorted(old), sorted(new))

    def test_idempotent_on_a_reload_and_on_a_second_import(self):
        for fresh in (False, True):
            self.assertEqual(engine.apply_payload(self.corrected, STEM), (self.corrected.payload, []))
            self.assertEqual(authoring.apply_payload(self.corrected, STEM, fresh=fresh), (self.corrected.payload, []))
        again, _ = sq.adapt_payload(self.corrected, sq.SCRIPTS[STEM], fresh=False)
        self.assertEqual(again, self.corrected.payload)

    def test_a_spent_kerr_trigger_is_not_given_the_alignment_action(self):
        world = base.fired(self.adapted, KERR)
        payload, applied = engine.apply_payload(world, STEM)
        self.assertEqual(sorted(applied), ['entity ammo2mmEC.ent Ammo Variant', 'nested crowbar.ent Mode[1] Impact Sound FX',
                                           'value bos_crate2se.ent Maximum Weight'])
        self.assertEqual(base.operations(base.repacked(world, payload), KERR), base.operations(world, KERR))

    def test_a_different_shipped_value_is_refused(self):
        slots = self.entities(self.adapted)
        crate = slots[496].table
        edit = [(crate.fields['Maximum Weight'].offset, crate.fields['Maximum Weight'].offset + 4, struct.pack('<i', 55))]
        with self.assertRaises(ValueError):
            engine.apply_payload(base.repacked(self.adapted, f.replace(self.adapted.payload, edit)), STEM)
        shipped = authoring.SPEECH_SWAPS[STEM]
        self.addCleanup(authoring.SPEECH_SWAPS.__setitem__, STEM, shipped)
        authoring.SPEECH_SWAPS[STEM] = (('Fooder-B03_F', ((0, 'M23_Not_Shipped', 'M23_Fodder03_B00'),)),)
        with self.assertRaises(ValueError):                        # a slot that holds neither the shipped nor the corrected key
            authoring.apply_payload(self.adapted, STEM, fresh=True)
        authoring.SPEECH_SWAPS[STEM] = (('Fooder-B99_F', ((0, 'None', 'M23_Fodder03_B00'),)),)
        with self.assertRaises(ValueError):                        # a node the map does not have
            authoring.apply_payload(self.adapted, STEM, fresh=True)


if __name__ == '__main__':
    unittest.main()
