"""V1.1 ``campaign_ready_lever_back``: a refused Ready of a still receiving Guest leaves the lever where the member value is (whole image, qemu).

The earlier Ready chain and the lever's setter are stand-ins; the new code is the image's.
"""
import struct
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_ready_lever_back as layer
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_ready_lever_back')
SEEN, SETS, NOTIFY = 0xd2c3f0, 0xd2c3f4, 0xd2c3f8          # scratch of the stand-ins
DATA = 'lobby: .zero 0x200\nclient: .zero 0x200\nlever: .zero 0x200\nevent: .zero 16\n'
RECORD = (' movzx eax,byte ptr [lever+0x11b]', ' movzx eax,byte ptr [client+0x104]', f' mov eax,[{SEEN:#x}]', f' mov eax,[{SETS:#x}]',
          f' mov eax,[{NOTIFY:#x}]', f' mov eax,[{layer.BACK:#x}]')
# the chain: note the call, then either swallow the press or take the event's value into the Client; both spoil ECX and pop the argument
NOTE = b'\xff\x05' + struct.pack('<I', SEEN)
SWALLOW = NOTE + b'\x31\xc9\xc2\x04\x00'
ACCEPT = NOTE + bytes.fromhex('8b442404' '8a5008' '8b8107010000' '889004010000' '31c9' 'c20400')
SETTER = (bytes.fromhex('8a442404' '88811b010000') + b'\xff\x05' + struct.pack('<I', SETS)
          + bytes.fromhex('0fb6442408') + b'\xa3' + struct.pack('<I', NOTIFY) + bytes.fromhex('c20800'))


def press(chain, *, coop=1, role=2, delivery=2, mine=True, pulled=1, member=0):
    """The lever already shows ``pulled``; the Client still publishes ``member``."""
    previous = hotfix.jump_target(BEFORE, layer.READY)
    wrapper = hotfix.jump_target(AFTER, layer.READY)
    case = (f' mov dword ptr [{layer.COOP:#x}],{coop}\n mov dword ptr [{layer.Q:#x}],{delivery}\n mov dword ptr [{layer.Q + 4:#x}],{role}\n'
            f' mov dword ptr [{layer.Q + 12:#x}],{"offset lobby" if mine else "offset client"}\n'
            ' mov dword ptr [lobby+0x107],offset client\n mov dword ptr [lobby+0x1ab],offset lever\n'
            f' mov byte ptr [lever+0x11b],{pulled}\n mov byte ptr [client+0x104],{member}\n mov byte ptr [event+8],{pulled}\n'
            f' mov dword ptr [{SEEN:#x}],0\n mov dword ptr [{SETS:#x}],0\n mov dword ptr [{NOTIFY:#x}],7\n mov dword ptr [{layer.BACK:#x}],0\n'
            f' mov ecx,offset lobby\n push offset event\n mov eax,{wrapper:#x}\n call eax\n')
    (row,) = imgemu.run(AFTER, [case], {}, RECORD, data=DATA, patches=((previous, chain), (layer.SET_LEVER, SETTER)))
    assert row['stack'] == 0, row
    lever, client, seen, sets, notify, back = row['values']
    return dict(lever=lever, member=client, chain=seen, sets=sets, notify=notify, back=back)


class Structure(unittest.TestCase):
    def test_changes_one_jump_and_appends_one_page(self):
        at = offset(BEFORE, layer.READY, 5)
        changed = {i for i in range(0x1000, len(BEFORE)) if AFTER[i] != BEFORE[i]}
        self.assertTrue(changed and changed <= set(range(at, at + 5)), sorted(changed)[:8])
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)
        with self.assertRaises(ValueError):
            layer._append(AFTER)


class Lever(unittest.TestCase):
    def test_a_swallowed_pull_while_the_save_arrives_goes_back(self):
        for delivery in (1, 2, 3):
            self.assertEqual(press(SWALLOW, delivery=delivery), dict(lever=0, member=0, chain=1, sets=1, notify=0, back=1), delivery)

    def test_an_accepted_pull_stays(self):
        self.assertEqual(press(ACCEPT, delivery=3), dict(lever=1, member=1, chain=1, sets=0, notify=7, back=0))

    def test_every_other_press_is_passed_on_untouched(self):
        for change in ({'coop': 0}, {'role': 1}, {'role': 0}, {'delivery': 0}, {'delivery': 4}, {'delivery': 5}, {'delivery': 13},
                       {'mine': False}):
            self.assertEqual(press(SWALLOW, **change), dict(lever=1, member=0, chain=1, sets=0, notify=7, back=0), change)


if __name__ == '__main__':
    unittest.main()
