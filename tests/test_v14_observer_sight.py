"""V1.4: a co-op player whose soldiers are all dead sees nobody for the mission scripts (``tools/campaign_observer_sight.py``; whole image,
qemu).  The script condition's own call is run into the original's visibility test, with a player record, a unit and a World of the test's."""
import unittest
from pathlib import Path

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_observer_sight as layer
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_observer_sight')
STOCK = (Path(__file__).resolve().parents[1] / 'game/app/BOS.exe').read_bytes()
LOAD_RECORD, ANSWER = 0x694fcf, 0x694fdd    # the condition's code from the loading of the seer's record to the use of the answer
ORDINARY = 0x50908d                         # the original's test for a player who is no observer (distance, sight, ...)
WORLD = 0x8bc564
DATA = ('world: .zero 0x900\nrecord: .zero 0x160\nholder: .long record\nspot: .zero 16\nunit: .zero 0x200\n'
        'units: .long unit\n .word 0,7\n')                  # one unit, number 0, handle check 7


def condition(coop, multiplayer, observer, dead_unit=0):
    word = '' if coop is None else f' mov dword ptr [{layer.COOP:#x}],{coop}\n'
    return (word + f' mov dword ptr [{WORLD:#x}],offset world\n mov dword ptr [world+0x743],offset units\n'
            f' mov byte ptr [world+0x7c9],{multiplayer}\n mov byte ptr [record+8],{observer}\n mov byte ptr [unit+0x16c],{dead_unit}\n'
            ' push 1\n push 0x00000007\n push offset spot\n mov eax,offset holder\n mov ebx,0x11\n mov ebp,0x22\n mov esi,0x33\n mov edi,0x44\n'
            f' jmp {LOAD_RECORD:#x}\n')


def run(image, *cases):
    """(where it went, answer, saved registers, bytes left on the stack) per case."""
    rows = imgemu.run(image, [condition(*case) for case in cases], {'answer': ANSWER, 'ordinary': ORDINARY},
                      [' mov eax,[regs]'] + [f' mov eax,[regs+{4 * n}]' for n in (3, 5, 6, 7)]
                      + [' mov eax,offset stack_top\n sub eax,[regs+16]'], data=DATA)
    out = []
    for row in rows:
        if row['exit'] == 'answer':
            out.append(('answer', *row['values']))
        else:
            out.append((row['exit'],))
    return out


SEEN, NOT_SEEN = ('answer', 1, 0x11, 0x22, 0x33, 0x44, 0), ('answer', 0, 0x11, 0x22, 0x33, 0x44, 0)


class ObserverSight(unittest.TestCase):
    def test_the_site_and_a_second_application(self):
        for image in (STOCK, BEFORE):
            at = offset(image, layer.SITE, 5)
            self.assertEqual(image[at:at + 5], layer.OLD)
        with self.assertRaises(ValueError):
            layer._append(AFTER)

    def test_only_the_scripts_call_changes(self):
        for caller in (0x451164, 0x6e5992):                                 # screen and orders
            at = offset(AFTER, caller, 5)
            self.assertEqual(AFTER[at:at + 5], BEFORE[at:at + 5])

    def test_a_coop_observer_sees_nobody(self):
        self.assertEqual(run(BEFORE, (1, 1, 1)), [SEEN])                    # the fault
        self.assertEqual(run(AFTER, (1, 1, 1)), [NOT_SEEN])

    def test_a_player_with_living_soldiers_is_tested_as_before(self):
        self.assertEqual(run(BEFORE, (1, 1, 0)), [('ordinary',)])
        self.assertEqual(run(AFTER, (1, 1, 0), (1, 1, 0, 1)), [('ordinary',), NOT_SEEN])

    def test_single_player_and_ordinary_multiplayer_are_unchanged(self):
        cases = [(None, 0, 0), (0, 0, 0), (0, 0, 1), (0, 1, 0), (0, 1, 1)]
        self.assertEqual(run(AFTER, *cases), run(BEFORE, *cases))
        self.assertEqual(run(AFTER, (0, 1, 1)), [SEEN])                     # an observer of an ordinary multiplayer game


if __name__ == '__main__':
    unittest.main()
