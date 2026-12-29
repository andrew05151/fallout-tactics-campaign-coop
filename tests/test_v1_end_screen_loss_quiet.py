"""Release V1 ``campaign_end_screen_loss_quiet``: no connection-lost box over a shown co-op end screen (whole image, qemu)."""
import struct
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_end_screen_loss_quiet as layer
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_end_screen_loss_quiet')
DATA = 'window: .zero 0x200\nclient: .zero 0x300\nframe: .long 0\n'
EXITS = {'message': layer.GATE_NEXT, 'returned': layer.HANDLER_RETURN}


def lost(*, record='offset window', vtable=layer.WINDOW_VTABLE):
    """The handler right after its detach: EDI = the Client."""
    return (f' mov dword ptr [window],{vtable:#x}\n mov dword ptr [{layer.RECORD:#x}],{record}\n'
            f' mov dword ptr [0x82ea44],0x1234abcd\n mov edi,offset client\n mov eax,0\n jmp {layer.GATE_SITE:#x}\n')


def run_lost(cases):
    rows = imgemu.run(AFTER, [lost(**c) for c in cases], EXITS, (' mov eax,[regs]',), data=DATA)
    assert all(row['stack'] == 0 for row in rows), rows
    return [(row['exit'], row['values'][0]) for row in rows]


class Structure(unittest.TestCase):
    def test_two_sites_one_page_and_only_once(self):
        sites = set()
        for site, length in layer.HOOK_SPANS:
            at = offset(BEFORE, site, length)
            sites |= set(range(at, at + length))
        changed = {i for i in range(0x1000, len(BEFORE)) if AFTER[i] != BEFORE[i]}
        self.assertTrue(changed <= sites, sorted(changed - sites)[:8])
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)
        with self.assertRaises(ValueError):
            layer._append(AFTER)

    def test_the_stock_bytes_around_both_sites_are_required(self):
        for site in layer.CONTEXT:
            with self.subTest(site=hex(site)):
                broken = bytearray(BEFORE)
                broken[offset(BEFORE, site, 1)] ^= 0xff
                with self.assertRaises(ValueError):
                    layer.verify(bytes(broken))


class Handler(unittest.TestCase):
    def test_a_shown_end_screen_goes_straight_to_the_return(self):
        self.assertEqual(run_lost([{}])[0][0], 'returned')             # no message, no box, no close

    def test_everywhere_else_the_handler_goes_on_with_its_displaced_load(self):
        # no end screen recorded; a record whose memory is no longer the window (destroyed: the base destructor's vtable)
        for row in run_lost([{'record': 0}, {'vtable': 0x82e588}, {'vtable': 0}]):
            self.assertEqual(row, ('message', 0x1234abcd))

    def test_the_return_it_takes_undoes_the_handlers_own_frame(self):
        # from the handler's first instruction, with the detach replaced by nothing: the caller gets control with a clean stack
        # qemu has no thread block: the handler's fs:[0] accesses are pointed (mapped copy only) at a scratch cell
        chain, cell = 0xd2c3f8, struct.pack('<I', 0xd2c3f8)
        patches = [(0x63209b, b'\x90' * 5)]
        for site, old in ((0x632087, b'\x64\xa1'), (0x63208e, b'\x64\x89\x25'), (0x63214b, b'\x64\x89\x0d')):
            self.assertEqual(AFTER[offset(AFTER, site, len(old)):][:len(old)], old)
            patches.append((site, b'\x3e' + old[1:] + cell))
        case = (f' mov dword ptr [window],{layer.WINDOW_VTABLE:#x}\n mov dword ptr [{layer.RECORD:#x}],offset window\n'
                f' mov dword ptr [{chain:#x}],0x11223344\n mov ecx,offset client\n mov edi,0x55\n'
                ' mov eax,0x632080\n call eax\n mov [frame],edi\n')
        row = imgemu.run(AFTER, [case], {}, (f' mov eax,[{chain:#x}]', ' mov eax,[frame]'), data=DATA, patches=patches)[0]
        self.assertEqual((row['stack'], row['values']), (0, [0x11223344, 0x55]))


class Close(unittest.TestCase):
    def test_the_closed_window_leaves_the_record_and_the_earlier_close_runs(self):
        cases = [(f' mov dword ptr [{layer.RECORD:#x}],offset window\n mov dword ptr [{layer.go.COOP:#x}],{coop}\n'
                  f' mov byte ptr [client+0x1f3],1\n mov byte ptr [0x8bddbd],1\n mov esi,offset client\n mov eax,0x55667788\n'
                  f' jmp {layer.CLOSE_SITE:#x}\n') for coop in (1, 0)]
        rows = imgemu.run(AFTER, cases, {'next': layer.leaves.NEXT},
                          (f' mov eax,[{layer.RECORD:#x}]', ' movzx eax,byte ptr [client+0x1f3]', ' movzx eax,byte ptr [0x8bddbd]',
                           ' mov eax,[regs]'), data=DATA)
        self.assertEqual([row['exit'] for row in rows], ['next', 'next'])
        self.assertEqual([row['values'] for row in rows], [[0, 0, 0, 0x55667788], [0, 1, 0, 0x55667788]])


if __name__ == '__main__':
    unittest.main()
