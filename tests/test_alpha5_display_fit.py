"""Alpha 5 Checkpoint 3 PO-21: the loading curtain and the Guest banner follow the live screen size (``campaign_display_fit``).

The composed product image runs under qemu-i386 (the expansion investigation's whole-image harness).  The layer's two wrappers are entered
with a fake display object (client size at ``+0x1c4`` / ``+0x1c8``, a fake DirectDraw back buffer at ``+0x195`` whose ``Blt`` slot is a
recording stub) and control is caught where it would continue into the accepted back-buffer wrappers (``draw_back`` and ``banner_back``,
caught by the harness at their entry), so the draw origin words they will read, the arguments, the stack and the Blt are checked.  The stock
bytes the hooks rely on are proved by content, a second application is refused, and only the two call sites, the new page and the tail size
fields change.  A missing toolchain or fixture fails the test (never skipped).

Neon remediation B, L2: the layer also re-points the three ``mov esi,offset s_d_*`` operands of the accepted curtain page whose detail lines
clipped at 800x600 to shorter strings of its own page.  The accepted curtain's own ``detail`` routine runs on the composed image under
qemu-i386 (the Guest's "Searching" row, the Host's and Guest's "Ready" and "Saving" rows) and its output is read back.
"""
from pathlib import Path
import unittest
from tests.layer_base import LATER_LAYERS          # the M16-M20 and final-content preparation layers follow the accepted ones

from tests.layer_base import before, imgemu, through
from tools import campaign_alpha5_state as alpha5
from tools import campaign_alpha31_hotfix as product
from tools import campaign_curtain_backbuffer as backbuffer
from tools import campaign_display_fit as P
from tools import campaign_edge_gate as edge_gate
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_loading_curtain as curtain
from tools.campaign_session_lifecycle import offset

LAYER = 'campaign_display_fit'
S = P.S
ZR = P.ZERO_RECT
DISPLAY_BYTES = 0x400
DATA = f'''
display: .zero 0x1c4
 .long 800
 .long 600
 .zero 0x240
surface: .long vtable
vtable: .zero 0x14
 .long blt_stub
 .zero 0x40
blt_calls: .long 0
blt_flags: .long 0
blt_size: .long 0
blt_color: .long 0
blt_dest: .long 0
blt_src: .long 0
blt_srcrect: .long 0
blt_result: .long 0
'''
HELPERS = '''
blt_stub:
 inc dword ptr [blt_calls]
 mov eax,[esp+8]
 mov [blt_dest],eax
 mov eax,[esp+12]
 mov [blt_src],eax
 mov eax,[esp+16]
 mov [blt_srcrect],eax
 mov eax,[esp+20]
 mov [blt_flags],eax
 mov edx,[esp+24]
 mov eax,[edx]
 mov [blt_size],eax
 mov eax,[edx+0x50]
 mov [blt_color],eax
 mov ecx,[edx+4]
 or [blt_color],ecx                       # any other stray word of the DDBLTFX would show here too
 mov eax,[blt_result]
 ret 24
'''
RECORD = [f' mov eax,[{ZR:#x}]', f' mov eax,[{ZR + 4:#x}]'] + [f' mov eax,[{S + 4 * i:#x}]' for i in range(7)] + [
    ' mov eax,[blt_calls]', ' mov eax,[blt_flags]', ' mov eax,[blt_size]', ' mov eax,[blt_color]', ' mov eax,[blt_dest]',
    ' mov eax,[blt_src]', ' mov eax,[blt_srcrect]', ' mov eax,[regs+12]', ' mov eax,[regs+24]', ' mov eax,[regs+28]', ' mov eax,[regs+20]']


def case(entry, width, height, *, surface=True, blt=0, kind=None):
    """Enter ``draw_fit`` / ``banner_fit`` as the frame hook's call does: cdecl (display, rect[, kind]) with a return address."""
    arguments = (' push 0x5a5a\n' if kind is not None else '') + ' push 0x4000000\n push offset display\n'
    return (f' mov dword ptr [display+0x1c4],{width}\n mov dword ptr [display+0x1c8],{height}\n'
            f' mov dword ptr [display+0x195],' + ('offset surface' if surface else '0') + '\n'
            f' mov dword ptr [blt_result],{blt}\n mov dword ptr [{ZR:#x}],0x7777\n mov dword ptr [{ZR + 4:#x}],0x8888\n'
            + ''.join(f' mov dword ptr [{S + 4 * i:#x}],0\n' for i in range(8))
            + ' mov dword ptr [blt_calls],0\n mov ebx,0x11111111\n mov esi,0x22222222\n mov edi,0x33333333\n mov ebp,0x44444444\n'
            + arguments + f' push offset 0x1\n jmp {entry:#x}\n')


def run(image, labels, cases):
    exits = {'draw_back': labels['draw_back'], 'banner_back': labels['banner_back']}
    rows = imgemu.run(image, cases, exits, RECORD, data=DATA, helpers=HELPERS)
    return [dict(exit=r['exit'], stack=r['stack'], x=r['values'][0], y=r['values'][1], state=tuple(r['values'][2:9]),
                 blt=tuple(r['values'][9:16]), regs=tuple(r['values'][16:20])) for r in rows]


class Composition(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = before(LAYER)
        cls.image = through(LAYER)

    def test_one_page_after_the_predecessor_and_a_second_application_is_refused(self):
        self.assertEqual(len(self.image), len(self.base) + hotfix.PAGE)
        P.verify(self.base)
        with self.assertRaises(ValueError):
            P.verify(self.image)
        with self.assertRaises(ValueError):
            P._append(self.image)

    def test_only_the_three_call_sites_the_three_curtain_operands_the_page_and_the_tail_change(self):
        machine, patches = P.plan(self.base)
        lines = [(site + 1, 4) for _, site, _, _, _ in P.CURTAIN_LINES]
        self.assertEqual([(site, len(new)) for site, new in patches], [(P.DRAW_CALL, 5), (P.BANNER_CALL, 5), (P.MAP_TICK_CALL, 5)] + lines)
        spans = [(offset(self.image, site, len(new)), offset(self.image, site, len(new)) + len(new)) for site, new in patches]
        changed = [i for i in range(len(self.base)) if self.base[i] != self.image[i]]
        outside = [i for i in changed if not any(a <= i < b for a, b in spans)]
        headers = min(raw_at for _, _, raw_at, raw_size in imgemu.sections(self.base) if raw_size)
        self.assertLess(len(outside), 64)                                  # PE header size fields only (section and image sizes, checksum)
        self.assertTrue(all(i < headers for i in outside), [hex(i) for i in outside[:8]])
        _, labels = P.build(hotfix.next_page_address(self.base), *P.verify(self.base))
        for (site, new), label in zip(patches, ('draw_fit', 'banner_fit', 'refresh_gate')):
            self.assertEqual(new[0], 0xe8)
            self.assertEqual(hotfix.jump_target(self.image, site), labels[label])
        page = hotfix.next_page_address(self.base)
        for name, site, _, _, text in P.CURTAIN_LINES:
            at = offset(self.image, site, 5)
            self.assertEqual(self.image[at], 0xbe)                                      # still the accepted mov esi,imm32
            operand = int.from_bytes(self.image[at + 1:at + 5], 'little')
            self.assertEqual(operand, labels[f'd_{name}'])
            self.assertTrue(page <= operand < page + hotfix.PAGE)
            at = offset(self.image, operand, len(text) + 1)
            self.assertEqual(self.image[at:at + len(text) + 1], text.encode() + b'\0')

    def test_the_wrappers_it_replaces_are_the_accepted_back_buffer_ones(self):
        draw, banner, gate = P.verify(self.base)
        self.assertEqual((draw, banner), (hotfix.jump_target(self.base, P.DRAW_CALL), hotfix.jump_target(self.base, P.BANNER_CALL)))
        self.assertEqual(gate, hotfix.jump_target(self.base, P.MAP_TICK_CALL))
        at = offset(self.base, gate, len(P.GATE_HEAD))
        self.assertEqual(self.base[at:at + len(P.GATE_HEAD)], P.GATE_HEAD)
        for target, head in ((draw, P.DRAW_BACK_HEAD), (banner, P.BANNER_BACK_HEAD)):
            at = offset(self.base, target, len(head))
            self.assertEqual(self.base[at:at + len(head)], head)
        self.assertIn(backbuffer.ZERO_RECT.to_bytes(4, 'little'), P.DRAW_BACK_HEAD)

    def test_each_stock_byte_it_relies_on_is_checked(self):
        draw, banner, gate = P.verify(self.base)
        for address, length in ((P.DRAW_CALL, 5), (P.BANNER_CALL, 5), (P.MAP_TICK_CALL, 5), (gate, len(P.GATE_HEAD)),
                                (draw, len(P.DRAW_BACK_HEAD)), (banner, len(P.BANNER_BACK_HEAD)),
                                *((a, len(b)) for a, b in P.CONTEXT.items()),
                                *((site, 5) for _, site, _, _, _ in P.CURTAIN_LINES), *((operand, len(text)) for _, _, operand, text, _ in P.CURTAIN_LINES)):
            for k in (0, length - 1):
                damaged = bytearray(self.base)
                damaged[offset(damaged, address + k, 1)] ^= 0x55
                with self.assertRaises(ValueError, msg=hex(address + k)):
                    P.verify(bytes(damaged))

    def test_the_state_words_are_free_before_it_and_use_the_reserved_block(self):
        self.assertEqual(S, alpha5.BLOCK + 0x440)
        alpha5.verify_free(self.base, S, P.STATE_BYTES)
        self.assertGreaterEqual(alpha5.SIZE, 0x440 + P.STATE_BYTES)

    def test_the_hook_spans_are_registered_and_only_the_z22_peer_left_and_departure_layers_follow(self):
        spans = product.hook_spans()
        later = product.LAYERS[product.LAYERS.index(P) + 1:]              # PO-22's special_z22, PO-08's peer_left_screen and PO-03/07's departure_notice append after it
        tail = sum((layer.HOOK_SPANS for layer in later), ())
        self.assertEqual(spans[len(spans) - len(tail) - len(P.HOOK_SPANS):len(spans) - len(tail)], P.HOOK_SPANS)
        self.assertEqual(P.HOOK_SPANS, ((P.DRAW_CALL, 5), (P.BANNER_CALL, 5), (P.MAP_TICK_CALL, 5),
                                        (0x1632a23, 4), (0x1632a6f, 4), (0x1632ae9, 4)))        # + the operands of the curtain's three string loads
        self.assertEqual([layer.__name__.rsplit('.', 1)[-1] for layer in later], ['campaign_special_z22', 'campaign_peer_left_screen', 'campaign_departure_notice', 'campaign_alpha5_session_guards', 'campaign_skill_check_crit'] + list(LATER_LAYERS))

    def test_the_launcher_reads_no_assembler(self):
        header = Path(P.__file__).read_text().split('\ndef build', 1)[0]
        self.assertNotIn('import assemble', header)
        self.assertNotIn('campaign_freeport_debrief_patch', header)


class Behaviour(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = through(LAYER)
        old = before(LAYER)
        draw, banner, gate = P.verify(old)
        _, cls.labels = P.build(hotfix.next_page_address(old), draw, banner, gate)
        cls.labels = dict(cls.labels, draw_back=draw, banner_back=banner, gate=gate)

    def curtain(self, *sizes, **kw):
        return run(self.image, self.labels, [case(self.labels['draw_fit'], w, h, **kw) for w, h in sizes])

    def banner(self, *sizes, **kw):
        return run(self.image, self.labels, [case(self.labels['banner_fit'], w, h, kind=2, **kw) for w, h in sizes])

    def test_800x600_leaves_the_origin_at_zero_and_makes_no_fill(self):
        row, = self.curtain((800, 600))
        self.assertEqual((row['exit'], row['x'], row['y']), ('draw_back', 0, 0))
        self.assertEqual(row['state'][:4], (1, 0, 0, 0))                    # one paint, no offset paint
        self.assertEqual(row['state'][4:6], (800, 600))
        self.assertEqual(row['blt'][0], 0)                                 # no Blt at all: the accepted pixels are unchanged
        row, = self.banner((800, 600))
        self.assertEqual((row['exit'], row['x'], row['y']), ('banner_back', 0, 0))
        self.assertEqual(row['state'][:4], (0, 0, 1, 0))

    def test_1024x768_centres_the_800x600_picture_on_a_black_fill(self):
        row, = self.curtain((1024, 768))
        self.assertEqual((row['exit'], row['x'], row['y']), ('draw_back', 112, 84))
        self.assertEqual(row['state'][:2], (1, 1))
        self.assertEqual(row['state'][4:6], (1024, 768))
        calls, flags, size, color, dest, src, srcrect = row['blt']
        self.assertEqual((calls, flags, size, color, dest, src, srcrect), (1, 0x1000400, 100, 0, 0, 0, 0))   # whole surface, WAIT | COLORFILL, black

    def test_the_banner_is_centred_on_the_width_at_the_top_of_the_screen(self):
        row, = self.banner((1024, 768))
        self.assertEqual((row['exit'], row['x'], row['y']), ('banner_back', 112, 0))
        self.assertEqual(row['state'][2:4], (1, 1))
        self.assertEqual(row['blt'][0], 0)                                 # the banner never clears anything: it overlays the live scene

    def test_other_sizes_and_implausible_values(self):
        sizes = ((1280, 1024), (1920, 1080), (1366, 768), (800, 768), (1024, 600), (640, 480), (0, 0), (0x100000, 0x100000), (1000, 0x7fffffff))
        rows = self.curtain(*sizes)
        expect = ((240, 212), (560, 240), (283, 84), (0, 84), (112, 0), (0, 0), (0, 0), (0, 0), (100, 0))
        for size, row, xy in zip(sizes, rows, expect):
            with self.subTest(size=size):
                self.assertEqual((row['x'], row['y']), xy)
                self.assertEqual(row['blt'][0], 1 if xy != (0, 0) else 0)
        for size, row, xy in zip(sizes, self.banner(*sizes), expect):
            with self.subTest(banner=size):
                self.assertEqual((row['x'], row['y']), (xy[0], 0))

    def test_the_arguments_the_stack_and_the_saved_registers_reach_the_accepted_wrapper_unchanged(self):
        for entry_size in ((800, 600), (1024, 768)):
            row, = self.curtain(entry_size)
            self.assertEqual(row['stack'], 12)                              # return address, display, rect: exactly the cdecl frame the hook pushed
            row, = self.banner(entry_size)
            self.assertEqual(row['stack'], 16)                              # ... and the kind
        # the registers the frame hook's code keeps (EBX, ESI, EDI, EBP) are as they were when the accepted wrapper is entered
        for row in (self.curtain((1024, 768))[0], self.banner((1024, 768))[0], self.curtain((800, 600))[0]):
            self.assertEqual(row['regs'], (0x11111111, 0x22222222, 0x33333333, 0x44444444))

    def test_a_refused_fill_is_counted_and_the_curtain_still_draws(self):
        row, = self.curtain((1024, 768), blt=0x887601c2)
        self.assertEqual((row['exit'], row['x'], row['y']), ('draw_back', 112, 84))
        self.assertEqual((row['state'][1], row['state'][6]), (1, 1))

    def test_no_back_buffer_means_no_fill_but_the_same_origin(self):
        row, = self.curtain((1024, 768), surface=False)
        self.assertEqual((row['exit'], row['x'], row['y'], row['blt'][0]), ('draw_back', 112, 84, 0))


D, J, Q = curtain.DATA, curtain.J, curtain.Q
CURTAIN_PAGE = 0x1632000                                       # the accepted Alpha 3 curtain page (one page after the Alpha 3 image)
SCRATCH = D + 0x100                                            # detail() builds its line here
LINE_RECORD = [f' mov eax,[{SCRATCH + 4 * i:#x}]' for i in range(12)]


def line_case(entry, row, role, j, counter=0, q=0):
    return (f' mov dword ptr [{J + 4:#x}],{role}\n mov dword ptr [{J:#x}],{j}\n mov dword ptr [{J + 252:#x}],{counter}\n mov dword ptr [{Q:#x}],{q}\n'
            f' mov dword ptr [{Q + 4:#x}],0\n mov dword ptr [{Q + 68:#x}],0\n mov dword ptr [{Q + 72:#x}],0\n'
            + ''.join(f' mov dword ptr [{SCRATCH + 4 * i:#x}],0\n' for i in range(16))
            + f' mov ebx,0x1234\n mov ebp,0x5678\n mov eax,{row}\n call {entry:#x}\n')


class CurtainLines(unittest.TestCase):
    """The accepted curtain's ``detail`` routine on the composed image: the three lines read the shorter strings, every other line is unchanged."""

    @classmethod
    def setUpClass(cls):
        cls.base = before(LAYER)
        cls.image = through(LAYER)
        machine, symbols = curtain.code(CURTAIN_PAGE)
        cls.entry = symbols['detail']
        at = offset(cls.base, cls.entry, 16)
        assert cls.base[at:at + 16] == machine[cls.entry - CURTAIN_PAGE:cls.entry - CURTAIN_PAGE + 16], 'the accepted curtain page is not where the test assumes'
        cls.cases = {'prep_host': (0, 1, 5, 0), 'prep_guest': (0, 2, 5, 0), 'room': (1, 1, 6, 0), 'wait_host': (1, 1, 5, 0), 'joined': (1, 2, 5, 0),
                     'search': (1, 2, 7, 12), 'search_big': (1, 2, 7, 4821), 'verify': (2, 2, 5, 0, 3), 'received': (2, 2, 5, 0, 0), 'start_host': (3, 1, 9, 0),
                     'start_guest': (3, 2, 5, 0), 'ready': (3, 2, 9, 0)}

    def lines(self, image, names):
        rows = imgemu.run(image, [line_case(self.entry, *self.cases[n]) for n in names], {}, LINE_RECORD, data=DATA, helpers=HELPERS)
        return [b''.join(v.to_bytes(4, 'little') for v in row['values'][:12]).split(b'\0')[0].decode() for row in rows]

    def test_the_three_clipping_lines_read_the_shorter_strings_with_the_counter_appended(self):
        names = ['prep_host', 'search', 'search_big', 'ready']
        old, new = self.lines(self.base, names), self.lines(self.image, names)
        self.assertEqual(old, ['Saving and preparing the next area', 'Searching for the Host room, checks: 12',
                               'Searching for the Host room, checks: 4821', 'Ready. Waiting for the Host to start'])
        self.assertEqual(new, ['Saving and preparing next area', 'Searching for Host, checks: 12', 'Searching for Host, checks: 4821',
                               'Ready. Waiting for Host to start'])

    def test_every_other_line_is_exactly_the_accepted_one(self):
        names = ['prep_guest', 'room', 'wait_host', 'joined', 'verify', 'received', 'start_host', 'start_guest']
        old, new = self.lines(self.base, names), self.lines(self.image, names)
        self.assertEqual(old, new)
        self.assertEqual(new, ['Waiting for the Host to prepare', 'Creating the co-op room', 'Waiting for the other player', 'Joined the Host',
                               'Verifying campaign data', 'Received KB: 0 of 0', 'Starting the mission', 'Starting the mission'])

    def test_the_new_lines_are_shorter_than_the_accepted_ones_and_within_the_budget(self):
        for _, _, _, accepted, new in P.CURTAIN_LINES:
            self.assertLess(len(new), len(accepted) - 1)
            self.assertLessEqual(len(new), 32)
        # the widest counter the curtain can show is a few thousand checks: "Searching for Host, checks: " + 5 digits is 33 characters
        self.assertLessEqual(len(P.CURTAIN_LINES[1][4]) + 5, 33)


WIN_DATA = f'''
win: .zero 0x300
cur_x: .long 0
cur_y: .long 0
cur_ok: .long 1
org_x: .long 0
org_y: .long 0
cts_ok: .long 1
cts_hwnd: .long 0
cursor_calls: .long 0
'''
WIN_HELPERS = '''
getcur_stub:
 inc dword ptr [cursor_calls]
 mov eax,[esp+4]
 mov ecx,[cur_x]
 mov [eax],ecx
 mov ecx,[cur_y]
 mov [eax+4],ecx
 mov eax,[cur_ok]
 ret 4
cts_stub:
 mov eax,[esp+4]
 mov [cts_hwnd],eax
 mov eax,[esp+8]
 mov ecx,[org_x]
 mov [eax],ecx
 mov ecx,[org_y]
 mov [eax+4],ecx
 mov eax,[cts_ok]
 ret 8
'''
WIN_RECORD = [' mov eax,[win+0xbb]', ' mov eax,[win+0xbf]', f' mov eax,[{S + 28:#x}]', f' mov eax,[{S + 32:#x}]', ' mov eax,[cursor_calls]',
              ' mov eax,[cts_hwnd]', ' mov eax,[regs+4]', ' mov eax,[regs+8]', ' mov eax,[regs+12]', ' mov eax,[regs+20]', ' mov eax,[regs+24]', ' mov eax,[regs+28]']


def win_case(cursor, origin, window_origin, stored, *, size=(1024, 768), fn=True, cursor_ok=1, cts_ok=1, hwnd=0x1234):
    """Enter ``refresh_gate`` as the world-map tick's call does: ECX = display, ESI = the window, a return address on the stack."""
    return (f' mov dword ptr [display+0x1c4],{size[0]}\n mov dword ptr [display+0x1c8],{size[1]}\n mov dword ptr [display+0x18],{hwnd}\n'
            f' mov dword ptr [cur_x],{cursor[0] & 0xffffffff}\n mov dword ptr [cur_y],{cursor[1] & 0xffffffff}\n mov dword ptr [cur_ok],{cursor_ok}\n'
            f' mov dword ptr [org_x],{origin[0]}\n mov dword ptr [org_y],{origin[1]}\n mov dword ptr [cts_ok],{cts_ok}\n'
            f' mov dword ptr [win+0xc3],{window_origin[0]}\n mov dword ptr [win+0xc7],{window_origin[1]}\n'
            f' mov dword ptr [win+0xbb],{stored[0] & 0xffffffff}\n mov dword ptr [win+0xbf],{stored[1] & 0xffffffff}\n'
            f' mov dword ptr [cts_hwnd],0\n mov dword ptr [cursor_calls],0\n'
            f' mov dword ptr [{S + 28:#x}],0\n mov dword ptr [{S + 32:#x}],0\n'
            f' mov dword ptr [{edge_gate.CURSOR_FN:#x}],' + ('offset getcur_stub' if fn is True else str(fn)) + '\n'
            f' mov dword ptr [{edge_gate.CLIENT_TO_SCREEN:#x}],offset cts_stub\n'
            ' mov ebx,0x11111111\n mov esi,offset win\n mov edi,0x33333333\n mov ebp,0x44444444\n mov ecx,offset display\n mov edx,0x55555555\n'
            ' push offset 0x1\n jmp ' + hex(win_case.entry) + '\n')


class WorldMapPointer(unittest.TestCase):
    """The world-map window's stored pointer position is refreshed from the real pointer before the stock edge test."""

    @classmethod
    def setUpClass(cls):
        cls.image = through(LAYER)
        old = before(LAYER)
        draw, banner, gate = P.verify(old)
        _, cls.labels = P.build(hotfix.next_page_address(old), draw, banner, gate)
        win_case.entry = cls.labels['refresh_gate']
        cls.gate = gate

    def rows(self, *cases):
        rows = imgemu.run(self.image, list(cases), {'gate': self.gate}, WIN_RECORD, data=DATA + WIN_DATA, helpers=HELPERS + WIN_HELPERS)
        return [dict(exit=r['exit'], stack=r['stack'], stored=tuple(r['values'][:2]), state=tuple(r['values'][2:4]), calls=r['values'][4],
                     hwnd=r['values'][5], regs=tuple(r['values'][6:12])) for r in rows]

    def test_a_stale_screen_position_is_replaced_by_the_window_position(self):
        # the Guest case: the pointer rests at screen (872, 624); the window sits at (112, 84); the stored value is still the screen position
        row, = self.rows(win_case((872, 624), (0, 0), (112, 84), (872, 624)))
        self.assertEqual((row['exit'], row['stored'], row['state']), ('gate', (760, 540), (1, 1)))
        self.assertEqual(row['hwnd'], 0x1234)

    def test_the_stored_value_is_left_alone_when_it_is_already_right_and_at_800x600(self):
        a, b = self.rows(win_case((872, 624), (0, 0), (112, 84), (760, 540)), win_case((300, 200), (0, 0), (0, 0), (300, 200), size=(800, 600)))
        self.assertEqual((a['stored'], a['state']), ((760, 540), (1, 0)))        # counted as a refresh, not as a change
        self.assertEqual((b['stored'], b['state']), ((300, 200), (1, 0)))

    def test_the_client_origin_is_subtracted(self):
        row, = self.rows(win_case((1000, 700), (100, 50), (112, 84), (5, 5)))
        self.assertEqual(row['stored'], (1000 - 100 - 112, 700 - 50 - 84))

    def test_a_pointer_outside_the_client_area_changes_nothing(self):
        rows = self.rows(win_case((-5, 300), (0, 0), (112, 84), (11, 22)), win_case((300, -1), (0, 0), (112, 84), (11, 22)),
                         win_case((1024, 300), (0, 0), (112, 84), (11, 22)), win_case((300, 768), (0, 0), (112, 84), (11, 22)))
        for row in rows:
            self.assertEqual((row['stored'], row['state'], row['exit']), ((11, 22), (0, 0), 'gate'))

    def test_a_pointer_on_the_last_pixels_inside_is_refreshed(self):
        row, = self.rows(win_case((1023, 767), (0, 0), (112, 84), (0, 0)))
        self.assertEqual(row['stored'], (1023 - 112, 767 - 84))

    def test_unavailable_calls_leave_everything_alone(self):
        rows = self.rows(win_case((872, 624), (0, 0), (112, 84), (9, 9), fn=0), win_case((872, 624), (0, 0), (112, 84), (9, 9), fn=1),
                         win_case((872, 624), (0, 0), (112, 84), (9, 9), cursor_ok=0), win_case((872, 624), (0, 0), (112, 84), (9, 9), cts_ok=0),
                         win_case((872, 624), (0, 0), (112, 84), (9, 9), hwnd=0), win_case((872, 624), (0, 0), (112, 84), (9, 9), size=(0, 0)))
        for row in rows:
            self.assertEqual((row['stored'], row['state'], row['exit']), ((9, 9), (0, 0), 'gate'))

    def test_the_gate_gets_the_stock_return_address_the_stack_and_all_registers(self):
        for case_ in (win_case((872, 624), (0, 0), (112, 84), (872, 624)), win_case((-5, 5), (0, 0), (112, 84), (1, 1))):
            row, = self.rows(case_)
            self.assertEqual(row['stack'], 4)                                   # exactly the return address of the stock call
            self.assertEqual((row['regs'][1], row['regs'][2], row['regs'][3], row['regs'][5]), (0x55555555, 0x11111111, 0x44444444, 0x33333333))


if __name__ == '__main__':
    unittest.main()
