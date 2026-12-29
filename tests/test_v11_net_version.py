"""V1.1: in co-op a V1 game and a V1.1 game refuse each other at the join; ordinary multiplayer is as before
(``tools/campaign_v11_net_version.py``).

Runs the real bytes of both images: the Host's welcome packet as the stock builder makes it, the joining game's comparison and the line it
names on a mismatch, with the co-op mode word set and clear."""
import struct
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_v11_net_version as layer
from tools.campaign_session_lifecycle import offset

BUILDER, SEND = 0x63e360, 0x7248a0                  # the Host's welcome builder and the send it ends in
ACCEPT, REFUSE, LOOKUP = 0x6324a9, 0x6323f7, 0x6c8bf0


def welcome(raw, coop):
    """(type, player, version) of the packet the Host of this image sends to a player who joined."""
    row = imgemu.run(raw, [f' mov dword ptr [{layer.COOP:#x}],{coop}\n push 0x77\n push 0x5\n call {BUILDER:#x}'], exits={'send': SEND},
                     record=[' mov eax,[regs+16]\n mov eax,[eax+4]\n mov eax,[eax]', ' mov eax,[regs+16]\n mov eax,[eax+4]\n mov eax,[eax+4]',
                             ' mov eax,[regs+16]\n mov eax,[eax+4]\n mov eax,[eax+8]'])[0]
    assert row['exit'] == 'send'
    return tuple(row['values'])


def answer(raw, version, coop):
    """What the joining game of this image does with a welcome that carries ``version``."""
    case = f' mov dword ptr [{layer.COOP:#x}],{coop}\n mov eax,offset packet\n mov dword ptr [packet+8],{version}\n jmp {layer.COMPARE:#x}'
    return imgemu.run(raw, [case], exits={'accept': ACCEPT, 'refuse': REFUSE}, data='packet: .zero 16')[0]['exit']


def line(raw, coop):
    """The address of the text the joining game names on a mismatch."""
    case = f' mov dword ptr [{layer.COOP:#x}],{coop}\n jmp {REFUSE:#x}'
    row = imgemu.run(raw, [case], exits={'lookup': LOOKUP}, record=[" mov eax,[regs+16]\n mov eax,[eax+4]"])[0]
    assert row['exit'] == 'lookup'
    return row['values'][0]


class NetVersion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v1, cls.v11 = release_v1_images('campaign_v11_net_version')

    def test_data_stays_and_a_second_application_is_refused(self):
        for raw in (self.v1, self.v11):
            self.assertEqual(struct.unpack('<I', raw[offset(raw, layer.NUMBER, 4):][:4])[0], layer.STOCK_VERSION)
        with self.assertRaises(ValueError):
            layer._append(self.v11)

    def test_coop_mixtures_are_refused_and_equal_versions_join(self):
        v1, v11 = welcome(self.v1, 1), welcome(self.v11, 1)
        self.assertEqual((v1[0], v1[2]), (0xc8, layer.STOCK_VERSION))
        self.assertEqual((v11[0], v11[2]), (0xc8, layer.COOP_VERSION))
        self.assertEqual(v1[1], v11[1])
        self.assertEqual(answer(self.v1, v1[2], 1), 'accept')
        self.assertEqual(answer(self.v11, v11[2], 1), 'accept')
        self.assertEqual(answer(self.v1, v11[2], 1), 'refuse')     # the locked V1 as Guest of a V1.1 Host
        self.assertEqual(answer(self.v11, v1[2], 1), 'refuse')     # V1.1 as Guest of a V1 Host

    def test_ordinary_multiplayer_is_unchanged(self):
        v1, v11 = welcome(self.v1, 0), welcome(self.v11, 0)
        self.assertEqual(v11, v1)
        for version in (layer.STOCK_VERSION, layer.COOP_VERSION):
            self.assertEqual(answer(self.v11, version, 0), answer(self.v1, version, 0))
        self.assertEqual(line(self.v11, 0), layer.STOCK_LINE)

    def test_own_line_only_in_coop(self):
        self.assertEqual(line(self.v1, 1), layer.STOCK_LINE)
        at = offset(self.v11, line(self.v11, 1), len(layer.TEXT))
        self.assertEqual(self.v11[at:at + len(layer.TEXT)], layer.TEXT)


if __name__ == '__main__':
    unittest.main()
