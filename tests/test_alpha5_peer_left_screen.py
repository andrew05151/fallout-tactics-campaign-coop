"""Alpha 5 Checkpoint 3 PL (PO-08): the Host's presentation when the Guest leaves (``campaign_peer_left_screen``).

The six hooks run on the composed image under qemu-i386 (the expansion investigation's whole-image harness), entered with
the registers and stack the stock code hands them: the turn executor's call of the "player left" handler (the Host
records the World and its tick), the multiplayer team result's victory post (skipped for a victory that follows the
record), the end-screen constructor (GO's hook, re-pointed; GO's code always follows), the caption key, the lists and the
paint of the marked window.  The stock bytes each hook relies on and GO's whole page are proved by content, a second
application is refused, and only the six sites, the new page and the tail size fields change.  A missing toolchain or
fixture fails the test (never skipped).
"""
import struct
import unittest
from tests.layer_base import LATER_LAYERS          # the M16-M20 and final-content preparation layers follow the accepted ones
from pathlib import Path

from tests.layer_base import before, imgemu, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_alpha5_state as alpha5
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_peer_left_screen as P
from tools.campaign_session_lifecycle import offset

LAYER = 'campaign_peer_left_screen'
S = P.S
WORDS = [f' mov eax,[{S + 4 * i:#x}]' for i in range(8)]
TEST = alpha5.BLOCK + 0x5a0                  # test words (spare, outside every sub-block in use)
FILLS, BLITS, BLIT_ARG, CLOCK = (TEST + 4 * n for n in range(4))
CLEAR = ''.join(f' mov dword ptr [{S + 4 * i:#x}],0\n' for i in range(8)) + ''.join(
    f' mov dword ptr [{TEST + 4 * i:#x}],0\n' for i in range(4)) + f' mov dword ptr [{P.TICK_IMPORT:#x}],offset tick_stub\n'
DATA = '''
surface: .long surface_vt
surface_vt: .zero 0x24
 .long fill_stub
 .long blit_stub
window: .zero 0x200
other_window: .zero 0x200
world_obj: .zero 0x800
other_world: .zero 0x800
client: .zero 0x300
server: .long 0x825260
stranger: .long 0x8008d4
'''
HELPERS = f'''
fill_stub:
 inc dword ptr [{FILLS:#x}]
 ret 0x10
blit_stub:
 inc dword ptr [{BLITS:#x}]
 mov eax,[esp+4]
 mov [{BLIT_ARG:#x}],eax
 ret 0x10
tick_stub:
 mov eax,[{CLOCK:#x}]
 ret
'''
LEFT_TICK = 1234


def flags(coop, win=1):
    return f' mov dword ptr [{P.COOP:#x}],{coop}\n mov byte ptr [{P.WIN:#x}],{win}\n'


def world(world='offset world_obj', tick=LEFT_TICK):
    return (f' mov dword ptr [{P.WORLD:#x}],{world}\n mov dword ptr [world_obj+0x2eb],{tick}\n'
            f' mov dword ptr [other_world+0x2eb],{tick}\n')


def pending(stamp=1000, clock=1000):
    return f' mov dword ptr [{S + 0xc:#x}],1\n mov dword ptr [{S + 0x10:#x}],{stamp}\n mov dword ptr [{CLOCK:#x}],{clock}\n'


class Composition(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = before(LAYER)
        cls.image = through(LAYER)

    def test_one_page_after_the_special_z22_predecessor_and_a_second_application_is_refused(self):
        self.assertEqual(len(self.image), len(self.base) + hotfix.PAGE)
        self.assertEqual(product.LAYERS[product.LAYERS.index(P) - 1].__name__.rsplit('.', 1)[-1], 'campaign_special_z22')
        P.verify(self.base)
        with self.assertRaises(ValueError):
            P.verify(self.image)
        with self.assertRaises(ValueError):
            P._append(self.image)

    def test_only_the_six_sites_the_page_and_the_tail_change(self):
        machine, patches = P.plan(self.base)
        self.assertEqual(len(patches), 6)
        self.assertEqual(sorted(site for site, _ in patches), sorted(site for site, _ in P.HOOK_SPANS))
        for site, new in patches:
            at = offset(self.image, site, len(new))
            self.assertEqual(self.image[at:at + len(new)], new)
            self.assertEqual(dict(P.HOOK_SPANS)[site], len(new))
        # the two re-pointed sites are GO's: the stock bytes behind GO's jumps are not touched (the spans are exactly the old ones)
        for site in (P.SCREEN_SITE, P.PAINT_SITE):
            self.assertNotEqual(hotfix.jump_target(self.base, site), hotfix.jump_target(self.image, site))
        allowed = set()
        for site, new in patches:
            at = offset(self.image, site, len(new))
            allowed.update(range(at, at + len(new)))
        outside = [i for i in range(len(self.base)) if self.base[i] != self.image[i] and i not in allowed]
        headers = min(raw_at for _, _, raw_at, raw_size in imgemu.sections(self.base) if raw_size)
        self.assertLess(len(outside), 64)            # PE header size fields only (section and image sizes, checksum)
        self.assertTrue(all(i < headers for i in outside), [hex(i) for i in outside[:8]])

    def test_the_new_page_ends_with_jumps_into_gos_code_and_the_stock_handler(self):
        go_screen, go_paint = P.verify(self.base)
        machine, labels = P.build(hotfix.next_page_address(self.base), go_screen, go_paint)
        for site, name in ((P.LEAVE_SITE, 'leave_call'), (P.VICTORY_SITE, 'victory_line'), (P.SCREEN_SITE, 'screen'),
                           (P.CAPTION_SITE, 'caption_key'), (P.LISTS_SITE, 'lists'), (P.PAINT_SITE, 'paint')):
            self.assertEqual(hotfix.jump_target(self.image, site), labels[name], name)
        self.assertEqual(self.image[offset(self.image, P.LEAVE_SITE, 1)], 0xe8)          # still a call: the handler returns to its caller
        for label in ('screen_go', 'paint_go'):
            self.assertIn(label, labels)
        page = offset(self.image, hotfix.next_page_address(self.base), hotfix.PAGE)
        self.assertIn(b'\xe9' + hotfix.rel32(labels['screen_go'], go_screen), self.image[page:page + hotfix.PAGE])
        self.assertIn(b'\xe9' + hotfix.rel32(labels['paint_go'], go_paint), self.image[page:page + hotfix.PAGE])
        self.assertIn(b'\xe9' + hotfix.rel32(labels['leave_go'], P.LEAVE_TARGET), self.image[page:page + hotfix.PAGE])

    def test_each_stock_byte_it_relies_on_is_checked(self):
        for site, expected in ((P.LEAVE_SITE, P.LEAVE_BYTES), (P.VICTORY_SITE, P.VICTORY_BYTES), (P.CAPTION_SITE, P.CAPTION_BYTES),
                               (P.LISTS_SITE, P.LISTS_BYTES), *P.CONTEXT.items()):
            for n in range(len(expected)):
                damaged = bytearray(self.base)
                damaged[offset(damaged, site + n, 1)] ^= 0x55
                with self.assertRaises(ValueError, msg=f'{site:#x}+{n}'):
                    P.verify(bytes(damaged))

    def test_gos_two_hooks_and_its_whole_page_are_checked(self):
        go_screen, go_paint = P.verify(self.base)
        for site, size in ((P.SCREEN_SITE, 7), (P.PAINT_SITE, 6)):
            for n in range(size):
                damaged = bytearray(self.base)
                damaged[offset(damaged, site + n, 1)] ^= 0x55
                with self.assertRaises(ValueError, msg=f'{site:#x}+{n}'):
                    P.verify(bytes(damaged))
        for n in (0, 1, 0x80, 0x400, 0xfff):                      # anywhere in GO's page
            damaged = bytearray(self.base)
            damaged[offset(damaged, go_screen + n, 1)] ^= 0x55
            with self.assertRaises(ValueError, msg=f'GO page +{n:#x}'):
                P.verify(bytes(damaged))

    def test_the_state_words_are_free_before_it_and_named_in_the_state_module(self):
        self.assertEqual(S, alpha5.BLOCK + 0x580)
        self.assertEqual(P.STATE_BYTES, 0x20)
        self.assertGreaterEqual(alpha5.SIZE, 0x580 + P.STATE_BYTES)
        alpha5.verify_free(self.base, S, P.STATE_BYTES)
        alpha5.verify_free(self.base, TEST, 0x10)
        self.assertLessEqual(S + P.STATE_BYTES, alpha5.BLOCK + 0x5a0)        # the layer's words end before the tests' words

    def test_the_literal_addresses_are_the_accepted_routines_and_strings(self):
        from tools import campaign_coop_end_screen as go
        self.assertEqual((P.SCREEN_SITE, P.PAINT_SITE, P.CLOSE_BUTTON), (go.SCREEN_SITE, go.PAINT_SITE, go.CLOSE_BUTTON))
        self.assertEqual((P.COOP, P.WORLD, P.WIN, P.POST), (go.COOP, go.WORLD, go.WIN, go.POST))
        raw = self.base
        at = offset(raw, P.KEY_LEFT, 15)
        self.assertEqual(raw[at:at + 15], b'net_playerLeft\0')
        text = Path(__file__).resolve().parents[1] / 'game/app/core/locale/gui/gui_text.txt'
        self.assertTrue(text.is_file(), 'the original game text is required (not skipped)')
        self.assertIn('net_playerLeft = {Has left the game.}', text.read_text(errors='replace'))

    def test_the_tick_import_is_kernel32_get_tick_count(self):
        raw = self.base
        pe = struct.unpack_from('<I', raw, 0x3c)[0]
        sections = imgemu.sections(raw)

        def at(rva):
            for start, size, raw_at, raw_size in sections:
                if start - 0x400000 <= rva < start - 0x400000 + raw_size:
                    return raw_at + rva - (start - 0x400000)
            raise AssertionError(hex(rva))
        descriptor = at(struct.unpack_from('<I', raw, pe + 24 + 104)[0])
        found = None
        while struct.unpack_from('<I', raw, descriptor + 12)[0]:
            lookup, _, _, name, thunk = struct.unpack_from('<IIIII', raw, descriptor)
            k = 0
            while struct.unpack_from('<I', raw, at(lookup or thunk) + 4 * k)[0]:
                if 0x400000 + thunk + 4 * k == P.TICK_IMPORT:
                    entry = struct.unpack_from('<I', raw, at(lookup or thunk) + 4 * k)[0]
                    found = (raw[at(name):].split(b'\0')[0].lower(), raw[at(entry) + 2:].split(b'\0')[0])
                k += 1
            descriptor += 20
        self.assertEqual(found, (b'kernel32.dll', b'GetTickCount'))

    def test_the_two_bounds_are_the_designed_ones(self):
        """The behaviour tests derive their boundaries from the module's constants, so the constants themselves are pinned here: the leave and
        the victory it causes share one tick call (measured on Wine: the same tick, 15 allows for a few ticks of slack), and a pending victory
        reaches its end screen within the 150-tick end timer (about ten seconds) and the presentation, two minutes is a safe upper bound."""
        self.assertEqual((P.WINDOW_TICKS, P.STALE_MS), (0, 120000))

    def test_the_hook_spans_are_registered_and_only_the_departure_notice_follows(self):
        spans = product.hook_spans()
        later = product.LAYERS[product.LAYERS.index(P) + 1:]              # PO-03/07's departure_notice appends after it
        tail = sum((layer.HOOK_SPANS for layer in later), ())
        self.assertEqual(spans[len(spans) - len(tail) - len(P.HOOK_SPANS):len(spans) - len(tail)], P.HOOK_SPANS)
        self.assertEqual([layer.__name__.rsplit('.', 1)[-1] for layer in later], ['campaign_departure_notice', 'campaign_alpha5_session_guards', 'campaign_skill_check_crit'] + list(LATER_LAYERS))
        self.assertEqual(P.HOOK_SPANS, ((0x6360de, 5), (0x4fd130, 5), (0x639c67, 7), (0x639ca6, 5), (0x639edd, 5), (0x63a960, 6)))

    def test_the_launcher_reads_no_assembler(self):
        header = Path(P.__file__).read_text().split('\ndef build', 1)[0]
        self.assertNotIn('import assemble', header)
        self.assertNotIn('campaign_freeport_debrief_patch', header)


class Behaviour(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = before(LAYER)
        cls.image = through(LAYER)
        cls.go_screen = hotfix.jump_target(cls.base, P.SCREEN_SITE)
        cls.go_paint = hotfix.jump_target(cls.base, P.PAINT_SITE)

    def run_cases(self, cases, exits, record=WORDS):
        return imgemu.run(self.image, [CLEAR + case for case in cases], exits, record, data=DATA, helpers=HELPERS)

    # --- 0x6360de: the "player left" record ----------------------------------------------------------------------------------
    def leave(self, coop, server='offset server', tick=LEFT_TICK, world_ptr='offset world_obj'):
        return (flags(coop) + world(world_ptr, tick) + f' mov dword ptr [client+0x248],{server}\n mov dword ptr [{S + 0x18:#x}],0x77\n'
                f' mov eax,0x3131\n mov ecx,offset client\n mov edx,0x4444\n mov ebx,0x5555\n mov esi,0x6666\n mov edi,0x7777\n'
                f' mov ebp,0x8888\n push 38\n jmp {P.LEAVE_SITE:#x}')

    LEAVE_RECORD = [' mov eax,[stack_top-4]', ' mov eax,[stack_top-8]', ' mov eax,[regs+0]', ' mov eax,[regs+4]\n sub eax,offset client',
                    ' mov eax,[regs+8]', ' mov eax,[regs+12]', ' mov eax,[regs+24]', ' mov eax,[regs+28]', ' mov eax,[regs+20]',
                    WORDS[0] + '\n test eax,eax\n jz 1f\n sub eax,offset world_obj\n1:', WORDS[1], WORDS[2], WORDS[6]]

    def test_a_host_records_the_world_and_its_tick_and_hands_the_call_on_unchanged(self):
        rows = self.run_cases([self.leave(1)], {'handler': P.LEAVE_TARGET}, self.LEAVE_RECORD)
        row = rows[0]
        self.assertEqual((row['exit'], row['stack']), ('handler', 8))
        self.assertEqual(row['values'][:9], [38, P.LEAVE_SITE + 5, 0x3131, 0, 0x4444, 0x5555, 0x6666, 0x7777, 0x8888])
        self.assertEqual(row['values'][9:], [0, LEFT_TICK, 1, 0x77])         # the World (relative), its tick, one leave; the others untouched

    def test_a_guest_single_player_and_an_unrecognised_server_record_nothing(self):
        cases = [self.leave(1, server=0), self.leave(1, server='offset stranger'), self.leave(0), self.leave(1, world_ptr=0)]
        rows = self.run_cases(cases, {'handler': P.LEAVE_TARGET}, self.LEAVE_RECORD)
        for n, row in enumerate(rows):
            self.assertEqual((row['exit'], row['stack']), ('handler', 8), n)
            self.assertEqual(row['values'][:9], [38, P.LEAVE_SITE + 5, 0x3131, 0, 0x4444, 0x5555, 0x6666, 0x7777, 0x8888], n)
            self.assertEqual(row['values'][9:], [0, 0, 0, 0x77], n)

    # --- 0x4fd130: the victory post ----------------------------------------------------------------------------------------------
    def victory(self, coop, left_world='offset world_obj', left_tick=LEFT_TICK, tick=LEFT_TICK, world_ptr='offset world_obj',
                clock=5000, leave=True):
        record = (f' mov dword ptr [{S:#x}],{left_world}\n mov dword ptr [{S + 4:#x}],{left_tick}\n' if leave else '')
        return (flags(coop) + world(world_ptr, tick) + record + f' mov dword ptr [{CLOCK:#x}],{clock}\n'
                f' mov dword ptr [{S + 0xc:#x}],0x9\n push 0\n push 0x6060\n mov ecx,0x8080\n jmp {P.VICTORY_SITE:#x}')

    VICTORY_RECORD = WORDS[:8] + [' mov eax,[stack_top-8]', ' mov eax,[stack_top-12]', ' mov eax,[regs+4]']

    def test_a_victory_that_follows_the_leave_is_not_posted_and_is_marked_pending(self):
        cases = [self.victory(1, tick=LEFT_TICK), self.victory(1), self.victory(1, tick=LEFT_TICK + P.WINDOW_TICKS)]
        rows = self.run_cases(cases, {'next': P.VICTORY_NEXT, 'post': P.POST}, self.VICTORY_RECORD)
        for n, row in enumerate(rows):
            self.assertEqual((row['exit'], row['stack']), ('next', 0), n)            # the post's two arguments are dropped, as GO's line does
            values = row['values']
            self.assertEqual((values[0], values[3], values[4]), (0, 1, 5000), n)     # consumed record, pending, its time
            self.assertEqual((values[6], values[7]), (1, 0), n)                       # one line not posted, no screen yet
            self.assertEqual(values[1], LEFT_TICK, n)

    def test_any_other_victory_posts_as_stock_and_clears_the_record(self):
        cases = [self.victory(1, tick=LEFT_TICK + P.WINDOW_TICKS + 1),                # too late
                 self.victory(1, tick=LEFT_TICK - 1),                                 # before the leave (another run of the World's tick)
                 self.victory(1, left_world='offset other_world'),                    # another World
                 self.victory(1, world_ptr=0),                                        # no World
                 self.victory(1, leave=False)]                                        # no leave at all
        rows = self.run_cases(cases, {'next': P.VICTORY_NEXT, 'post': P.POST}, self.VICTORY_RECORD)
        page = hotfix.next_page_address(self.base)
        for n, row in enumerate(rows):
            self.assertEqual((row['exit'], row['stack']), ('post', 12), n)
            values = row['values']
            self.assertEqual((values[0], values[3], values[6]), (0, 0, 0), n)         # nothing left over, not pending, nothing skipped
            self.assertEqual((values[8], values[10]), (0x6060, 0x8080), n)            # the caller's String and the poster are handed on unchanged
            self.assertTrue(page <= values[9] < page + hotfix.PAGE, n)                # the stock call returns into the new page

    def test_single_player_and_pvp_keep_the_stock_post_and_touch_nothing(self):
        rows = self.run_cases([self.victory(0)], {'next': P.VICTORY_NEXT, 'post': P.POST}, self.VICTORY_RECORD)
        row = rows[0]
        self.assertEqual((row['exit'], row['stack']), ('post', 12))
        self.assertNotEqual(row['values'][0], 0)                                      # the recorded World is untouched outside a co-op session
        self.assertEqual(row['values'][1:8], [LEFT_TICK, 0, 9, 0, 0, 0, 0])           # so is every other word (pending 9 as set)

    # --- 0x639c67: the end-screen constructor (GO's hook, re-pointed) -----------------------------------------------------
    def screen(self, coop, win=1, argument=1, stamp=1000, clock=1000, is_pending=True):
        return (flags(coop, win) + (pending(stamp, clock) if is_pending else f' mov dword ptr [{CLOCK:#x}],{clock}\n')
                + f' mov dword ptr [{S + 0x14:#x}],0x1234\n sub esp,0x100\n mov byte ptr [esp+0x88],{argument}\n'
                f' mov dword ptr [esp+0x50],11\n mov ebp,offset window\n mov ebx,0x77\n mov ecx,0x9999\n mov edx,0x4141\n'
                f' mov esi,0x6767\n mov edi,0x7878\n jmp {P.SCREEN_SITE:#x}')

    @staticmethod
    def is_window(source):
        return f' mov eax,{source}\n cmp eax,offset window\n sete al\n movzx eax,al'

    SCREEN_RECORD = [WORDS[3], is_window.__func__(f'[{S + 0x14:#x}]'), WORDS[7], ' mov eax,[regs+4]', ' mov eax,[regs+8]', ' mov eax,[regs+12]',
                     is_window.__func__('[regs+20]'), ' mov eax,[regs+24]', ' mov eax,[regs+28]', ' mov eax,[stack_top-0x100+0x50]',
                     ' mov eax,[stack_top-0x100+0x88]\n and eax,0xff']

    def check_go(self, row, argument, n=''):
        """GO's screen hook is reached with every register, the stack and the win argument as the stock constructor has them."""
        self.assertEqual((row['exit'], row['stack']), ('go', 0x100), n)
        self.assertEqual(row['values'][3:], [0x9999, 0x4141, 0x77, 1, 0x6767, 0x7878, 11, argument], n)

    def test_a_pending_victory_that_arrives_as_a_win_screen_marks_the_window(self):
        rows = self.run_cases([self.screen(1), self.screen(1, stamp=1000, clock=1000 + P.STALE_MS)], {'go': self.go_screen}, self.SCREEN_RECORD)
        for n, row in enumerate(rows):
            self.check_go(row, 1, n)
            self.assertEqual(row['values'][:3], [0, 1, 1], n)                         # pending consumed, the window marked, one screen

    def test_every_other_end_screen_is_gos_with_no_marked_window(self):
        cases = [self.screen(1, is_pending=False),                                    # no pending victory
                 self.screen(1, argument=0),                                          # a defeat screen (win argument 0)
                 self.screen(1, win=0),                                               # no WIN flag
                 self.screen(1, clock=1000 + P.STALE_MS + 1),                         # a stale pending victory
                 self.screen(1, clock=1000 - 5)]                                      # the clock before the stamp: wraps, stale
        rows = self.run_cases(cases, {'go': self.go_screen}, self.SCREEN_RECORD)
        for n, (row, argument) in enumerate(zip(rows, (1, 0, 1, 1, 1))):
            self.check_go(row, argument, n)
            self.assertEqual(row['values'][:3], [0, 0, 0], n)

    def test_single_player_and_pvp_reach_gos_screen_with_nothing_changed(self):
        rows = self.run_cases([self.screen(0)], {'go': self.go_screen}, [WORDS[3], WORDS[5], WORDS[7]])
        self.assertEqual((rows[0]['exit'], rows[0]['stack']), ('go', 0x100))
        self.assertEqual(rows[0]['values'], [1, 0x1234, 0])                           # the pending word and the old window stay as they were

    # --- 0x639ca6 / 0x639edd: the caption key and the lists --------------------------------------------------------------------------
    def window_case(self, coop, marked, site, ebp='offset window'):
        mark = f' mov dword ptr [{S + 0x14:#x}],offset window\n' if marked else ''
        return (flags(coop) + mark + f' sub esp,0x100\n mov dword ptr [esp+0x50],11\n mov dword ptr [esp+0x54],12\n'
                f' mov dword ptr [esp+0x58],13\n mov ebp,{ebp}\n mov ebx,0x77\n jmp {site:#x}')

    def test_the_marked_window_captions_the_leave_and_every_other_window_keeps_the_victory_key(self):
        rows = self.run_cases([self.window_case(1, True, P.CAPTION_SITE), self.window_case(1, True, P.CAPTION_SITE, 'offset other_window'),
                               self.window_case(1, False, P.CAPTION_SITE), self.window_case(0, True, P.CAPTION_SITE)],
                              {'next': P.CAPTION_NEXT}, [' mov eax,[stack_top-0x100-4]', ' mov eax,[regs+12]'])
        for n, (row, key) in enumerate(zip(rows, (P.KEY_LEFT, P.KEY_VICTORY, P.KEY_VICTORY, P.KEY_VICTORY))):
            self.assertEqual((row['exit'], row['stack']), ('next', 0x104), n)
            self.assertEqual(row['values'], [key, 0x77], n)

    def test_the_marked_window_goes_straight_to_close_with_an_empty_score_vector(self):
        rows = self.run_cases([self.window_case(1, True, P.LISTS_SITE)], {'close': P.CLOSE_BUTTON, 'stock': P.LISTS_NEXT},
                              [' mov eax,[stack_top-0x100+0x50]', ' mov eax,[stack_top-0x100+0x54]', ' mov eax,[stack_top-0x100+0x58]',
                               ' mov eax,[regs+12]'])
        self.assertEqual((rows[0]['exit'], rows[0]['stack']), ('close', 0x100))
        self.assertEqual(rows[0]['values'], [0, 0, 0, 0])

    def test_every_other_window_starts_the_lists_as_stock(self):
        rows = self.run_cases([self.window_case(1, True, P.LISTS_SITE, 'offset other_window'), self.window_case(1, False, P.LISTS_SITE),
                               self.window_case(0, True, P.LISTS_SITE)], {'close': P.CLOSE_BUTTON, 'stock': P.LISTS_NEXT},
                              [' mov eax,[stack_top-0x100-4]', ' mov eax,[stack_top-0x100+0x50]', ' mov eax,[stack_top-0x100+0x54]',
                               ' mov eax,[regs+12]'])
        for n, row in enumerate(rows):
            self.assertEqual((row['exit'], row['stack']), ('stock', 0x104), n)
            self.assertEqual(row['values'], [0x102, 11, 12, 0x77], n)

    # --- 0x63a960: the paint ------------------------------------------------------------------------------------------------
    def paint(self, coop, marked, bitmap, window='window'):
        mark = f' mov dword ptr [{S + 0x14:#x}],offset window\n' if marked else ''
        return (flags(coop) + mark + f' mov dword ptr [{window}+0xfa],{bitmap}\n push offset surface\n push offset {{back}}\n'
                f' mov ecx,offset {window}\n mov ebx,0x55\n mov esi,0x66\n jmp {P.PAINT_SITE:#x}')

    PAINT_RECORD = [f' mov eax,[{BLITS:#x}]', f' mov eax,[{FILLS:#x}]', f' mov eax,[{BLIT_ARG:#x}]', ' mov eax,[regs+0]', ' mov eax,[regs+12]',
                    ' mov eax,[regs+24]', ' mov eax,[regs+4]\n cmp eax,offset window\n sete al\n movzx eax,al']

    def test_the_marked_window_draws_its_background_only(self):
        rows = self.run_cases([self.paint(1, True, 0x4440), self.paint(1, True, 0)], {'go': self.go_paint}, self.PAINT_RECORD)
        self.assertEqual((rows[0]['exit'], rows[0]['stack']), ('returned', 0))
        self.assertEqual(rows[0]['values'][:3], [1, 0, 0x4440])                       # one background blit, no translucent fill
        self.assertEqual((rows[1]['exit'], rows[1]['stack']), ('returned', 0))
        self.assertEqual(rows[1]['values'][:2], [0, 0])

    def test_every_other_window_paints_with_gos_code(self):
        rows = self.run_cases([self.paint(1, False, 0x4440), self.paint(1, True, 0x4440, 'other_window'), self.paint(0, True, 0x4440)],
                              {'go': self.go_paint}, self.PAINT_RECORD)
        for n, row in enumerate(rows):
            self.assertEqual((row['exit'], row['stack']), ('go', 8), n)               # the surface and the return address, as handed in
            self.assertEqual(row['values'][4:6], [0x55, 0x66], n)
            self.assertEqual(row['values'][6], 0 if n == 1 else 1, n)                 # ECX still the window handed in


if __name__ == '__main__':
    unittest.main()
