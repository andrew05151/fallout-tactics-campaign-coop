"""Alpha 5 Checkpoint 3 PO-01: the Guest's stall banner also evaluates in interface mode 0 (``campaign_banner_play_mode``).

The composed product image runs under qemu-i386 (the expansion investigation's whole-image harness): the layer's ``play_mode`` stub
and the REAL accepted curtain evaluator ``banner_eval`` (``0x1632183``) that it is hooked into.  The Game's interface mode
``[Game+0x156]`` is 14 after a cold Load or an encounter (the multiplayer client creates its Game in that mode) and 0 after any native
window closed (the briefing, the inventory), which is what the stock close routine writes; every open native window has another
number (briefing 11, barter 6, Recruits 8, conversation 12, inventory 1, ...) and stays excluded.  The stock bytes the hook relies on are
proved by content, a second application is refused, and only the one site, the new page and the tail size fields change.  A missing
toolchain or fixture fails the test (never skipped).
"""
from pathlib import Path
import unittest
from tests.layer_base import LATER_LAYERS          # the M16-M20 and final-content preparation layers follow the accepted ones

from tests.layer_base import before, imgemu, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_alpha5_state as alpha5
from tools import campaign_banner_play_mode as P
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

LAYER = 'campaign_banner_play_mode'
EVAL = 0x1632183                                  # campaign_loading_curtain's banner_eval (the chain head RN and BO call through)
COOP, J, TICK, D = 0x948000, 0x1581dc0, 0x7fc14c, 0x1540000
WORLD, GAME = 0x8bc564, 0x8bc384
GAME_VTABLE = 0x801ac8
HOST, GUEST = 1, 2
S = P.STATE
NOW = 100000
STALL = 2                                         # banner_eval's result for "the Host's mission World stopped" (kind 2)
DATA = f'''
now: .long {NOW}
res: .long 0
sregs: .zero 16
game: .long {GAME_VTABLE}
 .zero 0x400
world: .zero 0x400
'''
HELPERS = '''
tick_stub:
 mov eax,[now]
 ret
'''
RECORD = [' mov eax,[res]'] + [f' mov eax,[{S + 4 * i:#x}]' for i in range(4)] + [
    ' mov eax,[sregs]', ' mov eax,[sregs+4]', ' mov eax,[sregs+8]', ' mov eax,[sregs+12]', f' mov eax,[{D + 0x90:#x}]', f' mov eax,[{D + 0x94:#x}]', f' mov eax,[{D + 0x98:#x}]']


def case(mode, *, coop=1, role=GUEST, state=1, vtable=GAME_VTABLE, game=True, world=True, tick=1000, watched=1000, since=NOW - 5000, kind=2,
         now=NOW, watch=True):
    """A Guest in a mission (reconnect state 1): the evaluator's watch words say the World tick has not changed for ``now - since`` ms
    (``watch=False`` leaves the words as the previous case left them: the same Guest a moment later)."""
    words = (f' mov dword ptr [{D + 0x90:#x}],{watched}\n mov dword ptr [{D + 0x94:#x}],{since}\n mov dword ptr [{D + 0x98:#x}],{kind}\n'
             if watch else '')
    return (f' mov dword ptr [{COOP:#x}],{coop}\n mov dword ptr [{J + 4:#x}],{role}\n mov dword ptr [{J:#x}],{state}\n'
            f' mov dword ptr [{TICK:#x}],offset tick_stub\n mov dword ptr [now],{now}\n'
            f' mov dword ptr [{WORLD:#x}],' + ('offset world' if world else '0') + '\n'
            f' mov dword ptr [{GAME:#x}],' + ('offset game' if game else '0') + '\n'
            f' mov dword ptr [game],{vtable}\n mov dword ptr [game+0x156],{mode}\n mov dword ptr [world+0x2eb],{tick}\n'
            + words + ''.join(f' mov dword ptr [{S + 4 * i:#x}],0\n' for i in range(8))
            + ' mov ebx,0x11111111\n mov esi,0x22222222\n mov edi,0x33333333\n mov ebp,0x44444444\n'
            f' call {EVAL:#x}\n mov [res],eax\n mov [sregs],ebx\n mov [sregs+4],esi\n mov [sregs+8],edi\n mov [sregs+12],ebp\n')


def run(image, cases):
    rows = imgemu.run(image, cases, {}, RECORD, data=DATA, helpers=HELPERS)
    return [dict(result=r['values'][0], accepted0=r['values'][1], last=r['values'][2], refused=r['values'][3], accepted14=r['values'][4],
                 regs=tuple(r['values'][5:9]), watched=r['values'][9], since=r['values'][10], kind=r['values'][11]) for r in rows]


class Composition(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = before(LAYER)
        cls.image = through(LAYER)

    def test_one_page_after_the_checkpoint_3_predecessor_and_a_second_application_is_refused(self):
        self.assertEqual(len(self.image), len(self.base) + hotfix.PAGE)
        P.verify(self.base)
        with self.assertRaises(ValueError):
            P.verify(self.image)
        with self.assertRaises(ValueError):
            P._append(self.image)

    def test_only_the_one_site_the_page_and_the_tail_change(self):
        machine, patches = P.plan(self.base)
        self.assertEqual([(site, len(new)) for site, new in patches], [(P.SITE, 7)])
        site, new = patches[0]
        at = offset(self.image, site, len(new))
        self.assertEqual(self.image[at:at + 7], new)
        self.assertEqual(new[0], 0xe9)
        self.assertEqual(new[5:], b'\x90\x90')                             # the 7-byte compare becomes jmp + 2 nops, the evaluator's own jne follows
        changed = [i for i in range(len(self.base)) if self.base[i] != self.image[i]]
        outside = [i for i in changed if not at <= i < at + 7]
        headers = min(raw_at for _, _, raw_at, raw_size in imgemu.sections(self.base) if raw_size)
        self.assertLess(len(outside), 64)                                  # PE header size fields only (section and image sizes, checksum)
        self.assertTrue(all(i < headers for i in outside), [hex(i) for i in outside[:8]])

    def test_each_stock_byte_it_relies_on_is_checked(self):
        for address, expected in ((P.SITE, P.SITE_BYTES), *P.CONTEXT.items()):
            for k in (0, len(expected) - 1):
                damaged = bytearray(self.base)
                damaged[offset(damaged, address + k, 1)] ^= 0x55
                with self.assertRaises(ValueError, msg=hex(address + k)):
                    P.verify(bytes(damaged))

    def test_the_state_words_are_free_before_it_and_use_the_spare_sub_block(self):
        self.assertEqual(S, alpha5.BLOCK + 0x3c0)
        alpha5.verify_free(self.base, S, P.STATE_BYTES)
        self.assertGreaterEqual(S, alpha5.BOLT + 0x20)                     # after the last sub-block in use

    def test_the_hook_span_is_registered_and_in_order(self):
        spans = product.hook_spans()
        later = product.LAYERS[product.LAYERS.index(P) + 1:]              # Alpha 5 CP3 packages append after it: PO-27's patch-only assignment layout, WM's guest_map_arrows and refusal_reasons, DP's display_fit, PO-22's special_z22
        tail = sum((layer.HOOK_SPANS for layer in later), ())
        self.assertEqual(spans[len(spans) - len(tail) - len(P.HOOK_SPANS):len(spans) - len(tail)], P.HOOK_SPANS)
        self.assertEqual([layer.__name__.rsplit('.', 1)[-1] for layer in later], ['campaign_recruits_assignment_layout', 'campaign_guest_map_arrows', 'campaign_refusal_reasons', 'campaign_display_fit', 'campaign_special_z22', 'campaign_peer_left_screen', 'campaign_departure_notice', 'campaign_alpha5_session_guards', 'campaign_skill_check_crit'] + list(LATER_LAYERS))

    def test_the_launcher_reads_no_assembler(self):
        header = Path(P.__file__).read_text().split('\ndef build', 1)[0]
        self.assertNotIn('import assemble', header)
        self.assertNotIn('campaign_freeport_debrief_patch', header)

    def test_the_site_jumps_to_the_new_page(self):
        machine, labels = P.build(hotfix.next_page_address(self.base))
        site, new = P.plan(self.base)[1][0]
        self.assertEqual(site + 5 + int.from_bytes(new[1:5], 'little', signed=True), labels['play_mode'])
        self.assertLess(len(machine.rstrip(b'\0')), 0x80)                  # a few instructions


class Behaviour(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = through(LAYER)
        cls.old = before(LAYER)

    def test_modes_0_and_14_are_play_and_every_native_window_mode_stays_excluded(self):
        modes = (14, 0, 11, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 13, 15, 16, 0x80000000)
        rows = run(self.image, [case(m) for m in modes])
        old = run(self.old, [case(m) for m in modes])
        for mode, row, before_row in zip(modes, rows, old):
            with self.subTest(mode=mode):
                self.assertEqual(row['result'], STALL if mode in (0, 14) else 0)
                self.assertEqual(before_row['result'], STALL if mode == 14 else 0)          # the accepted evaluator: only 14
                self.assertEqual(row['last'], mode)
                self.assertEqual((row['accepted0'], row['accepted14'], row['refused']),
                                 (1, 0, 0) if mode == 0 else (0, 1, 0) if mode == 14 else (0, 0, 1))

    def test_the_evaluators_other_rules_are_unchanged_for_mode_0(self):
        rows = run(self.image, [case(0, since=NOW - 1799), case(0, since=NOW - 1800), case(0, watched=999), case(0, kind=1)])
        self.assertEqual([r['result'] for r in rows], [0, STALL, 0, 0])
        for changed in rows[2:]:
            self.assertEqual((changed['watched'], changed['since']), (1000, NOW))            # a changed tick or kind restarts the watch
        # the same four with mode 14 give the same answers
        again = run(self.image, [case(14, since=NOW - 1799), case(14, since=NOW - 1800), case(14, watched=999), case(14, kind=1)])
        self.assertEqual([r['result'] for r in again], [r['result'] for r in rows])

    def test_an_open_native_window_restarts_the_stall_measurement_so_a_closed_briefing_never_flashes_the_banner(self):
        # The World was held for a long time by the briefing (mode 11: the evaluator does not run its watch), then the briefing closes
        # (mode 0, same World tick).  The old measurement ("unchanged since NOW - 20 s") must not carry over.
        rows = run(self.image, [case(11, since=NOW - 20000),
                                case(0, watch=False, now=NOW + 16),                  # the first frame after the close
                                case(0, watch=False, now=NOW + 16 + 1799),
                                case(0, watch=False, now=NOW + 16 + 1800)])
        self.assertEqual([r['result'] for r in rows], [0, 0, 0, STALL])
        self.assertEqual(rows[0]['kind'], 0)                                               # the excluded mode cleared the watched kind
        self.assertEqual((rows[1]['kind'], rows[1]['since'], rows[1]['watched']), (2, NOW + 16, 1000))
        # the accepted evaluator, which also refuses mode 11 but writes nothing, would have painted the banner on the first frame
        old = run(self.old, [case(14, since=NOW - 20000), case(14, watch=False, now=NOW + 16)])
        self.assertEqual([r['result'] for r in old], [STALL, STALL])
        # every excluded mode restarts it; modes 0 and 14 never write the watch words themselves
        for mode in (1, 6, 8, 11, 12):
            self.assertEqual(run(self.image, [case(mode)])[0]['kind'], 0, mode)
        for mode in (0, 14):
            row = run(self.image, [case(mode, since=NOW - 100)])[0]
            self.assertEqual((row['kind'], row['since'], row['watched']), (2, NOW - 100, 1000))

    def test_nothing_else_changes_for_a_host_a_single_player_game_a_map_state_or_an_unreadable_game(self):
        cases = [case(0, role=HOST), case(0, coop=0), case(0, state=2), case(0, state=3), case(0, state=0), case(0, game=False),
                 case(0, world=False), case(0, vtable=0x801ac9)]
        for row in run(self.image, cases):
            self.assertEqual(row['result'], 0)
            self.assertEqual((row['accepted0'], row['last'], row['refused'], row['accepted14']), (0, 0, 0, 0))   # the mode test is never reached

    def test_the_evaluators_saved_registers_survive(self):
        for row in run(self.image, [case(0), case(14), case(11)]):
            self.assertEqual(row['regs'], (0x11111111, 0x22222222, 0x33333333, 0x44444444))

    def test_the_stub_keeps_the_ordering_of_the_flags_for_every_mode(self):
        # The evaluator's own ``jne be_off`` follows the stub: equal means "go on".  Probed directly: jump to the stub and read ZF.
        machine, labels = P.build(hotfix.next_page_address(self.old))
        modes = (14, 0, 11, 1, 0xffffffff)
        cases = [f' mov dword ptr [game+0x156],{mode}\n mov edx,offset game\n jmp {labels["play_mode"]:#x}\n' for mode in modes]
        rows = imgemu.run(self.image, cases, {'next': P.NEXT}, (' mov eax,[kept_flags]',), data=DATA, helpers=HELPERS)
        for mode, row in zip(modes, rows):
            self.assertEqual(row['exit'], 'next')
            self.assertEqual(bool(row['values'][0] & 0x40), mode in (0, 14), mode)           # ZF


if __name__ == '__main__':
    unittest.main()
