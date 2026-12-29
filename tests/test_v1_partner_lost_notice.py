"""V1.1 ``campaign_partner_lost_notice``: a game ended by a shared window's recovery says why at the main menu (whole image, qemu).

The message box, the String constructor, the clock and ``IsBadReadPtr`` are stand-ins; the rest is the image's code.
"""
import struct
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_partner_lost_notice as layer
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_partner_lost_notice')
PUMPED = layer.verify(BEFORE)
S, M = layer.S, layer.M
FAKE = 0xd2e000                                  # harness scratch: +0.. stand-in addresses ; +0x20 boxes, +0x24 boxes on the menu, +0x28 text
STANDINS = ((layer.MESSAGE_BOX, 'box'), (layer.STRING_NEW, 'string'))
PATCHES = tuple((address, b'\xff\x25' + struct.pack('<I', FAKE + 4 * n)) for n, (address, _) in enumerate(STANDINS))
HELPERS = f'''box:
 inc dword ptr [{FAKE + 0x20:#x}]
 cmp dword ptr [esp+4],offset mainmenu
 jne 1f
 inc dword ptr [{FAKE + 0x24:#x}]
1:
 ret
string:
 mov eax,[esp+4]
 mov [{FAKE + 0x28:#x}],eax
 mov dword ptr [ecx],offset text+12
 mov eax,ecx
 ret 8
readable:
 xor eax,eax
 ret 8
clock:
 mov eax,[{FAKE + 0x2c:#x}]
 ret
'''
DATA = ('gamemain: .zero 0x200\nanother: .zero 0x200\nclient: .zero 0x400\nserver: .zero 0x100\nhead: .zero 0x40\nown: .zero 0x40\n'
        'partner: .zero 0x40\nmainmenu: .zero 0x124\ntext: .long 100,0,0,0,0\n')


def lines(*items):
    return ''.join(' ' + item + '\n' for item in items)


def scene(*, coop=1, game='offset gamemain', host=1, active=1, note=0, built=3, screen='offset gamemain', gone=0, now=5000, at=1000, menus=3,
          presses=(0, 0, 0), noted=0, menu_up=False):
    out = [f'mov dword ptr [{FAKE + 4 * n:#x}],offset {name}' for n, (_, name) in enumerate(STANDINS)]
    out += [f'mov dword ptr [{FAKE + k:#x}],0' for k in (0x20, 0x24, 0x28)]
    out += [f'mov dword ptr [{address:#x}],{value}' for address, value in (
        (FAKE + 0x2c, now), (0x7fc13c, 'offset readable'), (layer.TICK, 'offset clock'), (layer.COOP, coop), (layer.GAME, game),
        (M + 4, menus), (M + 24, 'offset mainmenu' if menu_up else 0), (S, note), (S + 4, at), (S + 8, built), (S + 0xc, screen),
        (S + 0x10, gone), (S + 0x14, 0), (S + 0x18, 0), (S + 0x1c, noted), *((M + 8 + 4 * n, count) for n, count in enumerate(presses)))]
    out += [f'mov dword ptr [mainmenu],{layer.MENU_VTABLE:#x}', 'mov dword ptr [gamemain+0xfe],offset client',
            'mov dword ptr [client],0x824ec0', f'mov dword ptr [client+0x248],{"offset server" if host else 0}',
            'mov dword ptr [server],0x825260', 'mov dword ptr [server+0xdb],offset head', 'mov dword ptr [head],offset own',
            'mov dword ptr [head+4],offset partner', 'mov dword ptr [own],offset partner', 'mov dword ptr [own+4],offset head',
            'mov byte ptr [own+8],1', 'mov byte ptr [own+0xf],1', 'mov dword ptr [partner],offset head', 'mov dword ptr [partner+4],offset own',
            'mov byte ptr [partner+8],1', f'mov byte ptr [partner+0xf],{int(active == 2)}']
    return lines(*out)


# +0 state, +0x10 gone, +0xc screen - gamemain, +8 menus, +0x1c presses, +0x14 noted
NOTE = [f' mov eax,[{S:#x}]', f' mov eax,[{S + 0x10:#x}]', f' mov eax,[{S + 0xc:#x}]\n sub eax,offset gamemain', f' mov eax,[{S + 8:#x}]',
        f' mov eax,[{S + 0x1c:#x}]', f' mov eax,[{S + 0x14:#x}]']
MARKED = lines('mov ebx,0x11', 'mov edi,0x33', 'mov ebp,0x44', 'mov esi,0x55')
KEEP = [' mov eax,ebx', ' mov eax,edi', ' mov eax,ebp', ' mov eax,esi']


def run(raw, text, exits, record):
    return imgemu.run(raw, [text], exits, record, data=DATA, helpers=HELPERS, patches=PATCHES)[0]


class Structure(unittest.TestCase):
    def test_changes_three_routes_and_appends_one_page(self):
        spans = {offset(BEFORE, site, size) + k for site, size in layer.HOOK_SPANS for k in range(size)}
        changed = {i for i in range(0x1000, len(BEFORE)) if AFTER[i] != BEFORE[i]}
        self.assertTrue(changed and changed <= spans, sorted(changed - spans)[:8])
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)
        with self.assertRaises(ValueError):
            layer._append(AFTER)

    def test_the_two_endings_are_every_direct_call_of_end(self):
        """All rel32 calls and jumps into ``End`` in every section of the image, before this layer."""
        pe = struct.unpack_from('<I', BEFORE, 60)[0]
        count, opt = struct.unpack_from('<H', BEFORE, pe + 6)[0], pe + 24
        table, base = opt + struct.unpack_from('<H', BEFORE, pe + 20)[0], struct.unpack_from('<I', BEFORE, opt + 28)[0]
        found = []
        for i in range(count):
            vsize, va, size, at = struct.unpack_from('<IIII', BEFORE, table + 40 * i + 8)
            data = BEFORE[at:at + min(size, max(vsize, size))]
            found += [base + va + k for k in range(len(data) - 4) if data[k] in (0xe8, 0xe9)
                      and (base + va + k + 5 + struct.unpack_from('<i', data, k + 1)[0]) & 0xffffffff == layer.END]
        self.assertEqual(sorted(found), sorted(layer.SITES))


class Ending(unittest.TestCase):
    """The recovery's ``push 16 ; call End``: End is reached with the same object and argument."""
    def end(self, site=layer.SITES[0], **keywords):
        text = scene(**keywords) + MARKED + lines('mov ecx,offset gamemain', 'push 16', f'jmp {site:#x}')
        row = run(AFTER, text, {'end': layer.END}, [' mov eax,[regs+4]\n sub eax,offset gamemain', ' mov eax,[regs+16]\n mov eax,[eax+4]'] + KEEP + NOTE)
        self.assertEqual(row['values'][:6], [0, 16, 0x11, 0x33, 0x44, 0x55])
        return tuple(row['values'][6:])                                             # state, gone, screen, menus, presses, noted

    def test_both_sites_note_the_ending(self):
        for site in layer.SITES:
            self.assertEqual(self.end(site, presses=(1, 2, 3), menus=7), (1, 1, 0, 7, 6, 1))

    def test_the_reason(self):
        self.assertEqual(self.end(active=2)[:2], (1, 0))                            # still in the Host's member list
        self.assertEqual(self.end(host=0)[:2], (1, 0))                              # the Guest

    def test_outside_co_op_and_for_another_screen_only_end_runs(self):
        self.assertEqual(self.end(coop=0)[0], 0)
        self.assertEqual(self.end(game='offset another')[0], 0)


class Pump(unittest.TestCase):
    WORDS = [f' mov eax,[{S:#x}]', f' mov eax,[{S + 0x18:#x}]', f' mov eax,[{FAKE + 0x20:#x}]', f' mov eax,[{FAKE + 0x24:#x}]']

    def frame(self, **keywords):
        keywords = {'note': 1, 'coop': 0, 'game': 0, 'menus': 4, 'menu_up': True, **keywords}
        text = scene(**keywords) + MARKED + lines(f'jmp {layer.PUMP_SITE:#x}')
        row = run(AFTER, text, {'on': PUMPED}, self.WORDS + KEEP)
        self.assertEqual((row['exit'], row['values'][4:]), ('on', [0x11, 0x33, 0x44, 0x55]))
        return tuple(row['values'][:4])                                             # state, shown, boxes, on the menu

    def test_the_message_once_on_the_new_menu(self):
        self.assertEqual(self.frame(), (0, 1, 1, 1))
        self.assertEqual(self.frame(note=0), (0, 0, 0, 0))

    def test_it_waits_for_the_screen_and_the_menu(self):
        self.assertEqual(self.frame(coop=1, game='offset gamemain', menus=3), (1, 0, 0, 0))      # End not yet carried out
        self.assertEqual(self.frame(menus=3), (1, 0, 0, 0))                                       # no new menu yet
        self.assertEqual(self.frame(menu_up=False), (1, 0, 0, 0))

    def test_no_message_over_anything_else(self):
        self.assertEqual(self.frame(presses=(1, 0, 0)), (0, 0, 0, 0))                             # single player or co-op was chosen
        self.assertEqual(self.frame(coop=1), (0, 0, 0, 0))                                        # the co-op menu is in use again
        self.assertEqual(self.frame(game='offset another'), (0, 0, 0, 0))
        self.assertEqual(self.frame(now=1001 + layer.WAIT_MS), (0, 0, 0, 0))
        self.assertEqual(self.frame(now=1000 + layer.WAIT_MS), (0, 1, 1, 1))

    def test_the_text_names_the_reason(self):
        for gone, words in ((1, 'no longer in the game'), (0, 'did not answer')):
            text = scene(note=1, coop=0, game=0, menus=4, menu_up=True, gone=gone) + lines(f'jmp {layer.PUMP_SITE:#x}')
            row = run(AFTER, text, {'on': PUMPED}, [f' mov eax,[{FAKE + 0x28:#x}]\n mov eax,[eax+{4 * n}]' for n in range(48)])
            shown = struct.pack('<48I', *row['values']).split(b'\0')[0].decode()
            self.assertIn(words, shown)
            self.assertIn('Your saves are unchanged.', shown)


if __name__ == '__main__':
    unittest.main()
