"""Release V1: no reputation penalty for killing a mission 26 brain (``tools/campaign_brains_reputation.py``)."""
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_brains_reputation as layer
from tools.campaign_session_lifecycle import offset

EXITS = {'penalty_test': layer.RESUME, 'none': layer.NO_PENALTY}
DATA = '''
world: .zero 0x800
victim: .zero 0x200
name_length: .long 6
name: .zero 32
'''


def kill(team, name, coop, multiplayer):
    text = name.encode('utf-16-le').ljust(16, b'\0')
    words = ''.join(f' mov dword ptr [name+{4 * i}],{int.from_bytes(text[4 * i:4 * i + 4], "little")}\n' for i in range(4))
    return words + f''' mov dword ptr [name_length],{len(name)}
 mov dword ptr [{layer.COOP:#x}],{coop}
 mov byte ptr [world+{layer.MULTIPLAYER:#x}],{multiplayer}
 mov dword ptr [world+{layer.TEAMS + 3 * layer.TEAM_SIZE:#x}],offset name
 mov dword ptr [world+{layer.TEAMS + 2 * layer.TEAM_SIZE:#x}],offset name
 mov byte ptr [world+0x520+29],0x5a
 mov word ptr [victim+0x39],{team}
 mov ebx,offset victim
 mov ecx,offset world
 mov edx,offset world+20
 mov ebp,9
 mov esi,0x22
 jmp {layer.SITE:#x}
'''


CASES = (((3, 'Brains', 1, 1), 'none'), ((3, 'Brains', 0, 0), 'none'),          # co-op and single player
         ((3, 'Brains', 0, 1), 'penalty_test'),                                  # competitive multiplayer: stock
         ((2, 'Brains', 1, 1), 'penalty_test'), ((3, 'Robots', 1, 1), 'penalty_test'), ((3, 'BrainsX', 1, 1), 'penalty_test'),
         ((3, 'brains', 1, 1), 'penalty_test'), ((3, 'Brain', 0, 0), 'penalty_test'))


class BrainsReputation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = release_v1_images('campaign_brains_reputation')

    def test_the_site_was_stock_and_a_second_application_is_refused(self):
        at = offset(self.before, layer.SITE, len(layer.OLD))
        self.assertEqual(self.before[at:at + len(layer.OLD)], layer.OLD)
        with self.assertRaises(ValueError):
            layer._append(self.after)

    def test_only_the_brains_team_skips_the_penalty(self):
        rows = imgemu.run(self.after, [kill(*args) for args, _ in CASES], EXITS,
                          record=[' mov eax,[regs]', ' mov eax,[regs+4]', ' mov eax,[regs+12]'], data=DATA)
        for (args, expected), row in zip(CASES, rows):
            with self.subTest(team=args[0], name=args[1], coop=args[2], multiplayer=args[3]):
                self.assertEqual(row['exit'], expected)
                if expected == 'penalty_test':                     # the displaced load ran: AL is the attitude byte
                    self.assertEqual(row['values'][0] & 0xff, 0x5a)


if __name__ == '__main__':
    unittest.main()
