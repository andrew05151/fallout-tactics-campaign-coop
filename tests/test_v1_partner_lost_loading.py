"""V1.1 ``campaign_partner_lost_loading``: a partner lost while the mission loads stops the Host's start (whole image, qemu).

The server is a stand-in object; everything from the call site is the image's code.
"""
import struct
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_partner_lost_loading as layer
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_partner_lost_loading', prior=('campaign_partner_lost_notice',))
S, R = layer.S, layer.REFUSED
DATA = 'server: .zero 0x100\ngamemain: .zero 0x200\n'


def lines(*items):
    return ''.join(' ' + item + '\n' for item in items)


def removal(*, coop=1, started=1, running=0, left=1, game='offset gamemain', transition=1, leaving=0, vtable=layer.SERVER_VTABLE):
    """The server's "call all_ready" after a member was removed; returns (where it went, al, leave, screen, gone, refused count, ours)."""
    case = lines(*(f'mov dword ptr [{address:#x}],{value}' for address, value in (
        (layer.COOP, coop), (layer.GAME, game), (layer.J, transition), (S, 0), (R, leaving), (R + 0xc, 0), (R + 0x10, 0), (R + 0x14, 0))),
        f'mov dword ptr [server],{vtable:#x}', f'mov byte ptr [server+0xa5],{started}', f'mov byte ptr [server+0xa6],{running}',
        f'mov dword ptr [server+0xdf],{left}', 'mov eax,0', 'mov ebx,0x11', 'mov edi,0x33', 'mov ebp,0x44',
        'mov ecx,offset server', 'mov esi,offset server', f'jmp {layer.READY_SITE:#x}')
    record = [' mov eax,[regs]\n and eax,0xff', ' mov eax,[regs+4]\n sub eax,offset server', ' mov eax,[regs+24]\n sub eax,offset server',
              ' mov eax,[regs+12]', ' mov eax,[regs+28]', ' mov eax,[regs+20]', f' mov eax,[{R:#x}]',
              f' mov eax,[{R + 0xc:#x}]\n test eax,eax\n jz 1f\n sub eax,offset gamemain\n inc eax\n1:', f' mov eax,[{R + 0x10:#x}]',
              f' mov eax,[{R + 0x14:#x}]', f' mov eax,[{S:#x}]']
    row = imgemu.run(AFTER, [case], {'ready': layer.READY, 'done': layer.READY_SITE + 5}, record, data=DATA)[0]
    assert row['values'][3:6] == [0x11, 0x33, 0x44], row['values']
    assert row['values'][2] == 0, row['values']                                  # ESI is still the server
    if row['exit'] == 'ready':
        assert row['values'][1] == 0, row['values']                              # and ECX for the question itself
    return (row['exit'], row['values'][0] if row['exit'] == 'done' else None, *row['values'][6:])


STOCK = ('ready', None, 0, 0, 0, 0, 0)


class Structure(unittest.TestCase):
    def test_changes_one_call_and_appends_one_page(self):
        spans = {offset(BEFORE, site, size) + k for site, size in (*layer.HOOK_SPANS, (layer.refused_text_operand(BEFORE), 4))
                 for k in range(size)}
        changed = {i for i in range(0x1000, len(BEFORE)) if AFTER[i] != BEFORE[i]}
        self.assertTrue(changed and changed <= spans, sorted(changed - spans)[:8])
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)
        with self.assertRaises(ValueError):
            layer._append(AFTER)


class Message(unittest.TestCase):
    def test_the_refused_start_now_names_both_ways_back(self):
        """The refused start exit's own pump, unchanged but for the string it takes."""
        operand = layer.refused_text_operand(BEFORE)
        (address,) = struct.unpack_from('<I', AFTER, offset(AFTER, operand, 4))
        text = AFTER[offset(AFTER, address, len(layer.TEXT) + 1):][:len(layer.TEXT) + 1]
        self.assertEqual(text, layer.TEXT.encode() + b'\0')
        self.assertIn('Start or load the campaign again', layer.TEXT)


class Removal(unittest.TestCase):
    def test_the_last_partner_lost_while_loading_stops_the_start(self):
        # leave = 1, the game screen, partner gone, one refused start, one of ours; AL = 1: the server does not start
        self.assertEqual(removal(), ('done', 1, 1, 1, 1, 1, 1))
        for transition in (0, 10, 11):                                            # New Campaign ; a transition's own start
            self.assertEqual(removal(transition=transition), ('done', 1, 1, 1, 1, 1, 1), transition)

    def test_already_leaving(self):
        self.assertEqual(removal(leaving=2), ('done', 1, 2, 0, 0, 0, 0))

    def test_every_other_removal_asks_as_before(self):
        for change in ({'coop': 0}, {'started': 0}, {'running': 1}, {'left': 2}, {'left': 0}, {'game': 0}, {'transition': 2}, {'transition': 9},
                       {'vtable': 0x825200}):
            self.assertEqual(removal(**change), STOCK, change)


if __name__ == '__main__':
    unittest.main()
