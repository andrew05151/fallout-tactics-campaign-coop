"""V1.4: a script's change of the BOS alignment reaches a Guest on team 8 (``tools/campaign_encounter_team_alignment.py``; whole image, qemu).
The original's action ``Set Team Alignment Matrix`` is run as a whole, with a World and an action of the test's, and both relation tables are
read back: team 8 gets the value in both, as the game reads both."""
import unittest
from pathlib import Path

from tests.layer_base import imgemu, name, release_v1_images
from tools import campaign_encounter_team_alignment as layer
from tools import campaign_release_v1 as release_v1
from tools import campaign_story_team as team
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_encounter_team_alignment')
STOCK = (Path(__file__).resolve().parents[1] / 'game/app/BOS.exe').read_bytes()
LOW, HIGH = 0x500, 0x600                                    # the part of the World that is read back: both tables and their surroundings
FILL, MINUS_TEN, TEN = 0x11, 0xf6, 0x0a
PAIRS = [(source, target) for source in range(9) for target in range(9)]
DATA = f'world: .zero {HIGH + 0x40:#x}\naction: .zero 0x20\n'
CAPTURE = ('capture: mov [regs],eax\n mov [regs+4],ecx\n mov [regs+8],edx\n mov [regs+12],ebx\n mov [regs+16],esp\n'
           ' mov [regs+20],ebp\n mov [regs+24],esi\n mov [regs+28],edi\n pushfd\n pop dword ptr [kept_flags]\n jmp dword ptr [back]\n')


def action(source, target, value, coop=None, guest_delta=0):
    """``coop`` None: neither word is written (the unpatched program has no Guest team word)."""
    words = '' if coop is None else (f' mov dword ptr [{layer.COOP:#x}],{coop}\n mov dword ptr [{team.DELTA:#x}],{guest_delta}\n')
    return (words + f' cld\n mov edi,offset world\n mov ecx,{HIGH:#x}\n mov al,{FILL:#x}\n rep stosb\n'
            f' mov dword ptr [{layer.WORLD:#x}],offset world\n mov dword ptr [action+0xb],{source}\n mov dword ptr [action+0xf],{target}\n'
            f' mov dword ptr [action+0x13],{value}\n mov eax,0x0a0a0a0a\n mov edx,0x0d0d0d0d\n mov ebx,0x11\n mov ebp,0x22\n mov esi,0x33\n'
            f' mov edi,0x44\n mov ecx,offset action\n push offset capture\n jmp {layer.ACTION:#x}\n')


def run(image, *cases):
    """(live table, base table, everything else read, registers and flags, bytes left on the stack) per case."""
    record = [f' mov eax,[world+{at}]' for at in range(LOW, HIGH, 4)]
    record += [f' mov eax,[regs+{4 * n}]' for n in (0, 1, 2, 3, 5, 6, 7)] + [' mov eax,[kept_flags]']
    out = []
    for row in imgemu.run(image, [action(*case) for case in cases], record=record, data=DATA, helpers=CAPTURE):
        words, rest = row['values'][:(HIGH - LOW) // 4], row['values'][(HIGH - LOW) // 4:]
        memory = b''.join(word.to_bytes(4, 'little') for word in words)
        live = memory[layer.LIVE - LOW:layer.LIVE - LOW + 81]
        base = memory[layer.BASE - LOW:layer.BASE - LOW + 81]
        other = memory[:layer.BASE - LOW] + memory[layer.LIVE - LOW + 81:]
        out.append((live, base, other, tuple(rest), row['stack']))
    return out


def written(*cells, value):
    table = bytearray([FILL]) * 81
    for source, target in cells:
        table[source * 9 + target] = value
    return bytes(table)


def stock_cells(source, target):
    return [] if source == target else [(source, target)]


def guest_cells(source, target):
    cells = stock_cells(source, target)
    if source == 1 and target not in (1, 8):
        cells.append((8, target))
    elif target == 1 and source not in (1, 8):
        cells.append((source, 8))
    return cells


class EncounterTeamAlignment(unittest.TestCase):
    def check(self, image, cases, cells, value):
        for (source, target), (live, base, other, _, stack) in zip(PAIRS, run(image, *cases)):
            expected = written(*cells(source, target), value=value)
            self.assertEqual((live, base), (expected, expected), (source, target))
            self.assertEqual(other, bytes([FILL]) * len(other), (source, target))           # nothing outside the two tables
            self.assertEqual(stack, 0)

    def test_the_site_the_registry_and_a_second_application(self):
        for image in (STOCK, BEFORE):
            at = offset(image, layer.ACTION, len(layer.STOCK))
            self.assertEqual(image[at:at + len(layer.STOCK)], layer.STOCK)
        site, ret = offset(AFTER, layer.SITE, len(layer.OLD)), offset(AFTER, layer.RETURN, 1)
        self.assertEqual((AFTER[site], AFTER[ret]), (0xe9, 0xc3))
        start = offset(AFTER, layer.ACTION, len(layer.STOCK))
        self.assertEqual(AFTER[start:site], BEFORE[start:site])
        names = list(release_v1.NAMES)
        at = names.index(name(layer))
        self.assertEqual((names[at - 1], names[at + 1]), ('campaign_observer_sight', 'campaign_map_save_wait'))
        with self.assertRaises(ValueError):
            layer._append(AFTER)

    def test_the_original_writes_one_direction_in_both_tables(self):
        self.check(STOCK, [(s, t, TEN) for s, t in PAIRS], stock_cells, TEN)

    def test_coop_guest_on_team_8_gets_the_same_value(self):
        for value in (MINUS_TEN, TEN):
            cases = [(s, t, value, 1, 0) for s, t in PAIRS]
            self.check(AFTER, cases, guest_cells, value)
            self.check(BEFORE, cases, stock_cells, value)                                   # the fault
        live = run(AFTER, (2, 1, MINUS_TEN, 1, 0), (1, 3, TEN, 1, 0))
        self.assertEqual((live[0][0][2 * 9 + 8], live[1][0][8 * 9 + 3]), (MINUS_TEN, TEN))

    def test_a_guest_who_shares_team_1_leaves_team_8_alone(self):
        self.check(AFTER, [(s, t, TEN, 1, team.SHARED_DELTA) for s, t in PAIRS], stock_cells, TEN)

    def test_single_player_and_ordinary_multiplayer_are_unchanged(self):
        for coop in (0, 2):                                     # the co-op word of everything that is not the co-op campaign
            for delta in (0, team.SHARED_DELTA):
                self.check(AFTER, [(s, t, TEN, coop, delta) for s, t in PAIRS], stock_cells, TEN)

    def test_registers_and_flags_are_the_originals(self):
        for coop, delta in ((0, 0), (1, 0), (1, team.SHARED_DELTA)):
            cases = [(s, t, MINUS_TEN, coop, delta) for s, t in PAIRS]
            before, after = run(BEFORE, *cases), run(AFTER, *cases)
            self.assertEqual([row[3:] for row in after], [row[3:] for row in before])
            self.assertEqual({row[3][3:7] for row in after}, {(0x11, 0x22, 0x33, 0x44)})     # ebx, ebp, esi, edi


if __name__ == '__main__':
    unittest.main()
