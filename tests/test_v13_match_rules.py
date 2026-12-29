"""V1.3: friendly fire, action point regeneration, real time and the time of day in co-op do not follow the Host's ordinary multiplayer options
(``tools/campaign_coop_match_rules.py``; whole image, qemu)."""
import struct
import unittest
from pathlib import Path

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_coop_match_rules as rules
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_coop_match_rules')
STOCK = (Path(__file__).resolve().parents[1] / 'game/app/BOS.exe').read_bytes()
COOP, INIT, READY, CREATED, OPTIONS = 0x948000, 0x4f4d90, 0x505800, 0x4a9b1a, 0x8bd9c0
WORDS = 0x16
DATA = f'world: .zero 0x900\nserver: .zero 0x120\nsettings: .zero {4 * WORDS}\n'
# what a Host may have chosen for ordinary multiplayer: every word marked, then the four of this layer
CHOSEN = {n: 0x01010101 * (n + 1) for n in range(WORDS)} | {5: 0x40000000, 6: 0x3f800000, 8: 1, 14: 0x41c00000}          # ..., midnight
OURS = {at // 4: value for at, value in rules.RULES}


def words(at, values=CHOSEN):
    return ''.join(f' mov dword ptr [{at}+{4 * n}],{value:#x}\n' for n, value in values.items())


def world(coop, multiplayer):
    """The original's World::init up to the call behind the settings."""
    word = '' if coop is None else f' mov dword ptr [{COOP:#x}],{coop}\n'
    return (word + words('settings') + words(f'{OPTIONS:#x}')
            + f' mov ecx,offset world\n push {multiplayer}\n push offset settings\n call {INIT:#x}\n')


def created(coop, vtable=rules.SERVER_VTABLE, server='offset server'):
    return (f' mov dword ptr [{COOP:#x}],{coop}\n mov dword ptr [server],{vtable:#x}\n' + words('server+0x31')
            + ' mov ebp,offset world+0x800\n' + f' mov eax,{server}\n jmp {rules.SERVER:#x}\n')


def run(image, cases, exits, base):
    record = [f' mov eax,[{base}+{4 * n}]' for n in range(WORDS)] + [' mov eax,[regs+4]']
    rows = imgemu.run(image, cases, exits, record, data=DATA,
                      patches=[(0x4f4d95, bytes.fromhex('90' * 11))])         # the World's reset call and its result: not needed here
    assert all(row['exit'] in exits for row in rows), rows
    return [dict(enumerate(row['values'][:WORDS])) for row in rows]


def worlds(image, *cases):
    return run(image, [world(*case) for case in cases], {'ready': READY}, 'world+0x771')


def servers(image, *cases):
    return run(image, [created(*case) for case in cases], {'created': CREATED}, 'server+0x31')


class MatchRules(unittest.TestCase):
    def test_the_sites_and_a_second_application(self):
        at = offset(BEFORE, rules.WORLD, len(rules.WORLD_OLD))
        self.assertEqual(BEFORE[at:at + len(rules.WORLD_OLD)], rules.WORLD_OLD)
        self.assertEqual(STOCK[offset(STOCK, rules.WORLD, 7):][:7], rules.WORLD_OLD)
        with self.assertRaises(ValueError):
            rules._append(AFTER)

    def test_the_values_are_single_players(self):
        solo, = worlds(STOCK, (None, 0))
        self.assertEqual({n: solo[n] for n in (5, 6)}, {n: OURS[n] for n in (5, 6)})

    def test_a_coop_world_ignores_the_hosts_choice_and_keeps_every_other_setting(self):
        before, = worlds(BEFORE, (1, 1))
        self.assertEqual(before, CHOSEN)                                       # the fault
        after, = worlds(AFTER, (1, 1))
        self.assertEqual(after, CHOSEN | OURS)

    def test_ordinary_multiplayer_and_single_player_worlds_are_unchanged(self):
        self.assertEqual(worlds(AFTER, (0, 1), (0, 0)), worlds(BEFORE, (0, 1), (0, 0)))
        self.assertEqual(worlds(AFTER, (0, 1))[0], CHOSEN)
        self.assertEqual(worlds(AFTER, (0, 0)), worlds(STOCK, (None, 0)))

    def test_the_coop_hosts_server(self):
        before, = servers(BEFORE, (1,))
        self.assertEqual({n: before[n] for n in OURS}, {n: CHOSEN[n] for n in OURS})
        after, = servers(AFTER, (1,))
        self.assertEqual(after, before | OURS)

    def test_other_servers_are_unchanged(self):
        cases = ((0,), (1, 0x12345678))
        self.assertEqual(servers(AFTER, *cases), servers(BEFORE, *cases))


if __name__ == '__main__':
    unittest.main()
