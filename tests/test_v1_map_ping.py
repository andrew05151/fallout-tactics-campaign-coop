"""Release V1: the map ping (``campaign_map_ping``) on the composed image under qemu-i386.

The emitted page runs from its four stock sites.  Stock routines are replaced by small fakes: the tick clock, the readability check, the
screen-to-world pick, the chat serializer (keeps the sent payload), the view repaint, the world-to-screen projection (the first two
floats become the screen place) and the surface's line method (counts lines, keeps their bounds and last colour; the white centre
dot's lines are counted and bounded apart, so ``colour`` is the marker's).  The World's player
records and the stock colour table are set by the colour cases; the other cases have no records.
The stock click handler, the double-click continuations, the previous receive head and the draw continuation are exits.
"""
import struct
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_map_ping as P
from tools.campaign_session_lifecycle import offset

DATA = '''
now: .long 0
pickv: .float 100, 200, 0
sent: .zero 32
sends: .long 0
repaints: .long 0
lines: .long 0
min_x: .long 0
max_x: .long 0
min_y: .long 0
max_y: .long 0
colour: .long 0
dot_lines: .long 0
dot_min_x: .long 0
dot_max_x: .long 0
dot_min_y: .long 0
dot_max_y: .long 0
world: .zero 0x900
world30: .zero 0x40
view: .zero 0x300
game: .zero 0x200
client: .zero 0x300
pos: .long 5, 6
packet: .zero 64
records: .zero 13611
surface: .long surface_vt
surface_vt: .zero 0x18
 .long line
'''
HELPERS = '''tick:
 mov eax,[now]
 ret
pick:
 mov eax,[esp+4]
 mov edx,[pickv]
 mov [eax],edx
 mov edx,[pickv+4]
 mov [eax+4],edx
 mov edx,[pickv+8]
 mov [eax+8],edx
 ret 8
send:
 pushad
 mov eax,[esp+36]
 mov esi,[eax]
 mov edi,offset sent
 mov ecx,8
 rep movsd
 inc dword ptr [sends]
 popad
 ret 0xc
repaint:
 inc dword ptr [repaints]
 ret
project:
 mov eax,[esp+4]
 mov edx,[esp+8]
 fld dword ptr [edx]
 fistp dword ptr [eax]
 fld dword ptr [edx+4]
 fistp dword ptr [eax+4]
 ret 8
line:
 pushad
 inc dword ptr [lines]
 mov eax,[esp+36]
 call bound
 mov eax,[esp+40]
 call bound
 mov eax,[esp+44]
 mov eax,[eax]
 cmp eax,0xffffffff
 je 5f
 mov [colour],eax
 popad
 ret 0x10
5: inc dword ptr [dot_lines]
 mov eax,[esp+36]
 call dot
 mov eax,[esp+40]
 call dot
 popad
 ret 0x10
dot:
 mov ebx,[eax]
 cmp ebx,[dot_min_x]
 jge 1f
 mov [dot_min_x],ebx
1: cmp ebx,[dot_max_x]
 jle 2f
 mov [dot_max_x],ebx
2: mov ebx,[eax+4]
 cmp ebx,[dot_min_y]
 jge 3f
 mov [dot_min_y],ebx
3: cmp ebx,[dot_max_y]
 jle 4f
 mov [dot_max_y],ebx
4: ret
bound:
 mov ebx,[eax]
 cmp ebx,[min_x]
 jge 1f
 mov [min_x],ebx
1: cmp ebx,[max_x]
 jle 2f
 mov [max_x],ebx
2: mov ebx,[eax+4]
 cmp ebx,[min_y]
 jge 3f
 mov [min_y],ebx
3: cmp ebx,[max_y]
 jle 4f
 mov [max_y],ebx
4: ret
'''
FAKES = {P.PICK: 'pick', P.SEND: 'send', P.REPAINT: 'repaint', P.PROJECT: 'project'}
S = P.S
RECORD = [f' mov eax,[{S + k:#x}]' for k in (0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44)] + [
    ' mov eax,[sends]', ' mov eax,[sent]', ' mov eax,[sent+4]', ' mov eax,[sent+8]', ' mov eax,[sent+12]', ' mov eax,[sent+16]',
    ' mov eax,[sent+24]', ' mov eax,[repaints]', ' mov eax,[lines]', ' mov eax,[min_x]', ' mov eax,[max_x]', ' mov eax,[min_y]',
    ' mov eax,[max_y]', ' mov eax,[colour]', ' mov eax,[dot_lines]', ' mov eax,[dot_min_x]', ' mov eax,[dot_max_x]',
    ' mov eax,[dot_min_y]', ' mov eax,[dot_max_y]']
NAMES = ('own_t', 'own_x', 'own_y', 'own_z', 'own_world', 'other_t', 'other_x', 'other_y', 'other_z', 'other_world', 'serial', 'sent_at',
         'sends', 'magic', 'sent_serial', 'sent_host', 'sent_x', 'sent_y', 'sent_tick', 'repaints', 'lines', 'min_x', 'max_x', 'min_y',
         'max_y', 'colour', 'dot_lines', 'dot_min_x', 'dot_max_x', 'dot_min_y', 'dot_max_y')


def hook(address, label):
    """The case writes a jump to a fake over a stock routine in the mapped copy."""
    return f' mov byte ptr [{address:#x}],0xe9\n mov eax,offset {label}\n sub eax,{address + 5:#x}\n mov [{address + 1:#x}],eax\n'


def setup(*, coop=1, alt=1, host=0, now=10000, tick=500, view_vt=P.VIEW_VTABLE, mp=1, reset=True, curtain=0, movie=0, mode=0):
    lines = [f' mov dword ptr [{P.TICK:#x}],offset tick', f' mov dword ptr [now],{now}', f' mov dword ptr [{P.COOP:#x}],{coop}',
             f' mov byte ptr [{P.ALT_LEFT:#x}],{alt}', f' mov byte ptr [{P.ALT_RIGHT:#x}],0',
            f' mov dword ptr [{P.WORLD:#x}],offset world',
             f' mov byte ptr [world+{P.MULTIPLAYER:#x}],{mp}', f' mov dword ptr [world+{P.TICK_COUNT:#x}],{tick}',
             ' mov dword ptr [world+0x30],offset world30', f' mov dword ptr [{P.GAME:#x}],offset game', f' mov dword ptr [game+{P.MODE:#x}],{mode}',
             ' mov dword ptr [game+0xfe],offset client', ' mov dword ptr [game+0x102],offset view',
             f' mov dword ptr [client],{P.CLIENT_VTABLE:#x}', f' mov dword ptr [client+0x248],{host}',
             f' mov dword ptr [view],{view_vt:#x}', ' mov dword ptr [view+0xc3],0', ' mov dword ptr [view+0xc7],0',
             ' mov dword ptr [view+0xcb],800', ' mov dword ptr [view+0xcf],480',
             f' mov dword ptr [{P.CURTAIN:#x}],{curtain}'] + [f' mov dword ptr [{a:#x}],{movie}' for a in P.MOVIE_HOLDS[:1]]
    lines += [f' mov dword ptr [{a:#x}],0' for a in P.MOVIE_HOLDS[1:]]
    if reset:
        lines += [f' mov dword ptr [{S + k:#x}],0' for k in range(0, P.STATE_BYTES, 4)]
        lines += [' mov dword ptr [sends],0', ' mov dword ptr [repaints],0', ' mov dword ptr [lines],0', ' mov dword ptr [sent],0']
    lines += [' mov dword ptr [min_x],9999', ' mov dword ptr [max_x],-9999', ' mov dword ptr [min_y],9999',
              ' mov dword ptr [max_y],-9999', ' mov dword ptr [colour],0', ' mov dword ptr [dot_lines],0',
              ' mov dword ptr [dot_min_x],9999', ' mov dword ptr [dot_max_x],-9999', ' mov dword ptr [dot_min_y],9999',
              ' mov dword ptr [dot_max_y],-9999']
    lines += [hook(a, label) for a, label in FAKES.items()]
    lines += [hook(P.READABLE, 'readable')]
    return '\n'.join(lines) + '\n'


def bits(value):
    return struct.unpack('<I', struct.pack('<f', value))[0]


def click(button=1, box=(0, 0), **state):
    return (setup(**state) + f' mov dword ptr [view+0x1be],100\n mov dword ptr [view+0x1c2],100\n mov dword ptr [view+0x1c6],{100 + box[0]}\n'
            f' mov dword ptr [view+0x1ca],{100 + box[1]}\n mov ecx,offset view\n mov ebx,0x1111\n mov esi,0x2222\n mov edi,0x3333\n'
            f' push 0\n push 0\n push {button}\n push offset pos\n jmp {P.CLICK:#x}\n')


def received(*, sender_host=1, magic=P.MAGIC, sent_tick=500, xyz=(300, 400, 0), **state):
    words = [0x12e, 7, 0x100000, 0, magic, 3, sender_host, *(v if isinstance(v, str) else bits(v) for v in xyz), sent_tick, 0]
    lines = setup(**state) + ''.join(f' mov dword ptr [packet+{4 * i}],{w if isinstance(w, str) else hex(w)}\n' for i, w in enumerate(words))
    return lines + f' mov ecx,offset client\n push 0\n push offset packet\n call {P.RECEIVE:#x}\n'


def draw(**state):
    return setup(**state) + f' mov esi,offset surface\n mov edi,offset view\n jmp {P.DRAW:#x}\n'


def teams(host_colour, guest_colour, players=39):
    """``players`` World records with these colour numbers for player 1 and 38, and the stock table entries used here."""
    table = {1: (1, 135 / 255, 0), 3: (0, 1, 0), 5: (0, 0, 1)}
    lines = [f' mov dword ptr [{P.COLOURS + 20 * n + 4 * i:#x}],{bits(v):#x}' for n, rgb in table.items() for i, v in enumerate(rgb)]
    lines += [f' mov dword ptr [records+{n * P.RECORD + P.COLOUR_AT}],{c:#x}' for n, c in ((1, host_colour), (38, guest_colour))]
    lines += [f' mov dword ptr [world+{P.PLAYERS:#x}],offset records',
              f' mov dword ptr [world+{P.PLAYERS + 4:#x}],offset records+{players * P.RECORD}']
    return '\n'.join(lines) + '\n'


def pinged(who, seen_by, **records):
    """Player ``who`` (1 Host, 0 Guest) pings and the picture of game ``seen_by`` is drawn: two cases, the second draws."""
    start = click(host=who) if who == seen_by else received(host=seen_by, sender_host=who)
    return (teams(**records) + start,
            setup(host=seen_by, now=10100, reset=False) + f' mov esi,offset surface\n mov edi,offset view\n jmp {P.DRAW:#x}\n')


class MapPing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base, cls.image = release_v1_images('campaign_map_ping')
        cls.exits = {'stock_click': P.CLICK_HANDLER, 'swallowed': P.CLICK + 5, 'skip_select': P.DOUBLE_SKIP, 'select': P.DOUBLE_NEXT,
                     'prior_receive': P.previous(cls.base), 'drawn': P.DRAW_NEXT}

    def run_cases(self, *cases):
        data = DATA
        helpers = HELPERS + 'readable:\n mov eax,1\n ret\n'
        rows = imgemu.run(self.image, list(cases), self.exits, RECORD, data=data, helpers=helpers)
        return [dict(zip(NAMES, row['values']), exit=row['exit'], stack=row['stack']) for row in rows]

    def test_one_page_four_sites_and_a_second_application_is_refused(self):
        self.assertEqual(len(self.image) - len(self.base), hotfix.PAGE)
        with self.assertRaises(ValueError):
            P._append(self.image)
        spans = [(offset(self.base, a, n), n) for a, n in P.HOOK_SPANS]
        changed = [i for i in range(0x1000, len(self.base)) if self.base[i] != self.image[i]]
        self.assertTrue(changed)
        self.assertEqual([i for i in changed if not any(a <= i < a + n for a, n in spans)], [])

    def test_alt_click_marks_the_place_sends_it_and_gives_no_order(self):
        row, guest = self.run_cases(click(host=1), click(host=0))
        for r in (row, guest):
            self.assertEqual(r['exit'], 'swallowed')                                 # the stock click handler never ran
            self.assertEqual(r['stack'], 0)                                         # the click's arguments were popped
            self.assertEqual((r['own_x'], r['own_y'], r['sends'], r['magic']), (bits(100), bits(200), 1, P.MAGIC))
            self.assertEqual((r['sent_x'], r['sent_y'], r['sent_tick']), (bits(100), bits(200), 500))
            self.assertEqual(r['repaints'], 1)
        self.assertEqual((row['sent_host'], guest['sent_host']), (1, 0))

    def test_other_clicks_stay_stock(self):
        rows = self.run_cases(click(alt=0), click(button=2), click(coop=0), click(mp=0), click(view_vt=0x1234), click(mode=2),
                              click(box=(40, 2)), click(box=(2, -40)))
        for row in rows:
            self.assertEqual(row['exit'], 'stock_click')
            self.assertEqual((row['sends'], row['own_t']), (0, 0))

    def test_at_most_one_ping_every_half_second_and_never_an_order_with_alt(self):
        rows = self.run_cases(click(now=10000), click(now=10200, reset=False), click(now=10499, reset=False),
                              click(now=10500, reset=False))
        self.assertEqual([r['exit'] for r in rows], ['swallowed'] * 4)
        self.assertEqual([r['sends'] for r in rows], [1, 1, 1, 2])

    def test_nothing_hit_sends_nothing_and_still_swallows(self):
        row, = self.run_cases(f' mov eax,[{P.NO_HIT:#x}]\n mov [pickv],eax\n mov eax,[{P.NO_HIT + 4:#x}]\n mov [pickv+4],eax\n'
                              + click() + f' mov dword ptr [pickv],{bits(100):#x}\n mov dword ptr [pickv+4],{bits(200):#x}\n')
        self.assertEqual((row['exit'], row['sends'], row['own_t']), ('swallowed', 0, 0))

    def test_double_click_with_alt_selects_nobody(self):
        def double(alt, **state):
            return setup(alt=alt, **state) + f' mov esi,offset view\n mov cl,1\n mov al,1\n cmp cl,al\n jmp {P.DOUBLE:#x}\n'
        rows = self.run_cases(double(1), double(0), double(1, coop=0),
                              setup(alt=1) + f' mov esi,offset view\n mov cl,2\n mov al,1\n cmp cl,al\n jmp {P.DOUBLE:#x}\n',
                              double(1, mode=14), double(1, mode=2))
        self.assertEqual([r['exit'] for r in rows], ['skip_select', 'select', 'select', 'skip_select', 'skip_select', 'select'])

    def test_the_partners_ping_is_shown_and_only_a_good_one(self):
        good = self.run_cases(received(host=0, sender_host=1))[0]
        self.assertEqual(good['exit'], 'returned')
        self.assertEqual((good['stack'], good['other_x'], good['other_y'], good['repaints']), (0, bits(300), bits(400), 1))
        self.assertNotEqual(good['other_t'], 0)
        dropped = self.run_cases(
            received(host=1, sender_host=1),                                        # own echo
            received(sent_tick=100),                                                # another map's clock
            received(xyz=('0x7f800000', 400, 0)),                                     # not a number
            received(view_vt=0x999),                                                # no mission view (world map, menu)
            received(curtain=1), received(movie=1), received(coop=0), received(mp=0))
        for row in dropped:
            self.assertEqual((row['exit'], row['other_t']), ('returned', 0))           # consumed, never chat
        other = self.run_cases(received(magic=0x12345678))[0]
        self.assertEqual(other['exit'], 'prior_receive')                             # every other packet goes on

    def test_the_marker_is_drawn_clamped_in_the_view_and_expires(self):
        inside, = self.run_cases(received(xyz=(300, 200, 0)) + setup(now=10100, reset=False)
                                 + f' mov esi,offset surface\n mov edi,offset view\n jmp {P.DRAW:#x}\n')
        self.assertEqual(inside['exit'], 'drawn')
        self.assertEqual((inside['lines'], inside['colour']), (15, P.PARTNER_COLOUR))
        self.assertEqual((inside['min_x'], inside['max_x']), (300 - P.RADIUS, 300 + P.RADIUS))
        self.assertEqual([inside[k] for k in ('dot_lines', 'dot_min_x', 'dot_max_x', 'dot_min_y', 'dot_max_y')], [3, 298, 302, 199, 201])
        outside, = self.run_cases(received(xyz=(-500, 5000, 0)) + setup(now=10100, reset=False)
                                  + f' mov esi,offset surface\n mov edi,offset view\n jmp {P.DRAW:#x}\n')
        self.assertEqual((outside['min_x'], outside['max_x']), (P.EDGE_X - P.RADIUS, P.EDGE_X + P.RADIUS))
        self.assertLessEqual(outside['max_y'], 480 - P.EDGE_BOTTOM + P.RADIUS + 2)   # above the buttons over the view
        above, = self.run_cases(received(xyz=(300, -5000, 0)) + setup(now=10100, reset=False)
                                + f' mov esi,offset surface\n mov edi,offset view\n jmp {P.DRAW:#x}\n')
        self.assertGreaterEqual(above['min_y'], P.EDGE_TOP - P.RADIUS)                  # below the plates over the view
        rows = self.run_cases(
            received(xyz=(300, 200, 0), now=10000),
            draw(now=10000 + P.LIFE_MS - 1, reset=False),
            draw(now=10000 + P.LIFE_MS + 2, reset=False),
            received(xyz=(300, 200, 0), now=20000),
            ' mov dword ptr [world+0x800],0\n' + draw(now=20100, reset=False).replace(
                f' mov dword ptr [{P.WORLD:#x}],offset world\n', f' mov dword ptr [{P.WORLD:#x}],offset world+4\n'))
        self.assertNotEqual(rows[1]['other_t'], 0)
        self.assertEqual(rows[2]['other_t'], 0)                                       # gone after four seconds
        self.assertEqual(rows[4]['other_t'], 0)                                       # gone with its World

    def pictures(self, *pings):
        rows = self.run_cases(*(case for ping in pings for case in ping))[1::2]
        self.assertEqual([(r['exit'], r['lines']) for r in rows], [('drawn', 15)] * len(pings))
        self.assertEqual([r['dot_lines'] for r in rows], [3] * len(pings))          # the white centre on every colour
        return [r['colour'] for r in rows]

    def test_both_games_draw_a_ping_in_the_pinging_players_team_colour(self):
        green, blue, orange = 0xff00ff00, 0xff0000ff, 0xffff8700
        for records, host, guest in ((dict(host_colour=3, guest_colour=5), green, blue),
                                     (dict(host_colour=0x15, guest_colour=0x21), blue, orange)):   # only the low four bits count
            with self.subTest(**records):
                colours = self.pictures(*(pinged(who, seen_by, **records) for who in (1, 0) for seen_by in (1, 0)))
                self.assertEqual(colours, [host, host, guest, guest])

    def test_without_the_players_record_the_fixed_colours_stay(self):
        short = dict(host_colour=3, guest_colour=5, players=38)                   # records 0 to 37: no Guest
        self.assertEqual(self.pictures(pinged(0, 1, **short), pinged(0, 0, **short), pinged(1, 0, **short)),
                         [P.PARTNER_COLOUR, P.OWN_COLOUR, 0xff00ff00])
        none = tuple(case.replace('offset records\n', '0\n', 1) for case in pinged(1, 1, **short))   # no records at all
        self.assertEqual(self.pictures(none), [P.OWN_COLOUR])

    def test_a_marker_set_and_drawn_at_the_same_clock_count_stays(self):
        # On Windows the count stands still for 10-16 ms, so the first picture can come at the count the marker was set at.
        for now, stamp in ((10000, 10000), (0, 0xffffffff)):
            with self.subTest(now=now):
                partner = self.run_cases(received(xyz=(300, 200, 0), now=now), draw(now=now, reset=False))
                self.assertEqual((partner[0]['other_t'], partner[1]['other_t'], partner[1]['lines']), (stamp, stamp, 15))
        own = self.run_cases(click(now=10000), draw(now=10000, reset=False))
        self.assertEqual((own[0]['own_t'], own[1]['own_t'], own[1]['lines']), (10000, 10000, 15))

    def test_no_marker_in_single_player_or_during_a_film(self):
        rows = self.run_cases(received(), draw(coop=0, reset=False), draw(curtain=1, reset=False), draw(movie=1, reset=False))
        for row in rows[1:]:
            self.assertEqual((row['exit'], row['lines']), ('drawn', 0))


if __name__ == '__main__':
    unittest.main()
