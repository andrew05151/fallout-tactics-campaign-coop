"""Alpha 5 CP3 CT: verified minor corrections of the shipped scripts (PO-04, PO-23), checked against the genuine original maps and locale files.

* Mardin ``Dar_D``: the one forced windowed speech whose only line has no text anywhere; the node holds no line afterwards.
* Quincy's siren shouts, Bunker Alpha's and Gamma's misdirected lines: each shipped key names a sibling's line though the right key is written
  and heard nowhere.
* Quincy's first brothel guard walks the patrol route that nothing uses (his controller named a route that does not exist).
Everything is applied to the co-op copy only (``tools/mission_authoring_fixes.py``); the original files are never touched.
"""
import re
import struct
import unittest

from tests import test_alpha5_authoring_fidelity as fid
from tests import test_mission_authoring_fixes as base
from tools import mission_authoring_fixes as fixes
from tools import mission_freeport_quests as q
from tools import mission_original_squad as native
from tools import mission_story_audit as audit


def field_text(value):
    try:
        return value.string()
    except ValueError:
        return None


def locale_text(stem):
    """The shipped speech file of a mission, comments included (whitespace collapsed)."""
    raw = (audit.CORE / 'locale/missions' / stem / ('MIS_%s_Speech.txt' % stem[-2:])).read_bytes()
    return ' '.join(raw.decode('latin-1').replace('//', ' ').split())


def references(world, name):
    """Every trigger operation and entity property that holds exactly the speech node ``name``."""
    found = []
    for trigger in q.triggers(world, remaining=True):
        for group in (trigger.conditions, trigger.actions):
            for operation in group:
                if any(field_text(v) == name for v in operation.table.fields.values()):
                    found.append(('trigger', trigger.name, operation.name))
    entities = native.entity_file(world)
    for slot in entities.slots.values():
        if slot.table is not None and any(field_text(v) == name for v in slot.table.fields.values()):
            found.append(('entity', slot.index))
    return found


def uses(nodes):
    """{key lower: [(node, slot)]} over the written lines of every node."""
    used = {}
    for name, strings in nodes.items():
        for slot in range(6):
            if strings[1 + 2 * slot] != 'None':
                used.setdefault(strings[1 + 2 * slot].lower(), []).append((name, slot))
    return used


class DarD(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.before = base.original('mission07')
            cls.cypher = base.original('mission02')
        except FileNotFoundError:
            raise unittest.SkipTest('original campaign archive not present')
        payload, cls.applied = fixes.apply_payload(cls.before, 'mission07', fresh=True)
        cls.after = base.repacked(cls.before, payload)

    def test_the_forced_line_has_no_text_in_any_shipped_locale_file(self):
        keys = fid.locale_keys()
        self.assertNotIn('m07_dar_d00_w', keys)
        self.assertEqual([k for k in keys if k.startswith('m07_dar_d')], [])
        # Dar's written situations are A (greeting, panic at the Matriarch), B and C (battle); a "D" situation does not exist
        self.assertEqual(sorted(k for k in keys if k.startswith('m07_dar_')),
                         ['m07_dar_a00_w', 'm07_dar_a01_w'] + ['m07_dar_b0%d' % i for i in range(5)] + ['m07_dar_c0%d' % i for i in range(5)])

    def test_the_node_is_forced_by_exactly_one_trigger_and_nothing_else_names_it(self):
        node = fid.speech_nodes(self.before.payload)['Dar_D']
        self.assertEqual(node[1:3], ['M07_Dar_D00_W', ''])
        self.assertEqual(node[3:], ['None', ''] * 5 + [''])
        self.assertEqual(references(self.before, 'Dar_D'),
                         [('trigger', 'SPEECH - Beast Lord Master sees BOS - Matriach dead', 'Force Speech')])

    def test_the_shipped_game_forces_an_empty_node_elsewhere(self):
        node = fid.speech_nodes(self.cypher.payload)['nCypher_Spotted']
        self.assertEqual([node[1 + 2 * i] for i in range(6)], ['None'] * 6)
        self.assertIn(('trigger', 'CHECK - Is Cypher Seen Talking To PCs?', 'Force Speech'), references(self.cypher, 'nCypher_Spotted'))

    def test_the_node_holds_no_line_afterwards_and_the_forcing_trigger_is_unchanged(self):
        node = fid.speech_nodes(self.after.payload)['Dar_D']
        if fixes.EMPTY_DAR_D:
            self.assertEqual(node[1:], ['None', ''] * 6 + [''])
            self.assertIn('speech line Dar_D[0] unused', self.applied)
        else:                                   # held back by the lead until natively verified: the shipped node is kept
            self.assertEqual(node[1:3], ['M07_Dar_D00_W', ''])
            self.assertNotIn('speech line Dar_D[0] unused', self.applied)
        name = 'SPEECH - Beast Lord Master sees BOS - Matriach dead'
        self.assertEqual(base.operations(self.after, name), base.operations(self.before, name))
        self.assertEqual(base.operations(self.after, name, 'conditions'), base.operations(self.before, name, 'conditions'))


class Swaps(unittest.TestCase):
    STEMS = ('mission06', 'bunker01', 'bunker03')

    @classmethod
    def setUpClass(cls):
        try:
            cls.before = {stem: base.original(stem) for stem in cls.STEMS}
        except FileNotFoundError:
            raise unittest.SkipTest('original campaign archive not present')
        cls.after = {}
        for stem in cls.STEMS:
            payload, _ = fixes.apply_payload(cls.before[stem], stem, fresh=True)
            cls.after[stem] = base.repacked(cls.before[stem], payload)
        cls.keys = fid.locale_keys()

    def test_every_rule_is_a_slip_the_right_key_is_written_and_heard_nowhere(self):
        total = 0
        for stem in self.STEMS:
            nodes = fid.speech_nodes(self.before[stem].payload)
            used = uses(nodes)
            for name, lines in fixes.SPEECH_SWAPS[stem]:
                for slot, shipped, belongs in lines:
                    total += 1
                    self.assertEqual(nodes[name][1 + 2 * slot], shipped, (name, slot))
                    self.assertIn(shipped.lower(), self.keys)
                    self.assertIn(belongs.lower(), self.keys)
                    self.assertNotIn(belongs.lower(), used, belongs)             # no node speaks it today
                    self.assertGreaterEqual(len(used[shipped.lower()]), 2, shipped)    # the shipped key is used by the sibling as well
                    # the key that belongs there has the node's own character and situation (K = the siren, H = the kill order for Felix)
                    stem_of = lambda key: re.sub(r'\d\d$', '', key.lower())
                    if stem == 'mission06':
                        self.assertEqual(stem_of(belongs).replace('_k', '_'), stem_of(shipped).replace('_h', '_'))
        self.assertEqual(total, 8 + 3 + 3)

    def test_only_those_keys_change(self):
        for stem in self.STEMS:
            before, after = fid.speech_nodes(self.before[stem].payload), fid.speech_nodes(self.after[stem].payload)
            self.assertEqual(before.keys(), after.keys())
            wanted = {(name, 1 + 2 * slot): belongs for name, lines in fixes.SPEECH_SWAPS[stem] for slot, _, belongs in lines}
            for name in before:
                for index, (old, new) in enumerate(zip(before[name], after[name])):
                    if (name, index) in wanted:
                        self.assertEqual(new, wanted[(name, index)])
                    else:
                        self.assertEqual(old, new, (stem, name, index))

    def test_the_siren_shouts_are_the_authored_siren_situation(self):
        # the shipped speech file says so: "Situation K: These are what the Beastlords may say if they need to set off the siren"
        text = locale_text('mission06')
        self.assertIn('Situation K: These are what the Beastlords may say if they need to set off', text)
        self.assertIn('Situation H: These are Felix\'s guards. This is what they say once the', text)
        nodes = fid.speech_nodes(self.after['mission06'].payload)
        for number in (1, 2, 3, 4):
            self.assertEqual(nodes['Beastlord%02d_K' % number][1:5:2], ['M06_Beastlord%02d_K00' % number, 'M06_Beastlord%02d_K01' % number])

    def test_the_siren_trigger_is_untouched(self):
        for name in ('CRITICAL - BL Kill Gen', 'EVENT - Players spotted near Evita. - SOUND Alarm.wav'):
            self.assertEqual(base.operations(self.after['mission06'], name), base.operations(self.before['mission06'], name))

    def test_idempotent(self):
        for stem in self.STEMS:
            for fresh in (False, True):
                self.assertEqual(fixes.apply_payload(self.after[stem], stem, fresh=fresh)[0], self.after[stem].payload)

    def test_a_node_that_holds_another_key_is_refused(self):
        broken = self.before['bunker03'].payload.replace(b'B03_Guard01_E04', b'B03_Guard01_E44')
        self.assertNotEqual(broken, self.before['bunker03'].payload)
        with self.assertRaises(ValueError):
            fixes.apply_payload(base.repacked(self.before['bunker03'], broken), 'bunker03', fresh=False)


class BrothelGuard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.before = base.original('mission06')
        except FileNotFoundError:
            raise unittest.SkipTest('original campaign archive not present')
        payload, cls.applied = fixes.apply_payload(cls.before, 'mission06', fresh=True)
        cls.after = base.repacked(cls.before, payload)

    @staticmethod
    def tags(world):
        entities = native.entity_file(world)
        return sorted((slot.index, slot.table.fields['Move Target Tag'].string()) for slot in entities.slots.values()
                      if slot.table is not None and entities.classes[slot.kind] == 'Controller' and 'Move Target Tag' in slot.table.fields)

    def test_the_shipped_controller_names_a_route_that_does_not_exist_and_the_sibling_route_is_unused(self):
        tags = self.tags(self.before)
        self.assertEqual([t for _, t in tags if t.startswith('Brothel')], ['Brothel Patrol2', 'Brothel Patrol'])
        self.assertEqual(sorted(fid.waypoints(self.before, 'Brothel Patrol1').values(), key=lambda p: p[0] or 0), [(None, '1'), (1, '0')])
        self.assertEqual(fid.waypoints(self.before, 'Brothel Patrol'), {})
        # the guard stands exactly on the unused route's first point (419.0 against 418.25, same row), the second guard on his own route's
        entities = native.entity_file(self.before)
        first = [struct.unpack('<3f', s.table.fields['frame'].raw[-12:]) for s in entities.slots.values()
                 if s.table is not None and entities.classes[s.kind] == 'WayPoint'
                 and s.table.fields['Tag Name'].raw == fixes._text('Brothel Patrol1') and 'Waypoint Index' not in s.table.fields]
        self.assertEqual(first, [(418.25, 32.0, 288.25)])

    def test_the_guard_walks_the_route_afterwards_and_nothing_else_changes(self):
        self.assertEqual([t for _, t in self.tags(self.after) if t.startswith('Brothel')], ['Brothel Patrol2', 'Brothel Patrol1'])
        self.assertIn('patrol Brothel Patrol -> Brothel Patrol1', self.applied)
        entities_before, entities_after = native.entity_file(self.before), native.entity_file(self.after)
        changed = [slot.index for slot in entities_before.slots.values()
                   if slot.table is not None and slot.table.properties() != entities_after.slots[slot.index].table.properties()]
        # the controller, and the pre-existing M6 entity corrections (tag respellings do not touch entities): exactly one entity
        self.assertEqual(changed, [1033])

    def test_idempotent_and_refuses_another_shape(self):
        self.assertEqual(fixes.apply_payload(self.after, 'mission06', fresh=False)[0], self.after.payload)
        broken = self.before.payload.replace(b'Brothel Patrol1', b'Brothel Patrol3')
        with self.assertRaises(ValueError):
            fixes.apply_payload(base.repacked(self.before, broken), 'mission06', fresh=True)


if __name__ == '__main__':
    unittest.main()
