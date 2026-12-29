"""V1.3: the first three days protect a co-op squad from critical hits as in single player
(``tools/campaign_coop_early_criticals.py``; whole image, qemu).  The original's World start is run from the point where it reads the clock to
the store of ``[World+0x42b]``, the byte both critical checks read."""
import unittest
from pathlib import Path

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_coop_early_criticals as layer
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_coop_early_criticals')
STOCK = (Path(__file__).resolve().parents[1] / 'game/app/BOS.exe').read_bytes()
CLOCK_READ = 0x4f2d62                       # reads the World clock and turns it into days
LIGHT, ON = 0x4f2da7, 0x4f2dc1              # behind the store: the single player light test, or past it
DAY = 86400000 // 3                         # World clock units in a day (the original counts the clock three times)
DATA = 'world: .zero 0x900\n'


def start(clock, coop, multiplayer):
    word = '' if coop is None else f' mov dword ptr [{layer.COOP:#x}],{coop}\n'
    return (word + f' mov dword ptr [world+0x2fb],{clock & 0xffffffff:#x}\n mov dword ptr [world+0x2ff],{clock >> 32:#x}\n'
            f' mov byte ptr [world+{layer.MULTIPLAYER:#x}],{multiplayer}\n mov byte ptr [world+0x42b],0x55\n'
            f' mov esi,offset world\n xor ebx,ebx\n sub esp,0x80\n jmp {CLOCK_READ:#x}\n')


def run(image, *cases):
    """(flag byte, goes to the single player light test) per (clock, co-op word, multiplayer byte)."""
    rows = imgemu.run(image, [start(*case) for case in cases], {'light': LIGHT, 'on': ON},
                      [' movzx eax,byte ptr [world+0x42b]'], data=DATA)
    return [(row['values'][0], row['exit'] == 'light') for row in rows]


CLOCKS = (0, 2 * DAY, 3 * DAY - 1, 3 * DAY, 640 * DAY)          # day 0, day 2, the end of day 2, day 3, day 640
EARLY = [1, 1, 1, 0, 0]


class EarlyCriticals(unittest.TestCase):
    def test_the_site_and_a_second_application(self):
        at = offset(BEFORE, layer.SITE, len(layer.OLD))
        self.assertEqual(BEFORE[at:at + len(layer.OLD)], layer.OLD)
        self.assertEqual(STOCK[offset(STOCK, layer.SITE, len(layer.OLD)):][:len(layer.OLD)], layer.OLD)
        with self.assertRaises(ValueError):
            layer._append(AFTER)

    def test_single_player_as_in_the_original(self):
        cases = [(clock, None, 0) for clock in CLOCKS]
        solo = run(STOCK, *cases)
        self.assertEqual(solo, [(flag, True) for flag in EARLY])
        self.assertEqual(run(AFTER, *[(clock, 0, 0) for clock in CLOCKS]), solo)

    def test_coop_follows_the_days(self):
        cases = [(clock, 1, 1) for clock in CLOCKS]
        self.assertEqual(run(BEFORE, *cases), [(0, False)] * len(CLOCKS))              # the fault
        self.assertEqual(run(AFTER, *cases), [(flag, False) for flag in EARLY])        # and no single player light step

    def test_ordinary_multiplayer_is_unchanged(self):
        cases = [(clock, 0, 1) for clock in CLOCKS]
        self.assertEqual(run(AFTER, *cases), run(BEFORE, *cases))
        self.assertEqual(run(AFTER, *cases), [(0, False)] * len(CLOCKS))


if __name__ == '__main__':
    unittest.main()
