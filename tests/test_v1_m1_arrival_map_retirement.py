"""Release V1: the arrival after the first mission empties the world-map block
(``tools/campaign_m1_arrival_map_retirement.py``)."""
import unittest
from pathlib import Path

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_entry_reconnect as reconnect
from tools import campaign_m1_arrival_map_retirement as layer
from tools import campaign_native_intermission as intermission
from tools.campaign_session_lifecycle import offset

ROOT = Path(__file__).resolve().parents[1]
W = layer.W
J_SOURCE, Z, PRIOR, R, B = 0x1581fb8, 0x1581b00, 0x1581000, 0x1581100, 0x15a3000
LATCH, ROOM = layer.GUEST_MAP_CLOSED, layer.ROOM_TEXT
RECORDED = (W, W + 12, W + 0x50, W + 508, W + 512, PRIOR, LATCH, ROOM, ROOM + 4, R, B, Z)
RECORD = [f' mov eax,[{address:#x}]' for address in RECORDED]


def arrival(mailbox, entry):
    """A bound map block, then the source-0 retirement from ``entry``."""
    return f''' cld
 mov eax,0x11111111
 mov edi,{W:#x}
 mov ecx,129
 rep stosd
 mov dword ptr [{W:#x}],1
 mov dword ptr [{W + 0x50:#x}],{mailbox}
 mov dword ptr [{J_SOURCE:#x}],0
 mov dword ptr [{Z:#x}],4
 mov dword ptr [{PRIOR:#x}],3
 mov dword ptr [{LATCH:#x}],1
 mov dword ptr [{R:#x}],0
 mov dword ptr [{B:#x}],0
 jmp {entry:#x}
'''


class FirstMissionArrival(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = release_v1_images('campaign_m1_arrival_map_retirement')

    def run_from(self, image, mailbox, entry):
        row = imgemu.run(image, [arrival(mailbox, entry)], {'tail': layer.CONTINUE}, record=RECORD)[0]
        return dict(zip(RECORDED, row['values']))

    def test_only_the_one_jump_is_re_pointed(self):
        layer.verify(self.before)
        self.assertEqual(self.after[offset(self.after, layer.SITE, 5)], 0xe9)
        with self.assertRaises(ValueError):
            layer._append(self.after)

    def test_the_bound_block_is_emptied_and_the_held_callback_frame_stays(self):
        old = self.run_from(self.before, 0, layer.SITE)
        self.assertEqual((old[W], old[W + 12], old[W + 508]), (1, 0x11111111, 0x11111111))
        new = self.run_from(self.after, 0, layer.SITE)
        self.assertEqual([new[a] for a in (W, W + 12, W + 0x50, W + 508)], [0, 0, 0, 0])
        self.assertEqual(new[W + 512], 0x11111111)
        self.assertEqual((new[PRIOR], new[R], new[B]), (3, 0, 0))

    def test_a_held_provider_callback_is_not_reset(self):
        new = self.run_from(self.after, 2, layer.SITE)
        self.assertEqual((new[W], new[W + 0x50], new[W + 508]), (1, 2, 0x11111111))

    def test_the_guest_can_close_the_next_world_map_too(self):
        self.assertEqual(LATCH, intermission.DATA + 40)
        self.assertEqual(self.run_from(self.before, 0, layer.SITE)[LATCH], 1)
        for mailbox in (0, 2):
            self.assertEqual(self.run_from(self.after, mailbox, layer.SITE)[LATCH], 0)

    def test_the_next_room_gets_its_whole_name(self):
        self.assertEqual(ROOM, reconnect.DATA + 320)
        old, new = self.run_from(self.before, 0, layer.SITE), self.run_from(self.after, 0, layer.SITE)
        self.assertEqual((old[ROOM], old[ROOM + 4] & 0xffff), (0, 0))
        text = new[ROOM].to_bytes(4, 'little') + (new[ROOM + 4] & 0xffff).to_bytes(2, 'little')
        self.assertEqual(text, b'Co-op ')
        self.assertEqual(len(text) + 32, 38)            # the length the Guest's search accepts
        latch = (ROOT / 'tools/campaign_entry_reconnect.py').read_text()
        self.assertIn(' mov dword ptr [J+320],0x6f2d6f43\n mov word ptr [J+324],0x2070\n', latch)      # the text of a Load
        self.assertIn(' cmp dword ptr [ebx-4],38\n', latch)

    def test_the_whole_first_mission_branch_reaches_it(self):
        branch = 0x16057c2                              # cmp [J+504],0: the departure source
        old = self.run_from(self.before, 0, branch)
        self.assertEqual((old[Z], old[W], old[W + 12]), (5, 1, 0x11111111))
        new = self.run_from(self.after, 0, branch)
        self.assertEqual((new[Z], new[W], new[W + 12], new[PRIOR]), (5, 0, 0, 3))


if __name__ == '__main__':
    unittest.main()
