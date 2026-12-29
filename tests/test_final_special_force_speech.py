"""Final campaign content preparation: ``campaign_special_force_speech`` under qemu-i386, and its table against the original special maps.

The page runs as emitted from the stock Force Speech site (``0x684e6e``) to the stock body (``0x684e74``, exit ``body``) or to the page it
stands in front of (the M16-M20 story speech page, exit ``following``).  ``IsBadReadPtr`` is answered "readable".  A missing toolchain fails
the test (never skipped).
"""
import glob
from pathlib import Path
import unittest
import zipfile

from tests.layer_base import before, imgemu
from tools import campaign_force_speech as authored
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_special_force_speech as X
from tools.campaign_session_lifecycle import offset

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / 'game/app/core'
BAD_READ = 0x7fc13c
HELPERS = 'readable_all:\n xor eax,eax\n ret 8\n'
CASE = dict(special=4, letter='Z', unit='Moron Captain', node='Morons C', coop=1, context=4, zero_flag=0, same=1, mp=1, lease=0,
            vtable=X.ACTION_VTABLE)
REGISTERS = [0x11111111, 0x33333333, 0x44444444, 0, 0x55555555]          # EAX ECX EDX EBX EBP as set by the case (EBX = 0 at the site)


def literal(label, value):
    return f'{label}: .byte ' + ','.join(map(str, (value + "\0").encode('utf-16-le'))) + '\n'


def run(image, following, overrides):
    data = 'world: .zero 0x800\nother: .zero 4\n'
    cases = []
    for number, override in enumerate(overrides):
        c = dict(CASE, **override)
        data += (f'.balign 4\naction_{number}: .long {c["vtable"]:#x}\n .zero 7\n .long unit_{number}\n .long node_{number}\n'
                 + literal(f'unit_{number}', c['unit']) + literal(f'node_{number}', c['node']))
        cases.append(f'''
 mov dword ptr [{BAD_READ:#x}],offset readable_all
 mov dword ptr [{X.COOP:#x}],{c['coop']}
 mov dword ptr [{X.CONTEXT:#x}],{c['context']}
 mov dword ptr [{X.AUTHORED:#x}],{(ord(c['letter']) << 8) | c['special']}
 mov dword ptr [{X.LEASE:#x}],{c['lease']}
 mov dword ptr [{X.WORLD:#x}],{'offset world' if c['same'] else 'offset other'}
 mov byte ptr [world+{X.MULTIPLAYER:#x}],{c['mp']}
 mov eax,{0 if c['zero_flag'] else 1}
 test eax,eax
 mov eax,0x11111111
 mov ebx,0
 mov ecx,0x33333333
 mov edx,0x44444444
 mov ebp,0x55555555
 mov esi,offset world
 mov edi,offset action_{number}
 jmp {X.SITE:#x}
''')
    rows = imgemu.run(image, cases, {'body': X.BODY, 'following': following},
                      ('mov eax,[regs]', 'mov eax,[regs+4]', 'mov eax,[regs+8]', 'mov eax,[regs+12]', 'mov eax,[regs+20]',
                       'mov eax,[regs+24]\n sub eax,offset world', 'mov eax,[kept_flags]'),
                      data=data, helpers=HELPERS)
    return [dict(exit=r['exit'], registers=r['values'][:5] == REGISTERS, world=r['values'][5] == 0, zf=bool(r['values'][6] & 0x40),
                 stack=r['stack']) for r in rows]


def originals():
    """Force Speech pairs of every original special map: {code: {(unit, node, modal)}}."""
    found = {}
    for archive in sorted(glob.glob(str(CORE / '*.bos'))):
        with zipfile.ZipFile(archive) as members:
            for name in members.namelist():
                low = name.lower()
                if low.startswith('campaigns/missions/special/mission') and low.endswith('.mis'):
                    events = {(e.unit, e.node, int(e.modal)) for e in authored.authored_events(members.read(name))}
                    if events:
                        found[low.rsplit('mission', 1)[1][:-4].upper()] = events
    return found


class SpecialForceSpeech(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = before('campaign_special_force_speech')
        cls.following = X.verify(cls.base)
        cls.image = X._append(cls.base)

    def test_one_page_one_site_and_a_second_application_is_refused(self):
        self.assertEqual(len(self.image) - len(self.base), hotfix.PAGE)
        with self.assertRaises(ValueError):
            X._append(self.image)
        spans = [(offset(self.base, a, n), n) for a, n in ((X.SITE, 6), *X.HOOK_SPANS)]
        changed = [i for i in range(0x1000, len(self.base)) if self.base[i] != self.image[i]]
        self.assertTrue(changed)
        self.assertEqual([i for i in changed if not any(a <= i < a + n for a, n in spans)], [])
        self.assertEqual(hotfix.jump_target(self.image, X.SITE), hotfix.next_page_address(self.base))
        # The body's own node dispatch (kind test at 0x684f1b) is the stock one: a conversation node is never redirected.
        at = offset(self.base, 0x684f1b, 5)
        self.assertEqual(self.image[at:at + 5], bytes.fromhex('803e01753b'))

    def test_every_listed_pair_reaches_the_stock_body_with_everything_as_found(self):
        pairs = [(number, unit, node) for number, rows in X.EVENTS.items() for unit, node in rows]
        for (number, unit, node), row in zip(pairs, run(self.image, self.following, [dict(special=n, unit=u, node=d) for n, u, d in pairs])):
            with self.subTest(special=number, node=node, unit=unit):
                self.assertEqual((row['exit'], row['registers'], row['world'], row['zf'], row['stack']), ('body', True, True, False, 0))

    def test_everything_else_continues_at_the_story_page_untouched(self):
        refused = {
            'another special': dict(special=7), 'the pair of another special': dict(special=5), 'Z18 is not listed': dict(special=18, unit='Komodo Man',
            node="Komodo Man's Speech"), 'a merchant encounter': dict(letter='T', special=4), 'no special': dict(letter='\0', special=0),
            'story context': dict(context=3), 'Bunker context': dict(context=1), 'not co-op': dict(coop=0), 'PvP word': dict(coop=2),
            'single player': dict(zero_flag=1), 'competitive world flag': dict(mp=0), 'another World': dict(same=0), 'lease busy': dict(lease=3),
            'another action class': dict(vtable=0x82b700), 'longer node': dict(node='Morons CC'), 'shorter node': dict(node='Morons'),
            'another unit': dict(unit='Female Moron'), 'node case': dict(node='morons c'),
            'the Z03 conversation node is not listed': dict(special=3, unit='Janet Badall', node="Janet Frees DC's"),
        }
        for (name, case), row in zip(refused.items(), run(self.image, self.following, list(refused.values()))):
            with self.subTest(name):
                self.assertEqual((row['exit'], row['registers'], row['world'], row['stack']), ('following', True, True, 0))
                self.assertEqual(row['zf'], name == 'single player')

    def test_before_this_layer_the_listed_pairs_were_skipped(self):
        """The story chain the layer stands in front of returns every listed pair to the stock multiplayer return."""
        pairs = [dict(special=n, unit=u, node=d) for n, rows in X.EVENTS.items() for u, d in rows]
        rows = imgemu.run(self.base, [c for c in run_cases_text(pairs)], {'body': X.BODY, 'skip': 0xd005e4}, data=data_text(pairs),
                          helpers=HELPERS)
        self.assertEqual({row['exit'] for row in rows}, {'skip'})

    @unittest.skipUnless(CORE.is_dir(), 'original game files required')
    def test_the_table_is_exactly_the_floating_lines_of_the_original_special_maps(self):
        found = originals()
        self.assertEqual(set(found), {'Z03', 'Z04', 'Z05', 'Z06', 'Z18'})
        table = {f'Z{n:02d}': {(u, d) for u, d in rows} for n, rows in X.EVENTS.items()}
        floating = {code: {(u, d) for u, d, m in events if m == 0} for code, events in found.items()}
        self.assertEqual(table, {code: pairs for code, pairs in floating.items() if pairs})
        # The forced conversation nodes (single player: a blocking conversation) are not listed (Sol High review 1).
        self.assertEqual({code: {(u, d) for u, d, m in events if m == 1} for code, events in found.items() if code in ('Z03', 'Z18')},
                         {'Z03': {('Janet Badall', "Janet Frees DC's")}, 'Z18': {('Komodo Man', "Komodo Man's Speech")}})
        self.assertEqual({code: {m for _, _, m in events} for code, events in found.items()},
                         {'Z03': {1}, 'Z04': {0}, 'Z05': {0}, 'Z06': {0}, 'Z18': {1}})


def data_text(pairs):
    text = 'world: .zero 0x800\n'
    for number, c in enumerate(pairs):
        text += (f'.balign 4\naction_{number}: .long {X.ACTION_VTABLE:#x}\n .zero 7\n .long unit_{number}\n .long node_{number}\n'
                 + literal(f'unit_{number}', c['unit']) + literal(f'node_{number}', c['node']))
    return text


def run_cases_text(pairs):
    for number, c in enumerate(pairs):
        yield f''' mov dword ptr [{BAD_READ:#x}],offset readable_all
 mov dword ptr [{X.COOP:#x}],1
 mov dword ptr [{X.CONTEXT:#x}],4
 mov dword ptr [{X.AUTHORED:#x}],{0x5a00 | c['special']}
 mov dword ptr [{X.LEASE:#x}],0
 mov dword ptr [{X.WORLD:#x}],offset world
 mov byte ptr [world+{X.MULTIPLAYER:#x}],1
 mov esi,offset world
 mov edi,offset action_{number}
 mov eax,1
 test eax,eax
 jmp {X.SITE:#x}
'''


if __name__ == '__main__':
    unittest.main()
