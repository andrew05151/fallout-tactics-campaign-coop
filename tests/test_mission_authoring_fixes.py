"""Track A authoring corrections on the genuine original scripts."""
import unittest
import zipfile

from tools import mission_authoring_fixes as fixes
from tools import mission_freeport_continuation as f
from tools import mission_freeport_quests as q
from tools import mission_original_squad as native
from tools import mission_story_audit as audit
from tools import mission_story_quests as sq

m = f.m
HILLARY = 'SPEECH - Hillary says Hillary_A00_W - ADD OBJECTIVE 2 '
CORRECTED = ('mission01', 'mission02', 'mission03', 'mission04', 'mission05', 'mission06', 'mission07', 'mission08', 'mission09', 'mission10',
             'mission12', 'mission15', 'mission16', 'mission17', 'bunker01', 'bunker02',
             'bunker03', 'bunker04', 'bunker05',      # bunker05: Epsilon's Unofficial Patch rows (M16-M20 preparation)
             'missionZ06')                             # Release V1: a special encounter (applied by its own import)
from tools import mission_m1620_rows as _m1620     # noqa: E402
CORRECTED = tuple(dict.fromkeys(CORRECTED + tuple(stem for stem, engines in _m1620.FIXES.items() if engines.get('authoring'))))


def original(stem):
    """The shipped World of a mission, Bunker or special, parsed: the loose campaign file, else the ``mis-core`` archive member."""
    name = 'campaigns/missions/core/%s.mis' % stem
    if stem.startswith('missionZ'):
        with zipfile.ZipFile(audit.CORE / 'Mis-Main_0.bos') as z:
            return m.parse(z.read('campaigns/missions/special/MissionZ%s.mis' % stem[8:]))
    if (audit.CORE / name).is_file():
        return m.parse((audit.CORE / name).read_bytes())
    for archive in sorted(audit.CORE.glob('mis-core_*.bos')):
        with zipfile.ZipFile(archive) as z:
            if name in z.namelist():
                return m.parse(z.read(name))
    raise FileNotFoundError(name)


def repacked(world, payload):
    return m.parse(f.pack(world, payload))


def operations(world, trigger, group='actions'):
    found = [t for t in q.triggers(world, remaining=True) if t.name == trigger]
    assert len(found) == 1, (trigger, len(found))
    return [(op.name, {k: v.raw for k, v in op.table.fields.items() if k != 'esbin'}) for op in getattr(found[0], group)]


def text(value):
    return fixes._text(value)


class EveryRule(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after, cls.applied = {}, {}, {}
        for stem in CORRECTED:
            cls.before[stem] = original(stem)
            payload, cls.applied[stem] = fixes.apply_payload(cls.before[stem], stem, fresh=True)
            cls.after[stem] = repacked(cls.before[stem], payload)

    def test_every_corrected_stem_is_covered(self):
        self.assertEqual(set(CORRECTED), set(fixes.STEMS))
        for stem in CORRECTED:
            self.assertTrue(self.applied[stem], stem)

    def test_a_second_application_changes_nothing(self):
        for stem in CORRECTED:
            for fresh in (False, True):
                payload, applied = fixes.apply_payload(self.after[stem], stem, fresh=fresh)
                self.assertEqual((payload, applied), (self.after[stem].payload, []), (stem, fresh))

    def test_freeport_ripley_joins_the_escapees(self):
        ops = operations(self.after['mission02'], 'SPEECH - PCs Talk To Ripley First Time <Prisoner Freed>')
        self.assertIn(('Change Team', {'Player': b'\x01\x13', 'Team': text('Escapees_Team')}), ops)
        self.assertEqual(len(ops), len(operations(self.before['mission02'], 'SPEECH - PCs Talk To Ripley First Time <Prisoner Freed>')))

    def test_rock_falls_records_dyson_and_adds_nanuks_recruits(self):
        world = self.after['mission03']
        self.assertEqual(operations(world, 'CVAR_M03_NPC_DYSON_FREE')[0][1]['Value'], text('TRUE'))
        self.assertEqual(operations(world, 'CVAR_M03_NPC_NANUK_FREE')[-1], ('Modify RecruitPool list', {'Tagname': text('mission03a')}))
        self.assertEqual(operations(world, 'CVAR_INITIALISE'), operations(self.before['mission03'], 'CVAR_INITIALISE'))

    def test_macomb_reputation_asks_what_the_objective_asks(self):
        wanted = operations(self.before['mission04'], 'OBJECTIVE 3 COMPLETE - Glasses given to Phillip - EXP', 'conditions')
        got = operations(self.after['mission04'], 'CVAR_M04_NPC_LIBRARIAN', 'conditions')
        self.assertEqual(got[0], wanted[0])
        self.assertEqual(got[1][0], 'All Alive at Exit Grid')

    def test_peoria_turrets_join_the_existing_sleeping_team(self):
        world = self.after['mission05']
        for trigger in ("Poppin'Up'n'Down", 'Shut Down Internal Turrets', 'Lockdown switch up again'):
            teams = [fields['Team'] for name, fields in operations(world, trigger) if name == 'Change Team']
            self.assertIn(text('8 Sleeping Turrets'), teams, trigger)
            self.assertNotIn(text('Sleeping Turrets'), teams, trigger)
        # the squad-loss text is set by the opening action, spent in every save: no correction is claimed for it
        self.assertEqual(operations(world, 'before_first_tick'), operations(self.before['mission05'], 'before_first_tick'))

    def test_quincy_variables_ghoul_flag_and_siren(self):
        world = self.after['mission06']
        names, values, _ = sq.variable_table(world.payload)
        table = dict(zip(names, values))
        for name in ('Hillary_Gen', 'Hillary_Evita', 'Hillary_Felix'):
            self.assertEqual(table[name], 'False')
        self.assertEqual(operations(world, 'DEBRIEF TOPIC 2 - Ghouls Rescued - Add Reputation')[-1],
                         ('Set Variable', {'Campaign': b'\x01', 'Variable': text('CVAR_M06_GHOULS_SAVED'), 'Value': text('TRUE')}))
        # the shipped siren trigger is left as it shipped: it names no existing trap and destroys nothing
        self.assertEqual(operations(world, 'CRITICAL - BL Kill Gen'), operations(self.before['mission06'], 'CRITICAL - BL Kill Gen'))

    def test_quincy_restores_the_two_cut_objectives(self):
        world = self.after['mission06']
        shipped = operations(self.before['mission06'], HILLARY)
        ops = operations(world, HILLARY)
        self.assertEqual(ops[:len(shipped)], shipped)
        self.assertEqual([fields['Add Objective'] for name, fields in ops[len(shipped):] if name == 'Add Objective'],
                         [text('M06_OBJ_03'), text('M06_OBJ_04')])
        self.assertEqual(ops[-1], ('Set Variable', {'Variable': text(fixes.BRIEFED), 'Value': text('True')}))
        for objective, variable in (('M06_OBJ_03', 'Gen_Rescued'), ('M06_OBJ_04', 'Felix_Rescued')):
            name = fixes.OBJECTIVE_PREFIX + objective
            self.assertEqual([c[1]['Variable'] for c in operations(world, name, 'conditions')], [text(fixes.BRIEFED), text(variable)])
            self.assertEqual(operations(world, name), [('Complete Objective', {'Complete Objective': text(objective)})])
        before = [t.name for t in q.triggers(self.before['mission06'], remaining=True)]
        after = [t.name for t in q.triggers(world, remaining=True)]
        self.assertEqual(after, before + [fixes.OBJECTIVE_PREFIX + o for o in ('M06_OBJ_03', 'M06_OBJ_04')])

    def test_a_reload_adds_no_new_objective_triggers(self):
        world = self.before['mission06']
        payload, applied = fixes.apply_payload(world, 'mission06', fresh=False)
        after = repacked(world, payload)
        self.assertEqual(len(q.triggers(after, remaining=True)), len(q.triggers(world, remaining=True)))
        self.assertNotIn(b'M06_OBJ_03', payload)

    def test_mardin_initialises_the_correctly_spelt_flag(self):
        names, values, _ = sq.variable_table(self.after['mission07'].payload)
        self.assertEqual(dict(zip(names, values))['Met_Matriarch'], 'False')

    def test_st_louis_key_matches_its_chest(self):
        entities = native.entity_file(self.after['mission09'])
        tags = [(entities.classes[s.kind], s.table.fields['Tag Name'].raw) for s in entities.slots.values()
                if s.table and 'Tag Name' in s.table.fields and s.table.fields['Tag Name'].raw in (text('key_Chest'), text('Mis09_KeySecret'))]
        self.assertEqual(sorted(tags), [('Container', text('key_Chest')), ('GenericItem', text('key_Chest'))])

    def test_bunker_alpha_enables_the_eleventh_group(self):
        ops = operations(self.after['bunker01'], 'ENABLE RANDOM ENCS FOR STAGE 2 - BEAST LORDS')
        groups = [fields['Set Random Encounter'] for name, fields in ops if name == 'Set Random Encounter Enable']
        self.assertEqual(len(set(groups)), 11)
        self.assertIn(text('BeastPack01_Easy'), groups)

    def test_an_unexpected_value_is_refused(self):
        world = self.before['mission03']
        trigger = next(t for t in q.triggers(world, remaining=True) if t.name == 'CVAR_M03_NPC_DYSON_FREE')
        value = trigger.actions[0].table.fields['Value']
        payload = f.replace(world.payload, [(value.offset, value.offset + len(value.raw), text('MAYBE'))])
        with self.assertRaises(ValueError):
            fixes.apply_payload(repacked(world, payload), 'mission03', fresh=False)


def fired(world, name, unfinished=0):
    """``world`` with trigger ``name`` latched as the engine saves it: every action started and, but for the last ``unfinished``,
    finished (the layout of the spent records in native saves)."""
    trigger = next(t for t in q.triggers(world, remaining=True) if t.name == name)
    flags = sq.record_flags(world.payload, trigger)
    at = world.payload.index(flags, trigger.start)
    edits = [(at + 8, at + 9, b'\x01')]
    for number, op in enumerate(trigger.actions):
        done = b'\x00' if number >= len(trigger.actions) - unfinished else b'\x01'
        properties = [('started', 1, b'\x01'), ('finished', 1, done), *op.table.properties()]
        edits.append((op.table.offset, op.table.end, f.coop.spawn._serialize(properties)))
    return repacked(world, f.replace(world.payload, edits))


class SpentRecords(unittest.TestCase):
    def test_nothing_is_appended_to_a_spent_record(self):
        for stem, rules in fixes.APPENDED.items():
            for name, _ in rules:
                with self.subTest(trigger=name):
                    world = fired(original(stem), name)
                    payload, _applied = fixes.apply_payload(world, stem, fresh=False)
                    self.assertEqual(operations(repacked(world, payload), name), operations(world, name))

    def test_a_record_still_running_keeps_its_saved_actions(self):
        for stem, rules in fixes.APPENDED.items():
            for name, _ in rules:
                with self.subTest(trigger=name):
                    world = fired(original(stem), name, unfinished=1)
                    payload, _applied = fixes.apply_payload(world, stem, fresh=False)
                    self.assertEqual(operations(repacked(world, payload), name), operations(world, name))


class AfterTheStoryAdapter(unittest.TestCase):
    """The launcher order: the co-op adapter first, the corrections second, and both again at the next Co-op Load."""

    def test_adapted_then_corrected_worlds_reload_unchanged(self):
        for stem in ('mission04', 'mission05', 'mission06', 'mission07', 'mission09'):
            with self.subTest(stem=stem):
                world = original(stem)
                adapted, _ = sq.adapt_payload(world, sq.SCRIPTS[stem], fresh=True)
                payload, applied = fixes.apply_payload(repacked(world, adapted), stem, fresh=True)
                self.assertTrue(applied)
                saved = repacked(world, payload)
                again, _ = sq.adapt_payload(saved, sq.SCRIPTS[stem], fresh=False)
                self.assertEqual(again, payload)
                self.assertEqual(fixes.apply_payload(saved, stem, fresh=False), (payload, []))
                self.assertLessEqual(len(q.triggers(saved, remaining=True)), 128)

    def test_a_hotfix3_world_gets_the_shipped_siren_back(self):
        world = original('mission06')
        siren = next(t for t in q.triggers(world, remaining=True) if t.name == 'CRITICAL - BL Kill Gen')
        edits = []
        for op in siren.actions:
            field = op.table.fields['Set Unit']
            edits.append((field.offset, field.offset + len(field.raw), field.raw.lower()))
        hotfix3 = repacked(world, f.replace(world.payload, edits))
        self.assertEqual([fields['Set Unit'] for _, fields in operations(hotfix3, 'CRITICAL - BL Kill Gen')],
                         [text('gen_bomb'), text('gen_bomb2')])
        payload, _ = fixes.apply_payload(hotfix3, 'mission06', fresh=False)
        self.assertEqual(operations(repacked(world, payload), 'CRITICAL - BL Kill Gen'), operations(world, 'CRITICAL - BL Kill Gen'))

    def test_the_story_adapter_no_longer_arms_the_siren(self):
        world = original('mission06')
        adapted, report = sq.adapt_payload(world, sq.SCRIPTS['mission06'], fresh=True)
        self.assertEqual(operations(repacked(world, adapted), 'CRITICAL - BL Kill Gen'), operations(world, 'CRITICAL - BL Kill Gen'))
        self.assertEqual([fields['Set Unit'] for _, fields in
                          operations(repacked(world, adapted), 'FAIL - Generators are Killed')[:2]], [text('gen_bomb'), text('gen_bomb2')])


if __name__ == '__main__':
    unittest.main()
