"""Layer campaign_guest_transition_reset: the Guest's automatic Join clears the interaction state (real shipped bytes under qemu-i386).

run (from the repository root):  python3 -m unittest tests.test_alpha4_guest_transition_reset
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import imgemu, before, through, unfixed, index     # noqa: E402

from tools import campaign_guest_transition_reset as P     # noqa: E402
S, J, CTX, M = P.STORY, P.J, P.CONTEXT, 0xd12400
AUTO_RETURN = 0x160493f                          # one of the five automatic Join return addresses (session lifecycle)
JOIN = 0x1606039
EXITS = {'original_join': 0xd0d316, 'player_reset': 0x160613d}
RECORD = (f'mov eax,[{S:#x}]', f'mov eax,[{S + 4:#x}]', f'mov eax,[{S + 256:#x}]', f'mov eax,[{CTX:#x}]',
          f'mov eax,[{M:#x}]', f'mov eax,[{M + 24:#x}]', 'mov eax,[regs+12]', 'mov eax,[regs+24]', f'mov eax,[{S + 600:#x}]')


def case(j, caller):
    """A stale shared-dialogue page (state 2, bound to a World that is gone), a completed Recruits capture and a story
    context of 1, then the Join callback as its caller reaches it."""
    return (f' mov dword ptr [{S:#x}],2\n mov dword ptr [{S + 4:#x}],0x1ef6000\n mov dword ptr [{S + 8:#x}],0xcd8c000\n'
            f' mov dword ptr [{S + 176:#x}],1\n mov dword ptr [{S + 256:#x}],7\n mov dword ptr [{S + 260:#x}],8\n'
            f' mov dword ptr [{S + 600:#x}],2\n'
            f' mov dword ptr [{M:#x}],4\n mov dword ptr [{M + 24:#x}],6\n mov dword ptr [{CTX:#x}],1\n'
            f' mov dword ptr [{J:#x}],{j}\n mov ebx,0x1234\n mov esi,0x5678\n push {caller:#x}\n jmp {JOIN:#x}\n')


CASES = (('automatic', 7, AUTO_RETURN), ('automatic_other_state', 5, AUTO_RETURN), ('player', 7, 0x401000))


class GuestTransitionReset(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = before('campaign_guest_transition_reset')
        cls.after = through('campaign_guest_transition_reset')

    def run_image(self, raw):
        rows = imgemu.run(raw, [case(j, caller) for _, j, caller in CASES], EXITS, RECORD)
        return {name: row for (name, _, _), row in zip(CASES, rows)}

    def test_before_keeps_the_stale_binding(self):
        rows = self.run_image(self.before)
        self.assertEqual(rows['automatic']['exit'], 'original_join')
        self.assertEqual(rows['automatic']['values'][:3], [2, 0x1ef6000, 7])          # stale page survives the automatic Join
        self.assertEqual(rows['player']['exit'], 'player_reset')

    def test_after_clears_only_for_the_automatic_join(self):
        rows = self.run_image(self.after)
        auto = rows['automatic']
        self.assertEqual(auto['exit'], 'original_join')
        self.assertEqual(auto['stack'], 4)                                           # the caller's return address, nothing else
        self.assertEqual(auto['values'][:3], [0, 0, 0])                              # story state, World, epoch cleared
        self.assertEqual(auto['values'][3], 1)                                       # unified context preserved
        self.assertEqual(auto['values'][4:6], [0, 0])                                # Recruits capture state and pair cleared
        self.assertEqual(auto['values'][6:8], [0x1234, 0x5678])                      # registers preserved
        self.assertEqual(auto['values'][8], 0)                                       # merchant state
        other = rows['automatic_other_state']                                        # not J == 7: the player's path, nothing cleared here
        self.assertEqual(other['exit'], 'player_reset')
        self.assertEqual(other['values'][:3], [2, 0x1ef6000, 7])
        player = rows['player']
        self.assertEqual(player['exit'], 'player_reset')
        self.assertEqual(player['values'][:3], [2, 0x1ef6000, 7])

    def test_other_paths_are_identical(self):
        before, after = self.run_image(self.before), self.run_image(self.after)
        for name in ('automatic_other_state', 'player'):
            self.assertEqual(before[name], after[name])

    def test_mutant_without_the_state_check_is_caught(self):
        raw = bytearray(self.after)
        page = P.plan(unfixed(index('campaign_guest_transition_reset')))[0]
        # flip the stub's ``jne player`` into a no-op: an automatic caller in another state would then be cleared
        at = bytes(self.after).rfind(page[:16])
        self.assertGreater(at, 0)
        jne = bytes(raw[at:at + 64]).find(b'\x75')
        self.assertGreater(jne, 0)
        raw[at + jne:at + jne + 2] = b'\x90\x90'
        rows = self.run_image(bytes(raw))
        self.assertEqual(rows['automatic_other_state']['values'][:3], [0, 0, 0])     # the mutant is visible to this test


if __name__ == '__main__':
    unittest.main()
