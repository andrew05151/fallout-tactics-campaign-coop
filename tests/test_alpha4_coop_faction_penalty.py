"""``campaign_coop_faction_penalty``: the relation penalty entry, run as shipped bytes under qemu-i386 on the composed product image.
The routine's body after the stolen prologue is replaced by a recorder (it needs a live World); the World is a fake with player
records.  Native evidence: ``poc/alpha4/ALPHA4_HOTFIX2_REPORT.md`` (Rock Falls brahmin, both teams).
"""
import struct
import unittest

from tests.layer_base import accepted_layers
from tests.layer_base import before, imgemu, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_coop_faction_penalty as L
from tools.campaign_session_lifecycle import offset

SLOT = 0xd1ff08                                    # scratch word used only by the harness copy
PATCHES = [(L.RESUME, b'\xff\x25' + struct.pack('<I', SLOT))]
RET = 0xd1ff0c                                     # exit marker: the penalty's own return address
DATA = '''
world: .zero 0x800
players: .zero 0x3600
calls: .long 0
log: .zero 64
'''
HELPERS = '''
body:
 mov eax,[calls]
 shl eax,4
 mov edx,[esp+16]
 mov [log+eax],edx
 mov edx,[esp+20]
 mov [log+eax+4],edx
 mov edx,[esp+24]
 mov [log+eax+8],edx
 sub ecx,offset world
 sub esi,offset world
 or ecx,esi
 mov [log+eax+12],ecx
 inc dword ptr [calls]
 pop edi
 pop esi
 pop ebx
 mov ecx,0
 mov edx,0
 ret 12
'''


def case(a, b, amount=4, *, coop=1, host_team=1, guest_team=8, host_kind=2, guest_kind=2, records=39, ai_team=3):
    words = [(hex(L.COOP), coop), (hex(SLOT), 'offset body'), ('world+0x733', 'offset players'),
             ('world+0x737', f'offset players+{records * L.RECORD}'),
             (f'players+{L.RECORD + L.TEAM}', host_team), (f'players+{38 * L.RECORD + L.TEAM}', guest_team),
             (f'players+{L.RECORD + L.KIND}', host_kind), (f'players+{38 * L.RECORD + L.KIND}', guest_kind),
             (f'players+{22 * L.RECORD + L.TEAM}', ai_team)]
    text = ''.join(f' mov dword ptr [{x}],{y}\n' for x, y in words)
    return (text + ' mov ecx,offset world\n mov ebx,0x33333333\n mov ebp,0x55555555\n mov esi,0x6666\n mov edi,0x7777\n'
            f' push {amount}\n push {b}\n push {a}\n push {hex(RET)}\n jmp {hex(L.SITE)}\n')


RECORD = (' mov eax,[calls]',) + tuple(f' mov eax,[log+{i * 4}]' for i in range(8)) + (
    ' mov eax,[regs+12]', ' mov eax,[regs+20]', ' mov eax,[regs+24]', ' mov eax,[regs+28]')


class FactionPenalty(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = through('campaign_coop_faction_penalty')
        cls.stock = before('campaign_coop_faction_penalty')

    def calls(self, a, b, amount=4, **form):
        row, = imgemu.run(self.image, [case(a, b, amount, **form)], {'returned': RET}, RECORD, data=DATA, helpers=HELPERS, patches=PATCHES)
        self.assertEqual((row['exit'], row['stack']), ('returned', 0), 'the routine returns with its three arguments removed')
        values = row['values']
        self.assertEqual(values[9:], [0x33333333, 0x55555555, 0x6666, 0x7777])
        log = [tuple(values[1 + 4 * i:5 + 4 * i]) for i in range(values[0])]
        self.assertTrue(all(r[3] == 0 for r in log), 'every call runs on the same World')
        return [r[:3] for r in log]

    def test_the_layer_changes_the_prologue_and_appends_one_page(self):
        old, new = self.stock, self.image
        self.assertEqual(len(new), len(old) + 4096)
        at = offset(old, L.SITE, len(L.OLD))
        differing = [i for i in range(0x1000, len(old)) if new[i] != old[i]]
        self.assertTrue(set(differing) <= set(range(at, at + len(L.OLD))))
        self.assertIs(accepted_layers()[-20], L)

    def test_either_coop_seat_on_either_side_also_applies_to_the_partner(self):
        self.assertEqual(self.calls(38, 22), [(1, 22, 4), (38, 22, 4)])
        self.assertEqual(self.calls(1, 22, 5), [(38, 22, 5), (1, 22, 5)])
        self.assertEqual(self.calls(22, 38, 1), [(22, 1, 1), (22, 38, 1)])
        self.assertEqual(self.calls(22, 1, 2), [(22, 38, 2), (22, 1, 2)])

    def test_nothing_changes_between_the_two_coop_teams(self):
        """Single player has one squad team: a friendly AI on the Host's team hit by the Guest must not split the two squads."""
        for name, (a, b, form) in {
                'Guest hits an AI on the Host team': (38, 22, dict(ai_team=1)), 'the reverse order': (22, 38, dict(ai_team=1)),
                'Host hits an AI on the Guest team': (1, 22, dict(ai_team=8)), 'the two co-op seats': (38, 1, {}), 'the same seat': (1, 1, {}),
                'Host hits an AI on its own team (no mirrored cross-team call)': (1, 22, dict(ai_team=1)),
                'Guest hits an AI on its own team': (38, 22, dict(ai_team=8))}.items():
            with self.subTest(name=name):
                self.assertEqual(self.calls(a, b, **form), [])

    def test_everything_else_runs_once_with_the_original_arguments(self):
        for name, (a, b, form) in {
                'AI against AI': (5, 22, {}),
                'single player': (38, 22, dict(coop=0)), 'shared team': (38, 22, dict(guest_team=1)),
                'no human Host seat': (38, 22, dict(host_kind=1)), 'no human Guest seat': (1, 22, dict(guest_kind=1)),
                'short player table': (1, 22, dict(records=38))}.items():
            with self.subTest(name=name):
                self.assertEqual(self.calls(a, b, **form), [(a, b, 4)])


if __name__ == '__main__':
    unittest.main()
