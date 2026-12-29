"""Layer campaign_curtain_guest_destination: the Guest's provisional curtain background follows the location the party stands on
(the selection call of the real shipped bytes under qemu-i386).

run (from the repository root):  python3 -m unittest tests.test_alpha4_curtain_guest_destination
"""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import imgemu, before, through, unfixed, index     # noqa: E402

from tools import campaign_curtain_guest_destination as G     # noqa: E402
from tools import campaign_curtain_destination as destination     # noqa: E402
from tools import campaign_curtain_locations as locations         # noqa: E402
from tools import campaign_hotfix_layer as hotfix                 # noqa: E402
from tools import campaign_loading_curtain as curtain             # noqa: E402

D, J = curtain.DATA, curtain.J
O_BMP = D + curtain.O_BMP
DATA = '''
bitmap: .ascii "BM"
 .long 1440054, 0, 54, 40, 800, 600
 .word 1, 24
 .long 0, 0, 0, 0, 0, 0
 .zero 64
'''
FAKE = {'freeport': 0x5001000, 'rockfalls': 0x5002000, 'encounter': 0x5003000, 'beta': 0x5010000, 'gamma': 0x5011000}
RECORD = (f'mov eax,[{G.DEST:#x}]', f'mov eax,[{G.DSTATE:#x}]', f'mov eax,[{O_BMP:#x}]\n sub eax,offset bitmap',
          f'mov eax,[{O_BMP:#x}]', 'mov eax,ebx', 'mov eax,esi')
PLACES = {'beta': (3791.5, 1109.4), 'alpha': (4210, 774), 'freeport': (3984, 692), 'rockfalls': (3984, 932),
          'gamma': (3967, 1645), 'road': (3900, 1000), 'near_beta': (3791 + 30, 1109)}


def bits(value):
    return struct.unpack('<I', struct.pack('<f', float(value)))[0]


def case(entry, n, role, source, place, j=5, target=0, committed=0, lobby=None):
    x, y = PLACES[place]
    text = ''.join(f' mov dword ptr [{address:#x}],{value}\n' for address, value in (
        (destination.LTICK, 0), (G.DEST, 0), (G.DSTATE, 0), (destination.ORIG, 0), (destination.SLOTS, 0),
        (locations.MY_RAISE, 0), (locations.MY_PICK, 0), (G.G_RAISE, 0), (G.G_PICK, 0),
        (D + curtain.O_RAISE, 1000 + n), (D + curtain.O_GOT, 1440054),
        (destination.SLOTS + 4, FAKE['freeport']), (destination.SLOTS + 8, FAKE['rockfalls']),
        (destination.SLOTS + 12, FAKE['encounter']), (locations.SLOTS, FAKE['beta']), (locations.SLOTS + 4, FAKE['gamma']),
        (J, j), (destination.J_ROLE, role), (destination.J_SOURCE, source), (destination.J_TARGET, target),
        (destination.COMMITTED, committed), (locations.SEEN_X, bits(x)), (locations.SEEN_Y, bits(y)),
        (destination.LOBBY_STATE, 0), (destination.LOBBY_COUNTER, 7)))
    text += f' mov dword ptr [{O_BMP:#x}],offset bitmap\n mov ebx,0x1234\n mov esi,0x5678\n call {entry:#x}\n'
    if lobby is not None:                           # a later paint of the same raise: the lobby header was rebuilt
        text += (f' mov dword ptr [{J:#x}],8\n mov dword ptr [{destination.LOBBY_STATE:#x}],2\n'
                 f' mov dword ptr [{destination.LOBBY_COUNTER:#x}],8\n mov dword ptr [{destination.LOBBY_CONTEXT:#x}],{lobby}\n'
                 f' call {entry:#x}\n')
    return text


CASES = (
    ('guest_beta', dict(role=2, source=1, place='beta')),
    ('guest_alpha', dict(role=2, source=4, place='alpha')),
    ('guest_freeport', dict(role=2, source=1, place='freeport')),
    ('guest_rockfalls', dict(role=2, source=6, place='rockfalls')),
    ('guest_gamma', dict(role=2, source=1, place='gamma')),
    ('guest_road', dict(role=2, source=1, place='road')),
    ('guest_near_beta', dict(role=2, source=1, place='near_beta')),
    ('guest_beta_then_bunker', dict(role=2, source=1, place='beta', lobby=1)),
    ('guest_beta_then_encounter', dict(role=2, source=1, place='beta', lobby=4)),
    ('guest_beta_target_encounter', dict(role=2, source=1, place='beta', j=9, target=4)),
    ('guest_mission_return', dict(role=2, source=3, place='beta', target=1)),
    ('host_beta', dict(role=1, source=1, place='beta', committed=1)),
    ('host_encounter', dict(role=1, source=1, place='beta', committed=4)),
)


class GuestDestination(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = before('campaign_curtain_guest_destination')
        cls.after = through('campaign_curtain_guest_destination')

    def run_image(self, raw):
        entry = hotfix.jump_target(raw, G.SITE)
        rows = imgemu.run(raw, [case(entry, n, **arguments) for n, (_, arguments) in enumerate(CASES)], record=RECORD, data=DATA)
        out = {}
        for (name, _), row in zip(CASES, rows):
            dest, state, original, bitmap, ebx, esi = row['values']
            picture = 'default' if original == 0 else next(k for k, v in FAKE.items() if v == bitmap)
            self.assertEqual((ebx, esi, row['stack']), (0x1234, 0x5678, 0))
            out[name] = (dest, state, picture)
        return out

    def test_before_every_guest_map_departure_starts_with_the_encounter_picture(self):
        rows = self.run_image(self.before)
        for name in ('guest_beta', 'guest_alpha', 'guest_freeport', 'guest_rockfalls', 'guest_gamma', 'guest_road'):
            self.assertEqual(rows[name], (3, 2, 'encounter'))

    def test_after_the_provisional_picture_is_the_location(self):
        rows = self.run_image(self.after)
        self.assertEqual(rows['guest_beta'], (0, 2, 'beta'))
        self.assertEqual(rows['guest_alpha'], (0, 2, 'default'))
        self.assertEqual(rows['guest_freeport'], (1, 2, 'freeport'))
        self.assertEqual(rows['guest_rockfalls'], (2, 2, 'rockfalls'))
        self.assertEqual(rows['guest_gamma'], (0, 2, 'gamma'))
        self.assertEqual(rows['guest_road'], (3, 2, 'encounter'))                 # not on a marker: as before
        self.assertEqual(rows['guest_near_beta'], (3, 2, 'encounter'))            # 30 units away: not "on" it

    def test_the_real_destination_still_replaces_the_guess(self):
        rows = self.run_image(self.after)
        self.assertEqual(rows['guest_beta_then_bunker'], (0, 1, 'beta'))
        self.assertEqual(rows['guest_beta_then_encounter'], (3, 1, 'encounter'))
        self.assertEqual(rows['guest_beta_target_encounter'], (3, 1, 'encounter'))

    def test_final_choices_are_unchanged(self):
        before, after = self.run_image(self.before), self.run_image(self.after)
        for name in ('guest_beta_then_bunker', 'guest_beta_then_encounter', 'guest_beta_target_encounter',
                     'guest_mission_return', 'host_beta', 'host_encounter', 'guest_road', 'guest_near_beta'):
            self.assertEqual(before[name], after[name], name)
        self.assertEqual(after['host_beta'], (0, 1, 'beta'))


if __name__ == '__main__':
    unittest.main()
