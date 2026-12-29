"""M16-M20 stream C: the co-op campaign victory screen (``campaign_victory_screen``).

Runs the layer on the composed Hotfix 1 image under qemu-i386 (the whole-image harness), entered with the registers and the stack
the stock end-screen constructor hands the hook.  A missing toolchain fails the test (never skipped).
"""
import struct
import unittest

from tests.layer_base import imgemu, through
from tools import campaign_alpha5_state as alpha5
from tools import campaign_coop_end_screen as G
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_victory_screen as V
from tools.campaign_session_lifecycle import offset

BASE = 'campaign_skill_check_crit'                    # the newest layer of the Hotfix 1 image
TEST = alpha5.BLOCK + 0x3e0
STRING_ARG, PLAYS = TEST, TEST + 4
GO = G.GAMEOVER
PEER = V.PEER_LEFT
TICK_IMPORT = 0x7fc14c
WORDS = [f' mov eax,[{GO + 4 * i:#x}]' for i in range(8)]
CLEAR = ''.join(f' mov dword ptr [{GO + 4 * i:#x}],0\n' for i in range(8)) + ''.join(
    f' mov dword ptr [{PEER + 4 * i:#x}],0\n' for i in range(8)) + ''.join(
    f' mov dword ptr [{TEST + 4 * i:#x}],0\n' for i in range(2)) + f' mov dword ptr [{TICK_IMPORT:#x}],offset tick_stub\n'
HELPERS = '''
tick_stub:
 mov eax,1000
 ret
'''
PATCHES = [(G.STRING, bytes.fromhex('8b542404') + b'\x89\x15' + struct.pack('<I', STRING_ARG) + bytes.fromhex('c20800')),
           (G.PLAY, b'\xff\x05' + struct.pack('<I', PLAYS) + bytes.fromhex('c20c00'))]
RECORD = WORDS[:6] + [f' mov eax,[{STRING_ARG:#x}]', f' mov eax,[{PLAYS:#x}]', ' mov eax,[regs+12]',
                      ' mov eax,[stack_top-0x100+0x50]', ' mov eax,[stack_top-0x100+0x54]',
                      ' mov eax,[stack_top-0x100+0x58]', ' mov eax,[regs+0]', f' mov eax,[{PEER + 0x14:#x}]']


def screen(coop, *, win=0, argument=1, pending=0):
    return (f' mov dword ptr [{G.COOP:#x}],{coop}\n mov byte ptr [{G.DEATH:#x}],0\n mov byte ptr [{G.FAIL:#x}],0\n'
            f' mov byte ptr [{G.WIN:#x}],{win}\n mov dword ptr [{PEER + 0xc:#x}],{pending}\n'
            f' mov dword ptr [{PEER + 0x10:#x}],1000\n mov dword ptr [{PEER + 0x14:#x}],0x1234\n sub esp,0x100\n'
            f' mov byte ptr [esp+0x88],{argument}\n mov dword ptr [esp+0x50],11\n mov dword ptr [esp+0x54],12\n'
            f' mov dword ptr [esp+0x58],13\n mov ebp,0x5150\n mov ebx,0x77\n mov ecx,0x9999\n jmp {V.SCREEN_SITE:#x}')


class Victory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = through(BASE)
        cls.image = V._append(cls.base)

    def run_cases(self, cases):
        return imgemu.run(self.image, [CLEAR + case for case in cases], {'close': G.CLOSE_BUTTON, 'stock': G.SCREEN_NEXT},
                          RECORD, data='', helpers=HELPERS, patches=PATCHES)

    def test_one_page_after_the_peer_left_layer_and_a_second_application_is_refused(self):
        self.assertEqual(len(self.image) - len(self.base), hotfix.PAGE)
        with self.assertRaises(ValueError):
            V._append(self.image)
        site = offset(self.base, V.SCREEN_SITE, V.SCREEN_BYTES)
        changed = [i for i in range(len(self.base)) if self.base[i] != self.image[i]]
        self.assertEqual([i for i in changed if i >= 0x1000 and not site <= i < site + V.SCREEN_BYTES], [])    # the jump and PE sizes only

    def test_the_hook_span_is_the_peer_left_jump(self):
        self.assertEqual(V.HOOK_SPANS, ((G.SCREEN_SITE, 7),))
        at = offset(self.image, V.SCREEN_SITE, 7)
        self.assertEqual(self.image[at], 0xe9)
        self.assertEqual(self.image[at + 5:at + 7], b'\x90\x90')

    def test_a_co_op_campaign_victory_plays_the_end_music_and_shows_only_close(self):
        row, = self.run_cases([screen(1, win=1)])
        shown, last, window, _, _, world = row['values'][:6]
        text, plays, ebx, list0, list1, list2 = row['values'][6:12]
        self.assertEqual(row['exit'], 'close')
        self.assertEqual(row['stack'], 0x100)
        self.assertEqual((shown, last, window, world), (1, V.VICTORY_KIND, 0x5150, 0))
        self.assertEqual((text, plays), (V.VICTORY_MUSIC, 1))
        self.assertEqual((ebx, list0, list1, list2), (0, 0, 0, 0))
        self.assertEqual(row['values'][-1], 0)                     # the peer-left window record is cleared

    def test_music_is_the_single_player_victory_track(self):
        data = self.image
        at = offset(data, V.VICTORY_MUSIC, 22)
        self.assertEqual(data[at:at + 22], b'battle/MX_END_VCT.MP3\x00')

    def test_pvp_a_defeat_a_leave_victory_and_an_undecided_end_keep_the_earlier_screens(self):
        rows = self.run_cases([screen(0, win=1), screen(1, win=1, argument=0), screen(1, win=0), screen(1, win=1, pending=1)])
        for row in rows:
            self.assertEqual(row['exit'], 'stock')
            self.assertEqual(row['stack'], 0x100)
            self.assertEqual(row['values'][0], 0)                  # GO's defeat window was not shown
            self.assertEqual(row['values'][7], 0)                  # no music
            self.assertEqual(row['values'][8:12], [0x77, 11, 12, 13])
        self.assertEqual(rows[3]['values'][-1], 0x5150)            # the peer-left layer marked the window as it always does


if __name__ == '__main__':
    unittest.main()
