"""V1.2 ``campaign_ping_attention``: the pulsing World marker, the minimap mark and the two sounds (whole image, qemu).

The accepted click and receive heads run as composed, so a sound is heard only for a ping they really send or show.  Stock routines are
small fakes: clock, pick, serializer, repaint, projection (x, y of the place are the screen place), the minimap transform (x and z in
quarter units are the pixel), the minimap's own paint, the String constructor, the sound call (keeps the path) and the surface's line.
"""
import unittest

from tests import test_v1_map_ping as base
from tests.layer_base import imgemu, release_v1_images
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_map_ping as P
from tools import campaign_ping_attention as L
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_ping_attention')
BAR = 0x400
DATA = base.DATA + '''
beeps: .long 0
clicks: .long 0
other_sounds: .long 0
paints: .long 0
widget: .zero 0x300
bar: .zero 0x300
.long 7
text: .long 0
'''
HELPERS = base.HELPERS + '''readable:
 mov eax,1
 ret
newstring:
 mov dword ptr [ecx],offset text
 mov dword ptr [text-12],7
 mov eax,[esp+4]
 mov [text],eax
 ret 8
play:
 pushad
 mov eax,[esp+40]
 mov eax,[eax]
 mov eax,[eax]
 cmp eax,%(beep)d
 jne 1f
 inc dword ptr [beeps]
 jmp 3f
1: cmp eax,%(click)d
 jne 2f
 inc dword ptr [clicks]
 jmp 3f
2: inc dword ptr [other_sounds]
3: popad
 ret 0x10
freed:
 ret
stockpaint:
 inc dword ptr [paints]
 ret 4
minimap:
 mov eax,[esp+4]
 mov edx,[esp+8]
 mov ecx,[edx]
 sar ecx,2
 mov [eax],ecx
 mov ecx,[edx+8]
 sar ecx,2
 mov [eax+4],ecx
 ret 8
''' % dict(beep=L.BEEP, click=L.CLICK_SOUND)
FAKES = {**base.FAKES, P.READABLE: 'readable', L.NEW_STRING: 'newstring', L.PLAY: 'play', L.FREE: 'freed', L.PAINT: 'stockpaint',
         L.TO_MINIMAP: 'minimap'}
RECORD = [f' mov eax,[{P.S}]', f' mov eax,[{P.S + 20}]', ' mov eax,[sends]'] + [
    f' mov eax,[{name}]' for name in ('beeps', 'clicks', 'other_sounds', 'paints', 'lines', 'min_x', 'max_x', 'min_y', 'max_y', 'colour',
                                      'dot_lines', 'repaints')] + [
    f' mov eax,[{L.Q + k}]' for k in (L.MARKS, L.MARK_X, L.MARK_Y)] + [' mov eax,[text-12]']
NAMES = ('own_t', 'other_t', 'sends', 'beeps', 'clicks', 'other_sounds', 'paints', 'lines', 'min_x', 'max_x', 'min_y', 'max_y', 'colour',
         'dot_lines', 'repaints', 'marks', 'mark_x', 'mark_y', 'refs')


def setup(*, reset=True, **state):
    text = base.setup(reset=reset, **state)
    for address, label in FAKES.items():
        text += base.hook(address, label)
    text += f' mov dword ptr [{L.ALLOCATOR:#x}],0\n'
    text += (f' mov dword ptr [game],{L.GAMEMAIN_VTABLE:#x}\n mov dword ptr [game+{L.GAME_BAR:#x}],offset bar\n'
             f' mov dword ptr [bar+{L.BAR_MINIMAP:#x}],offset widget\n mov dword ptr [widget],{L.MINIMAP_VTABLE:#x}\n'
             f' mov byte ptr [widget+{L.VISIBLE:#x}],1\n mov dword ptr [widget+{L.MAP_OBJECT:#x}],1\n'
             ' mov dword ptr [widget+0xc3],0\n mov dword ptr [widget+0xc7],0\n mov dword ptr [widget+0xcb],208\n'
             ' mov dword ptr [widget+0xcf],102\n')
    if reset:
        text += ''.join(f' mov dword ptr [{name}],0\n' for name in ('beeps', 'clicks', 'other_sounds', 'paints'))
        text += ''.join(f' mov dword ptr [{L.Q + k}],0\n' for k in range(0, 24, 4))
    return text


def click(**state):
    return setup(**state) + (' mov dword ptr [view+0x1be],100\n mov dword ptr [view+0x1c2],100\n mov dword ptr [view+0x1c6],100\n'
                             ' mov dword ptr [view+0x1ca],100\n mov ecx,offset view\n push 0\n push 0\n push 1\n push offset pos\n'
                             f' jmp {P.CLICK:#x}\n')


def received(*, sender_host=1, xyz=(100, 50, 0), sent_tick=500, **state):
    words = [0x12e, 7, 0x100000, 0, P.MAGIC, 3, sender_host, *(base.bits(v) for v in xyz), sent_tick, 0]
    return (setup(**state) + ''.join(f' mov dword ptr [packet+{4 * i}],{w:#x}\n' for i, w in enumerate(words))
            + f' mov ecx,offset client\n push 0\n push offset packet\n call {P.RECEIVE:#x}\n')


def view(**state):
    return setup(reset=False, **state) + f' mov esi,offset surface\n mov edi,offset view\n jmp {P.DRAW:#x}\n'


def minimap(**state):
    return setup(reset=False, **state) + f' mov ecx,offset widget\n push offset surface\n call dword ptr [{L.PAINT_SLOT:#x}]\n'


def run(*cases):
    exits = {'swallowed': P.CLICK + 5, 'drawn': P.DRAW_NEXT}
    rows = imgemu.run(AFTER, list(cases), exits, RECORD, data=DATA, helpers=HELPERS)
    return [dict(zip(NAMES, row['values']), exit=row['exit'], stack=row['stack']) for row in rows]


class Sounds(unittest.TestCase):
    def test_the_partner_hears_the_beep_once_for_a_shown_ping_and_not_for_a_dropped_one(self):
        rows = run(received(host=0, sender_host=1), received(host=0, sender_host=1, now=11000, reset=False),
                   received(host=0, sender_host=0, reset=False), received(host=0, sender_host=1, sent_tick=100, reset=False),
                   received(host=0, sender_host=1, curtain=1, reset=False))
        self.assertEqual([(r['exit'], r['stack']) for r in rows], [('returned', 0)] * 5)
        self.assertEqual([r['beeps'] for r in rows], [1, 2, 2, 2, 2])
        self.assertEqual((rows[-1]['clicks'], rows[-1]['other_sounds'], rows[-1]['refs']), (0, 0, 6))   # the String's one reference dropped

    def test_the_sender_hears_the_click_once_per_ping_sent(self):
        rows = run(click(now=10000, host=1), click(now=10200, host=1, reset=False), click(now=10500, host=1, reset=False))
        self.assertEqual([r['exit'] for r in rows], ['swallowed'] * 3)
        self.assertEqual([(r['sends'], r['clicks'], r['beeps']) for r in rows], [(1, 1, 0), (1, 1, 0), (2, 2, 0)])


class World(unittest.TestCase):
    def test_a_marker_in_the_view_stays_in_it_and_is_bigger_in_the_first_second(self):
        rows = run(received(host=0, xyz=(400, 240, 0)), view(host=0, now=10000), view(host=0, now=11500))
        first, later = rows[1], rows[2]
        self.assertEqual((first['exit'], first['dot_lines'] > 0), ('drawn', True))
        self.assertEqual((first['colour'], later['colour']), (P.PARTNER_COLOUR, P.PARTNER_COLOUR))
        self.assertEqual((first['min_x'], first['max_x']), (400 - L.RADIUS_FIRST, 400 + L.RADIUS_FIRST))
        self.assertEqual((later['min_x'], later['max_x']), (400 - L.RADIUS, 400 + L.RADIUS))

    def test_a_place_outside_has_the_marker_inside_the_edge_and_an_arrow(self):
        for xyz in ((-500, 240, 0), (2000, 240, 0), (400, -900, 0), (400, 900, 0), (-500, -900, 0), (2000, 900, 0)):
            with self.subTest(xyz=xyz):
                row = run(received(host=0, xyz=xyz), view(host=0, now=11500))[1]
                self.assertTrue(0 <= row['min_x'] and row['max_x'] < 800, row)
                self.assertTrue(0 <= row['min_y'] and row['max_y'] < 480, row)
                self.assertGreater(row['lines'], 0)

    def test_an_edge_place_inside_the_view_does_not_draw_outside_it(self):
        for xyz in ((2, 2, 0), (798, 478, 0)):
            row = run(received(host=0, xyz=xyz), view(host=0, now=10000))[1]
            self.assertTrue(0 <= row['min_x'] and row['max_x'] <= 800 and 0 <= row['min_y'] and row['max_y'] <= 480, row)

    def test_six_seconds_then_gone_and_gone_with_world_curtain_and_film(self):
        rows = run(received(host=0, now=10000), view(host=0, now=10000 + L.LIFE_MS - 1), view(host=0, now=10000 + L.LIFE_MS),
                   received(host=0, now=20000), view(host=0, now=20100, curtain=1), received(host=0, now=30000),
                   view(host=0, now=30100, movie=1), received(host=0, now=40000),
                   view(host=0, now=40100).replace(f' mov dword ptr [{P.WORLD:#x}],offset world\n',
                                                   f' mov dword ptr [{P.WORLD:#x}],offset world+4\n'))
        self.assertEqual([bool(rows[i]['other_t']) for i in (1, 2, 4, 6, 8)], [True, False, False, False, False])

    def test_a_dark_team_colour_gets_a_white_line(self):
        def white(colour_number, rgb):
            state = ''.join(f' mov dword ptr [{P.COLOURS + 20 * colour_number + 4 * i:#x}],{base.bits(v):#x}\n' for i, v in enumerate(rgb))
            state += f' mov dword ptr [records+{P.RECORD + P.COLOUR_AT}],{colour_number}\n mov dword ptr [world+{P.PLAYERS:#x}],offset records\n'
            state += f' mov dword ptr [world+{P.PLAYERS + 4:#x}],offset records+{39 * P.RECORD}\n'
            return run(state + received(host=0, xyz=(400, 240, 0)), view(host=0, now=11500))[1]
        dark, light = white(5, (0, 0, 1)), white(3, (0, 1, 0))
        self.assertEqual((dark['colour'], light['colour']), (0xff0000ff, 0xff00ff00))
        self.assertEqual(dark['lines'] - light['lines'], 2 * 4)                     # one white diamond in each of the two


class Minimap(unittest.TestCase):
    def test_the_stock_paint_runs_and_the_mark_is_at_the_place(self):
        rows = run(received(host=0, xyz=(100, 0, 50)), minimap(host=0, now=10100))
        row = rows[1]
        self.assertEqual((row['exit'], row['stack'], row['paints'], row['marks']), ('returned', 0, 1, 1))
        self.assertEqual((row['mark_x'], row['mark_y'], row['colour']), (100, 50, P.PARTNER_COLOUR))
        self.assertTrue(0 <= row['min_x'] and row['max_x'] < 208 and 0 <= row['min_y'] and row['max_y'] < 102, row)

    def test_a_far_place_is_held_at_the_edge_in_its_direction(self):
        width, height = 208, 102
        for x, z, expected in ((1000, 51, (width // 2 + width // 2 - L.MAP_X, height // 2)), (-1000, 51, (L.MAP_X, height // 2)),
                               (104, 900, (104, height // 2 + height // 2 - L.MAP_Y)), (104, -900, (104, L.MAP_Y)),
                               (2104, 1051, (104 + 80, 51 + 40)), (-896, -449, (104 - 80, 51 - 40))):
            with self.subTest(x=x, z=z):
                row = run(received(host=0, xyz=(x, 0, z)), minimap(host=0, now=10100))[1]
                self.assertEqual((row['mark_x'], row['mark_y']), expected)
                self.assertTrue(0 <= row['min_x'] and row['max_x'] < width and 0 <= row['min_y'] and row['max_y'] < height, row)

    def test_no_mark_without_a_live_ping_outside_co_op_or_behind_a_curtain(self):
        rows = run(minimap(host=0), received(host=0), minimap(host=0, coop=0), minimap(host=0, curtain=1), minimap(host=0, movie=1),
                   minimap(host=0, now=10000 + L.LIFE_MS), minimap(host=0, now=10100))
        self.assertEqual([r['marks'] for r in rows], [0, 0, 0, 0, 0, 0, 1])
        self.assertEqual([r['paints'] for r in rows[2:]], [1, 2, 3, 4, 5])                   # the stock paint always runs

    def test_the_view_repaints_the_minimap_while_a_ping_lives(self):
        rows = run(received(host=0), view(host=0, now=10100))
        self.assertEqual(rows[1]['repaints'] - rows[0]['repaints'], 2)                    # the view and the minimap widget
        rows = run(received(host=0), view(host=0, now=10100).replace(f' mov byte ptr [widget+{L.VISIBLE:#x}],1\n',
                                                                     f' mov byte ptr [widget+{L.VISIBLE:#x}],0\n'))
        self.assertEqual(rows[1]['repaints'] - rows[0]['repaints'], 1)                    # switched off: left alone


class Structure(unittest.TestCase):
    def test_one_page_four_sites_and_a_second_application_is_refused(self):
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)
        spans = [(offset(BEFORE, a, n), n) for a, n in L.HOOK_SPANS]
        changed = [i for i in range(0x1000, len(BEFORE)) if BEFORE[i] != AFTER[i]]
        self.assertTrue(changed)
        self.assertEqual([i for i in changed if not any(a <= i < a + n for a, n in spans)], [])
        with self.assertRaises(ValueError):
            L._append(AFTER)


if __name__ == '__main__':
    unittest.main()
