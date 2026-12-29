"""M17 Buena Vista (``mission22``): the co-op adaptation of the genuine original script, offline.

* every Player 1 presence trigger gets a flagged Guest twin and none asks a team (team 1 also holds the Grail squad and Percy);
* awards pay both players once, exits need both squads;
* UP-17a (the debrief split at exactly 30 robot deaths) and UP-17b (the bonus objective is added) are applied by the two engines,
  fail closed, and leave a corrected World unchanged on a second application and on a canonical reload;
* nothing else in the script changes.
"""
import struct
import unittest

from tests import test_mission_authoring_fixes as base
from tools import mission_authoring_fixes as authoring
from tools import mission_freeport_continuation as f
from tools import mission_freeport_quests as q
from tools import mission_m1015_fixes as engine
from tools import mission_m17_buena_vista as mission
from tools import mission_story_audit as audit
from tools import mission_story_quests as sq

m = f.m
STEM = 'mission22'
HOST, GUEST = b'\1\1', b'\1\x26'
DEBRIEF = 'ADD_DEBRIEF_TOPIC_01'


def triggers(world):
    return q.triggers(world, remaining=True)


class BuenaVista(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world = base.original(STEM)
        cls.script = sq.SCRIPTS[STEM]
        payload, cls.report = sq.adapt_payload(cls.world, cls.script, fresh=True)
        cls.adapted = base.repacked(cls.world, payload)
        payload, cls.authored = authoring.apply_payload(cls.adapted, STEM, fresh=True)
        cls.authoring = base.repacked(cls.adapted, payload)
        payload, cls.corrected = engine.apply_payload(cls.authoring, STEM)
        cls.final = base.repacked(cls.authoring, payload)
        cls.before, cls.after = triggers(cls.world), triggers(cls.final)

    # --- the party adapter ------------------------------------------------------------------------------------------------------------
    def test_the_pinned_script_names_the_sixteen_presence_triggers_and_no_team_query(self):
        guarded = dict(self.script.guarded)
        self.assertEqual(len(guarded), 16)
        self.assertEqual(self.script.party_presence, ())
        names = {t.name for t in self.before}
        self.assertTrue(set(guarded) <= names)
        for name in guarded:
            self.assertEqual([t.name for t in self.before].count(name), 1, name)
        # every other Player 1 zone query of the map is one of them (none was forgotten)
        asked = {t.name for t in self.before if any(o.name == 'Quantity - Player' and o.table.fields['Player'].raw == HOST for o in t.conditions)}
        self.assertEqual(asked, set(guarded))

    def test_each_presence_trigger_has_a_flagged_guest_twin_asking_the_guest(self):
        guarded = dict(self.script.guarded)
        by_name = {t.name: t for t in self.after}
        for name, flag in guarded.items():
            with self.subTest(name):
                twin = by_name[sq.COPY_PREFIX + name]
                for trigger in (by_name[name], twin):
                    self.assertTrue(sq.has_guard(trigger, self.final.payload, flag))
                    self.assertTrue(sq.first_action_sets(trigger, flag))
                players = [o.table.fields['Player'].raw for o in twin.conditions if o.name == 'Quantity - Player']
                self.assertEqual(players, [GUEST])
                players = [o.table.fields['Player'].raw for o in by_name[name].conditions if o.name == 'Quantity - Player']
                self.assertEqual(players, [HOST])
                # the same zone and the same actions after the flag claim
                zone = lambda t: [o.table.fields['at'].raw for o in t.conditions if o.name == 'Quantity - Player']
                self.assertEqual(zone(twin), zone(by_name[name]))
                tail = lambda t: [self.final.payload[o.start:o.table.end] for o in t.actions[1:]]
                self.assertEqual(tail(twin), tail(by_name[name]))
        flags = set(guarded.values())
        self.assertEqual(len(flags), 16)

    def test_no_team_query_is_made_where_ai_of_team_one_can_stand(self):
        for trigger in self.after:
            for o in trigger.conditions:
                if o.name == 'Quantity - Team':
                    self.assertEqual(o.table.fields['Team'].string(), 'Robots', trigger.name)     # only the shipped robot-death queries

    def test_the_two_zones_the_ai_of_team_one_enters_have_their_own_player_twins(self):
        """Entrance_Zone is on the Grail squad's charge, Percy_Zone holds Percy: both stay per-player queries."""
        names = {t.name: t for t in self.after}
        for name in ('Entrance_Rob_Activate', 'Corridor_Rob_Activate', 'Corridor_Percy_Activate'):
            for trigger in (names[name], names[sq.COPY_PREFIX + name]):
                self.assertEqual([o.name for o in trigger.conditions].count('Quantity - Team'), 0)

    def test_awards_pay_both_players_once_and_exits_need_both_squads(self):
        by_name = {t.name: t for t in self.after}
        for name, amount in self.script.awards.items():
            paid = [(o.table.fields['Player'].raw, o.table.fields['XP amount'].integer()) for o in by_name[name].actions
                    if o.name == 'Add Experience To Player']
            self.assertEqual(sorted(paid), [(HOST, amount), (GUEST, amount)], name)
        self.assertEqual(sorted(self.script.exits), ['CVAR_M22_COMPLETE', 'Mission_Complete'])
        for name in self.script.exits:
            exits = [o.table.fields['Players at Exit Grid'].raw for o in by_name[name].conditions if o.name == 'All Alive at Exit Grid']
            self.assertEqual(exits, [HOST, GUEST], name)

    def test_the_adapter_is_idempotent_on_a_canonical_reload(self):
        again, _ = sq.adapt_payload(self.adapted, self.script, fresh=False)
        self.assertEqual(again, self.adapted.payload)

    # --- the Guest's camera ------------------------------------------------------------------------------------------------------------
    def test_each_center_view_of_player_one_has_a_non_blocking_guest_copy_right_before_it(self):
        old, new = self.world.payload, self.final.payload
        self.assertEqual(self.script.views, ('CUT_SCENE', 'Terminal_Sigma_CO', 'Terminal_Sigma_Explode'))
        after = {t.name: t for t in self.after}
        for name in self.script.views:
            with self.subTest(name):
                before = [t for t in self.before if t.name == name][0]
                hosts = [i for i, o in enumerate(before.actions) if o.name == 'Center View']
                self.assertEqual(len(hosts), 1)
                got = after[name].actions
                at = [i for i, o in enumerate(got) if o.name == 'Center View']
                self.assertEqual(len(got), len(before.actions) + 1 + (name in self.script.awards))
                self.assertEqual(at, [hosts[0], hosts[0] + 1])
                copy, host = got[at[0]].table.fields, got[at[1]].table.fields
                self.assertEqual((copy['Player'].raw, host['Player'].raw), (GUEST, HOST))
                self.assertEqual(copy['on Unit'].raw, host['on Unit'].raw)
                self.assertNotIn(b'\1', copy['blocking'].raw if 'blocking' in copy else b'\0')
                self.assertEqual(old[before.actions[hosts[0]].start:before.actions[hosts[0]].table.end],
                                 new[got[at[1]].start:got[at[1]].table.end])      # the original action itself is untouched
        # the opening scene's own action still blocks (the original's timing)
        cut = after['CUT_SCENE'].actions
        self.assertEqual(cut[0].table.fields['blocking'].raw, b'\0')
        self.assertEqual(cut[1].table.fields['blocking'].raw, b'\1')

    def test_the_views_are_idempotent_and_a_changed_copy_is_refused(self):
        again, report = sq.adapt_payload(self.adapted, self.script, fresh=False)
        self.assertEqual(again, self.adapted.payload)
        self.assertEqual(dict(report['guest_views']), {'CUT_SCENE': 1, 'Terminal_Sigma_CO': 1, 'Terminal_Sigma_Explode': 1})
        trigger = [t for t in triggers(self.adapted) if t.name == 'CUT_SCENE'][0]
        bad = bytearray(self.adapted.payload)
        field = trigger.actions[0].table.fields['on Unit']
        bad[field.offset + 4] ^= 1                                      # the copy names another unit than the original
        with self.assertRaises(ValueError):
            sq.adapt_payload(base.repacked(self.adapted, bytes(bad)), self.script, fresh=False)

    def test_a_world_saved_without_the_copies_is_left_as_saved(self):
        import dataclasses
        bare = dataclasses.replace(self.script, views=())
        plain, _ = sq.adapt_payload(self.world, bare, fresh=True)
        world = base.repacked(self.world, plain)
        payload, report = sq.adapt_payload(world, self.script, fresh=False)
        self.assertEqual(dict(report['guest_views']), {'CUT_SCENE': 0, 'Terminal_Sigma_CO': 0, 'Terminal_Sigma_Explode': 0})
        self.assertEqual(payload, world.payload)

    # --- the Unofficial Patch rows ---------------------------------------------------------------------------------------------------
    def operation(self, trigger_list, ordinal):
        return [t for t in trigger_list if t.name == DEBRIEF][ordinal].conditions[1]

    def test_up17a_the_second_debrief_asks_more_than_29_and_nothing_else_of_the_two_changes(self):
        low_before, high_before = (self.operation(self.before, i).table.fields['has'].raw for i in (0, 1))
        low_after, high_after = (self.operation(self.after, i).table.fields['has'].raw for i in (0, 1))
        self.assertEqual((low_before, high_before), (bytes((0, 30, 0, 30, 0)), bytes((1, 30, 0, 30, 0))))
        self.assertEqual((low_after, high_after), (bytes((0, 30, 0, 30, 0)), bytes((1, 29, 0, 29, 0))))
        self.assertIn('changed %s: Quantity - Team' % DEBRIEF, self.corrected)

    def test_up17a_every_robot_death_count_now_fires_exactly_one_debrief(self):
        def fires(has, dead):
            comparison, low, _, high, _ = has
            return {0: dead < low, 1: dead > low}[comparison]
        shipped = [self.operation(self.before, i).table.fields['has'].raw for i in (0, 1)]
        fixed = [self.operation(self.after, i).table.fields['has'].raw for i in (0, 1)]
        stuck = [n for n in range(0, 200) if sum(fires(h, n) for h in shipped) == 0]
        self.assertEqual(stuck, [30])                        # the defect: only exactly 30 fires neither
        for n in range(0, 200):
            self.assertEqual(sum(fires(h, n) for h in fixed), 1, n)

    def test_up17a_the_rest_of_both_debrief_triggers_is_untouched(self):
        old, new = self.world.payload, self.final.payload
        for ordinal in (0, 1):
            before = [t for t in self.before if t.name == DEBRIEF][ordinal]
            after = [t for t in self.after if t.name == DEBRIEF][ordinal]
            for group in ('actions', 'conditions'):
                wanted = [old[o.start:o.table.end] for o in getattr(before, group)]
                got = [new[o.start:o.table.end] for o in getattr(after, group)]
                if ordinal == 1 and group == 'conditions':
                    self.assertEqual(got[0], wanted[0])
                    self.assertEqual(len(got), len(wanted))
                    self.assertNotEqual(got[1], wanted[1])
                    self.assertEqual(len(got[1]), len(wanted[1]))
                else:
                    self.assertEqual(got, wanted)

    def test_up17b_the_bonus_objective_is_added_by_a_one_shot_on_the_first_tick(self):
        self.assertEqual(self.authored, ['objective M22_OBJ_03'])
        added = [t for t in self.after if t.name == authoring.OBJECTIVE_PREFIX + 'M22_OBJ_03']
        self.assertEqual(len(added), 1)
        self.assertEqual([o.name for o in added[0].actions], ['Add Objective'])
        self.assertEqual(added[0].actions[0].table.fields['Add Objective'].string(), 'M22_OBJ_03')
        # the objective the shipped trigger completes names the same key
        completes = [o for t in self.before if t.name == 'OBJECTIVE 3 COMPLETE - Most robots dead' for o in t.actions]
        self.assertEqual(completes[0].table.fields['Complete Objective'].string(), 'M22_OBJ_03')

    def test_corrections_are_stable_and_a_second_application_changes_nothing(self):
        payload, applied = authoring.apply_payload(self.authoring, STEM, fresh=False)
        self.assertEqual((applied, payload), ([], self.authoring.payload))
        payload, applied = authoring.apply_payload(self.authoring, STEM, fresh=True)
        self.assertEqual((applied, payload), ([], self.authoring.payload))
        payload, applied = engine.apply_payload(self.final, STEM)
        self.assertEqual((applied, payload), ([], self.final.payload))

    def test_a_changed_debrief_condition_is_refused_and_two_holders_are_refused(self):
        fields = self.operation(self.before, 1).table.fields['has']
        bad = bytearray(self.world.payload)
        bad[fields.offset:fields.offset + 5] = bytes((1, 31, 0, 31, 0))                # neither shipped nor corrected: nothing holds, skipped
        world = base.repacked(self.world, bytes(bad))
        self.assertEqual(engine._script_edits(world, STEM)[1], [])
        low = self.operation(self.before, 0).table.fields['has']
        both = bytearray(self.world.payload)
        both[low.offset:low.offset + 5] = bytes((1, 30, 0, 30, 0))                     # a second trigger holding the shipped value
        with self.assertRaises(ValueError):
            engine._script_edits(base.repacked(self.world, bytes(both)), STEM)

    def test_the_shipped_ammo_copies_are_corrected_by_the_shared_rows(self):
        entities = f.native.entity_file(self.final)
        flamers = [s.table for s in entities.slots.values() if s.table is not None and 'EntPath' in s.table.fields
                   and s.table.fields['EntPath'].string().endswith('ammoFlamer.ent')]
        self.assertEqual(len(flamers), 2)
        for table in flamers:
            self.assertEqual(table.fields['Ammo Variant'].string(), 'Flame')

    # --- nothing else changed -----------------------------------------------------------------------------------------------------
    def test_every_other_trigger_is_unchanged(self):
        old, new = self.world.payload, self.final.payload
        extra = {sq.COPY_PREFIX + n for n, _ in self.script.guarded} | {authoring.OBJECTIVE_PREFIX + 'M22_OBJ_03'}
        guarded = dict(self.script.guarded)
        paid = set(self.script.awards) | set(self.script.exits)
        self.assertEqual([t.name for t in self.after if t.name not in extra], [t.name for t in self.before])
        originals = [t for t in self.after if t.name not in extra]
        for b, a in zip(self.before, originals):
            if b.name in guarded or b.name in paid or b.name == DEBRIEF or b.name in self.script.views:
                continue
            self.assertEqual(new[a.start:a.end], old[b.start:b.end], b.name)

    def test_the_forced_speech_is_the_one_original_pair(self):
        self.assertEqual(mission.SPEECH[STEM], (('GrailSquad_Lancelot', 'Bosleader_A_01_CO', 1),))

    def test_the_original_file_is_not_touched(self):
        raw, _ = audit.original_bytes(STEM)
        self.assertEqual(m.sha256(raw), 'e1dda734f98317a651338ff512291090d0615dbe254c2960baa17c563b044d4e')


if __name__ == '__main__':
    unittest.main()
