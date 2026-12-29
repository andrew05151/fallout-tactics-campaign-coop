"""Layer campaign_curtain_backbuffer: the raised curtain and the Guest banner paint the BACK buffer and are shown by the engine's full present
(the frame hook of the real shipped bytes under qemu-i386, with recording DirectDraw and GDI stubs).

run (from the repository root):  python3 -m unittest tests.test_alpha4_curtain_backbuffer
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import imgemu, before, through, unfixed, index     # noqa: E402

from tools import campaign_curtain_backbuffer as R     # noqa: E402
from tools import campaign_loading_curtain as curtain            # noqa: E402

D, J, Q = curtain.DATA, curtain.J, curtain.Q
FRAME_HOOK = curtain.FRAME_HOOK
EXITS = {'skip': curtain.FRAME_SKIP, 'full': curtain.FRAME_FULL, 'normal': curtain.FRAME_NORMAL}
WORLD, GAME = 0x8bc564, 0x8bc384

DATA = '''
display: .zero 0x195
 .long back_surface
 .long primary_surface
 .zero 64
back_surface: .long vtable
 .long 0xbac0
primary_surface: .long vtable
 .long 0x9817
vtable: .zero 0x44
 .long getdc
 .zero 0x20
 .long releasedc
 .zero 64
bitmap: .ascii "BM"
 .long 1440054, 0, 54, 40, 800, 600
 .word 1, 24
 .long 0, 0, 0, 0, 0, 0
 .zero 64
clock: .long 100000
dc_surface: .long 0
release_surface: .long 0
dib_x: .long 0x7777
dib_y: .long 0x7777
text_x: .long 0x7777
text_y: .long 0x7777
texts: .long 0
world: .zero 0x800
game: .long 0x801ac8
 .zero 0x200
'''
HELPERS = '''
tick: mov eax,[clock]
 ret
getdc:                       # (this, HDC*) stdcall
 mov eax,[esp+4]
 mov [dc_surface],eax
 mov eax,[esp+8]
 mov dword ptr [eax],0x4dc
 xor eax,eax
 ret 8
releasedc:
 mov eax,[esp+4]
 mov [release_surface],eax
 xor eax,eax
 ret 8
setdib:                      # (hdc, x, y, w, h, ...) 12 arguments
 mov eax,[esp+8]
 mov [dib_x],eax
 mov eax,[esp+12]
 mov [dib_y],eax
 mov eax,600
 ret 48
two: mov eax,1
 ret 8
textout:                     # (hdc, x, y, text, length)
 cmp dword ptr [texts],0
 jne counted
 mov eax,[esp+8]
 mov [text_x],eax
 mov eax,[esp+12]
 mov [text_y],eax
counted:
 inc dword ptr [texts]
 mov eax,1
 ret 20
'''
RECORD = ('mov eax,[dc_surface]', 'mov eax,[release_surface]', 'mov eax,[dib_x]', 'mov eax,[dib_y]', 'mov eax,[regs+4]',
          'mov eax,[regs+24]', 'mov eax,[texts]', 'mov eax,[text_x]', 'mov eax,[text_y]', f'mov eax,[{D + curtain.O_STATE:#x}]')
NAMES = ('dc_surface', 'release_surface', 'dib_x', 'dib_y', 'ecx', 'esi', 'texts', 'text_x', 'text_y', 'state')


def common(tick):
    """Assets loaded (GDI slots, fonts, an 800x600x24 bitmap), co-op on, the clock, a client rectangle at (310, 170)."""
    gdi = ''.join(f' mov dword ptr [{D + 4 * i:#x}],offset {name}\n'
                  for i, name in enumerate(('setdib', 'two', 'two', 'two', 'textout', 'two', 'two')))
    return (gdi + f' mov dword ptr [{D + curtain.O_LOAD:#x}],1\n mov dword ptr [{D + curtain.O_BMP:#x}],offset bitmap\n'
            f' mov dword ptr [{D + curtain.O_GOT:#x}],1440054\n mov dword ptr [{D + curtain.O_FONT_T:#x}],1\n'
            f' mov dword ptr [{D + curtain.O_FONT_B:#x}],1\n mov dword ptr [{curtain.TICK:#x}],offset tick\n'
            f' mov dword ptr [clock],{tick}\n mov dword ptr [{curtain.COOP_MODE:#x}],1\n mov dword ptr [0x8bdd2c],0\n'
            # every destination-art slot is marked failed, so the art layers fall back to the loaded bitmap (no file calls)
            + ''.join(f' mov dword ptr [{D + 0xd0 + 4 * i:#x}],-1\n' for i in range(1, 8))
            + ' mov dword ptr [dc_surface],0\n mov dword ptr [release_surface],0\n mov dword ptr [dib_x],0x7777\n'
            ' mov dword ptr [dib_y],0x7777\n mov dword ptr [texts],0\n')


ENTER = (' sub esp,0x90\n mov dword ptr [esp+0x54],310\n mov dword ptr [esp+0x58],170\n mov dword ptr [esp+0x5c],1110\n'
         ' mov dword ptr [esp+0x60],770\n mov esi,offset display\n mov eax,[esi+0x195]\n mov ecx,[esi+0x19d]\n'
         f' mov ebp,310\n mov ebx,170\n jmp {FRAME_HOOK:#x}\n')


def curtain_case(tick):
    """Guest, reconnect state 5 (inside the transition window): the curtain raises and paints."""
    return common(tick) + f' mov dword ptr [{J:#x}],5\n mov dword ptr [{J + 4:#x}],2\n mov dword ptr [{J + 504:#x}],1\n' + ENTER


def banner_case():
    """Guest in a mission whose Host stopped simulating: the banner paints on the second frame, 2 s after the first."""
    state = (f' mov dword ptr [{J:#x}],1\n mov dword ptr [{J + 4:#x}],2\n mov dword ptr [{WORLD:#x}],offset world\n'
             f' mov dword ptr [{GAME:#x}],offset game\n mov dword ptr [game+0x156],14\n mov dword ptr [world+0x2eb],77\n'
             f' mov dword ptr [{D + curtain.O_STATE:#x}],0\n mov dword ptr [{D + curtain.O_WAS:#x}],0\n')
    return common(200000) + state + ENTER, common(202000) + state + ENTER


class CurtainBackBuffer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = before('campaign_curtain_backbuffer')
        cls.after = through('campaign_curtain_backbuffer')

    def run_image(self, raw):
        first, second = banner_case()
        cases = [curtain_case(100000), curtain_case(100100), curtain_case(100400), first, second]
        rows = imgemu.run(raw, cases, EXITS, RECORD, data=DATA, helpers=HELPERS)
        return [dict(zip(NAMES, row['values']), exit=row['exit']) for row in rows]

    def test_before_paints_the_primary_and_skips_the_present(self):
        raised, quiet, repaint, _, banner = self.run_image(self.before)
        for row in (raised, repaint):
            self.assertEqual(row['exit'], 'skip')
            self.assertEqual((row['dib_x'], row['dib_y']), (310, 170))                # the window's screen origin
        self.assertEqual(quiet['exit'], 'skip')
        self.assertEqual(banner['exit'], 'skip')
        self.assertEqual((banner['text_x'], banner['text_y']), (310 + 250, 170 + 10))

    def test_after_paints_the_back_buffer_and_presents_it(self):
        primary_before = self.run_image(self.before)[0]['dc_surface']
        raised, quiet, repaint, idle, banner = self.run_image(self.after)
        for row in (raised, repaint):
            self.assertEqual(row['exit'], 'full')
            self.assertNotEqual(row['dc_surface'], primary_before)                    # GetDC on the back buffer
            self.assertEqual(row['dc_surface'], row['release_surface'])
            self.assertEqual(row['dc_surface'], row['ecx'])                           # and that surface is the blit source
            self.assertEqual((row['dib_x'], row['dib_y']), (0, 0))
            self.assertEqual(row['state'], 1)
            self.assertGreater(row['texts'], 3)
        self.assertEqual(quiet['exit'], 'skip')                                       # 100 ms later: no paint, no present
        self.assertEqual(quiet['dc_surface'], 0)
        self.assertEqual(idle['exit'], 'normal')                                      # banner not due yet: the engine presents
        self.assertEqual(banner['exit'], 'full')
        self.assertEqual(banner['dc_surface'], banner['ecx'])
        self.assertEqual((banner['text_x'], banner['text_y']), (250, 10))

    def test_same_content_is_drawn(self):
        before, after = self.run_image(self.before), self.run_image(self.after)
        for a, b in zip(before, after):
            self.assertEqual(a['texts'], b['texts'])
            self.assertEqual(a['state'], b['state'])
            self.assertEqual(a['esi'], b['esi'])


if __name__ == '__main__':
    unittest.main()
