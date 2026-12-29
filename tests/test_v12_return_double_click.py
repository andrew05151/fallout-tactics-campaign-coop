"""V1.2: the second click of a double click on CLOSE leaves no mark; any other press ends the automatic return as before."""
import struct
import unittest

from tests import layer_base
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_return_double_click as layer

BEFORE, AFTER = layer_base.release_v1_images('campaign_return_double_click')
imgemu = layer_base.imgemu
B, S, CLICK = layer.B, layer.screens.S, layer.screens.CLICK
FLAG = 0x8bdf90
DATA = 'tick_now: .long 0\nevent: .zero 0x40\nflags_after: .long 0\nkept: .zero 20\n'
HELPERS = '''
tick_stub:
 mov eax,[tick_now]
 ret
'''


def closed(at):
    """The end window closed at this tick."""
    return f' mov dword ptr [{layer.CLOSED_AT:#x}],{at}\n'


def clean():
    words = ''.join(f' mov dword ptr [{B + at:#x}],0\n' for at in range(0, layer.STATE_BYTES, 4)) + closed(0)
    return (words + f' mov dword ptr [{layer.TICK:#x}],offset tick_stub\n mov byte ptr [{layer.screens.PRESS_NEXT:#x}],0xc3\n'
            f' mov byte ptr [{S + CLICK:#x}],0\n')


def press(tick, x, y, button=1, forget=True):
    """One press at (x, y); ``forget`` clears the mark first, as the CLOSE does."""
    text = f' mov byte ptr [{S + CLICK:#x}],0\n' if forget else ''
    return (text + f' mov dword ptr [tick_now],{tick}\n mov dword ptr [event+{layer.EVENT_X}],{x}\n'
            f' mov dword ptr [event+{layer.EVENT_Y}],{y}\n mov byte ptr [{FLAG + button:#x}],0\n mov eax,{button}\n mov esi,offset event\n'
            f' mov ebx,0x1111\n mov edi,0x2222\n mov ebp,0x3333\n mov ecx,0x4444\n mov edx,0x5555\n stc\n call {layer.SITE:#x}\n'
            ' pushfd\n pop dword ptr [flags_after]\n mov [kept],ebx\n mov [kept+4],edi\n mov [kept+8],ebp\n mov [kept+12],ecx\n'
            ' mov [kept+16],edx\n')


RECORD = [f' movzx eax,byte ptr [{S + CLICK:#x}]', f' mov eax,[{B + layer.SWALLOWED:#x}]']


def run(*cases, record=RECORD):
    rows = imgemu.run(AFTER, [clean() + case for case in cases], {}, record, data=DATA, helpers=HELPERS)
    return [row['values'] for row in rows]


class Repeat(unittest.TestCase):
    def test_the_second_click_of_a_double_click_leaves_no_mark(self):
        first = press(100000, 400, 560)
        rows = run(first + press(100200, 400, 560),                    # the usual double click
                   first + press(101000, 410, 552),                    # a slow one, the mouse moved a little
                   first + press(102000, 432, 528),                    # the bounds themselves
                   first + press(100200, 400, 560) + press(100400, 400, 560))     # a triple click
        self.assertEqual(rows, [[0, 1], [0, 1], [0, 1], [0, 2]])

    def test_every_other_press_ends_the_return(self):
        first = press(100000, 400, 560)
        rows = run(first,                                               # the first press itself
                   first + press(102001, 400, 560),                     # too late
                   first + press(100200, 433, 560),                     # elsewhere
                   first + press(100200, 367, 560),
                   first + press(100200, 400, 593),
                   first + press(100200, 400, 527),
                   first + press(100200, 640, 116),                     # LOAD CAMPAIGN right after CLOSE
                   first + press(99000, 400, 560))                      # an older tick (the count wraps: not a repeat)
        self.assertEqual(rows, [[1, 0]] * 8)

    def test_the_second_press_on_close_handled_when_the_menu_is_there(self):
        first = press(100000, 400, 560) + closed(100090)
        rows = run(first + press(103400, 400, 560),                             # measured: 3.4 s later
                   first + press(103400, 400, 560) + press(103420, 400, 560),   # a triple click, both queued
                   first + press(110090, 410, 565),                             # the bound itself
                   first + press(110091, 400, 560),                             # too long after the close
                   first + press(103400, 640, 116),                             # a button of the menu: the player takes over
                   press(95000, 400, 560) + closed(100090) + press(103400, 400, 560),   # the noted press was not the CLOSE
                   press(100000, 400, 560) + press(103400, 400, 560))           # no end window at all
        self.assertEqual(rows, [[0, 1], [0, 2], [0, 1], [1, 0], [1, 0], [1, 0], [1, 0]])

    def test_the_tick_count_may_wrap(self):
        rows = run(press(0xffffff00, 400, 560) + press(0x100, 400, 560),
                   press(0xffffff00, 400, 560) + closed(0xffffff80) + press(0xd00, 400, 560))
        self.assertEqual(rows, [[0, 1], [0, 1]])

    def test_an_earlier_mark_stays(self):
        # only the repeated press leaves none; what is there is not taken back
        rows = run(press(100000, 400, 560) + press(100200, 400, 560, forget=False))
        self.assertEqual(rows, [[1, 1]])

    def test_the_button_is_stored_and_nothing_else_moves(self):
        record = [f' movzx eax,byte ptr [{FLAG + 2:#x}]', ' mov eax,[flags_after]\n and eax,1',
                  *(f' mov eax,[kept+{4 * n}]' for n in range(5))]
        rows = run(press(100000, 400, 560, button=2), press(100000, 400, 560) + press(100100, 400, 560, button=2), record=record)
        for row in rows:
            self.assertEqual(row, [1, 1, 0x1111, 0x2222, 0x3333, 0x4444, 0x5555])   # the game's own store; flags and registers kept


class Sites(unittest.TestCase):
    def test_only_the_named_site_changes_and_a_second_application_is_refused(self):
        changed = {i for i, (a, b) in enumerate(zip(BEFORE, AFTER)) if a != b}
        sites = set()
        for site, size in layer.HOOK_SPANS:
            at = imgemu.file_offset(BEFORE, site)
            sites |= set(range(at, at + size))
        pe = struct.unpack_from('<I', BEFORE, 60)[0]
        headers = set(range(pe, struct.unpack_from('<I', BEFORE, pe + 24 + 60)[0]))
        self.assertEqual(changed - sites - headers, set())
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)
        with self.assertRaises(ValueError):
            layer.plan(AFTER)
        for site in (layer.SITE, layer.screens.PRESS_NEXT, 0x72787a):
            image = bytearray(BEFORE)
            image[imgemu.file_offset(BEFORE, site)] ^= 0xff
            with self.assertRaises(ValueError, msg=hex(site)):
                layer.plan(bytes(image))


if __name__ == '__main__':
    unittest.main()
