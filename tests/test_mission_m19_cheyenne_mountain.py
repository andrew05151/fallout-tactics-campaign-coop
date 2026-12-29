"""M19 Cheyenne Mountain (``mission24``): the party adaptation, the corrections and the chain rows meet on the genuine original script.

Pipeline as the launcher runs it on an original import: the party adapter (``mission_story_quests.adapt_payload``), the M10-M15-style
engine (``mission_m1015_fixes``: the chain's ``Goto Mission`` rows, UP-19a) and the Track A engine (``mission_authoring_fixes``: the three
zone-less party quantities).  Each step is applied to the output of the one before, as in ``campaign_freeport_roster.Prepared.build``.
"""
import unittest
from unittest import mock

from tests import test_mission_authoring_fixes as base
from tools import mission_authoring_fixes as authoring
from tools import mission_freeport_quests as q
from tools import mission_m19_cheyenne_mountain as m19
from tools import mission_m1015_fixes as engine
from tools import mission_story_quests as sq

STEM = 'mission24'
SUCCESS = 'MISSION_SUCESS - nuke detonated - EXP'
BONUS = 'EVENT - nuke detonated, all BOS alive - EXP'
REPUTATION = 'LOSE REPUTATION - Any BOS dudes dead'
COMPLETE = 'CVAR_M24_COMPLETE'
HOST = b'\x01\x01'
GUEST = b'\x01&'


def triggers(world):
    return {t.name: t for t in q.triggers(world, remaining=True)}


def ops(trigger, group):
    return [(op.name, {k: v.raw for k, v in op.table.fields.items() if k != 'esbin'}) for op in getattr(trigger, group)]


def pipeline(world, fresh=True):
    payload, report = sq.adapt_payload(world, sq.SCRIPTS[STEM], fresh=fresh)
    world = base.repacked(world, payload)
    payload, applied_a = engine.apply_payload(world, STEM)
    world = base.repacked(world, payload)
    payload, applied_b = authoring.apply_payload(world, STEM, fresh=fresh)
    return base.repacked(world, payload), report, applied_a + applied_b


class Original(unittest.TestCase):
    """Facts of the shipped script the adaptation rests on (a different map would fail here first)."""

    @classmethod
    def setUpClass(cls):
        cls.world = base.original(STEM)
        cls.t = triggers(cls.world)

    def test_the_script_is_the_one_analysed(self):
        self.assertEqual(len(self.t), 38)
        self.assertEqual(sq.SCRIPTS[STEM].party_presence, tuple(m19.PARTY_PRESENCE))
        self.assertEqual(len(set(name for name, _ in m19.PARTY_PRESENCE)), 14)

    def test_every_player_one_literal_is_accounted_for(self):
        """Conditions: 14 zone presences (party team query), 3 zone-less quantities (authoring rows).  Actions: two XP awards (Guest copies),
        and the failure camera, which only moves a view."""
        asking = {}
        for name, trigger in self.t.items():
            for group in ('conditions', 'actions'):
                for op in getattr(trigger, group):
                    for key, field in op.table.fields.items():
                        if field.kind == 17 and field.raw == HOST:
                            asking.setdefault((group, op.name), []).append(name)
        self.assertEqual({k: len(v) for k, v in asking.items()},
                         {('conditions', 'Quantity - Player'): 17, ('actions', 'Add Experience To Player'): 2,
                          ('actions', 'Center View'): 1})
        presence = {name for name, _ in m19.PARTY_PRESENCE}
        zone_less = {row[0] for row in m19.AUTHORING_ROWS}
        self.assertEqual(set(asking[('conditions', 'Quantity - Player')]), presence | zone_less)
        self.assertEqual(set(asking[('actions', 'Add Experience To Player')]), {BONUS, SUCCESS})
        self.assertEqual(asking[('actions', 'Center View')], ['FAILURE - vehicle destroyed'])

    def test_the_quartermaster_list_exists_and_no_trigger_names_it(self):
        """``mission24`` is a stock list (pulse grenades 15, 2mm EC 1000, .50 cal) of the campaign table; only Bunker Epsilon's triggers add lists."""
        import struct
        blob = (base.audit.CORE / 'Mis-Main_0.bos').read_bytes()
        key, found, at = b'\t\x00\x00\x00mission24', [], 0
        while (at := blob.find(key, at)) >= 0:                  # entry = list name, item path, count (little-endian u32)
            size = struct.unpack_from('<I', blob, at + len(key))[0]
            start = at + len(key) + 4
            found.append((blob[start:start + size].decode('latin1'), struct.unpack_from('<I', blob, start + size)[0]))
            at += 1
        self.assertEqual(found, [('entities/weapons/Grenades/pulseGrenade.ent', 15), ('entities/items/ammo/ammo2mmEC.ent', 1000),
                                 ('entities/items/ammo/ammo50Cal.ent', 1000)])
        for name, trigger in self.t.items():
            for op in trigger.actions:
                self.assertNotEqual(op.name, 'Add items to QuarterMaster list', name)


class Adapted(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = base.original(STEM)
        cls.after, cls.report, cls.applied = pipeline(cls.before)
        cls.b, cls.a = triggers(cls.before), triggers(cls.after)

    def test_zone_presence_asks_the_party_and_keeps_every_other_property(self):
        for name, team in m19.PARTY_PRESENCE:
            with self.subTest(name):
                (old,), (new,) = ([o for o in getattr(t[name], 'conditions') if o.name.startswith('Quantity')] for t in (self.b, self.a))
                self.assertEqual((old.name, new.name), ('Quantity - Player', 'Quantity - Team'))
                for key in ('has', 'type', 'at'):
                    self.assertEqual(new.table.fields[key].raw, old.table.fields[key].raw)
                self.assertEqual(new.table.fields['Team'].raw, base.text('BOS'))
                self.assertEqual(ops(self.b[name], 'actions'), ops(self.a[name], 'actions'))
                self.assertEqual(len(self.b[name].conditions), len(self.a[name].conditions))

    def test_the_preserve_pairs_ask_the_same_team_and_zone(self):
        """One player inside and the other outside: in-zone (> 0) is true, out-of-zone (== 0) is false, for every pair, whoever stands where."""
        for inside, outside in (('EVENT - Player in Tur_D, arm turret', 'EVENT - Player out of Tur_D, disarm turret'),
                                ('EVENT - Player in Tur_H, arm turret', 'EVENT - Player out of Tur_H, disarm turret'),
                                ('EVENT - player in backdoor_zone, open bunker back door',
                                 'EVENT - player NOT in backdoor_zone, close bunker back-door')):
            a, b = ([o for o in self.a[n].conditions if o.name == 'Quantity - Team'][0].table.fields for n in (inside, outside))
            self.assertEqual((a['Team'].raw, a['at'].raw, a['type'].raw), (b['Team'].raw, b['at'].raw, b['type'].raw))
            self.assertEqual((a['has'].raw, b['has'].raw), (b'\x01\0\0\0\0', b'\x02\0\0\0\0'))

    def test_the_three_zone_less_quantities_ask_the_party(self):
        expect = {BONUS: (b'\x02\0\0\0\0', m19.DEATHS), SUCCESS: (b'\x01\0\0\0\0', m19.ALIVE), REPUTATION: (b'\x01\0\0\0\0', m19.DEATHS)}
        for name, (has, kind) in expect.items():
            with self.subTest(name):
                team = [o for o in self.a[name].conditions if o.name == 'Quantity - Team']
                self.assertEqual(len(team), 1)
                self.assertEqual({k: v.raw for k, v in team[0].table.fields.items() if k != 'esbin'},
                                 {'Team': base.text('BOS'), 'has': has, 'type': kind})
                self.assertFalse([o for o in self.a[name].conditions if o.name == 'Quantity - Player'])
                self.assertEqual(len(self.a[name].conditions), len(self.b[name].conditions))

    def test_no_player_one_condition_is_left(self):
        for name, trigger in self.a.items():
            for op in trigger.conditions:
                self.assertFalse(any(f.kind == 17 and f.raw == HOST for f in op.table.fields.values()), name)

    def test_both_players_are_paid_once_each(self):
        for name, amount in ((BONUS, 45950), (SUCCESS, 183800)):
            xp = [op.table.fields for op in self.a[name].actions if op.name == 'Add Experience To Player']
            self.assertEqual([f['Player'].raw for f in xp], [HOST, GUEST], name)
            self.assertEqual({f['XP amount'].integer() for f in xp}, {amount})
            self.assertEqual(sum(op.name == 'Add Experience To Player' for op in self.a[name].actions), 2)

    def test_the_chain_rows_and_the_quartermaster_list_land_in_the_right_order(self):
        actions = [n for n, _ in ops(self.a[SUCCESS], 'actions')]
        self.assertEqual(actions[-2:], ['Set Mission State', 'End Mission'])
        self.assertNotIn('Goto Mission', actions)
        self.assertEqual(ops(self.a[COMPLETE], 'actions')[-1],
                         ('Add items to QuarterMaster list', {'Tagname': base.text('mission24')}))
        self.assertEqual([n for n, _ in ops(self.a[COMPLETE], 'actions')][:-1], [n for n, _ in ops(self.b[COMPLETE], 'actions')])
        self.assertEqual(len(self.a), len(self.b))

    def test_nothing_else_of_the_script_changed(self):
        changed = {BONUS, SUCCESS, REPUTATION, COMPLETE} | {n for n, _ in m19.PARTY_PRESENCE}
        for name in self.b:
            if name == 'FAILURE - vehicle destroyed':        # the Guest's non-blocking copy of the camera move, right before the original
                before, after = ops(self.b[name], 'actions'), ops(self.a[name], 'actions')
                self.assertEqual(after, [('Center View', dict(before[0][1], Player=b'\x01\x26', blocking=b'\0'))] + before)
                self.assertEqual(ops(self.b[name], 'conditions'), ops(self.a[name], 'conditions'))
            elif name not in changed:
                self.assertEqual((ops(self.b[name], 'conditions'), ops(self.b[name], 'actions')),
                                 (ops(self.a[name], 'conditions'), ops(self.a[name], 'actions')), name)

    def test_a_reload_changes_nothing(self):
        again, report, applied = pipeline(self.after, fresh=False)
        self.assertEqual((again.payload, applied), (self.after.payload, []))

    def test_a_one_shot_that_fired_gets_no_stock_list(self):
        with mock.patch.object(engine, '_fired', return_value=True):
            payload, applied = engine.apply_payload(base.original(STEM), STEM)
        self.assertFalse([a for a in applied if 'QuarterMaster' in a or 'CVAR_M24' in a])


class Opening(unittest.TestCase):
    def test_the_pretick_trigger_with_its_slideshow_variable_counts_as_spent_when_started(self):
        """Found natively (pair-d): the original opening trigger of mission24 is Death Text + 2 Objectives + Set Variable."""
        from types import SimpleNamespace
        from tools import mission_story_quests as quests

        def trigger(*ops):
            return SimpleNamespace(name='before_first_tick', actions=[SimpleNamespace(name=n, started=s) for n, s in ops])
        shipped = (('Set Death Text', True), ('Add Objective', True), ('Add Objective', True), ('Set Variable', True))
        with mock.patch.object(quests, '_flag', lambda op, key: op.started):
            self.assertTrue(quests.spent_opening(trigger(*shipped)))
            self.assertFalse(quests.spent_opening(trigger(*shipped[:3], ('Set Variable', False))))
            self.assertFalse(quests.spent_opening(trigger(*shipped[:3], ('Wait', True))))
        names = [t.name for t in quests.q.triggers(base.original(STEM), remaining=True)]
        opening = quests.q.triggers(base.original(STEM), remaining=True)[names.index('before_first_tick')]
        self.assertEqual([op.name for op in opening.actions], ['Set Death Text', 'Add Objective', 'Add Objective', 'Set Variable'])


class Rows(unittest.TestCase):
    def test_the_merged_tables_hold_the_chain_rows_and_ours(self):
        self.assertEqual(engine.REPLACED_ACTIONS[STEM], m19.chain.FIXES[STEM]['m1015']['REPLACED_ACTIONS'])
        self.assertEqual(engine.APPENDED[STEM][:-1], m19.chain.FIXES[STEM]['m1015']['APPENDED'])
        self.assertEqual(engine.APPENDED[STEM][-1], m19.QUARTERMASTER)
        self.assertEqual(authoring.REPLACED_CONDITIONS[STEM], m19.AUTHORING_ROWS)

    def test_a_changed_shipped_value_is_refused(self):
        world = base.original(STEM)
        row = list(m19.AUTHORING_ROWS[0])
        row[3] = b'\x01\x26'
        with mock.patch.dict(authoring.REPLACED_CONDITIONS, {STEM: (tuple(row),) + m19.AUTHORING_ROWS[1:]}):
            with self.assertRaises(ValueError):
                authoring.apply_payload(world, STEM, fresh=True)


class OffMapRobots(unittest.TestCase):
    """UP-19b is excluded: the six robots outside the playable area already are out of play in the shipped file."""

    def test_their_two_controllers_ship_deactivated_own_nothing_else_and_no_trigger_names_them(self):
        world = base.original(STEM)
        entities = engine.f.native.entity_file(world)
        owned = {12: [], 18: []}
        for slot in entities.slots.values():
            fields = slot.table.fields if slot.table is not None else {}
            if 'Player Index' in fields and fields['Player Index'].integer() in owned:
                owned[fields['Player Index'].integer()].append((slot.index, entities.classes[slot.kind]))
                if entities.classes[slot.kind] == 'Controller':
                    self.assertEqual(fields['Controller Type'].string(), 'Deactivate')
        self.assertEqual({k: sorted(v) for k, v in owned.items()},
                         {12: [(159, 'Actor'), (173, 'Controller'), (206, 'Actor'), (208, 'Actor')],
                          18: [(571, 'Controller'), (578, 'Actor'), (585, 'Actor'), (593, 'Actor')]})
        for trigger in q.triggers(world, remaining=True):
            for op in trigger.conditions + trigger.actions:
                self.assertFalse({f.raw for k, f in op.table.fields.items() if 'Player' in k} & {b'\x01\x0c', b'\x01\x12'}, trigger.name)


if __name__ == '__main__':
    unittest.main()
