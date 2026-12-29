"""``campaign_character_modal_stale``: the re-pointed registration call of ``setMode``'s Character case, run as shipped bytes under
qemu-i386 on the composed product image through this layer.  Native evidence: ``poc/alpha4/ALPHA4_WINDOWS_VERIFICATION_REPORT.md``
(Character screen, shared barter and Escape).
"""
import unittest

from tests.layer_base import accepted_layers
from tests.layer_base import before, imgemu, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_character_modal_stale as L
from tools.campaign_session_lifecycle import offset

DATA = '''
game: .zero 0x200
world: .zero 0x800
'''
STALE = 0x5ca1e000


def case(*, coop=1, world=True, flag=1, mode=12, screen=STALE):
    """The state when the Character constructor has returned: ESI = GameMain, the mode word as left by whatever ran under the loop."""
    words = [(L.COOP, coop), (L.WORLD, 'offset world' if world else 0), ('game+0x156', mode), ('game+0x12e', screen)]
    text = ''.join(f' mov dword ptr [{a if isinstance(a, str) else hex(a)}],{v}\n' for a, v in words)
    return (text + f' mov byte ptr [world+0x7c9],{flag}\n mov esi,offset game\n mov ecx,0x44444444\n mov edx,0x22222222\n mov ebx,0x33333333\n'
            ' mov ebp,0x55555555\n mov edi,0x66666666\n mov eax,0x11111111\n push 0x7777777\n push 0x8888888\n jmp ' + hex(L.SITE) + '\n')


RECORD = (' mov eax,[game+0x12e]', ' mov eax,[regs]', ' mov eax,[regs+4]', ' mov eax,[regs+8]', ' mov eax,[regs+12]', ' mov eax,[regs+20]',
          ' mov eax,[regs+24]', ' mov eax,[regs+28]', ' mov eax,[regs+16]')
# regs: eax ecx edx ebx esp ebp esi edi (the harness order)


class Guard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = through('campaign_character_modal_stale')
        cls.stock = before('campaign_character_modal_stale')

    def run_cases(self, cases):
        return imgemu.run(self.image, cases, {'registered': L.REGISTER, 'returned': 0x4724d6}, RECORD, data=DATA, helpers='')

    def test_the_layer_changes_one_call_and_appends_one_page(self):
        old, new = self.stock, self.image
        self.assertEqual(len(new), len(old) + 4096)
        at = offset(old, L.SITE, 5)
        differing = [i for i in range(0x1000, len(old)) if new[i] != old[i]]
        self.assertTrue(set(differing) <= set(range(at + 1, at + 5)), 'only the call displacement and the tail size fields differ')
        self.assertIs(accepted_layers()[-23], L)
        self.assertEqual(L.HOOK_SPANS, ((L.SITE, 5),))

    def test_a_replaced_screen_drops_the_stale_completion(self):
        for mode in (1, 2, 4, 6, 11, 12, 14):
            with self.subTest(mode=mode):
                row, = self.run_cases([case(mode=mode)])
                self.assertEqual(row['exit'], 'returned', 'the call is skipped and returns to the next instruction')
                screen, eax, ecx, edx, ebx, ebp, esi, edi, esp_slot = row['values']
                self.assertEqual(screen, 0, 'the stale screen pointer is cleared')
                self.assertEqual([ecx, edx, ebx, ebp, edi], [0x44444444, 0x22222222, 0x33333333, 0x55555555, 0x66666666])
                self.assertEqual(row['stack'], 0, 'the two arguments of the routine are consumed (ret 8)')

    def test_the_closed_or_current_screen_runs_the_stock_registration(self):
        for name, form in {'closed itself (mode 0)': dict(mode=0), 'still current (mode 3)': dict(mode=3), 'single player': dict(coop=0),
                           'no world': dict(world=False), 'world not co-op': dict(flag=0)}.items():
            with self.subTest(name=name):
                row, = self.run_cases([case(**form)])
                self.assertEqual(row['exit'], 'registered')
                screen, eax, ecx, edx, ebx, ebp, esi, edi, esp_slot = row['values']
                self.assertEqual(screen, STALE, 'the pointer the stock code stored is untouched')
                self.assertEqual([eax, ecx, edx, ebx, ebp, edi], [0x11111111, 0x44444444, 0x22222222, 0x33333333, 0x55555555, 0x66666666])
                self.assertEqual(row['stack'], 12, 'the return address and both arguments are still on the stack')


if __name__ == '__main__':
    unittest.main()
