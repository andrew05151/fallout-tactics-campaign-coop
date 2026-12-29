"""V1.2: the Host's "no Guest has arrived" card of an in-game Load is offered after 75 s of an open room."""
import struct
import unittest

from tests import layer_base
from tools import campaign_alpha5_state as state
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_lobby_card_bound as layer

BEFORE, AFTER = layer_base.release_v1_images('campaign_lobby_card_bound')
imgemu = layer_base.imgemu
TICK_IMPORT = 0x7fc14c
J, CLOCK, SHOWN = 0x1581dc0, state.SEAMLESS + 172, state.SEAMLESS + 176
CURTAIN_STATE, CARD = 0x1540040, 0x15400b0
ENTRY = 0x16d08ad
START = 1000000


def put(where, value):
    return f' mov dword ptr [{where:#x}],{value}\n'


def case(age, room=8, curtain=1):
    text = f' mov dword ptr [{TICK_IMPORT:#x}],offset tick\n' + put(J, room) + put(CLOCK, START) + put(SHOWN, 0)
    text += put(CURTAIN_STATE, curtain) + put(CARD, 0) + f' mov dword ptr [now],{START + age}\n'
    return text + f' call {ENTRY:#x}\n'


def run(image, *cases):
    rows = imgemu.run(image, list(cases), {}, [f' mov eax,[{CARD:#x}]', f' mov eax,[{CLOCK:#x}]'], data='now: .long 0\n',
                      helpers='tick:\n mov eax,[now]\n ret\n')
    return [row['values'] for row in rows]


class Card(unittest.TestCase):
    def test_offered_at_75_s_of_an_open_room_and_not_before(self):
        rows = run(AFTER, case(74999), case(75000), case(120000), case(75000, curtain=2))
        self.assertEqual([r[0] for r in rows], [0, 1, 1, 1])

    def test_the_build_before_waited_120_s(self):
        self.assertEqual([r[0] for r in run(BEFORE, case(119999), case(120000))], [0, 1])

    def test_a_guest_who_arrived_starts_the_clock_again(self):
        self.assertEqual(run(AFTER, case(200000, room=7))[0], [0, 0])

    def test_no_card_without_the_loading_curtain(self):
        self.assertEqual(run(AFTER, case(200000, curtain=0))[0][0], 0)


class Sites(unittest.TestCase):
    def test_only_the_constant_changes_and_a_second_application_is_refused(self):
        changed = {i for i, (a, b) in enumerate(zip(BEFORE, AFTER)) if a != b}
        at = imgemu.file_offset(BEFORE, layer.SITE)
        pe = struct.unpack_from('<I', BEFORE, 60)[0]
        headers = set(range(pe, struct.unpack_from('<I', BEFORE, pe + 24 + 60)[0]))
        self.assertEqual(changed - set(range(at, at + 5)) - headers, set())
        self.assertEqual(AFTER[len(BEFORE):], bytes(hotfix.PAGE))
        with self.assertRaises(ValueError):
            layer.plan(AFTER)


if __name__ == '__main__':
    unittest.main()
