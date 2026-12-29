"""Minimap Player guard: the shipped getter (``0x65af20``) under qemu-i386 against a model view, World and player vector,
before the layer and with it.

run (from the repository root):  python3 -m unittest tests.test_alpha4_minimap_player_guard
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import before, imgemu, through                      # noqa: E402
from tools import campaign_minimap_player_guard as L                      # noqa: E402

M = 'campaign_minimap_player_guard'
PLAYERS, STRIDE, ID = 3, L.STRIDE, 7              # element 1 carries the local client's id
LIVE, STALE = 'players+0x15d', 'old+0x15d'
DATA = f'''
.balign 16
view: .zero 0x110
client: .zero 0x140
world: .zero 0x800
 .zero 0x200
old: .zero {STRIDE * 3}
 .zero 0x200
players: .zero {STRIDE * PLAYERS}
 .zero 0x200
returned: .long 0
cached: .long 0
wanted: .long 0, 0
'''
# name: (helper word, cached pointer, vector elements (-1: no World), expected (returned, cached))
CASES = {
    'live cached element kept': (1, 'players+0x2ba', 3, ('players+0x2ba', 'players+0x2ba')),
    'destroyed element re-resolved': (1, STALE, 3, (LIVE, LIVE)),
    'misaligned pointer re-resolved': (1, 'players+0x15e', 3, (LIVE, LIVE)),
    'element past the end re-resolved': (1, 'players+0x15d*3', 3, (LIVE, LIVE)),
    'below the vector re-resolved': (1, 'players-0x15d', 3, (LIVE, LIVE)),
    'shrunk vector without the client answers none': (1, STALE, 1, ('0', '0')),
    'empty World vector answers none': (1, STALE, 0, ('0', '0')),
    'no World at all answers none': (1, STALE, -1, ('0', '0')),
    'empty cache looks up': (1, '0', 3, (LIVE, LIVE)),
    'later helper states guard too': (13, STALE, 3, (LIVE, LIVE)),
    'idle helper keeps stock': (0, STALE, 3, (STALE, STALE)),
    'stock lookup unchanged when idle': (0, '0', 3, (LIVE, LIVE)),
}
VALUE = lambda text: '0' if text == '0' else 'offset ' + text                # noqa: E731


def case(helper, cached, count, expected):
    text = (f' mov dword ptr [{L.HELPER:#x}],{helper}\n mov dword ptr [{L.DROPS:#x}],0\n'
            f' mov dword ptr [view+0xfa],offset client\n mov dword ptr [view+0xfe],{VALUE(cached)}\n'
            f' mov dword ptr [client+0x130],{ID}\n')
    text += ''.join(f' mov dword ptr [players+{STRIDE * i + 0x31:#x}],{ID if i == 1 else 100 + i}\n' for i in range(PLAYERS))
    text += f' mov dword ptr [{L.WORLD:#x}],{"0" if count < 0 else "offset world"}\n'
    if count > 0:
        text += f' mov dword ptr [world+0x733],offset players\n mov dword ptr [world+0x737],offset players+{STRIDE}*{count}\n'
    else:
        text += ' mov dword ptr [world+0x733],0\n mov dword ptr [world+0x737],0\n'
    text += (f' mov dword ptr [wanted],{VALUE(expected[0])}\n mov dword ptr [wanted+4],{VALUE(expected[1])}\n'
             ' mov ebx,0x11111111\n mov esi,0x33333333\n mov edi,0x44444444\n mov ecx,offset view\n'
             f' call {L.SITE:#x}\n mov [returned],eax\n sub ebx,0x11111111\n sub esi,0x33333333\n sub edi,0x44444444\n'
             ' or ebx,esi\n or ebx,edi\n mov [cached],ebx\n jmp {back}\n')
    return text


RECORD = ('mov eax,[returned]', 'mov eax,[wanted]', 'mov eax,[view+0xfe]', 'mov eax,[wanted+4]', 'mov eax,[cached]',
          f'mov eax,[{L.DROPS:#x}]')


class Guard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        def run(raw):
            rows = imgemu.run(raw, [case(*row) for row in CASES.values()], {}, RECORD, data=DATA)
            return {name: (row['exit'], row['values']) for name, row in zip(CASES, rows)}
        cls.before, cls.after = run(before(M)), run(through(M))

    def test_the_stock_getter_returns_the_destroyed_player(self):
        for name, (helper, cached, _, _) in CASES.items():
            exit_, (returned, wanted, stored, wanted_stored, clobbered, _) = self.before[name]
            stale = helper != 0 and cached not in ('0', 'players+0x2ba')
            self.assertEqual((returned, stored) != (wanted, wanted_stored), stale, name)

    def test_the_guard_resolves_the_current_player_only_while_the_helper_is_engaged(self):
        for name, (helper, cached, _, _) in CASES.items():
            exit_, (returned, wanted, stored, wanted_stored, clobbered, drops) = self.after[name]
            self.assertEqual((exit_, returned, stored, clobbered), ('returned', wanted, wanted_stored, 0), name)
            self.assertEqual(drops, int(helper != 0 and cached not in ('0', 'players+0x2ba')), name)


if __name__ == '__main__':
    unittest.main()
