"""Layer campaign_host_transition_reset: the entry-Host confirmation runs the interaction reset and nothing else
changes (shipped bytes under qemu-i386).

run (from the repository root):  python3 -m unittest tests.test_alpha4_host_transition_reset
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import imgemu, before, through                      # noqa: E402
from tools import campaign_host_transition_reset as L                     # noqa: E402
from tools import campaign_hotfix_layer as hotfix                         # noqa: E402
from tools.campaign_session_lifecycle import offset                       # noqa: E402

M = 'campaign_host_transition_reset'
S, CTX, H = 0xa45000, L.CONTEXT, L.H
CASE = (f' mov dword ptr [{S:#x}],2\n mov dword ptr [{S + 4:#x}],0x2fa7218\n mov dword ptr [{S + 600:#x}],2\n'
        f' mov dword ptr [0x945000],2\n mov dword ptr [0xd12400],4\n mov dword ptr [{CTX:#x}],1\n'
        f' mov dword ptr [{H:#x}],1\n mov dword ptr [{H + 20:#x}],6\n mov ebx,0x1234\n mov esi,0x5678\n mov edi,0x9abc\n'
        f' mov ecx,0x77\n stc\n jmp {L.SITE:#x}\n')
RECORD = (f'mov eax,[{S:#x}]', f'mov eax,[{S + 4:#x}]', f'mov eax,[{S + 600:#x}]', 'mov eax,[0x945000]',
          'mov eax,[0xd12400]', f'mov eax,[{CTX:#x}]', f'mov eax,[{H:#x}]', f'mov eax,[{H + 20:#x}]', 'mov eax,[regs+4]',
          'mov eax,[regs+12]', 'mov eax,[regs+24]', 'mov eax,[regs+28]', 'mov eax,[kept_flags]\n and eax,1')


class HostTransitionReset(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = before(M), through(M)

    def run_image(self, raw):
        return imgemu.run(raw, [CASE], {'next': L.SITE + len(L.OLD)}, RECORD)[0]

    def test_before_the_stale_page_survives(self):
        row = self.run_image(self.before)
        self.assertEqual(row['exit'], 'next')
        self.assertEqual(row['values'][:8], [2, 0x2fa7218, 2, 2, 4, 1, 1, 7])

    def test_after_the_page_is_idle_and_the_confirmation_continues_unchanged(self):
        old, row = self.run_image(self.before), self.run_image(self.after)
        self.assertEqual(row['exit'], 'next')
        self.assertEqual(row['values'][:5], [0, 0, 0, 0, 0])
        self.assertEqual(row['values'][5:8], [1, 1, 7])            # context kept, armed count advanced once
        self.assertEqual(row['values'][8:], old['values'][8:])     # registers and the carry flag
        self.assertEqual(row['stack'], old['stack'])

    def test_it_calls_the_same_chain_as_the_player_reset(self):
        self.assertEqual(L.verify(self.before), hotfix.jump_target(self.before, L.RESET_CALL))

    def test_an_image_with_another_confirmation_is_refused(self):
        raw = bytearray(self.before)
        raw[offset(raw, L.SITE, 1)] = 0x90
        with self.assertRaises(ValueError):
            L.verify(bytes(raw))


if __name__ == '__main__':
    unittest.main()
