"""The later stories' authored forced speech: the shipped bytes under qemu-i386, and the table against the original maps.

Integrated review 2026-12-01, finding 2: every later-story pair matched neither accepted catalogue, so the stock
multiplayer return skipped the line while the trigger's other actions ran.

run (from the repository root):  python3 -m unittest tests.test_alpha4_story_force_speech
"""
import glob
from pathlib import Path
import sys
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests.layer_base import before, imgemu, through                      # noqa: E402
from tools import campaign_force_speech as authored                       # noqa: E402
from tools import campaign_story_force_speech as layer                    # noqa: E402

CORE = ROOT / 'game/app/core'
TRUE, FALSE = b'\xb8\x01\x00\x00\x00\xc3', b'\x31\xc0\xc3'       # mov eax,1 ; ret   /   xor eax,eax ; ret
BAD_READ = 0x7fc13c                                     # the accepted comparison asks IsBadReadPtr: everything readable
HELPERS = 'readable_all:\n xor eax,eax\n ret 8\n'
CASE = dict(story=4, unit='Car giving guy', node='nPilot_MainDialogue', context=3, zero_flag=0, same=1, mp=1, lease=0,
            window=0, vtable=layer.ACTION_VTABLE, in_world=True, members=True)


def original(number):
    path = CORE / f'campaigns/missions/core/mission{number:02d}.mis'
    if path.is_file():
        return path.read_bytes()
    for archive in sorted(glob.glob(str(CORE / '*.bos'))):
        with zipfile.ZipFile(archive) as members:
            for name in members.namelist():
                if name.lower() == f'campaigns/missions/core/mission{number:02d}.mis':
                    return members.read(name)
    return None


def literal(label, value):
    return f'{label}: .byte ' + ','.join(map(str, (value + "\0").encode('utf-16-le'))) + '\n'


def run(image, overrides, patches=()):
    """One emulated ``ActionForceSpeech`` entry per override; returns (exit, lease word, lease World ok, registers ok)."""
    data = 'world: .zero 0x800\ngame: .zero 0x200\nother: .zero 4\n'
    cases = []
    for number, override in enumerate(overrides):
        c = dict(CASE, **override)
        data += (f'.balign 4\naction_{number}: .long {c["vtable"]:#x}\n .zero 7\n .long unit_{number}\n .long node_{number}\n'
                 + literal(f'unit_{number}', c['unit']) + literal(f'node_{number}', c['node']))
        cases.append(f'''
 mov dword ptr [{BAD_READ:#x}],offset readable_all
 mov dword ptr [{layer.CONTEXT:#x}],{c['context']}
 mov dword ptr [{layer.STORY:#x}],{c['story']}
 mov dword ptr [{layer.LEASE:#x}],{c['lease']}
 mov dword ptr [{layer.LEASE + 4:#x}],0
 mov dword ptr [{layer.WORLD:#x}],{'offset world' if c['same'] else 'offset other'}
 mov byte ptr [world+{layer.MULTIPLAYER:#x}],{c['mp']}
 mov dword ptr [{layer.GAME:#x}],offset game
 mov dword ptr [game+{layer.WINDOW:#x}],{c['window']}
 mov eax,{0 if c['zero_flag'] else 1}
 test eax,eax
 mov eax,0x11111111
 mov ebx,0x22222222
 mov ecx,0x33333333
 mov edx,0x44444444
 mov ebp,0x55555555
 mov esi,offset world
 mov edi,offset action_{number}
 jmp {layer.SITE:#x}
''')
    results, outcome = [], []
    for number, (case, override) in enumerate(zip(cases, overrides)):
        c = dict(CASE, **override)
        stubs = [(layer.READABLE, TRUE), (layer.IN_WORLD, TRUE if c['in_world'] else FALSE),
                 (layer.MEMBERS, TRUE if c['members'] else FALSE), *patches]
        outcome.append((case, tuple(stubs)))
    # one harness run per distinct stub set
    for stubs in dict.fromkeys(s for _, s in outcome):
        chosen = [i for i, (_, s) in enumerate(outcome) if s == stubs]
        rows = imgemu.run(image, [outcome[i][0] for i in chosen], {'body': layer.BODY, 'previous': layer.PREVIOUS},
                          (f'mov eax,[{layer.LEASE:#x}]', f'mov eax,[{layer.LEASE + 4:#x}]\n sub eax,offset world',
                           'mov eax,[regs]', 'mov eax,[regs+4]', 'mov eax,[regs+8]', 'mov eax,[regs+12]',
                           'mov eax,[regs+20]', 'mov eax,[regs+24]\n sub eax,offset world',
                           f'mov eax,[{layer.LEASE + 12:#x}]\n sub eax,[regs+16]'),
                          data=data, helpers=HELPERS, patches=stubs)
        for i, row in zip(chosen, rows):
            v = row['values']
            results.append((i, dict(exit=row['exit'], lease=v[0], lease_world=v[1], frame=v[8],
                                    registers=v[2:8] == [0x11111111, 0x33333333, 0x44444444, 0x22222222, 0x55555555, 0])))
    return [r for _, r in sorted(results, key=lambda item: item[0])]


class StoryForceSpeech(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = through('campaign_story_force_speech')

    def test_every_authored_pair_reaches_the_stock_body_with_the_modal_lease_only_when_modal(self):
        pairs = [(story, unit, node, modal) for story, rows in layer.EVENTS.items() for unit, node, modal in rows]
        got = run(self.image, [dict(story=s, unit=u, node=n) for s, u, n, _ in pairs])
        for (story, unit, node, modal), row in zip(pairs, got):
            with self.subTest(story=story, node=node):
                self.assertEqual(row['exit'], 'body')
                self.assertTrue(row['registers'])
                self.assertEqual(row['lease'], layer.SHARED if modal else 0)
                if modal:
                    self.assertEqual((row['lease_world'], row['frame']), (0, 52))   # the caller frame the release test matches

    def test_everything_else_continues_at_the_accepted_handler_untouched(self):
        refused = {
            'another story': dict(story=6), 'no later story': dict(story=0), 'unsupported story': dict(story=8),
            'Bunker context': dict(context=1), 'Freeport context': dict(context=2), 'encounter context': dict(context=4),
            'single player': dict(zero_flag=1), 'competitive world flag': dict(mp=0), 'another World': dict(same=0),
            'lease busy': dict(lease=3), 'window open': dict(window=0x1234), 'another action class': dict(vtable=0x82b700),
            'story World check': dict(in_world=False), 'membership check': dict(members=False),
            'longer node': dict(node='nPilot_MainDialogueX'), 'shorter node': dict(node='nPilot_Main'),
            'another unit': dict(unit='Phillip'),
        }
        for (name, case), row in zip(refused.items(), run(self.image, list(refused.values()))):
            with self.subTest(name):
                self.assertEqual(row['exit'], 'previous')
                self.assertTrue(row['registers'])
                self.assertEqual(row['lease'], case.get('lease', 0))

    def test_a_floating_line_needs_no_free_window(self):
        row, = run(self.image, [dict(unit='mystery bandit', node='nKeyBanditOffer', window=0x1234)])
        self.assertEqual((row['exit'], row['lease']), ('body', 0))

    def test_the_candidate_before_this_layer_skipped_them(self):
        # the accepted handler is entered directly: its catalogue holds no later story pair
        old = before('campaign_story_force_speech')
        pairs = [(story, unit, node) for story, rows in layer.EVENTS.items() for unit, node, _ in rows]
        cases = []
        data = 'world: .zero 0x800\n'
        for number, (story, unit, node) in enumerate(pairs):
            data += (f'.balign 4\naction_{number}: .long {layer.ACTION_VTABLE:#x}\n .zero 7\n .long unit_{number}\n'
                     f' .long node_{number}\n' + literal(f'unit_{number}', unit) + literal(f'node_{number}', node))
            cases.append(f''' mov dword ptr [{BAD_READ:#x}],offset readable_all
 mov dword ptr [{layer.CONTEXT:#x}],3
 mov dword ptr [{layer.LEASE:#x}],0
 mov dword ptr [{layer.WORLD:#x}],offset world
 mov byte ptr [world+{layer.MULTIPLAYER:#x}],1
 mov esi,offset world
 mov edi,offset action_{number}
 mov eax,1
 test eax,eax
 jmp {layer.SITE:#x}
''')
        rows = imgemu.run(old, cases, {'body': layer.BODY, 'skip': 0xd005e4}, data=data, helpers=HELPERS,
                          patches=[(layer.READABLE, TRUE), (layer.IN_WORLD, TRUE), (layer.MEMBERS, TRUE)])
        self.assertEqual({row['exit'] for row in rows}, {'skip'})

    @unittest.skipUnless(CORE.is_dir(), 'original game files required')
    def test_the_table_is_exactly_the_original_missions(self):
        for number in (4, 5, 6, 7, 9, 10):
            raw = original(number)
            self.assertIsNotNone(raw, number)
            found = {(e.unit, e.node, int(e.modal)) for e in authored.authored_events(raw)}
            self.assertEqual(found, set(layer.EVENTS.get(number, ())), number)

    def test_a_second_application_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'accepted Force Speech route'):
            layer.plan(self.image)


if __name__ == '__main__':
    unittest.main()
