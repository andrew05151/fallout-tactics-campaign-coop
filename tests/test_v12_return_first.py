"""V1.2: ``campaign_v12_return_first`` on the composed image under qemu-i386.

The readability probe and the lobby binding call are stand-ins; everything else is the image's code.  Each changed site is run for the whole
matrix of the state words it reads, before and after the layer: it differs for a first visit to Mission 2 or 3 from a mission-return World Map
and nowhere else.
"""
import itertools
import struct
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_mission_return_encounters as encounters
from tools import campaign_story_departure as accepted
from tools import campaign_story_revisit as revisit
from tools import campaign_v12_return_first as layer
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_v12_return_first')
FAKE = 0xd2e000                                   # harness scratch: the stand-in addresses, then the binding's answer
BINDING_ANSWER = FAKE + 0x20
STANDINS = ((encounters.READABLE, 'readable'), (encounters.NEW_BINDING, 'binding'))
PATCHES = tuple((address, b'\xff\x25' + struct.pack('<I', FAKE + 4 * n)) for n, (address, _) in enumerate(STANDINS))
HELPERS = f'''readable:
 mov eax,1
 mov ecx,0xdead0001
 mov edx,0xdead0002
 ret
binding:
 mov eax,[{BINDING_ANSWER:#x}]
 mov ecx,0xdead0003
 mov edx,0xdead0004
 ret
'''
WORLD_NOW, MAP_ROOT = 0x12340000, 0x23450000
STOCK = 0x160d054                                 # behind every departure page: the single-player and cold-map test
NOT_READY = 0x160d730
ROUTE = 0x161c000                                 # the whole destination routing, from the context-1 test on
GUEST_SITE = 0x1614358
ORIGINAL = 'campaigns/missions/core/{}.mis'
CACHED = 'user/$$current$$/{}.sav'
PATHS = (ORIGINAL.format('mission02'), ORIGINAL.format('mission03'), CACHED.format('mission01'), CACHED.format('mission02'),
         CACHED.format('mission03'), ORIGINAL.format('mission01'), ORIGINAL.format('mission04'), ORIGINAL.format('bunker01'),
         ORIGINAL.format('bunker02'), CACHED.format('bunker01'))


def word(address, value):
    return f' mov dword ptr [{address:#x}],{value}\n'


def read(address):
    return f' mov eax,[{address:#x}]'


def standins():
    return ''.join(f' mov dword ptr [{FAKE + 4 * n:#x}],offset {name}\n' for n, (_, name) in enumerate(STANDINS))


MARKED = ' mov eax,0x11111111\n mov ecx,0x22222222\n mov edx,0x33333333\n mov ebx,0x44444444\n mov esi,0x55555555\n mov edi,0x66666666\n'
KEPT = [f' mov eax,[regs+{4 * n}]' for n in (1, 3, 6, 7)]          # ECX, EBX, ESI, EDI


def data():
    return 'frame: .zero 64\npointer: .zero 4\n' + ''.join(
        f'path_{n}: .long {len(path)}\npath_{n}t: .byte ' + ','.join(str(b) for b in (path + '\0').encode('utf-16-le')) + '\n'
        for n, path in enumerate(PATHS))


def run(image, cases, exits, record):
    return imgemu.run(image, cases, exits, record, data=data(), helpers=HELPERS, patches=PATCHES)


def click(*, context, path, mode=1, coop=1, caller=encounters.MARKER_RETURN, modal=2, role=1, root=MAP_ROOT, noted=0x777):
    n = PATHS.index(path)
    return (standins() + word(encounters.COOP, coop) + word(encounters.CONTEXT, context) + word(encounters.A, modal)
            + word(encounters.A + 4, role) + word(encounters.A + 12, MAP_ROOT) + word(layer.WORLD, WORLD_NOW) + word(layer.N, noted)
            + word(revisit.STATE, 0) + word(0x15a3000, 0) + word(0x15a3280, 0) + word(0x1561100, 0)
            + f' mov dword ptr [frame+36],{caller:#x}\n mov dword ptr [frame+40],offset pointer\n mov dword ptr [frame+44],{mode}\n'
            + f' mov dword ptr [pointer],offset path_{n}t\n mov ebp,offset frame\n' + MARKED + f' mov ecx,{root:#x}\n'
            + f' jmp {ROUTE:#x}\n')


def park(*, context, committed, story=0, s=0, noted=WORLD_NOW, coop=1, r=0):
    return (standins() + word(encounters.COOP, coop) + word(encounters.CONTEXT, context) + word(encounters.COMMITTED, committed)
            + word(layer.STORY, story) + word(revisit.STATE, s) + word(layer.WORLD, WORLD_NOW) + word(layer.N, noted)
            + word(encounters.R, r) + word(encounters.SOURCE, 2) + word(0x15a3000, 0) + word(0x15b2800, 0) + word(0x15b281c, 0)
            + MARKED + f' jmp {layer.PARK:#x}\n')


def accept(site, *, slot, source, target=1, committed=None, story=0, s=0, noted=WORLD_NOW, coop=1, binding=1):
    return (standins() + word(encounters.COOP, coop) + word(encounters.SOURCE, source) + word(encounters.TARGET, target)
            + word(encounters.COMMITTED, slot if committed is None else committed) + word(layer.STORY, story) + word(revisit.STATE, s)
            + word(layer.N, noted) + word(BINDING_ANSWER, binding) + MARKED + f' mov eax,{slot}\n jmp {site:#x}\n')


def classify(path, story):
    """The departure classification of an admitted click: EBX = the clicked path, the story word as the game left it."""
    return word(layer.STORY, story) + MARKED + f' mov ebx,offset path_{PATHS.index(path)}t\n jmp 0x160d57b\n'


class Name(unittest.TestCase):
    EXITS = {'classified': 0x160d5f8, 'unnamed': 0x160d73a}
    WORDS = (0, 1, 3, 4, 26)

    def test_rock_falls_is_still_rock_falls_while_the_story_word_says_mission_1(self):
        rows = [(path, story) for path in PATHS for story in self.WORDS]
        cases = [classify(path, story) for path, story in rows]
        record = [' mov eax,ebx']
        old, new = run(BEFORE, cases, self.EXITS, record), run(AFTER, cases, self.EXITS, record)
        answers = {row: (rows_after['exit'], rows_after['values'][0]) for row, rows_after in zip(rows, new)}
        self.assertEqual(answers[layer.MAPS[1], 1], ('classified', 3))
        self.assertEqual(answers[layer.MAPS[1], 0], ('classified', 3))
        self.assertEqual(answers[layer.MAPS[0], 1], ('classified', 2))
        changed = [row for row, before, after in zip(rows, old, new)
                   if (before['exit'], before['exit'] == 'classified' and before['values'][0])
                   != (after['exit'], after['exit'] == 'classified' and after['values'][0])]
        # the original map of Mission 1 is never on a World Map (a campaign starts there, so its marker names the kept cache)
        self.assertEqual(changed, [(layer.MAPS[1], 1), (ORIGINAL.format('mission01'), 1)])
        self.assertEqual(answers[ORIGINAL.format('mission01'), 1][0], 'unnamed')


class Structure(unittest.TestCase):
    def test_the_layer_changes_only_its_sites_appends_one_page_and_applies_once(self):
        sites = layer.HOOK_SPANS + ((layer.NAME_SITE, 5),)
        spans = {offset(BEFORE, site, size) + k for site, size in sites for k in range(size)}
        changed = {i for i in range(0x1000, len(BEFORE)) if AFTER[i] != BEFORE[i]}
        self.assertTrue(changed and changed <= spans, sorted(changed - spans)[:8])
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)
        with self.assertRaises(ValueError):
            layer._append(AFTER)

    def test_the_two_original_maps_are_the_ones_the_departure_classifier_names(self):
        wanted = (layer.MAPS[0] + '\0').encode('utf-16-le')                  # the image's own Mission 2 comparison
        at = offset(BEFORE, 0x160d812, len(wanted))
        self.assertEqual(BEFORE[at:at + len(wanted)], wanted)
        self.assertEqual(layer.MAPS, PATHS[:2])
        self.assertIn((layer.MAPS[1] + '\0').encode('utf-16-le'), BEFORE)


class Click(unittest.TestCase):
    EXITS = {'admit': encounters.ADMIT, 'stock': STOCK, 'not_ready': NOT_READY}

    def test_only_a_first_visit_to_mission_2_or_3_from_a_return_map_is_new(self):
        rows = [dict(context=context, path=path, mode=mode) for context in (0, 1, 2, 3) for path in PATHS for mode in (1, 3)]
        rows += [dict(context=context, path=layer.MAPS[0], **other) for context in (2, 3)
                 for other in (dict(coop=0), dict(caller=0x6bcc98), dict(modal=3), dict(role=38), dict(root=MAP_ROOT + 4))]
        record = KEPT + [read(layer.N)]
        cases = [click(**row) for row in rows]
        old, new = run(BEFORE, cases, self.EXITS, record), run(AFTER, cases, self.EXITS, record)
        admitted = []
        for row, before, after in zip(rows, old, new):
            context = row['context']
            first = (context in (2, 3) and row['path'] in layer.MAPS and row.get('mode', 1) == 1
                     and set(row) == {'context', 'path', 'mode'})
            if first:
                admitted.append((context, row['path']))
                self.assertEqual(before['exit'], 'stock', row)                       # the fault: the single-player selection
                self.assertEqual((after['exit'], after['values'][4]), ('admit', WORLD_NOW), row)
                self.assertEqual(after['values'][:2], [MAP_ROOT, 0x44444444], row)
                continue
            self.assertEqual((after['exit'], after['values'][:4]), (before['exit'], before['values'][:4]), row)
            noted = 0 if context in (2, 3) and row.get('coop', 1) == 1 else 0x777     # every return-map selection forgets
            self.assertEqual(after['values'][4], noted, row)
        self.assertEqual(admitted, [(context, path) for context in (2, 3) for path in layer.MAPS])


class Park(unittest.TestCase):
    EXITS = {'admitted': encounters.PARK_ADMIT, 'kept': 0x15b4456}

    def test_the_whole_matrix(self):
        rows = [dict(context=c, committed=k, story=t, s=s, noted=n, r=r) for c, k, t, s, n, r in itertools.product(
            (1, 2, 3, 4), (0, 1, 2, 3, 4), (0, 1), (0, 2), (0, WORLD_NOW, WORLD_NOW + 8), (0, 3, 1))]
        rows += [dict(context=2, committed=2, coop=0)]
        cases = [park(**row) for row in rows]
        old, new = run(BEFORE, cases, self.EXITS, KEPT), run(AFTER, cases, self.EXITS, KEPT)
        opened = []
        for row, before, after in zip(rows, old, new):
            mine = (row['context'] in (2, 3) and row['committed'] in (2, 3) and row.get('story', 0) == 0 and row.get('s', 0) == 0
                    and row.get('noted', WORLD_NOW) == WORLD_NOW and row.get('r', 0) in (0, 3) and row.get('coop', 1) == 1)
            if mine:
                self.assertEqual((before['exit'], after['exit']), ('kept', 'admitted'), row)
                opened.append((row['context'], row['committed'], row['r']))
            else:
                self.assertEqual((after['exit'], after['values']), (before['exit'], before['values']), row)
        self.assertEqual(opened, [(c, k, r) for c in (2, 3) for k in (2, 3) for r in (0, 3)])


class Accept(unittest.TestCase):
    HOST = {'bound': encounters.HOST_ACCEPT, 'same': accepted.HOST_ACCEPTED, 'refused': encounters.FAIL}
    GUEST = {'bound': encounters.GUEST_ACCEPT, 'same': accepted.GUEST_ACCEPTED, 'refused': encounters.FAIL}
    RECORD = [read(encounters.TARGET), read(layer.N)]

    def test_the_host_takes_slot_2_or_3_from_a_return_map_and_nothing_else_changes(self):
        rows = [dict(slot=slot, source=source, target=target, committed=committed, story=story, s=s, noted=noted)
                for slot, source, target, committed, story, s, noted in itertools.product(
                    (1, 2, 3, 4), (1, 2, 3, 4), (1, 2, 3), (2, 3, 4), (0, 1), (0, 1, 2), (0, WORLD_NOW))]
        cases = [accept(layer.HOST_SITE, **row) for row in rows]
        old = run(BEFORE, cases, self.HOST, self.RECORD)
        new = run(AFTER, cases, self.HOST, self.RECORD)
        bound = []
        for row, before, after in zip(rows, old, new):
            mine = (row['slot'] in (2, 3) and row['slot'] == row['committed'] and row['source'] in (2, 3) and row['target'] == 1
                    and row['story'] == 0 and row['s'] == 0 and row['noted'])
            if mine:
                self.assertEqual(before['exit'], 'refused', row)
                self.assertEqual((after['exit'], after['values']), ('bound', [row['slot'], 0]), row)
                bound.append((row['slot'], row['source']))
            else:
                self.assertEqual((after['exit'], after['values']), (before['exit'], before['values']), row)
        self.assertEqual(bound, [(2, 2), (2, 3), (3, 2), (3, 3)])

    def test_a_failed_binding_refuses_and_keeps_the_target(self):
        rows = run(AFTER, [accept(layer.HOST_SITE, slot=2, source=3, binding=0)], self.HOST, self.RECORD)
        self.assertEqual((rows[0]['exit'], rows[0]['values']), ('refused', [1, WORLD_NOW]))

    def test_the_guest_already_takes_these_from_the_same_map(self):
        cases = [accept(GUEST_SITE, slot=slot, source=source, noted=0) for slot in (2, 3) for source in (2, 3)]
        rows = run(AFTER, cases, self.GUEST, self.RECORD)
        self.assertEqual([(row['exit'], row['values'][0]) for row in rows], [('bound', 2), ('bound', 2), ('bound', 3), ('bound', 3)])


if __name__ == '__main__':
    unittest.main()
