"""V1.3: the range at which a sneaking unit is found out is Solo Play's in co-op (``tools/campaign_coop_sneak_range.py``; whole image, qemu).

The reference is the untouched original with the World's multiplayer flag clear.  The order's own compare and the end of the repeated check's
range formula run from the image's live bytes."""
import struct
import unittest
from pathlib import Path

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_coop_sneak_range as sneak
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_coop_sneak_range')
STOCK = (Path(__file__).resolve().parents[1] / 'game/app/BOS.exe').read_bytes()
COOP, WORLD, FLAG = 0x948000, 0x8bc564, 0x7c9
DATA = 'world: .zero 0x800\nframe: .zero 0x200\nstart: .long 0\nheld: .long 0\n'
FRAME = 'frame+0x100'
FOUND, HIDDEN = 0x545531, 0x545468
RANGE_READY = 0x5a2864
FACTORS = (0x2c, 0x1c, 0x4c, 0x3c, 0x34)             # the check's factors: facing, sneak, light, ... (floats on its frame)
# (range, distance): the four measured pairs of 2026-12-28 and the edges
MEASURED = ((21.818182, 39.61), (21.818182, 45.62), (17.454546, 45.62), (13.090909, 45.62), (13.500109, 56.42))
EDGES = ((20.0, 19.999), (20.0, 20.0), (20.0, 20.001), (20.0, 39.999), (20.0, 40.0), (20.0, 41.0), (0.0, 1.0), (70.0, 59.0))
MODES = ((1, 1), (0, 1), (0, 0))


def bits(value):
    return struct.unpack('<I', struct.pack('<f', value))[0]


def world(coop, multiplayer):
    """The untouched original has no co-op word: ``None`` writes nothing."""
    word = '' if coop is None else f' mov dword ptr [{COOP:#x}],{coop}\n'
    return word + f' mov dword ptr [{WORLD:#x}],offset world\n mov byte ptr [world+{FLAG:#x}],{multiplayer}\n mov esp,offset {FRAME}\n'


def order(reach, distance, coop, multiplayer):
    return (world(coop, multiplayer) + f' mov dword ptr [{FRAME}+0x18],{bits(reach)}\n mov dword ptr [{FRAME}+0x3c],{bits(distance)}\n'
            ' xor ebx,ebx\n jmp 0x545445\n')


def orders(image, cases):
    rows = imgemu.run(image, [order(*case) for case in cases], {'found': FOUND, 'hidden': HIDDEN}, data=DATA)
    return [row['exit'] for row in rows]


def check(base, factors, coop, multiplayer):
    text = world(coop, multiplayer) + f' mov dword ptr [start],{bits(base)}\n'
    for at, value in zip(FACTORS, factors):
        text += f' mov dword ptr [{FRAME}+{at:#x}],{bits(value)}\n'
    return text + ' mov ecx,offset world\n fld dword ptr [start]\n jmp 0x5a2832\n'


def ranges(image, cases):
    rows = imgemu.run(image, [check(*case) for case in cases], {'ready': RANGE_READY}, (f' mov eax,[{FRAME}+0x28]',), data=DATA)
    assert all(row['exit'] == 'ready' for row in rows)
    return [struct.unpack('<f', struct.pack('<I', row['values'][0]))[0] for row in rows]


BASES = [(base, factors) for base in (5.0, 13.0, 14.0) for factors in
         ((1.0,) * 5, (0.75, 0.619, 1.0, 0.8, 1.5), (0.5, 0.333, 0.6, 1.0, 1.0))]


class SneakRange(unittest.TestCase):
    def test_the_sites_were_stock_and_a_second_application_is_refused(self):
        for site, old in ((sneak.ORDER, sneak.ORDER_OLD), (sneak.CHECK, sneak.CHECK_OLD)):
            at = offset(BEFORE, site, len(old))
            self.assertEqual(BEFORE[at:at + len(old)], old)
            self.assertEqual(STOCK[offset(STOCK, site, len(old)):][:len(old)], old)
            self.assertEqual(AFTER[offset(AFTER, site, 1)], 0xe9)
        with self.assertRaises(ValueError):
            sneak._append(AFTER)

    def test_the_order_in_coop_answers_like_single_player(self):
        cases = MEASURED + EDGES
        solo = orders(STOCK, [(*case, None, 0) for case in cases])
        self.assertEqual(solo, ['found' if reach > distance else 'hidden' for reach, distance in cases])
        self.assertEqual(orders(AFTER, [(*case, 1, 1) for case in cases]), solo)
        before = orders(BEFORE, [(*case, 1, 1) for case in cases])
        self.assertEqual(before, ['found' if 2 * reach > distance else 'hidden' for reach, distance in cases])
        self.assertEqual((solo[0], before[0]), ('hidden', 'found'))            # the measured difference

    def test_the_repeated_check_in_coop_has_single_players_range(self):
        solo = ranges(STOCK, [(*case, None, 0) for case in BASES])
        self.assertTrue(all(value > 0 for value in solo))
        self.assertEqual(ranges(AFTER, [(*case, 1, 1) for case in BASES]), solo)
        self.assertEqual(ranges(BEFORE, [(*case, 1, 1) for case in BASES]), [2 * value for value in solo])

    def test_ordinary_multiplayer_and_single_player_are_unchanged(self):
        for mode in MODES[1:]:
            for run, cases in ((orders, MEASURED + EDGES), (ranges, BASES)):
                self.assertEqual(run(AFTER, [(*case, *mode) for case in cases]), run(BEFORE, [(*case, *mode) for case in cases]), mode)

    def test_a_co_op_word_without_the_multiplayer_flag_is_single_player(self):
        self.assertEqual(orders(AFTER, [(*case, 1, 0) for case in EDGES]), orders(STOCK, [(*case, None, 0) for case in EDGES]))

    def test_ordinary_sight_is_not_touched(self):
        """The sight routine and its limit of 100 are the original's bytes."""
        for at, size in ((0x4ff340, 0x200), (0x553790, 0x80)):
            self.assertEqual(AFTER[offset(AFTER, at, size):][:size], BEFORE[offset(BEFORE, at, size):][:size])


if __name__ == '__main__':
    unittest.main()
