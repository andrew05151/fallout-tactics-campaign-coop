"""V1.2 ``campaign_partner_lost_map``: a Host alone on the co-op World Map is told so (whole image, qemu).

The message box, the String constructor, the clock and ``IsBadReadPtr`` are stand-ins; the rest is the image's code.
"""
import struct
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_partner_lost_map as layer
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_partner_lost_map')
PUMPED = layer.verify(BEFORE)
S, A = layer.S, layer.A
FAKE = 0xd2e000                                  # harness scratch: +0.. stand-in addresses ; +0x20 boxes, +0x24 boxes on the map, +0x28 text
STANDINS = ((layer.MESSAGE_BOX, 'box'), (layer.STRING_NEW, 'string'))
PATCHES = tuple((address, b'\xff\x25' + struct.pack('<I', FAKE + 4 * n)) for n, (address, _) in enumerate(STANDINS))
HELPERS = f'''box:
 inc dword ptr [{FAKE + 0x20:#x}]
 cmp dword ptr [esp+4],offset window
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
DATA = ('client: .zero 0x400\nserver: .zero 0x100\nwindow: .zero 0x200\nmanager: .zero 0x200\nother: .zero 0x200\ntext: .long 100,0,0,0,0\n'
        'head: .zero 0x40\nnode0: .zero 0x40\nnode1: .zero 0x40\nnode2: .zero 0x40\n')
HOST_ID, GUEST_ID = 0x32e4278, 0x32e9a10


def lines(*items):
    return ''.join(' ' + item + '\n' for item in items)


def members(ids, running):
    """The server's member list: a ring through its head, each node's player id at +0x31."""
    names = ['head'] + [f'node{n}' for n in range(len(ids))]
    out = [f'mov byte ptr [server+0xa6],{running}', 'mov dword ptr [server+0xdb],offset head']
    out += [f'mov dword ptr [{name}],offset {after}' for name, after in zip(names, names[1:] + names[:1])]
    out += [f'mov dword ptr [node{n}+0x31],{value}' for n, value in enumerate(ids)]
    return out


def scene(*, coop=1, modal=2, role=1, j=2, count=1, top='offset window', shown=0, since=0, now=10000, boxes=0, held=0,
          running=0, ids=None):
    out = [f'mov dword ptr [{FAKE + 4 * n:#x}],offset {name}' for n, (_, name) in enumerate(STANDINS)]
    out += [f'mov dword ptr [{FAKE + k:#x}],0' for k in (0x20, 0x24, 0x28)]
    out += [f'mov dword ptr [{address:#x}],{value}' for address, value in (
        (FAKE + 0x2c, now), (0x7fc13c, 'offset readable'), (layer.TICK, 'offset clock'), (layer.COOP, coop), (A, modal), (A + 4, role),
        (A + 8, 'offset client'), (A + 12, 'offset window'), (layer.J, j), (S, shown), (S + 4, since), (S + 8, boxes))]
    out += ['mov dword ptr [client],0x824ec0', 'mov dword ptr [client+0x248],offset server', 'mov dword ptr [server],0x825260',
            f'mov dword ptr [server+0xdf],{count}', f'mov dword ptr [window],{layer.MAP_VTABLE:#x}',
            'mov dword ptr [window+0xb7],offset manager', f'mov dword ptr [manager],{layer.WINDOW_MANAGER:#x}',
            f'mov dword ptr [manager+0x173],{top}', f'mov byte ptr [window+0x102],{held}']
    out += members([HOST_ID, GUEST_ID][:count] if ids is None else ids, running)
    return lines(*out)


WORDS = [f' mov eax,[{S:#x}]\n sub eax,offset window', f' mov eax,[{S + 4:#x}]', f' mov eax,[{S + 8:#x}]', f' mov eax,[{FAKE + 0x20:#x}]',
         f' mov eax,[{FAKE + 0x24:#x}]']
MARKED = lines('mov ebx,0x11', 'mov edi,0x33', 'mov ebp,0x44', 'mov esi,0x55')
KEEP = [' mov eax,ebx', ' mov eax,edi', ' mov eax,ebp', ' mov eax,esi']


def run(text, record):
    return imgemu.run(AFTER, [text], {'on': PUMPED}, record, data=DATA, helpers=HELPERS, patches=PATCHES)[0]


class Structure(unittest.TestCase):
    def test_changes_one_route_and_appends_one_page(self):
        spans = {offset(BEFORE, site, size) + k for site, size in layer.HOOK_SPANS for k in range(size)}
        changed = {i for i in range(0x1000, len(BEFORE)) if AFTER[i] != BEFORE[i]}
        self.assertTrue(changed and changed <= spans, sorted(changed - spans)[:8])
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)
        with self.assertRaises(ValueError):
            layer._append(AFTER)


class Pump(unittest.TestCase):
    def frame(self, **keywords):
        """(window told or None, alone since, boxes counted, boxes opened, on the map) after one pump."""
        row = run(scene(**keywords) + MARKED + lines(f'jmp {layer.PUMP_SITE:#x}'), WORDS + KEEP)
        self.assertEqual((row['exit'], row['values'][5:]), ('on', [0x11, 0x33, 0x44, 0x55]))
        told, since, counted, opened, on_map = row['values'][:5]
        return told, since, counted, opened, on_map

    def test_two_seconds_alone_open_one_box_on_the_map(self):
        self.assertEqual(self.frame()[1:], (10001, 0, 0, 0))                          # first seen: the clock starts
        self.assertEqual(self.frame(since=8001, now=9999)[2:], (0, 0, 0))             # 1998 ms (the clock is kept odd, so never 0)
        self.assertEqual(self.frame(since=8001, now=10001), (0, 8001, 1, 1, 1))

    def test_one_box_for_a_map_window(self):
        self.assertEqual(self.frame(shown='offset window', since=1, boxes=1)[2:], (1, 0, 0))

    def test_the_partner_present_a_transition_or_a_held_map_restarts_the_clock(self):
        for case in [dict(count=2), dict(held=1)] + [dict(j=step) for step in range(3, 11)]:
            self.assertEqual(self.frame(since=1, **case)[1:], (0, 0, 0, 0), case)

    def test_a_running_server_keeps_a_lost_partner_in_the_list_without_an_id(self):
        # the state read on the native map after a Bunker: running, two members, the Guest's id 0
        lost = dict(running=1, count=2, ids=[HOST_ID, 0])
        self.assertEqual(self.frame(**lost)[1:], (10001, 0, 0, 0))
        self.assertEqual(self.frame(since=8001, now=10001, **lost), (0, 8001, 1, 1, 1))
        self.assertEqual(self.frame(since=1, running=1, count=2, ids=[0, HOST_ID])[1:], (1, 1, 1, 1))   # in either order
        self.assertEqual(self.frame(since=1, running=1, count=1, ids=[HOST_ID])[1:], (1, 1, 1, 1))      # or taken out

    def test_a_running_server_with_both_players_is_left_alone(self):
        for ids in ([HOST_ID, GUEST_ID], [HOST_ID, GUEST_ID, 0], [0, 0]):
            self.assertEqual(self.frame(since=1, running=1, count=len(ids), ids=ids)[1:], (0, 0, 0, 0), ids)

    def test_a_server_that_is_not_running_is_read_by_its_count_only(self):
        self.assertEqual(self.frame(since=1, running=0, count=2, ids=[HOST_ID, 0])[1:], (0, 0, 0, 0))

    def test_a_lost_partner_during_a_transition_or_on_a_held_map_is_not_told(self):
        for case in [dict(held=1)] + [dict(j=step) for step in range(3, 11)]:
            self.assertEqual(self.frame(since=1, running=1, count=2, ids=[HOST_ID, 0], **case)[1:], (0, 0, 0, 0), case)

    def test_a_list_that_does_not_end_is_not_believed(self):
        ring = scene(since=1, running=1, count=2, ids=[HOST_ID, 0]) + lines('mov dword ptr [node1],offset node1')
        row = run(ring + MARKED + lines(f'jmp {layer.PUMP_SITE:#x}'), WORDS + KEEP)
        self.assertEqual(row['values'][1:5], [0, 0, 0, 0])

    def test_every_resting_value_of_the_transition_word_is_told(self):
        # 0 New Campaign, 1 cold-loaded map, 2 every other World Map (the value review 1 found the box never came on), 11, 13
        for step in (0, 1, 2, 11, 13):
            self.assertEqual(self.frame(since=1, j=step)[1:], (1, 1, 1, 1), step)

    def test_waits_while_something_covers_the_map(self):
        self.assertEqual(self.frame(since=1, top='offset other')[2:], (0, 0, 0))
        self.assertEqual(self.frame(since=1, top=0)[2:], (0, 0, 0))

    def test_only_the_co_op_host_on_an_open_map(self):
        self.assertEqual(self.frame(since=1, coop=0)[1:], (1, 0, 0, 0))
        self.assertEqual(self.frame(since=1, role=38)[1:], (1, 0, 0, 0))
        self.assertEqual(self.frame(since=1, shown='offset window', modal=3)[1], 0)  # the map closed: forgotten
        self.assertEqual(self.frame(since=1, modal=3)[2:], (0, 0, 0))

    def test_the_text(self):
        text = scene(since=1) + lines(f'jmp {layer.PUMP_SITE:#x}')
        row = run(text, [f' mov eax,[{FAKE + 0x28:#x}]\n mov eax,[eax+{4 * n}]' for n in range(48)])
        shown = struct.pack('<48I', *row['values']).split(b'\0')[0].decode()
        self.assertEqual(shown, layer.TEXT[:len(shown)])
        self.assertIn('no longer in the game', shown)


if __name__ == '__main__':
    unittest.main()
