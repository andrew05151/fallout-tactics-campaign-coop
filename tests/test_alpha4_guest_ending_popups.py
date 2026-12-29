"""A window after the Guest's debrief is closed for the Guest: the shipped bytes under qemu-i386.

Native finding (Wine pair, 2026-11-30 and 2026-12-01, Mission 2 ending): the Guest closed its debrief, an objective
"Success" window followed, the Guest's scripts stopped behind it and the Host left for the world map without the Guest.

run (from the repository root):  python3 -m unittest tests.test_alpha4_guest_ending_popups
"""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import before, imgemu, through                      # noqa: E402
from tools import campaign_guest_ending_popups as layer                   # noqa: E402
from tools import campaign_hotfix_layer as hotfix                         # noqa: E402

DEBRIEF, SUCCESS = 0x2000, 0x3000
# One World update of the Guest after its debrief opened; E+8 = 0 while the debrief has not been seen closed.
BASE = dict(world=1, same=1, coop=1, role=2, mp=1, j=0, popup=SUCCESS, closed=100, tick=110)
DONE_STUB = b'\xff\x05' + struct.pack('<I', 0x3800100) + b'\x89\x0d' + struct.pack('<I', 0x3800104) + b'\xc2\x04\x00'


class GuestEndingPopups(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = through('campaign_guest_ending_popups')
        cls.old = before('campaign_guest_ending_popups')
        cls.next = [hotfix.jump_target(cls.old, site) for site in (layer.OPENED, layer.UPDATE, layer.RESET)]
        assert cls.next == [layer.PREVIOUS[s] for s in (layer.OPENED, layer.UPDATE, layer.RESET)]

    def updates(self, overrides):
        """Per case: (Done calls, closed window, E world kept, E+8, registers and stack intact)."""
        cases = []
        for override in overrides:
            c = dict(BASE, **override)
            cases.append(f'''
 mov dword ptr [calls],0
 mov dword ptr [closed_window],0
 mov dword ptr [{layer.E:#x}],{'offset world' if c['world'] else 0}
 mov dword ptr [{layer.E + 4:#x}],{DEBRIEF}
 mov dword ptr [{layer.E + 8:#x}],{c['closed']}
 mov dword ptr [{layer.COOP:#x}],{c['coop']}
 mov dword ptr [{layer.J:#x}],{c['j']}
 mov dword ptr [{layer.J + 4:#x}],{c['role']}
 mov dword ptr [{layer.WORLD:#x}],{'offset world' if c['same'] else 'offset other'}
 mov byte ptr [world+{layer.MULTIPLAYER:#x}],{c['mp']}
 mov dword ptr [world+{layer.TICK:#x}],{c['tick']}
 mov dword ptr [{layer.POPUP:#x}],{c['popup']}
 mov eax,0x11111111
 mov ebx,0x22222222
 mov ecx,0x33333333
 mov edx,0x44444444
 mov ebp,0x55555555
 mov esi,offset world
 mov edi,0x66666666
 jmp {layer.UPDATE:#x}
''')
        # the call counter and the closed window live at the addresses the stub writes
        data = 'world: .zero 0x800\nother: .zero 4\n'
        cases = [c.replace('[calls]', '[0x3800100]').replace('[closed_window]', '[0x3800104]') for c in cases]
        record = ['mov eax,[0x3800100]', 'mov eax,[0x3800104]', f'mov eax,[{layer.E:#x}]\n sub eax,offset world',
                  f'mov eax,[{layer.E + 8:#x}]',
                  *(f'mov eax,[regs+{4 * i}]' for i in (0, 1, 2, 3, 5, 7))]
        rows = imgemu.run(self.image, cases, {'next': self.next[1]}, record, data=data,
                          patches=[(layer.DONE, DONE_STUB)])
        out = []
        for row in rows:
            v = row['values']
            intact = v[4:] == [0x11111111, 0x33333333, 0x44444444, 0x22222222, 0x55555555, 0x66666666] and row['stack'] == 0
            out.append((v[0], v[1], v[2] == 0, v[3], intact, row['exit']))
        return out

    def test_a_later_window_is_closed_once_the_debrief_has_closed(self):
        close = {
            'success window after the debrief': {},
            'window follows within the same update': dict(closed=0, popup=SUCCESS),
            'later window reuses the debrief address': dict(popup=DEBRIEF),
            'at the limit': dict(tick=99 + layer.LIMIT),
        }
        for (name, case), got in zip(close.items(), self.updates(close.values())):
            with self.subTest(name):
                self.assertEqual(got[:2], (1, case.get('popup', SUCCESS)))
                self.assertTrue(got[2], 'the mark stays')
                self.assertTrue(got[4])
                self.assertEqual(got[5], 'next')

    def test_everything_else_is_left_open(self):
        keep = {
            'the debrief itself': dict(closed=0, popup=DEBRIEF),
            'no window': dict(popup=0),
            'no debrief seen': dict(world=0),
            'another World': dict(same=0),
            'Host': dict(role=1),
            'original multiplayer': dict(coop=0),
            'single player': dict(mp=0),
            'transition running': dict(j=3),
            'transition ending': dict(j=10),
            'past the limit': dict(tick=100 + layer.LIMIT),
        }
        for (name, _), got in zip(keep.items(), self.updates(keep.values())):
            with self.subTest(name):
                self.assertEqual(got[0], 0)
                self.assertTrue(got[4])
                self.assertEqual(got[5], 'next')

    def test_the_closed_debrief_is_remembered_and_the_mark_is_dropped(self):
        cases = [dict(closed=0, popup=0, tick=250), dict(closed=0, popup=0, tick=0), dict(closed=0, popup=DEBRIEF),
                 dict(j=5), dict(tick=100 + layer.LIMIT), dict(j=11)]
        got = self.updates(cases)
        self.assertEqual([(g[2], g[3]) for g in got[:3]], [(True, 251), (True, 1), (True, 0)])
        self.assertEqual([(g[2], g[3]) for g in got[3:5]], [(False, 0), (False, 0)])      # world word cleared
        self.assertEqual((got[5][0], got[5][2]), (1, True))                             # J 11 is not a transition

    def test_the_debrief_marks_only_the_guest_of_a_co_op_world(self):
        rows = []
        for coop, role, mp in ((1, 2, 1), (1, 1, 1), (0, 2, 1), (1, 2, 0)):
            rows.append(f''' mov dword ptr [{layer.E:#x}],0
 mov dword ptr [{layer.E + 8:#x}],77
 mov dword ptr [{layer.COOP:#x}],{coop}
 mov dword ptr [{layer.J + 4:#x}],{role}
 mov dword ptr [{layer.WORLD:#x}],offset world
 mov byte ptr [world+{layer.MULTIPLAYER:#x}],{mp}
 mov dword ptr [{layer.POPUP:#x}],{DEBRIEF}
 mov eax,0x11111111
 jmp {layer.OPENED:#x}
''')
        got = imgemu.run(self.image, rows, {'next': self.next[0]},
                         [f'mov eax,[{layer.E:#x}]', f'mov eax,[{layer.E + 4:#x}]', f'mov eax,[{layer.E + 8:#x}]',
                          'mov eax,[regs]'], data='world: .zero 0x800\n')
        self.assertEqual([r['exit'] for r in got], ['next'] * 4)
        self.assertEqual([r['values'][1:] for r in got[:1]], [[DEBRIEF, 0, 0x11111111]])
        self.assertNotEqual(got[0]['values'][0], 0)
        for row in got[1:]:
            self.assertEqual((row['values'][0], row['values'][3]), (0, 0x11111111))

    def test_the_session_reset_clears_the_mark(self):
        row, = imgemu.run(self.image, [f''' mov dword ptr [{layer.E:#x}],5
 mov dword ptr [{layer.E + 4:#x}],6
 mov dword ptr [{layer.E + 8:#x}],7
 call {layer.RESET:#x}
'''], {'next': self.next[2]},
                          [f'mov eax,[{layer.E:#x}]', f'mov eax,[{layer.E + 4:#x}]', f'mov eax,[{layer.E + 8:#x}]'])
        self.assertEqual((row['exit'], row['values']), ('next', [0, 0, 0]))

    def test_a_second_application_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'earlier route'):
            layer.plan(self.image)


if __name__ == '__main__':
    unittest.main()
