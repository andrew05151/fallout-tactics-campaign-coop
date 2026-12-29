"""Release V1 ``campaign_start_refused_exit``: a refused mission start under the running game screen leaves to the main menu (whole image, qemu).

The menu's constructor, the allocator, the message box, the clock and ``IsBadReadPtr`` are stand-ins; the rest is the image's code.
"""
import struct
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_start_refused_exit as layer
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_start_refused_exit')
UPDATED, PUMPED = layer.verify(BEFORE)
S, M = layer.S, layer.M
FAKE = 0xd2e000                                  # harness scratch: +0.. stand-in addresses ; +0x20 menus built, +0x24 its parent, +0x28 boxes,
STANDINS = ((layer.NEW, 'new'), (layer.MENU, 'menu'), (layer.MESSAGE_BOX, 'box'), (layer.STRING_NEW, 'string'))      # +0x2c kind, +0x30 text
PATCHES = tuple((address, b'\xff\x25' + struct.pack('<I', FAKE + 4 * n)) for n, (address, _) in enumerate(STANDINS))
HELPERS = f'''new:
 mov eax,offset mainmenu
 ret
menu:
 inc dword ptr [{FAKE + 0x20:#x}]
 mov eax,[esp+4]
 mov [{FAKE + 0x24:#x}],eax
 inc dword ptr [{M + 4:#x}]
 mov dword ptr [{M:#x}],0
 mov [{M + 24:#x}],ecx
 mov dword ptr [ecx],{layer.MENU_VTABLE:#x}
 mov eax,ecx
 ret 4
box:
 inc dword ptr [{FAKE + 0x28:#x}]
 mov eax,[esp+12]
 mov [{FAKE + 0x2c:#x}],eax
 cmp dword ptr [esp+4],offset mainmenu
 jne 1f
 inc dword ptr [{FAKE + 0x34:#x}]
1:
 ret
string:
 mov eax,[esp+4]
 mov [{FAKE + 0x30:#x}],eax
 mov dword ptr [ecx],offset text+12
 mov eax,ecx
 ret 8
readable:
 xor eax,eax
 ret 8
clock:
 mov eax,[{FAKE + 0x38:#x}]
 ret
'''
DATA = ('world: .zero 0x1000\ngamemain: .zero 0x200\nanother: .zero 0x200\nclient: .zero 0x400\nserver: .zero 0x100\nhead: .zero 0x40\nown: .zero 0x40\n'
        'partner: .zero 0x40\nmainmenu: .zero 0x124\ntext: .long 100,0,0,0,0\nframe: .zero 0x40\n')


def lines(*items):
    return ''.join(' ' + item + '\n' for item in items)


def scene(*, coop=1, game='offset gamemain', host=1, active=1, note=0, built=0, screen='offset gamemain', gone=0, now=5000, at=1000, menus=3, transition=1, presses=(0, 0, 0), noted=0):
    out = [f'mov dword ptr [{FAKE + 4 * n:#x}],offset {name}' for n, (_, name) in enumerate(STANDINS)]
    out += [f'mov dword ptr [{FAKE + k:#x}],0' for k in range(0x20, 0x38, 4)]
    out += [f'mov dword ptr [{at_:#x}],{value}' for at_, value in (
        (FAKE + 0x38, now), (0x7fc13c, 'offset readable'), (layer.TICK, 'offset clock'), (layer.COOP, coop), (layer.GAME, game),
        (layer.WORLD, 'offset world'), (layer.ROOT, 0x5150), (M + 4, menus), (M + 24, 0),
        (S, note), (S + 4, at), (S + 8, built), (S + 0xc, screen), (S + 0x10, gone), (S + 0x14, 0), (S + 0x18, 0), (S + 0x1c, noted), (layer.J, transition), *((M + 8 + 4 * n, count) for n, count in enumerate(presses)))]
    out += ['mov dword ptr [client],0x824ec0', f'mov dword ptr [client+0x248],{"offset server" if host else 0}', 'mov byte ptr [client+0x1f4],0',
            'mov dword ptr [server],0x825260', 'mov dword ptr [server+0xdb],offset head', 'mov dword ptr [head],offset own',
            'mov dword ptr [head+4],offset partner', 'mov dword ptr [own],offset partner', 'mov dword ptr [own+4],offset head',
            'mov byte ptr [own+8],1', 'mov byte ptr [own+0xf],1', 'mov dword ptr [partner],offset head', 'mov dword ptr [partner+4],offset own',
            'mov byte ptr [partner+8],1', f'mov byte ptr [partner+0xf],{int(active == 2)}']
    return lines(*out)


MARKED = lines('mov ebx,0x11', 'mov edi,0x33', 'mov ebp,0', 'mov esi,offset client')
STATE = [f' mov eax,[{S + 4 * n:#x}]' for n in (0, 4, 5, 6)]                                  # state, gone, refused, messages
KEEP = [' mov eax,ebx', ' mov eax,edi', ' mov eax,ebp', ' mov eax,esi\n sub eax,offset client']


def run(raw, text, exits, record):
    return imgemu.run(raw, [text], exits, record, data=DATA, helpers=HELPERS, patches=PATCHES)[0]


class Structure(unittest.TestCase):
    def test_changes_five_routes_and_appends_one_page(self):
        spans = {offset(BEFORE, site, size) + k for site, size in layer.HOOK_SPANS for k in range(size)}
        changed = {i for i in range(0x1000, len(BEFORE)) if AFTER[i] != BEFORE[i]}
        self.assertTrue(changed and changed <= spans, sorted(changed - spans)[:8])
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)
        with self.assertRaises(ValueError):
            layer._append(AFTER)


class RefusedStart(unittest.TestCase):
    """From the original's test of the start call's answer (``0x63761e``)."""
    def start(self, answer=0, raw=AFTER, **keywords):
        row = run(raw, scene(**keywords) + MARKED + lines(f'mov eax,{answer}', 'jmp 0x63761e'),
                  {'thrown': layer.FAILED_NEXT if raw is AFTER else layer.FAILED_SITE, 'ended': layer.STARTED}, STATE + KEEP)
        self.assertEqual(row['values'][4:], [0x11, 0x33, 0, 0])
        return row['exit'], tuple(row['values'][:4])

    def test_the_original_throws_and_we_leave(self):
        self.assertEqual(self.start(raw=BEFORE)[0], 'thrown')
        self.assertEqual(self.start(), ('ended', (1, 1, 1, 0)))                       # the Host, the partner lost
        self.assertEqual(self.start(active=2), ('ended', (1, 0, 1, 0)))               # refused for another reason
        self.assertEqual(self.start(host=0), ('ended', (1, 0, 1, 0)))                 # the Guest
        self.assertEqual(self.start(note=1), ('ended', (1, 0, 0, 0)))                 # asked again: noted once

    def test_everything_else_stays_original(self):
        self.assertEqual(self.start(answer=1), ('ended', (0, 0, 0, 0)))
        self.assertEqual(self.start(coop=0), ('thrown', (0, 0, 0, 0)))
        self.assertEqual(self.start(game=0), ('thrown', (0, 0, 0, 0)))


class Hold(unittest.TestCase):
    def update(self, **keywords):
        text = scene(**keywords) + lines('mov ebx,0x11', 'mov edi,0x33', 'mov ebp,0x44', 'mov esi,offset world', 'mov eax,0xaabbccdd',
                                         f'jmp {layer.UPDATE_SITE:#x}')
        row = run(AFTER, text, {'left': layer.UPDATE_LEAVE, 'runs': UPDATED}, [' mov eax,[regs]'] + KEEP[:3])
        self.assertEqual(row['values'][1:], [0x11, 0x33, 0x44])
        return row['exit'], row['values'][0]

    def test_the_world_stands_until_its_screen_has_ended(self):
        self.assertEqual(self.update(note=0), ('runs', 0xaabbccdd))
        for note in (1, 2):
            self.assertEqual(self.update(note=note), ('left', 0xaabbcc00))
            self.assertEqual(self.update(note=note, game='offset another'), ('runs', 0xaabbccdd))


class Timers(unittest.TestCase):
    """The view timer and the CONNECTING list's timer find no game screen while it is being left."""
    def test_the_view_timer(self):
        for raw, note, game, expected in ((AFTER, 0, 'offset gamemain', 'on'), (AFTER, 0, 0, 'nothing'), (AFTER, 2, 'offset another', 'on'), (AFTER, 1, 'offset gamemain', 'nothing'),
                                          (AFTER, 2, 'offset gamemain', 'nothing'), (BEFORE, 2, 'offset gamemain', 'on')):
            text = scene(note=note, game=game) + lines('mov byte ptr [client+0x24e],0', 'mov ecx,offset client', 'jmp 0x632b90')
            row = run(raw, text, {'nothing': 0x632c46, 'on': 0x632bb2}, [' mov eax,[regs+4]\n sub eax,offset client'])
            self.assertEqual((row['exit'], row['values'], row['stack']), (expected, [0], 24))

    def test_the_connecting_list_timer(self):
        """``0x640ad0`` begins with an exception frame (FS), which this harness does not have: from its question on."""
        for raw, note, game, expected in ((AFTER, 0, 'offset gamemain', 'on'), (AFTER, 0, 0, 'nothing'), (AFTER, 2, 'offset another', 'on'), (AFTER, 1, 'offset gamemain', 'nothing'),
                                          (AFTER, 2, 'offset gamemain', 'nothing'), (BEFORE, 2, 'offset gamemain', 'on')):
            text = scene(note=note, game=game) + lines('sub esp,0x70', 'mov ecx,offset client', 'mov ebx,0x11', 'jmp 0x640ae8')
            row = run(raw, text, {'nothing': 0x640cb7, 'on': 0x640b06}, [' mov eax,[regs+4]\n sub eax,offset client'])
            self.assertEqual((row['exit'], row['values'], row['stack']), (expected, [0], 0x70 + 12))


class Pump(unittest.TestCase):
    WORDS = STATE + [f' mov eax,[{FAKE + k:#x}]' for k in (0x20, 0x24, 0x28, 0x2c, 0x34)] + [f' mov eax,[{layer.J:#x}]', f' mov eax,[{S + 0x1c:#x}]']

    def frame(self, extra=(), frames=1, **keywords):
        text = scene(**keywords) + lines(*extra) + lines('mov ebx,0x11', 'mov edi,0x33', 'mov ebp,0x44', 'mov esi,offset client', f'jmp {layer.PUMP_SITE:#x}')
        row = run(AFTER, text, {'on': PUMPED}, self.WORDS + KEEP)
        self.assertEqual((row['exit'], row['values'][11:]), ('on', [0x11, 0x33, 0x44, 0]))
        return dict(zip(('state', 'gone', 'refused', 'said', 'menus', 'parent', 'boxes', 'kind', 'on_menu', 'transition', 'noted'), row['values']))

    MENU_UP = (f'mov dword ptr [{M + 24:#x}],offset mainmenu', f'mov dword ptr [mainmenu],{layer.MENU_VTABLE:#x}')

    def check(self, result, **expected):
        self.assertEqual({key: result[key] for key in expected}, expected)

    def test_the_menu_is_built_once_by_the_ordinary_exit(self):
        self.check(self.frame(note=1), state=2, menus=1, parent=0x5150, boxes=0)
        self.check(self.frame(note=0), state=0, menus=0, boxes=0)
        self.check(self.frame(note=1, game=0), state=0, menus=0)                      # the screen ended by itself
        self.check(self.frame(note=1, game='offset another'), state=0, menus=0)

    def test_a_pending_transition_ends_with_the_menu(self):
        """``campaign_loading_curtain`` keeps a raised curtain for J 2..10, whatever stands under it."""
        for before in range(15):
            after = 0 if 2 <= before <= 10 else before
            self.check(self.frame(note=1, transition=before), state=2, menus=1, transition=after)
            self.check(self.frame(note=1, transition=before, game=0), state=0, menus=0, transition=after)
            self.check(self.frame(note=0, transition=before), transition=before)

    def test_a_press_on_the_menu_or_another_game_screen_drops_the_message(self):
        ready = dict(note=2, built=3, menus=4, coop=0, extra=self.MENU_UP)
        self.check(self.frame(note=1, presses=(5, 6, 7)), state=2, noted=18)
        self.check(self.frame(**ready, game=0, presses=(5, 6, 7), noted=18), state=0, boxes=1)
        for presses in ((6, 6, 7), (5, 7, 7), (5, 6, 8)):
            self.check(self.frame(**ready, presses=presses, noted=18), state=2, boxes=0)                # its own screen is still ending: guarded
            self.check(self.frame(**ready, game=0, presses=presses, noted=18), state=0, boxes=0)
        self.check(self.frame(**ready, game='offset another'), state=0, boxes=0)

    def test_the_reason_is_shown_when_the_screen_is_gone(self):
        self.check(self.frame(note=2, built=3, menus=4, coop=0, extra=self.MENU_UP), state=2, menus=0, boxes=0)       # still ending
        for gone in (0, 1):
            self.check(self.frame(note=2, built=3, menus=4, coop=0, game=0, gone=gone, extra=self.MENU_UP),
                       state=0, said=1, menus=0, boxes=1, kind=4, on_menu=1)

    def test_no_message_over_anything_else(self):
        ready = dict(note=2, built=3, menus=4, coop=0, game=0)
        self.check(self.frame(**{**ready, 'menus': 3}, extra=self.MENU_UP), state=2, boxes=0)                         # no new menu yet
        self.check(self.frame(**{**ready, 'coop': 1}, extra=self.MENU_UP), state=0, boxes=0)                          # the player went on
        self.check(self.frame(**ready, extra=(f'mov dword ptr [{M + 24:#x}],offset mainmenu', 'mov dword ptr [mainmenu],0x1234')), state=2, boxes=0)
        self.check(self.frame(**ready, now=1000 + layer.WAIT_MS, extra=self.MENU_UP), boxes=1)
        self.check(self.frame(**ready, now=1001 + layer.WAIT_MS, extra=self.MENU_UP), state=0, boxes=0)

    def test_the_text_names_the_reason(self):
        for gone, words in ((1, 'the other player is no longer in the game'), (0, 'The mission could not be started')):
            text = scene(note=2, built=3, menus=4, coop=0, game=0, gone=gone) + lines(*self.MENU_UP, f'jmp {layer.PUMP_SITE:#x}')
            size = 128
            row = run(AFTER, text, {'on': PUMPED}, [f' mov eax,[{FAKE + 0x30:#x}]\n mov eax,[eax+{4 * n}]' for n in range(size // 4)])
            shown = struct.pack(f'<{size // 4}I', *row['values']).split(b'\0')[0].decode()
            self.assertIn(words, shown)
        for text in layer.TEXT.values():
            self.assertLess(len(text), 170)


if __name__ == '__main__':
    unittest.main()
