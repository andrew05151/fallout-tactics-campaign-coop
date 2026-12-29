"""Release V1 ``campaign_first_tick_records``: used soldier records are not built again on the first tick (whole image, qemu).

The original first-tick loop of the World update runs for all 39 players with the image's own guards and roster checks.  Stand-ins: the
original record builder ``0x4e22d0`` (counts its calls), the test after it (``0x4f8cf0``, says no) and ``IsBadReadPtr``.
"""
import struct
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_first_tick_records as layer
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_first_tick_records')
LOOP, DONE, BUILDER, OTHER = 0x4fca46, 0x4fcaae, 0x4e22d0, 0x4f8cf0
FAKE = 0xd2e000                                  # harness scratch: +0 builder calls, +4 and +8 the stand-ins
PATCHES = ((BUILDER, b'\xff\x25' + struct.pack('<I', FAKE + 4)), (OTHER, b'\xff\x25' + struct.pack('<I', FAKE + 8)))
HELPERS = f'''builder:
 inc dword ptr [{FAKE:#x}]
 ret
other:
 xor eax,eax
 ret
readable:
 xor eax,eax
 ret 8
'''
# context: initializer record, admission record
WORLDS = {1: (0xd08000, 0xa1fd80), 2: (0x15b8000, 0xb1fd80), 3: (0xc46000, 0xc1fd80), 4: (0xc46000, 0xc1fd80)}
SQUAD = [(1, 143), (1, 178), (1, 209), (38, 231), (38, 272), (38, 291)]           # (player, entity slot), three soldiers each
NPCS = [(2, 70), (2, 76), (17, 85)]
PLAYERS = 39
DATA = ('world: .zero 0x1000\nplayers: .zero 39*349\nnodes: .zero 39*64\nrecords: .zero 39*8*123\nregistry: .zero 1024*8\n'
        'actors: .zero 9*0x1100\ngamemain: .zero 0x200\nclient: .zero 0x400\nmanager: .zero 0x100\nqueue: .zero 64\n')


def case(context, *, queues=(), records=0, counter=1, stage=0, capacity=None):
    """A World whose records are in place.  ``queues``: {(player, ordinal): changes}; ``records``: records beyond the soldiers' of Player 1."""
    init, admission = WORLDS[context]
    out = [f'mov dword ptr [{at:#x}],{value}' for at, value in (
        (FAKE, 0), (FAKE + 4, 'offset builder'), (FAKE + 8, 'offset other'), (0x7fc13c, 'offset readable'),
        (0x948000, 1), (0xd02000, context), (0x8bc564, 'offset world'), (0x8bc384, 'offset gamemain'), (0x8bdd2c, 'offset manager'),
        (init, 3), (init + 4, 'offset world'), (init + 16, 1), (init + 48, 0),
        (admission, 3), (admission + 16, 'offset world'), (admission + 20, 'offset client'), (admission + 164, 3),
        (0xd1b03c, 'offset world'), (0xd1b0a8, len(SQUAD)), (0x15a4a80, 0), (0x15a4a84, 0), (0x15a4a88, 0), (layer.STAGE, stage))]
    out += ['mov dword ptr [world+0x733],offset players', f'mov dword ptr [world+0x737],offset players+{PLAYERS * 349}',
            'mov dword ptr [world+0x743],offset registry', 'mov dword ptr [world+0x747],offset registry+1024*8',
            'mov byte ptr [world+0x7c9],1', f'mov dword ptr [world+0x2eb],{counter}']
    for n, (player, slot) in enumerate(SQUAD):
        out += [f'mov dword ptr [{0xd1b0b0 + 12 * n:#x}],{slot << 16}', f'mov dword ptr [{0xd1b0b4 + 12 * n:#x}],{player}']
    everyone = SQUAD + NPCS
    for player in range(PLAYERS):
        rows = [(n, slot) for n, (owner, slot) in enumerate(everyone) if owner == player]
        at, head, first = f'players+{player * 349}', f'nodes+{player * 64}', f'records+{player * 8 * 123}'
        human = int(player in (1, 38))
        size = 123 * (len(rows) + (records if player == 1 else 0))
        out += [f'mov dword ptr [{at}],0x80942c', f'mov dword ptr [{at}+0x3b],{player}', f'mov dword ptr [{at}+0x159],{1 + human}',
                f'mov byte ptr [{at}+4],{human}', f'mov byte ptr [{at}+0x12c],{human}', f'mov dword ptr [{at}+0x4b],offset {head}',
                f'mov dword ptr [{at}+0x4f],{len(rows)}', f'mov dword ptr [{head}],offset {head}+{12 if rows else 0}',
                f'mov dword ptr [{head}+4],offset {head}+{12 * len(rows)}', f'mov dword ptr [{at}+0x14d],offset {first}',
                f'mov dword ptr [{at}+0x151],offset {first}+{size}', f'mov dword ptr [{at}+0x155],offset {first}+{size}']
        for ordinal, (n, slot) in enumerate(rows):
            node, actor, record = f'{head}+{12 * (ordinal + 1)}', f'actors+{n * 0x1100}', f'{first}+{123 * ordinal}'
            after = 0 if ordinal + 1 == len(rows) else 12 * (ordinal + 2)
            out += [f'mov dword ptr [{node}],offset {head}+{after}', f'mov dword ptr [{node}+4],offset {head}+{12 * ordinal}',
                    f'mov dword ptr [{node}+8],{slot << 16}', f'mov dword ptr [registry+{slot * 8}],offset {actor}',
                    f'mov dword ptr [{actor}],0x80c1d0', f'mov dword ptr [{actor}+0x146],{slot << 16}',
                    f'mov dword ptr [{actor}+0x163],{player}', f'mov dword ptr [{actor}+0x281],30', f'mov dword ptr [{actor}+0xff9],{ordinal}']
            changes = dict(queues).get((player, ordinal))
            if changes is not None:
                room = changes if capacity is None else capacity
                out += [f'mov dword ptr [{record}+0x6c],offset queue+16', f'mov dword ptr [{record}+0x70],offset queue+{16 + 4 * changes}',
                        f'mov dword ptr [{record}+0x74],offset queue+{16 + 4 * room}']
    out += ['mov esi,offset world', f'jmp {LOOP:#x}']
    return ''.join(f' {line}\n' for line in out)


def builds(raw, *args, **keywords):
    """How often the original builder ran in the first-tick loop, and the guard's own count of skipped players."""
    record = [f' mov eax,[{at:#x}]' for at in (FAKE, 0x15a4a84)]
    row = imgemu.run(raw, [case(*args, **keywords)], {'done': DONE}, record, data=DATA, helpers=HELPERS, patches=PATCHES)[0]
    assert row['exit'] == 'done', row
    return tuple(row['values'])


EVERY_SOLDIER = {(player, ordinal): 1 for player in (1, 38) for ordinal in range(3)}      # as in Springfield


class Structure(unittest.TestCase):
    def test_changes_three_tests_and_appends_one_page(self):
        spans = {offset(BEFORE, site, size) + k for site, size in layer.HOOK_SPANS for k in range(size)}
        changed = {i for i in range(0x1000, len(BEFORE)) if AFTER[i] != BEFORE[i]}
        self.assertTrue(changed and changed <= spans, sorted(changed - spans)[:8])
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)
        with self.assertRaises(ValueError):
            layer._append(AFTER)


class FirstTick(unittest.TestCase):
    def test_unused_records_are_kept_as_before(self):
        for context in WORLDS:
            for name, raw in (('before', BEFORE), ('after', AFTER)):
                with self.subTest(context=context, image=name):
                    self.assertEqual(builds(raw, context), (0, PLAYERS))

    def test_used_records_were_built_twice_and_are_kept_now(self):
        for context in WORLDS:
            for name, queues, capacity in (('every soldier', EVERY_SOLDIER, None), ('one soldier', {(38, 2): 3}, 4),
                                           ('an NPC', {(17, 0): 1}, None), ('emptied again', {(1, 1): 0}, 2)):
                with self.subTest(context=context, queues=name):
                    self.assertEqual(builds(BEFORE, context, queues=queues, capacity=capacity), (PLAYERS, 0))
                    self.assertEqual(builds(AFTER, context, queues=queues, capacity=capacity), (0, PLAYERS))

    def test_missing_extra_or_broken_records_are_still_refused(self):
        for context in WORLDS:
            for name, keywords in (('missing', dict(records=-1)), ('extra', dict(records=3)), ('extra and used', dict(records=3, queues=EVERY_SOLDIER)),
                                   ('end before begin', dict(queues={(1, 0): -1}, capacity=0)), ('end after capacity', dict(queues={(1, 0): 2}, capacity=1))):
                with self.subTest(context=context, records=name):
                    self.assertEqual(builds(AFTER, context, **keywords), (PLAYERS, 0))


class CheckAfterOurOwnBuild(unittest.TestCase):
    """The same check follows the build at counter 0: there a used queue is still wrong."""
    CHECKS = {1: 0x155e1ea, 2: 0x15b71ea, 3: 0x15d31ea}

    def answer(self, context, **keywords):
        text = case(context, counter=0, **keywords).replace(f' jmp {LOOP:#x}\n', f' call {self.CHECKS[context]:#x}\n mov [regs],eax\n jmp {{back}}\n')
        return imgemu.run(AFTER, [text], {}, [' mov eax,[regs]'], data=DATA, helpers=HELPERS, patches=PATCHES)[0]['values'][0]

    def test_it_still_wants_empty_queues(self):
        for context in self.CHECKS:
            for stage in (0, 1, 2):              # 1: left over from an earlier refusal
                with self.subTest(context=context, stage=stage):
                    self.assertEqual(self.answer(context, stage=stage), 1)
                    self.assertEqual(self.answer(context, stage=stage, queues=EVERY_SOLDIER), 0)


if __name__ == '__main__':
    unittest.main()
