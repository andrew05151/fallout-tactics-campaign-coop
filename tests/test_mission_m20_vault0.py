"""M20 Vault 0 (``mission25``) and the Calculator (``mission26``): the co-op adaptation applied to the genuine original maps.

Offline (no game): the party rows of ``tools/mission_m20_vault0.py`` through the real adapters (``mission_story_quests.adapt_payload``,
``mission_m1015_fixes``, ``mission_authoring_fixes``): every Player 1 literal condition of both scripts has its party counterpart, the
Unofficial Patch rows are present, a reload and a second application change nothing, and nothing else of either script changes.
"""
import re
import struct
import unittest
import zipfile

from tests import test_mission_authoring_fixes as base
from tools import mission_authoring_fixes as authoring
from tools import mission_chain_rows as chain
from tools import mission_freeport_continuation as f
from tools import mission_freeport_quests as q
from tools import mission_m1015_fixes as engine
from tools import mission_m20_locale as locale20
from tools import mission_m20_vault0 as m20
from tools import mission_story_quests as sq

HOST, GUEST = b'\x01\x01', b'\x01\x26'


def by_name(world):
    out = {}
    for t in q.triggers(world, remaining=True):
        out.setdefault(t.name, []).append(t)
    return out


def adapt(stem):
    """The co-op script of an original map, as the launcher builds it: party adapter, then the two correction engines."""
    world = base.original(stem)
    payload, report = sq.adapt_payload(world, sq.SCRIPTS[stem], fresh=True)
    adapted = base.repacked(world, payload)
    payload, applied_a = engine.apply_payload(adapted, stem)
    adapted = base.repacked(world, payload)
    payload, applied_b = authoring.apply_payload(adapted, stem, fresh=True)
    return world, base.repacked(world, payload), report, applied_a + applied_b


def literals(trigger, group='conditions'):
    return [(op.name, op.table.fields['Player'].raw) for op in getattr(trigger, group)
            if 'Player' in op.table.fields and op.table.fields['Player'].kind == 17]


class Base:
    STEM = None

    @classmethod
    def setUpClass(cls):
        cls.world, cls.after, cls.report, cls.applied = adapt(cls.STEM)
        cls.before_t, cls.after_t = by_name(cls.world), by_name(cls.after)

    def ops(self, world, name, group='conditions'):
        trigger = (self.before_t if world is self.world else self.after_t)[name][0]
        return [(op.name, {k: v.raw for k, v in op.table.fields.items() if k != 'esbin'}) for op in getattr(trigger, group)]

    def test_each_camera_scene_gains_exactly_one_non_blocking_guest_copy(self):
        for name in sq.SCRIPTS[self.STEM].views:
            before, after = self.ops(self.world, name, 'actions'), self.ops(self.after, name, 'actions')
            at = [n for n, _ in before].index('Center View')
            copy = dict(before[at][1], Player=b'\x01\x26')
            if 'blocking' in copy:
                copy['blocking'] = b'\0'
            self.assertEqual(after, before[:at] + [('Center View', copy)] + before[at:], name)
            self.assertEqual(self.ops(self.world, name), self.ops(self.after, name), name)

    def test_idempotent_on_reload_and_second_application(self):
        again, report = sq.adapt_payload(self.after, sq.SCRIPTS[self.STEM], fresh=False)
        self.assertEqual(again, self.after.payload)
        self.assertEqual(engine.apply_payload(self.after, self.STEM)[0], self.after.payload)
        self.assertEqual(authoring.apply_payload(self.after, self.STEM, fresh=False)[0], self.after.payload)


class Vault0(Base, unittest.TestCase):
    STEM = 'mission25'
    PRESENCE = ('Enter Corridor', 'Enter Security Zone', 'EVENT - Enter Powerplant')
    CHANGED = set(PRESENCE) | {'Head Terminal - No Head', 'Terminal 03 accessed', 'Head Terminal - Has Head', 'EVENT - Activate All Generators',
                               'MISSION END - All alive at exit grid (elevator)', 'CVAR_M25_COMPLETE',
                               'VICTORY CONDITIONS - Use Elevator, Generators On'}

    def test_only_the_declared_triggers_differ(self):
        self.assertEqual([t.name for t in q.triggers(self.world, remaining=True)], [t.name for t in q.triggers(self.after, remaining=True)])
        for name, found in self.before_t.items():
            same = self.world.payload[found[0].start:found[0].end] == self.after.payload[self.after_t[name][0].start:self.after_t[name][0].end]
            self.assertEqual(same, name not in self.CHANGED | set(sq.SCRIPTS[self.STEM].views), name)

    def test_zone_arrivals_ask_the_party_team_and_nothing_else_changes_in_them(self):
        for name in self.PRESENCE:
            before, after = self.ops(self.world, name), self.ops(self.after, name)
            self.assertEqual(before[0][0], 'Quantity - Player')
            self.assertEqual(after[0][0], 'Quantity - Team')
            self.assertEqual(after[0][1]['Team'], f.string('BOS'))
            self.assertEqual({k: v for k, v in after[0][1].items() if k != 'Team'}, {k: v for k, v in before[0][1].items() if k != 'Player'})
            self.assertEqual(self.ops(self.world, name, 'actions'), self.ops(self.after, name, 'actions'))

    def test_head_terminal_refuses_only_when_neither_player_holds_the_head(self):
        before, after = self.before_t['Head Terminal - No Head'][0], self.after_t['Head Terminal - No Head'][0]
        self.assertEqual(literals(before), [('Quantity - Player', HOST)])
        self.assertEqual(literals(after), [('Quantity - Player', HOST), ('Quantity - Player', GUEST)])
        host, guest = [op for op in after.conditions if op.name == 'Quantity - Player']
        self.assertEqual({k: v.raw for k, v in host.table.fields.items() if k != 'Player'},
                         {k: v.raw for k, v in guest.table.fields.items() if k != 'Player'})
        self.assertEqual(guest.table.fields['type'].raw, rows_tagged_equipped('dental_head'))
        self.assertEqual([op.name for op in after.conditions], ['Object Script State', 'Quantity - Player', 'Quantity - Player'])
        # the "has head" trigger holds no item query of its own and still follows the refusal in the list (the stock order)
        names = [t.name for t in q.triggers(self.after, remaining=True)]
        self.assertLess(names.index('Head Terminal - No Head'), names.index('Head Terminal - Has Head'))
        self.assertEqual([op.name for op in self.after_t['Head Terminal - Has Head'][0].conditions], ['Object Script State'])

    def test_every_award_pays_both_players_and_every_exit_needs_both_squads(self):
        for name in ('Terminal 03 accessed', 'Head Terminal - Has Head', 'EVENT - Activate All Generators'):
            self.assertEqual(sorted(p for _, p in literals(self.after_t[name][0], 'actions') if _ == 'Add Experience To Player'), [HOST, GUEST], name)
        for name in ('CVAR_M25_COMPLETE', 'MISSION END - All alive at exit grid (elevator)'):
            exits = [op.table.fields['Players at Exit Grid'].raw for op in self.after_t[name][0].conditions if op.name == 'All Alive at Exit Grid']
            self.assertEqual(exits, [HOST, GUEST], name)

    def test_unofficial_patch_up20a_completes_the_objective_when_the_exit_opens(self):
        actions = self.ops(self.after, 'VICTORY CONDITIONS - Use Elevator, Generators On', 'actions')
        self.assertEqual([a for a, _ in actions], ['Toggle Exit Grids', 'Set object script state', 'Complete Objective'])
        self.assertEqual(actions[-1][1], {'Complete Objective': f.string('M25_OBJ_01')})
        self.assertNotIn('Complete Objective', [a for a, _ in self.ops(self.after, 'MISSION END - All alive at exit grid (elevator)', 'actions')])
        # the objective the trigger completes is the one the opening trigger adds
        self.assertIn('Add Objective', [a for a, _ in self.ops(self.after, 'before_first_tick', 'actions')])

    def test_the_chain_rows_keep_the_ending_last_and_the_objective_is_not_after_it(self):
        actions = [a for a, _ in self.ops(self.after, 'MISSION END - All alive at exit grid (elevator)', 'actions')]
        self.assertEqual(actions, ['Wait', 'Set Mission State', 'End Mission'])
        self.assertEqual(m20.FIXES['mission25']['m1015']['REPLACED_ACTIONS'], chain.FIXES['mission25']['m1015']['REPLACED_ACTIONS'])
        self.assertEqual(m20.FIXES['mission25']['m1015']['APPENDED'][0], chain.FIXES['mission25']['m1015']['APPENDED'][0])

    def test_every_player_one_condition_has_its_counterpart(self):
        """Nothing of the original script still asks Player 1 alone, except what is deliberately left (see the report)."""
        alone = [(t.name, name) for t in q.triggers(self.after, remaining=True) for name, p in literals(t) if p == HOST
                 and not (name == 'All Alive at Exit Grid' or any(o == 'Quantity - Player' and pp == GUEST for o, pp in literals(t)))]
        self.assertEqual(alone, [])

    def test_unofficial_patch_up20b_maximus_lines_have_six_keys_and_the_text_to_match(self):
        from tools import mission_authoring_fixes as fixes
        nodes = lambda world: {name: strings for name, strings in speech_nodes(world.payload).items()}
        before, after = nodes(self.world), nodes(self.after)
        keys = lambda strings: [strings[1 + 2 * slot] for slot in range(6)]
        self.assertEqual(keys(before['Maximus_B00_F']), ['M25_Maximus_C00'] * 6)
        self.assertEqual(keys(after['Maximus_B00_F']), ['M25_Maximus_C%02d' % n for n in range(6)])
        for name in before:
            if name != 'Maximus_B00_F':
                self.assertEqual(before[name], after[name], name)
        text = locale20.from_archive((base.audit.CORE / locale20.ARCHIVE.split('/')[-1]).read_bytes())
        written = re.findall(rb'^\s*(M25_Maximus_C\d\d)\s*=', text, re.M)
        self.assertEqual(written, [k.encode() for k in ['M25_Maximus_C%02d' % n for n in range(7)]])
        self.assertTrue(set(keys(after['Maximus_B00_F'])) <= {k.decode() for k in written})

    def test_the_corrected_speech_file_changes_only_the_seven_keys_and_refuses_anything_else(self):
        with zipfile.ZipFile(base.audit.CORE / 'loc-mis_E.bos') as z:
            shipped = z.read(locale20.MEMBER)
        out = locale20.corrected(shipped)
        self.assertEqual(len(out), len(shipped))
        differing = [i for i in range(len(out)) if out[i] != shipped[i]]
        self.assertEqual(len(differing), 6)           # one digit each of the six renamed keys; the first keeps its name
        self.assertEqual(re.sub(rb'M25_Maximus_C0\d', b'M25_Maximus_C00', out), shipped)
        with self.assertRaises(ValueError):
            locale20.corrected(shipped + b' ')
        with self.assertRaises(ValueError):
            locale20.corrected(out)                  # a second application is refused: the pinned original is required

    def test_the_install_generates_the_corrected_file(self):
        import sys
        sys.path.insert(0, str(base.audit.ROOT / 'packaging/alpha02'))
        import alpha02_install as install
        self.assertIn(locale20.PATH, install.OUTPUTS)

    def test_the_unresolved_dental_and_speech_facts(self):
        self.assertEqual(m20.UNRESOLVED_SPEECH, {'mission25': (('humanoid_broken', 'Heroy_B'),)})


def speech_nodes(payload):
    at = payload.index(f.SPEECH_LIST) + len(f.SPEECH_LIST)
    count = struct.unpack_from('<I', payload, at)[0]
    reader = f.m.Reader(payload, at + 4)
    out = {}
    for _ in range(count):
        reader.take(len(f.SPEECH_NODE))
        reader.take(1)
        strings = [f.text(reader) for _ in range(14)]
        out[strings[0]] = strings
    return out


def rows_tagged_equipped(tag):
    return struct.pack('<I', len('ItemsTaggedEquipped')) + b'ItemsTaggedEquipped' + struct.pack('<I', len(tag)) + tag.encode()


class Calculator(Base, unittest.TestCase):
    STEM = 'mission26'
    ITEMS = {'GENERAL - Near Death - No items': 2, 'GENERAL - Near Death - Has Locket': 2, 'GENERAL - Near Death - Has Letter': 1}

    def test_only_the_declared_triggers_differ(self):
        changed = set(self.ITEMS) | {'CALCULATOR - Enter First Time', 'CALCULATOR - Enter Second Time', 'GENERAL - Sees Players'} | set(sq.SCRIPTS[self.STEM].views)
        for name, found in self.before_t.items():
            same = self.world.payload[found[0].start:found[0].end] == self.after.payload[self.after_t[name][0].start:self.after_t[name][0].end]
            self.assertEqual(same, name not in changed, name)
        self.assertEqual(sorted(set(self.after_t) - set(self.before_t)), ['COOP - Guest copy - GENERAL - Sees Players'])

    def test_the_general_sighting_is_one_shot_for_the_party(self):
        original = self.after_t['GENERAL - Sees Players'][0]
        twin = self.after_t['COOP - Guest copy - GENERAL - Sees Players'][0]
        see = lambda t: [op.table.fields for op in t.conditions if op.name == 'Can See'][0]
        self.assertEqual((see(original)['Player1'].raw, see(twin)['Player1'].raw), (HOST, GUEST))
        self.assertEqual(see(original)['Player2'].raw, see(twin)['Player2'].raw)
        for t in (original, twin):
            self.assertEqual([op.name for op in t.conditions][-1], 'Variable')
            self.assertEqual(t.actions[0].name, 'Set Variable')
            self.assertEqual(t.actions[0].table.fields['Variable'].raw, f.string('COOP_Calculator_General_Seen'))
        self.assertEqual([op.name for op in original.actions][1:], [op.name for op in self.before_t['GENERAL - Sees Players'][0].actions])

    def test_calculator_zone_entries_ask_the_party_and_keep_the_brains_query(self):
        for name in ('CALCULATOR - Enter First Time', 'CALCULATOR - Enter Second Time'):
            after = self.ops(self.after, name)
            self.assertEqual(after[0][0], 'Quantity - Team')
            self.assertEqual(after[0][1]['Team'], f.string('Bos'))
            self.assertEqual(self.ops(self.world, name, 'actions'), self.ops(self.after, name, 'actions'))
        second = self.ops(self.after, 'CALCULATOR - Enter Second Time')
        self.assertEqual([o for o, _ in second], ['Quantity - Team', 'Quantity - Team'])
        self.assertEqual(second[1][1]['Team'], f.string('Brains'))

    def test_the_general_item_queries_ask_the_whole_party(self):
        for name, count in self.ITEMS.items():
            before, after = self.ops(self.world, name), self.ops(self.after, name)
            self.assertEqual([o for o, _ in before].count('Quantity - Player'), count)
            self.assertEqual([o for o, _ in after].count('Quantity - Player'), 0)
            self.assertEqual([o for o, _ in after].count('Quantity - Team'), count)
            for (bo, bf), (ao, af) in zip(before, after):
                if bo == 'Quantity - Player':
                    self.assertEqual(af['Team'], f.string('Bos'))
                    self.assertEqual({k: v for k, v in af.items() if k != 'Team'}, {k: v for k, v in bf.items() if k != 'Player'})   # has/type byte for byte
                else:
                    self.assertEqual((bo, bf), (ao, af))

    def test_the_victory_reputation_reads_belong_to_the_chain_stream(self):
        # [35]/[36] ask the whole team (mission_chain_conditions.reputation_edits): not touched here
        for name in ('VICTORY - Player Gives Brain - Good Player', 'VICTORY - Player Gives Brain - Bad Player'):
            self.assertEqual(self.ops(self.world, name), self.ops(self.after, name))

    def test_no_player_one_item_or_presence_query_is_left(self):
        left = [(t.name, name) for t in q.triggers(self.after, remaining=True) for name, p in literals(t) if p == HOST
                and name in ('Quantity - Player', 'Quantity - Player Kills') and not t.name.startswith('VICTORY - Player Gives Brain')]
        self.assertEqual(left, [])


if __name__ == '__main__':
    unittest.main()
