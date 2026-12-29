"""Track A Milestone 4 display layers, run from the real composed bytes under qemu-i386 with recording engine/Windows stubs:
``campaign_map_own_view``, ``campaign_banner_repaint``, ``campaign_edge_gate``, ``campaign_wine_redraw``.

run (from the repository root):  python3 -m unittest tests.test_alpha4_display_layers
"""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import accepted_layers
from tests.layer_base import imgemu, before, through     # noqa: E402

from tools import campaign_alpha31_hotfix as product     # noqa: E402
from tools import campaign_banner_repaint as banner      # noqa: E402
from tools import campaign_curtain_backbuffer as backbuffer  # noqa: E402
from tools import campaign_edge_gate as edge             # noqa: E402
from tools import campaign_hotfix_layer as hotfix        # noqa: E402
from tools import campaign_loading_curtain as curtain    # noqa: E402
from tools import campaign_map_own_view as view          # noqa: E402
from tools import campaign_wine_redraw as redraw         # noqa: E402
from tools.campaign_session_lifecycle import offset      # noqa: E402

D = curtain.DATA
MODULES = (view, banner, edge, redraw)
OWN_WORDS = (banner.REPAINTS, banner.PAINTED, edge.CURSOR_FN, edge.SUPPRESSED, view.MOVED, view.FOLLOWS, redraw.HOST_KIND,
             redraw.CAMERA, redraw.CAMERA + 4, redraw.CAMERA + 8, redraw.REDRAWS, redraw.TICKS)


class Composition(unittest.TestCase):
    def test_the_four_layers_are_the_tail(self):
        self.assertEqual(accepted_layers()[-4:], MODULES)

    def test_each_layer_changes_only_its_sites_besides_the_new_page_and_header(self):
        for module in MODULES:
            name = module.__name__.rsplit('.', 1)[-1]
            old, new = before(name), through(name)
            self.assertEqual(len(new), len(old) + hotfix.PAGE, name)
            allowed = set()
            for address, size in module.HOOK_SPANS:
                at = offset(old, address, size)
                allowed.update(range(at, at + size))
            changed = [i for i in range(0x1000, len(old)) if old[i] != new[i]]
            self.assertEqual([i for i in changed if i not in allowed], [], name)
            self.assertTrue(changed, name)

    def test_private_words_are_distinct_inside_the_curtain_page_and_unused_before(self):
        self.assertEqual(len(set(OWN_WORDS)), len(OWN_WORDS))
        raw = before('campaign_map_own_view')
        for word in OWN_WORDS:
            self.assertTrue(D + 0xfc0 <= word <= D + 0xffc and word % 4 == 0)
        for address in range(D + 0xfc0, D + 0x1000, 4):
            self.assertNotIn(struct.pack('<I', address), raw, hex(address))

    def test_a_second_application_is_refused(self):
        for module in MODULES:
            with self.assertRaises(ValueError):
                module._append(through('campaign_wine_redraw'))


# --- map view -----------------------------------------------------------------------------------------------------------

MAP_W = 0x15b2000
KEEP_COUNT, KEEP_ECX, REVEALS = D + 0xff0, D + 0xff4, D + 0xff8      # harness-only counters in free words

MAP_DATA = '''
manager: .zero 0x200
payload: .long 0x45000000, 0x44000000, 0x45100000, 0x44100000
mapview: .zero 16
'''


def map_case(host_view, host_party, guest_view, guest_party):
    words = ''.join(f' mov dword ptr [payload+{4 * i}],{v:#x}\n' for i, v in enumerate(host_view + host_party))
    words += ''.join(f' mov dword ptr [manager+{0x9d + 4 * i:#x}],{v:#x}\n' for i, v in enumerate(guest_view + guest_party))
    return (words + f' mov dword ptr [{MAP_W + 8:#x}],offset manager\n mov dword ptr [{MAP_W + 20:#x}],offset mapview\n'
            f' mov dword ptr [{view.MOVED:#x}],0\n mov esi,offset payload\n mov eax,0x1234\n jmp {view.VIEW_COPY:#x}\n')


def reveal_case(moved):
    return (f' mov dword ptr [{view.MOVED:#x}],{moved}\n mov dword ptr [{KEEP_COUNT:#x}],0\n mov dword ptr [{KEEP_ECX:#x}],0\n'
            f' mov dword ptr [{REVEALS:#x}],0\n mov dword ptr [{MAP_W + 20:#x}],offset mapview\n mov ebx,0x55\n mov esi,0x66\n'
            f' jmp {view.REVEAL_CALL:#x}\n')


MAP_PATCHES = (
    (view.GUEST_REVEAL, b'\xff\x05' + struct.pack('<I', REVEALS) + b'\xc3'),          # inc [REVEALS] ; ret
    (view.KEEP_VISIBLE, b'\x89\x0d' + struct.pack('<I', KEEP_ECX) + b'\xff\x05' + struct.pack('<I', KEEP_COUNT) + b'\xc3'),
)


class MapOwnView(unittest.TestCase):
    RECORD = (*(f'mov eax,[manager+{0x9d + 4 * i:#x}]' for i in range(4)), f'mov eax,[{view.MOVED:#x}]',
              'mov eax,[regs+24]\n sub eax,offset payload', 'mov eax,[regs]')

    def apply(self, raw, cases):
        return imgemu.run(raw, cases, {'after': view.VIEW_COPY + len(view.VIEW_COPY_BYTES)}, self.RECORD, data=MAP_DATA)

    def test_before_the_host_view_overwrites_the_guest_view(self):
        row, = self.apply(before('campaign_map_own_view'),
                          [map_case((0x45000000, 0x44000000), (0x45100000, 0x44100000), (0x44800000, 0x44200000), (0x45100000, 0x44100000))])
        self.assertEqual(row['values'][:4], [0x45000000, 0x44000000, 0x45100000, 0x44100000])

    def test_after_only_the_party_is_copied_and_movement_is_noticed(self):
        still, moved_x, moved_y = self.apply(through('campaign_map_own_view'), [
            map_case((0x45000000, 0x44000000), (0x45100000, 0x44100000), (0x44800000, 0x44200000), (0x45100000, 0x44100000)),
            map_case((0x45000000, 0x44000000), (0x45200000, 0x44100000), (0x44800000, 0x44200000), (0x45100000, 0x44100000)),
            map_case((0x45000000, 0x44000000), (0x45100000, 0x44300000), (0x44800000, 0x44200000), (0x45100000, 0x44100000))])
        for row in (still, moved_x, moved_y):
            self.assertEqual(row['exit'], 'after')
            self.assertEqual(row['values'][:2], [0x44800000, 0x44200000])       # the Guest's own view survives
            self.assertEqual(row['values'][5], 16)                              # ESI past all four words, as before
            self.assertEqual(row['values'][6], 0x1234)                          # EAX preserved
        self.assertEqual(still['values'][2:5], [0x45100000, 0x44100000, 0])
        self.assertEqual(moved_x['values'][2:5], [0x45200000, 0x44100000, 1])
        self.assertEqual(moved_y['values'][2:5], [0x45100000, 0x44300000, 1])

    def test_keep_party_visible_runs_only_after_movement(self):
        record = (f'mov eax,[{REVEALS:#x}]', f'mov eax,[{KEEP_COUNT:#x}]', f'mov eax,[{KEEP_ECX:#x}]\n sub eax,offset mapview',
                  f'mov eax,[{view.MOVED:#x}]', 'mov eax,[regs+12]', 'mov eax,[regs+24]')
        idle, travelled = imgemu.run(through('campaign_map_own_view'), [reveal_case(0), reveal_case(1)],
                                     {'after': view.REVEAL_CALL + 5}, record, data=MAP_DATA, patches=MAP_PATCHES)
        self.assertEqual(idle['values'][:2], [1, 0])                            # the reveal still runs; the view is left alone
        self.assertEqual(travelled['values'][:4], [1, 1, 0, 0])                 # recentre check on the map view, flag consumed
        for row in (idle, travelled):
            self.assertEqual((row['exit'], row['values'][4], row['values'][5]), ('after', 0x55, 0x66))


# --- banner / curtain removal -------------------------------------------------------------------------------------------

ROOT_DATA = '''
root: .long root_vtable
root_vtable: .zero 12
 .long invalidate
invalidated: .long 0
invalidated_this: .long 0
'''
ROOT_HELPERS = '''
invalidate:
 inc dword ptr [invalidated]
 mov [invalidated_this],ecx
 ret
'''


def exit_case(site, root='offset root', painted=1):
    """The state the curtain code has just before ``popad ; popfd ; jmp``; ``painted=None`` keeps the word as it is."""
    keep = '' if painted is None else f' mov dword ptr [{banner.PAINTED:#x}],{painted}\n'
    return (f' mov dword ptr [{banner.ROOT:#x}],{root}\n{keep} mov dword ptr [invalidated],0\n mov dword ptr [invalidated_this],0\n'
            ' mov esi,0x1111\n mov ebx,0x2222\n mov ecx,0x3333\n pushfd\n pushad\n mov esi,0\n mov ecx,0\n'
            f' jmp {site - 2:#x}\n')


class BannerRepaint(unittest.TestCase):
    RECORD = ('mov eax,[invalidated]', 'mov eax,[invalidated_this]\n sub eax,offset root', 'mov eax,[regs+24]',
              'mov eax,[regs+12]', 'mov eax,[regs+4]', f'mov eax,[{banner.PAINTED:#x}]')

    def run_exits(self, raw, cases):
        rows = imgemu.run(raw, cases, {'full': banner.FRAME_FULL}, self.RECORD, data=ROOT_DATA, helpers=ROOT_HELPERS)
        for row in rows:
            self.assertEqual((row['exit'], row['stack']), ('full', 0))
            self.assertEqual(row['values'][2:5], [0x1111, 0x2222, 0x3333])      # ESI, EBX, ECX of the frame function
        return rows

    def test_before_nothing_is_invalidated(self):
        for row in self.run_exits(before('campaign_banner_repaint'), [exit_case(site) for site in banner.EXITS]):
            self.assertEqual(row['values'][0], 0)

    def test_removing_painted_pixels_invalidates_the_root_once(self):
        rows = self.run_exits(through('campaign_banner_repaint'), [exit_case(site) for site in banner.EXITS])
        for row in rows:
            self.assertEqual(row['values'][:2], [1, 0])                          # one call, on the root window
            self.assertEqual(row['values'][5], 0)                                # the record is consumed

    def test_a_banner_that_keeps_failing_to_draw_repaints_once_not_every_present(self):
        first, second, third = self.run_exits(through('campaign_banner_repaint'), [
            exit_case(banner.DROP_EXIT), exit_case(banner.DROP_EXIT, painted=None), exit_case(banner.DROP_EXIT, painted=None)])
        self.assertEqual([row['values'][0] for row in (first, second, third)], [1, 0, 0])

    def test_a_curtain_paint_failure_always_repaints(self):
        row, = self.run_exits(through('campaign_banner_repaint'), [exit_case(banner.FAILED_EXIT, painted=0)])
        self.assertEqual(row['values'][0], 1)

    def test_nothing_painted_or_no_root_invalidates_nothing(self):
        rows = self.run_exits(through('campaign_banner_repaint'), [
            exit_case(banner.BANNER_OFF_EXIT, painted=0), exit_case(banner.DROP_EXIT, painted=0),
            exit_case(banner.BANNER_OFF_EXIT, root='0')])
        self.assertEqual([row['values'][0] for row in rows], [0, 0, 0])

    def test_only_a_successful_paint_is_recorded_on_the_way_to_the_present(self):
        present = banner.verify(before('campaign_banner_repaint'))
        for site in banner.SHOWN_EXITS:
            with self.subTest(site=hex(site)):
                cases = [f' mov dword ptr [{backbuffer.PRESENT:#x}],{fresh}\n mov dword ptr [{banner.PAINTED:#x}],{old}\n'
                         ' mov esi,0x1111\n mov ebx,0x2222\n mov ecx,0x3333\n pushfd\n pushad\n mov esi,0\n'
                         f' jmp {site - 2:#x}\n' for fresh, old in ((1, 0), (0, 0), (0, 1))]
                rows = imgemu.run(through('campaign_banner_repaint'), cases, {'present': present}, self.RECORD,
                                  data=ROOT_DATA, helpers=ROOT_HELPERS)
                self.assertEqual([row['values'][5] for row in rows], [1, 0, 1])
                for row in rows:
                    self.assertEqual((row['exit'], row['stack'], row['values'][2:5]), ('present', 0, [0x1111, 0x2222, 0x3333]))


# --- edge gate and Wine redraw ------------------------------------------------------------------------------------------

GATE_DATA = f'''
display: .long display_vtable
 .zero 0x14
 .long 0xbeef                          # +0x18 HWND
display_vtable: .zero 0x60
 .long predicate
fullscreen: .long 1
cursor: .long 0, 0
origin: .long 0, 0
have_module: .long 1
cursor_ok: .long 1
wine: .long 1
cursor_calls: .long 0
scroller: .zero 0x200
scrolled: .zero 0x200                  # the view the window scrolls
world: .zero 0x100
worldview: .long {redraw.WORLD_VIEW_VTABLE:#x}
 .zero 0x1fc
redraws: .long 0
redraw_this: .long 0
'''
GATE_HELPERS = '''
predicate:
 mov al,[fullscreen]
 ret
module_handle:                  # (name) stdcall
 mov eax,[have_module]
 ret 4
proc_address:                   # (module, name) stdcall; "wine_get_version" or "GetCursorPos"
 mov eax,[esp+8]
 cmp byte ptr [eax],'w'
 jne want_cursor
 mov eax,[wine]
 ret 8
want_cursor:
 mov eax,offset get_cursor
 ret 8
get_cursor:                     # (point) stdcall
 inc dword ptr [cursor_calls]
 mov edx,[esp+4]
 mov eax,[cursor]
 mov [edx],eax
 mov eax,[cursor+4]
 mov [edx+4],eax
 mov eax,[cursor_ok]
 ret 4
client_rect:                    # (hwnd, rect) stdcall
 mov edx,[esp+8]
 mov dword ptr [edx],0
 mov dword ptr [edx+4],0
 mov dword ptr [edx+8],800
 mov dword ptr [edx+12],600
 mov eax,1
 ret 8
client_to_screen:               # (hwnd, point) stdcall
 mov edx,[esp+8]
 mov eax,[origin]
 add [edx],eax
 mov eax,[origin+4]
 add [edx+4],eax
 mov eax,1
 ret 8
record_redraw:
 inc dword ptr [redraws]
 mov [redraw_this],ecx
 ret
'''


# The setters' follow-up (start or stop the scroll timer) needs the live engine; the setters themselves run as shipped.
FOLLOW_UPS = ((0x659cd0, b'\xc3'), (0x6bd0c0, b'\xc3'))
ALL_ON = 0x01010101
# edge and keyboard flag dwords of a view; in an edge dword the bytes are up, down, left, right
FLAGS = {edge.TACTICAL_SETTERS: (0x106, 0x10a), edge.MAP_SETTERS: (0x184, 0x180)}
RIGHT_ONLY = 0x01000000


def gate_setup(mouse, cursor, *, fullscreen=1, origin=(0, 0), module=1, cursor_ok=1):
    slots = ((edge.GET_MODULE_HANDLE, 'module_handle'), (edge.GET_PROC_ADDRESS, 'proc_address'),
             (edge.GET_CLIENT_RECT, 'client_rect'), (edge.CLIENT_TO_SCREEN, 'client_to_screen'))
    text = ''.join(f' mov dword ptr [{slot:#x}],offset {name}\n' for slot, name in slots)
    values = (('fullscreen', fullscreen), ('have_module', module), ('cursor_ok', cursor_ok), ('cursor_calls', 0),
              ('cursor', cursor[0]), ('cursor+4', cursor[1]), ('origin', origin[0]), ('origin+4', origin[1]),
              ('scroller+0xbb', mouse[0]), ('scroller+0xbf', mouse[1]), ('scroller+0xc3', 0), ('scroller+0xc7', 0),
              ('scroller+0xcb', 800), ('scroller+0xcf', 600))
    text += ''.join(f' mov dword ptr [{name}],{value & 0xffffffff:#x}\n' for name, value in values)
    text += ''.join(f' mov dword ptr [scroller+{where:#x}],offset scrolled\n' for where, _, _ in edge.VIEWS.values())
    text += ''.join(f' mov dword ptr [scrolled+{where:#x}],{ALL_ON:#x}\n' for pair in FLAGS.values() for where in pair)
    return text + (f' mov dword ptr [{edge.CURSOR_FN:#x}],0\n mov ecx,offset display\n mov esi,offset scroller\n'
                   ' mov ebx,0x77\n mov edi,0x88\n mov ebp,0x99\n')


GATE_RECORD = ('mov eax,[regs]\n and eax,0xff', 'mov eax,[scroller+0xbb]', 'mov eax,[scroller+0xbf]', 'mov eax,[cursor_calls]',
               'mov eax,[regs+24]\n sub eax,offset scroller', 'mov eax,[regs+12]', 'mov eax,[regs+28]', 'mov eax,[regs+20]')


def flag_record(setters):
    return tuple(f'mov eax,[scrolled+{where:#x}]' for where in FLAGS[setters])


class EdgeGate(unittest.TestCase):
    def gate(self, cases, site=edge.SITES[0], layer='campaign_edge_gate'):
        """Each case -> [predicate answer, mouse x, mouse y, GetCursorPos calls, edge flags, keyboard flags]."""
        setters = edge.VIEWS[site][1]
        rows = imgemu.run(through(layer), [case + f' jmp {site:#x}\n' for case in cases], {'after': site + 5},
                          GATE_RECORD + flag_record(setters), data=GATE_DATA, helpers=GATE_HELPERS, patches=FOLLOW_UPS)
        for row in rows:
            self.assertEqual(row['exit'], 'after')
            self.assertEqual(row['stack'], 0)
            self.assertEqual(row['values'][4:8], [0, 0x77, 0x88, 0x99])         # ESI, EBX, EDI, EBP preserved
        return [row['values'][:4] + row['values'][8:] for row in rows]

    def test_a_pointer_inside_the_window_runs_the_stock_test(self):
        for pos in ((0, 300), (799, 300), (400, 0), (400, 599), (0, 0), (799, 599), (300, 200)):
            with self.subTest(pos=pos):
                self.assertEqual(self.gate([gate_setup(pos, pos)]), [[1, *pos, 1, ALL_ON, ALL_ON]])

    def test_a_pointer_outside_clears_the_edge_flags_and_keeps_the_stored_position(self):
        cases = (((799, 300), (950, 300)), ((0, 300), (-5, 300)), ((400, 0), (400, -20)), ((400, 599), (400, 640)),
                 ((799, 599), (1200, 900)), ((0, 0), (-1, -1)), ((799, 300), (800, 300)), ((300, 200), (900, 200)))
        rows = self.gate([gate_setup(mouse, cursor) for mouse, cursor in cases])
        for row, (mouse, _) in zip(rows, cases):
            self.assertEqual(row, [0, *mouse, 1, 0, ALL_ON])       # stock block skipped, keyboard scrolling untouched

    def test_the_client_origin_is_honoured(self):
        inside, outside = self.gate([gate_setup((0, 0), (310, 170), origin=(310, 170)),
                                     gate_setup((0, 0), (309, 170), origin=(310, 170))])
        self.assertEqual(inside, [1, 0, 0, 1, ALL_ON, ALL_ON])
        self.assertEqual(outside, [0, 0, 0, 1, 0, ALL_ON])

    def test_windowed_mode_and_failed_calls_keep_the_stock_behaviour(self):
        windowed, no_module, failed = self.gate([gate_setup((799, 300), (950, 300), fullscreen=0),
                                                 gate_setup((799, 300), (950, 300), module=0),
                                                 gate_setup((799, 300), (950, 300), cursor_ok=0)])
        self.assertEqual(windowed, [0, 799, 300, 0, ALL_ON, ALL_ON])   # predicate false returned, cursor never queried
        self.assertEqual(no_module, [1, 799, 300, 0, ALL_ON, ALL_ON])
        self.assertEqual(failed, [1, 799, 300, 1, ALL_ON, ALL_ON])

    def test_each_window_with_its_own_stock_block_scrolls_inside_and_not_outside(self):
        for site, (_, setters, done) in edge.VIEWS.items():
            with self.subTest(site=hex(site)):
                cases = [gate_setup((799, 300), cursor) + f' jmp {site:#x}\n' for cursor in ((799, 300), (950, 300))]
                inside, outside = imgemu.run(
                    through('campaign_edge_gate'), cases, {'done': done},
                    flag_record(setters) + ('mov eax,[scroller+0xbb]', 'mov eax,[scroller+0xbf]'),
                    data=GATE_DATA, helpers=GATE_HELPERS, patches=FOLLOW_UPS)
                self.assertEqual(inside['values'], [RIGHT_ONLY, ALL_ON, 799, 300])
                self.assertEqual(outside['values'], [0, ALL_ON, 799, 300])

    def test_the_mouse_move_handler_keeps_the_stock_call(self):
        raw = through('campaign_edge_gate')
        at = offset(raw, 0x6b69ef, 5)
        self.assertEqual(raw[at:at + 5], edge.SITE_BYTES)


def redraw_case(camera, *, wine=1, kind=0, world='offset world', vtable=redraw.WORLD_VIEW_VTABLE, reset=True):
    text = gate_setup((799, 300), (950, 300))
    text += f' mov dword ptr [wine],{wine}\n mov dword ptr [{redraw.WORLD:#x}],{world}\n mov dword ptr [worldview],{vtable:#x}\n'
    text += ' mov dword ptr [scroller+0x102],offset worldview\n mov dword ptr [redraws],0\n'
    if reset:
        text += (f' mov dword ptr [{redraw.HOST_KIND:#x}],{kind}\n'
                 + ''.join(f' mov dword ptr [{redraw.CAMERA + 4 * i:#x}],0\n' for i in range(3)))
    text += ''.join(f' mov dword ptr [world+{0x4c + 4 * i:#x}],{v:#x}\n' for i, v in enumerate(camera))
    return text


class WineRedraw(unittest.TestCase):
    def run_cases(self, cases):
        raw = through('campaign_wine_redraw')
        site = redraw.SITE
        # Each case rewrites the engine's invalidate routine to "push offset record_redraw ; ret".
        stub = (f' mov byte ptr [{redraw.REDRAW:#x}],0x68\n mov dword ptr [{redraw.REDRAW + 1:#x}],offset record_redraw\n'
                f' mov byte ptr [{redraw.REDRAW + 5:#x}],0xc3\n')
        record = (*GATE_RECORD[:3], 'mov eax,[redraws]', 'mov eax,[redraw_this]\n sub eax,offset worldview',
                  f'mov eax,[{redraw.HOST_KIND:#x}]', 'mov eax,[regs+24]\n sub eax,offset scroller')
        rows = imgemu.run(raw, [stub + case + f' jmp {site:#x}\n' for case in cases], {'after': site + 5}, record,
                          data=GATE_DATA, helpers=GATE_HELPERS, patches=FOLLOW_UPS)
        for row in rows:
            self.assertEqual((row['exit'], row['stack'], row['values'][6]), ('after', 0, 0))
            self.assertEqual(row['values'][:3], [0, 799, 300])                  # the edge gate still ran afterwards
        return [row['values'][3:6] for row in rows]

    def test_wine_repaints_once_per_camera_movement(self):
        first, same, moved_y, moved_z = self.run_cases([
            redraw_case((1, 2, 3)), redraw_case((1, 2, 3), reset=False), redraw_case((1, 9, 3), reset=False),
            redraw_case((1, 9, 8), reset=False)])
        self.assertEqual((first[0], first[1], first[2]), (1, 0, 1))             # on the world view; recorded as Wine
        self.assertEqual(same[0], 0)
        self.assertEqual(moved_y[0], 1)
        self.assertEqual(moved_z[0], 1)

    def test_windows_never_repaints(self):
        looked_up, cached = self.run_cases([redraw_case((1, 2, 3), wine=0), redraw_case((4, 5, 6), wine=1, kind=2)])
        self.assertEqual((looked_up[0], looked_up[2]), (0, 2))
        self.assertEqual((cached[0], cached[2]), (0, 2))

    def test_no_world_or_another_view_class_is_left_alone(self):
        no_world, other = self.run_cases([redraw_case((1, 2, 3), world=0), redraw_case((1, 2, 3), vtable=0x82db04)])
        self.assertEqual(no_world[0], 0)
        self.assertEqual(other[0], 0)


if __name__ == '__main__':
    unittest.main()
