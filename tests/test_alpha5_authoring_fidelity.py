"""Alpha 5 CP3 FD: speech lines that were never written, and two broken waypoint routes, on the genuine original maps.

Mardin (mission07): twelve Beast Lords' and the six prisoners' random speech nodes keep a fourth line whose text key has no text in the shipped
locale files (the game shows a red "Locale not found").  Bunker Beta (bunker02): the ghoul recruits' two-point patrol numbers both points 0, each
leading to a point 1 that does not exist.  Mardin's freed prisoners' escape path numbers two points 13.  All of it is corrected in the co-op copy
only (``tools/mission_authoring_fixes.py``); the original files are never touched.
"""
import re
import struct
import unittest
import zipfile

from tests import test_mission_authoring_fixes as base
from tools import mission_authoring_fixes as fixes
from tools import mission_freeport_continuation as f
from tools import mission_original_squad as native
from tools import mission_story_audit as audit


def locale_keys():
    keys = set()
    pattern = r'^\s*([A-Za-z0-9_ \-]+?)\s*=\s*\{'

    def absorb(raw):
        text = raw.decode('utf-16') if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else raw.decode('latin-1')
        keys.update(key.lower() for key in re.findall(pattern, text, re.M))

    for archive in sorted(audit.CORE.glob('*.bos')):
        if not archive.name.lower().startswith(('loc', 'locale')):
            continue
        with zipfile.ZipFile(archive) as z:
            for name in z.namelist():
                if name.lower().endswith('.txt'):
                    absorb(z.read(name))
    for path in (audit.CORE / 'locale').rglob('*.txt') if (audit.CORE / 'locale').is_dir() else ():
        absorb(path.read_bytes())
    return keys


def speech_nodes(payload):
    """{node name: [name, (key, event) x 6, node event]} of the speech list."""
    at = payload.index(f.SPEECH_LIST) + len(f.SPEECH_LIST)
    count = struct.unpack_from('<I', payload, at)[0]
    reader = f.m.Reader(payload, at + 4)
    nodes = {}
    for _ in range(count):
        assert reader.take(len(f.SPEECH_NODE)) == f.SPEECH_NODE
        reader.take(1)
        strings = [f.text(reader) for _ in range(14)]
        nodes[strings[0]] = strings
    return nodes


def waypoints(world, tag):
    entities = native.entity_file(world)
    out = {}
    for slot in entities.slots.values():
        table = slot.table
        if table is not None and entities.classes[slot.kind] == 'WayPoint' and table.fields['Tag Name'].string() == tag:
            fields = table.fields
            out[slot.index] = (struct.unpack('<i', fields['Waypoint Index'].raw)[0] if 'Waypoint Index' in fields else None,
                               fields['Next Waypoint List'].string())
    return out


class Mardin(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.before = base.original('mission07')
        except FileNotFoundError:
            raise unittest.SkipTest('original campaign archive not present')
        payload, cls.applied = fixes.apply_payload(cls.before, 'mission07', fresh=True)
        cls.after = base.repacked(cls.before, payload)

    def test_every_dropped_line_names_a_key_the_shipped_locale_lacks(self):
        keys = locale_keys()
        self.assertGreater(len(keys), 8000)
        nodes = speech_nodes(self.before.payload)
        lines = 0
        for name, rules in fixes.SPEECH_LINES['mission07']:
            for slot, key, event in rules:
                lines += 1
                self.assertEqual((nodes[name][1 + 2 * slot], nodes[name][2 + 2 * slot]), (key, event), name)
                self.assertNotIn(key.lower(), keys, key)
                # and the node's written lines are untouched: they are exactly the slots before it
                for written in range(slot):
                    self.assertIn(nodes[name][1 + 2 * written].lower(), keys, (name, written))
        self.assertEqual(lines, 24 + fixes.EMPTY_DAR_D)     # 24 random lines, and the windowed Dar_D line once PO-04's fallback is enabled

    def test_only_the_unwritten_lines_change(self):
        before, after = speech_nodes(self.before.payload), speech_nodes(self.after.payload)
        self.assertEqual(before.keys(), after.keys())
        dropped = {(name, 1 + 2 * slot) for name, rules in fixes.SPEECH_LINES['mission07'] for slot, _, _ in rules}
        changed = 0
        for name in before:
            for index, (old, new) in enumerate(zip(before[name], after[name])):
                if old == new:
                    continue
                changed += 1
                self.assertIn((name, index) if index % 2 else (name, index - 1), dropped)
        for name, rules in fixes.SPEECH_LINES['mission07']:
            for slot, key, event in rules:
                self.assertEqual((after[name][1 + 2 * slot], after[name][2 + 2 * slot]), ('None', ''))
        # 24 keys (25 with Dar_D), plus the six events the rescue lines carried
        self.assertEqual(changed, 24 + fixes.EMPTY_DAR_D + 6)

    def test_the_freed_prisoners_path_numbers_its_end_fourteen(self):
        before, after = waypoints(self.before, 'wp_prisonrun'), waypoints(self.after, 'wp_prisonrun')
        self.assertEqual(sorted(i for i, _ in before.values() if i is not None), [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 13])
        self.assertEqual(sorted((i or 0) for i, _ in after.values()), list(range(15)))
        ends = [slot for slot, (index, following) in after.items() if index == 14]
        self.assertEqual([after[slot][1] for slot in ends], ['-1'])
        # exactly one waypoint changed
        self.assertEqual([slot for slot in before if before[slot] != after[slot]], ends)

    def test_nothing_else_of_the_world_changes(self):
        self.assertEqual(self.before.payload.count(f.MANAGER), self.after.payload.count(f.MANAGER))
        entities_before, entities_after = native.entity_file(self.before), native.entity_file(self.after)
        changed = [slot.index for slot in entities_before.slots.values()
                   if slot.table is not None and slot.table.properties() != entities_after.slots[slot.index].table.properties()]
        self.assertEqual(len(changed), 1)

    def test_idempotent_and_refuses_a_different_line(self):
        self.assertEqual(fixes.apply_payload(self.after, 'mission07', fresh=True), (self.after.payload, []))
        broken = self.before.payload.replace(b'M07_Beastlord05_A03', b'M07_Beastlord05_A33')
        self.assertNotEqual(broken, self.before.payload)
        with self.assertRaises(ValueError):
            fixes.apply_payload(base.repacked(self.before, broken), 'mission07', fresh=True)


class BunkerBeta(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.before = base.original('bunker02')
        except FileNotFoundError:
            raise unittest.SkipTest('original campaign archive not present')
        payload, cls.applied = fixes.apply_payload(cls.before, 'bunker02', fresh=False)
        cls.after = base.repacked(cls.before, payload)

    def test_the_ghoul_patrol_becomes_a_two_point_loop(self):
        before, after = waypoints(self.before, 'WP_INC_Ghouls'), waypoints(self.after, 'WP_INC_Ghouls')
        self.assertEqual(sorted(before.values()), [(None, '1'), (None, '1')])
        first, second = sorted(after)
        self.assertEqual((after[first], after[second]), ((None, '1'), (1, '0')))
        self.assertEqual(self.applied, ['route WP_INC_Ghouls point 1'])

    def test_no_other_entity_and_no_trigger_changes(self):
        entities_before, entities_after = native.entity_file(self.before), native.entity_file(self.after)
        changed = [slot.index for slot in entities_before.slots.values()
                   if slot.table is not None and slot.table.properties() != entities_after.slots[slot.index].table.properties()]
        self.assertEqual(len(changed), 1)

    def test_idempotent_and_a_saved_world_that_has_run_is_corrected_too(self):
        self.assertEqual(fixes.apply_payload(self.after, 'bunker02', fresh=False), (self.after.payload, []))
        self.assertEqual(fixes.apply_payload(self.after, 'bunker02', fresh=True), (self.after.payload, []))

    def test_a_route_of_another_shape_is_refused(self):
        payload = self.before.payload
        at = payload.index(b'WP_INC_Ghouls', payload.index(b'WP_INC_Ghouls') + 20)      # the second waypoint's tag
        # make the second route point lead somewhere else: its successor list is the next string field
        marker = payload.index(b'\x01\x00\x00\x001', at)
        broken = payload[:marker] + b'\x01\x00\x00\x002' + payload[marker + 5:]
        self.assertEqual(len(broken), len(payload))
        with self.assertRaises(ValueError):
            fixes.apply_payload(base.repacked(self.before, broken), 'bunker02', fresh=False)


if __name__ == '__main__':
    unittest.main()
