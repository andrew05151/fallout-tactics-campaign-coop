"""Release V1: a co-op player in Observer Mode is heard by the other player (``tools/campaign_observer_messages.py``)."""
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_observer_messages as layer
from tools.campaign_session_lifecycle import offset

RELAY, SEND, WORLD, HEARD = 0x63e1a0, 0x7248a0, 0x8bc564, 0x8bc3f0
HOST, GUEST = 1, 2                                          # network ids, also the bits of HEARD
DATA = '''server: .zero 0x200
head: .zero 0x40
host: .zero 0x40
guest: .zero 0x40
world: .zero 0x800
records: .zero 0x2ba
packet: .zero 0x40
'''
# The network send, replaced: it only notes the receiver.  mov eax,[esp+0xc] ; or [HEARD],eax ; ret 0x10
SEND_STUB = bytes.fromhex('8b44240c' '0905') + HEARD.to_bytes(4, 'little') + bytes.fromhex('c21000')


def said(sender, dead=(), coop=1, kind=0x12e, team=0, started=1):
    """The real relay of a packet from ``sender``: two connected clients, their two records in a running World."""
    clients = ''
    for n, (name, ident, after) in enumerate((('host', HOST, 'guest'), ('guest', GUEST, 'head'))):
        clients += f''' mov dword ptr [{name}],offset {after}
 mov byte ptr [{name}+8],1
 mov byte ptr [{name}+0xf],1
 mov dword ptr [{name}+0x31],{ident}
 mov dword ptr [{name}+0x35],{ident + 0x20}
 mov dword ptr [records+{n * 0x15d + 0x31}],{ident + 0x20}
 mov byte ptr [records+{n * 0x15d + 8}],{int(ident in dead)}
 mov word ptr [records+{n * 0x15d + 0x39}],1
'''
    return f'''{clients} mov dword ptr [head],offset host
 mov dword ptr [server+0xdb],offset head
 mov byte ptr [server+0xa6],{started}
 mov dword ptr [world+0x733],offset records
 mov dword ptr [world+0x737],offset records+{2 * 0x15d}
 mov dword ptr [{WORLD:#x}],offset world
 mov dword ptr [{layer.COOP:#x}],{coop}
 mov dword ptr [{HEARD:#x}],0
 mov dword ptr [packet],{kind:#x}
 mov dword ptr [packet+8],{team}
 mov ebx,0x11
 mov esi,0x22
 mov edi,0x33
 mov ebp,0x44
 push {sender}
 push offset packet
 mov ecx,offset server
 call {RELAY:#x}
'''


class ObserverMessages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = release_v1_images('campaign_observer_messages')

    def heard(self, raw, cases):
        record = [f' mov eax,[{HEARD:#x}]', ' mov eax,[packet+4]', ' mov eax,ebx', ' mov eax,esi', ' mov eax,edi', ' mov eax,ebp']
        rows = imgemu.run(raw, [said(*case[:1], **case[1]) for case in cases], record=record, data=DATA, patches=[(SEND, SEND_STUB)])
        for case, row in zip(cases, rows):
            self.assertEqual(row['values'][1:], [case[0] + 0x20, 0x11, 0x22, 0x33, 0x44])     # the sender's id, the caller's registers
        return [row['values'][0] for row in rows]

    def test_only_the_store_is_replaced(self):
        layer.verify(self.before)
        base = offset(self.before, 0x63e000, 0x1000)
        changed = {0x63e000 + i for i in range(0x1000) if self.before[base + i] != self.after[base + i]}
        self.assertTrue(changed and changed <= {layer.SITE + i for i in range(len(layer.OLD))})
        self.assertGreater(hotfix.jump_target(self.after, layer.SITE), 0x1000000)
        with self.assertRaises(ValueError):
            layer._append(self.after)

    def test_an_observing_player_is_heard_in_co_op(self):
        cases = [(GUEST, dict(dead=(GUEST,))), (HOST, dict(dead=(HOST,))), (GUEST, dict(dead=(GUEST,), kind=0x12d, team=1))]
        self.assertEqual(self.heard(self.before, cases), [GUEST, HOST, GUEST])                # the defect: nobody else hears it
        self.assertEqual(self.heard(self.after, cases), [HOST | GUEST] * 3)

    def test_everything_else_is_as_before(self):
        both = HOST | GUEST
        cases = [(GUEST, {}), (HOST, {}), (HOST, dict(dead=(GUEST,))), (GUEST, dict(dead=(GUEST,), coop=0)),
                 (HOST, dict(dead=(HOST, GUEST), coop=0)), (GUEST, dict(dead=(GUEST,), started=0)), (GUEST, dict(coop=0))]
        expected = [both, both, both, GUEST, both, both, both]
        self.assertEqual(self.heard(self.before, cases), expected)
        self.assertEqual(self.heard(self.after, cases), expected)


if __name__ == '__main__':
    unittest.main()
