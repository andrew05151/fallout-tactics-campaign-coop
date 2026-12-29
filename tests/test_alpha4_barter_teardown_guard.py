"""``campaign_barter_teardown_guard``: the barter window destructor's re-pointed call, run as shipped bytes under qemu-i386 on the
composed product image through this layer.  Native evidence: ``poc/alpha4/disconnect/SONNET_HANDOFF.md`` and the integration report.
"""
import unittest

from tests.layer_base import accepted_layers
from tests.layer_base import before, imgemu, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_barter_teardown_guard as L

BODY, SITE_RETURN, AFTER_CLEAR = 0x454f58, 0x454f7b, 0x4552f8
DATA = '''
window: .zero 0x200
'''
# The destructor is entered as its deleting stub enters it (ECX = the window), just past its exception-frame prologue (qemu-user has
# no FS segment): the three pushes and the ``sub esp,0x14`` of 0x454f40..0x454f55 are made here, so the frame is the native one.
# The three barter handles hold stale values.
ENTER = (f' mov dword ptr [0x8bc210],0x00070123\n mov dword ptr [0x8bc20c],0x00090456\n mov dword ptr [0x8bc204],0x000b0789\n'
         f' mov ecx,offset window\n mov ebx,0x11111111\n mov ebp,0x22222222\n push offset {{back}}\n push 0xffffffff\n push 0x7bfd90\n push 0\n sub esp,0x14\n jmp {BODY:#x}\n')
RECORD = (' mov eax,[regs+12]', ' mov eax,[regs+20]', ' mov eax,[regs+16]', ' mov eax,[0x8bc210]', ' mov eax,[0x8bc20c]', ' mov eax,[0x8bc204]',
          ' mov eax,[regs+16]\n mov eax,[eax]', ' mov eax,offset window')


class Guard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = through('campaign_barter_teardown_guard')
        cls.stock = before('campaign_barter_teardown_guard')

    def run_cases(self, image, exits):
        cases = [f' mov dword ptr [{L.GAME_MAIN:#x}],0\n' + ENTER, f' mov dword ptr [{L.GAME_MAIN:#x}],0x12345678\n' + ENTER]
        return imgemu.run(image, cases, exits, RECORD, data=DATA)

    def test_the_layer_changes_one_call_and_appends_one_page(self):
        old, new = self.stock, self.image
        self.assertEqual(len(new), len(old) + 4096)
        differing = [i for i in range(len(old)) if new[i] != old[i]]
        from tools.campaign_session_lifecycle import offset
        at = offset(old, L.SITE, 5)
        header = [i for i in differing if i < 0x1000]
        self.assertTrue(set(differing) - set(header) <= set(range(at + 1, at + 5)), 'only the call displacement and the tail size fields differ')
        self.assertIs(accepted_layers()[-25], L)                                # one later tail layer: the speech native-close guard
        self.assertEqual(new[at], 0xe8)
        self.assertEqual(L.HOOK_SPANS, ((L.SITE, 5),))

    def test_gamemain_gone_skips_every_trader_call_and_reaches_the_tail(self):
        # exits: the original callee (must NOT be reached), the tail after the handle clears (must be reached)
        gone, live = self.run_cases(self.image, {'offers': L.RETURN_OFFERS, 'tail': AFTER_CLEAR})
        self.assertEqual(gone['exit'], 'tail')
        ebx, ebp, esp, a, b, c, top, window = gone['values']
        self.assertEqual((ebx, ebp), (0, window), 'the tail runs with EBX = 0 and EBP = the window')
        self.assertEqual((a & 0xffffffff, b, c), (0, 0, 0), 'the three barter handles are zeroed by the destructor tail')
        # ESP at the tail equals ESP at the call site: measured on the live path of the same image below
        self.assertEqual(live['exit'], 'offers')
        self.assertEqual(live['values'][6], SITE_RETURN, 'the live path enters 0x4569a0 with the original return address')
        self.assertEqual(live['values'][0:2], [0, window])
        self.assertEqual(esp, live['values'][2] + 4, 'tail ESP = call-site ESP (the live exit is one return address deeper)')
        self.assertEqual(live['values'][3:6], [0x00070123, 0x00090456, 0x000b0789], 'nothing is touched before the original callee')

    def test_without_the_layer_the_destructor_enters_the_trader_lookup_with_gamemain_gone(self):
        gone, live = self.run_cases(self.stock, {'offers': L.RETURN_OFFERS, 'tail': AFTER_CLEAR})
        self.assertEqual((gone['exit'], live['exit']), ('offers', 'offers'))        # the unguarded path that faults natively


if __name__ == '__main__':
    unittest.main()
