"""V1.2: drugs last as long in co-op as in single player (``tools/campaign_drug_duration.py``)."""
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_drug_duration as layer
from tools.campaign_session_lifecycle import offset

HOURS, MINUTES = 0x5c5bb8, 0x5c5bcb        # the function behind its question "is the unit Minutes?"
CALLER = 0x5c3f60                          # where the first of the four callers goes on
DATA = 'world: .zero 0x800\neffect: .zero 0x400\ntext_header: .long 1000,0,0\ntext: .zero 16\n'


def length(number, unit, coop, multiplayer):
    """The rest of the function as its own frame stands there: ESI and EBX pushed last, the unit text in the first local."""
    return f''' mov dword ptr [{layer.COOP:#x}],{coop}
 mov dword ptr [{layer.WORLD:#x}],offset world
 mov byte ptr [world+{layer.MULTIPLAYER:#x}],{multiplayer}
 mov dword ptr [effect+0x35f],{number}
 push offset effect
 push {CALLER:#x}
 push -1
 push 0
 push 0
 sub esp,0x18
 mov dword ptr [esp],offset text
 push 0x22
 push 0x66
 mov esi,offset effect
 jmp {unit:#x}
'''


SECOND = 1000
# (number, unit, co-op word, World multiplayer flag) -> milliseconds of World time (the original counts an hour as 20 minutes, a minute in full)
CASES = (
    ((6, HOURS, 0, 0), 6 * 3600 * SECOND // 3), ((90, MINUTES, 0, 0), 90 * 60 * SECOND), ((1, MINUTES, 0, 0), 60 * SECOND),    # single player
    ((6, HOURS, 1, 1), 6 * 3600 * SECOND // 3), ((90, MINUTES, 1, 1), 90 * 60 * SECOND), ((1, MINUTES, 1, 1), 60 * SECOND),    # co-op: the same
    ((48, HOURS, 1, 1), 48 * 3600 * SECOND // 3), ((0, HOURS, 1, 1), 0),
    ((1, HOURS, 0, 1), 90 * SECOND), ((3, HOURS, 0, 1), 180 * SECOND), ((6, HOURS, 0, 1), 240 * SECOND), ((48, HOURS, 0, 1), 240 * SECOND),                           # competitive: stock
    ((90, MINUTES, 0, 1), 240 * SECOND), ((0, HOURS, 0, 1), 90 * SECOND),
)


class DrugDuration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = release_v1_images('campaign_drug_duration')

    def run_cases(self, raw):
        rows = imgemu.run(raw, [length(*args) for args, _ in CASES], {'done': CALLER}, data=DATA,
                          record=[' mov eax,[regs]', ' mov eax,[regs+8]', ' mov eax,[regs+12]', ' mov eax,[regs+24]'],
                          patches=[(0x5c5cb6, b'\x90' * 7)])                                # the frame's fs:[0], which the harness has not
        for row in rows:
            self.assertEqual(row['exit'], 'done')
            self.assertEqual(row['values'][2:], [0x22, 0x66])                               # EBX and ESI as the caller had them
        return [row['values'][0] | row['values'][1] << 32 for row in rows]

    def test_the_two_sites_were_stock_and_a_second_application_is_refused(self):
        for site, old in ((layer.UNIT, layer.UNIT_OLD), (layer.CLAMP, layer.CLAMP_OLD)):
            at = offset(self.before, site, len(old))
            self.assertEqual(self.before[at:at + len(old)], old)
            self.assertEqual(self.after[offset(self.after, site, 1)], 0xe9)
        with self.assertRaises(ValueError):
            layer._append(self.after)

    def test_every_drug_effect_asks_this_one_function(self):
        text = offset(self.before, 0x401000, 1)
        calls = [0x401000 + at for at in range(0x3f0000) if self.before[text + at] == 0xe8
                 and (0x401000 + at + 5 + int.from_bytes(self.before[text + at + 1:text + at + 5], 'little')) & 0xffffffff == layer.DURATION]
        self.assertEqual(calls, [0x5c3f5b, 0x5c4126, 0x5c45ae, 0x5c47e5])

    def test_the_length_in_every_mode(self):
        for (args, expected), got in zip(CASES, self.run_cases(self.after)):
            with self.subTest(number=args[0], unit='hours' if args[1] == HOURS else 'minutes', coop=args[2], multiplayer=args[3]):
                self.assertEqual(got, expected)

    def test_before_this_layer_coop_held_every_drug_to_four_minutes(self):
        got = dict(zip([args for args, _ in CASES], self.run_cases(self.before)))
        self.assertEqual([got[(6, HOURS, 1, 1)], got[(48, HOURS, 1, 1)]], [240 * SECOND, 240 * SECOND])
        self.assertEqual(got[(6, HOURS, 0, 0)], 6 * 3600 * SECOND // 3)


if __name__ == '__main__':
    unittest.main()
