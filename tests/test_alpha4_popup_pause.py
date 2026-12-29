"""A mission message popup pauses the co-op World on the Host: the shipped bytes under qemu-i386.

Native finding (Wine pair, 2026-11-30): the squad was killed while a mission popup was open, because the multiplayer
World update ignores the pause the original popup raises.

run (from the repository root):  python3 -m unittest tests.test_alpha4_popup_pause
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import before, imgemu, through                      # noqa: E402
from tools import campaign_popup_pause as layer                           # noqa: E402
from tools.campaign_session_lifecycle import offset                       # noqa: E402


class PopupPause(unittest.TestCase):
    #        coop, popup, same World, multiplayer, reconnect state, client vtable, server, usable, argument
    BASE = dict(coop=1, popup=0x1234, same=1, mp=1, j=0, vtable=layer.CLIENT_VTABLE, server=0x1234, usable=1, argument=1)
    CASES = {'host popup': {}, 'host popup after admission': dict(j=11), 'host popup at J 2': dict(j=2),
             'host popup, world stopped': dict(usable=0),
             'no popup': dict(popup=0), 'guest popup': dict(server=0), 'single player': dict(mp=0),
             'original multiplayer': dict(coop=0), 'another world': dict(same=0), 'no client': dict(argument=0),
             'another object': dict(vtable=0x824ec4), 'transition starting': dict(j=3), 'transition ending': dict(j=10),
             'no popup, world stopped': dict(popup=0, usable=0)}
    LEAVES = {'host popup', 'host popup after admission', 'host popup at J 2', 'host popup, world stopped'}

    def run_cases(self, image):
        data = 'world: .zero 0x800\nclient: .zero 0x260\n'
        cases = []
        for override in self.CASES.values():
            c = dict(self.BASE, **override)
            cases.append(
                f' mov dword ptr [{layer.COOP:#x}],{c["coop"]}\n mov dword ptr [{layer.POPUP:#x}],{c["popup"]}\n'
                f' mov esi,offset world\n mov dword ptr [{layer.WORLD:#x}],{"offset world" if c["same"] else "offset client"}\n'
                f' mov byte ptr [world+{layer.MULTIPLAYER:#x}],{c["mp"]}\n mov byte ptr [world+0x60],{c["usable"]}\n'
                f' mov dword ptr [{layer.J:#x}],{c["j"]}\n mov dword ptr [client],{c["vtable"]:#x}\n'
                f' mov dword ptr [client+{layer.SERVER:#x}],{c["server"]}\n'
                f' mov eax,{"offset client" if c["argument"] else "0"}\n mov dword ptr [esp+{layer.ARGUMENT:#x}],eax\n'
                f' jmp {layer.SITE:#x}\n')
        rows = imgemu.run(image, cases, {'run': layer.NEXT, 'leave': layer.LEAVE}, ('mov eax,[kept_flags]',), data=data)
        self.zero = {name: bool(row['values'][0] & 0x40) for name, row in zip(self.CASES, rows)}
        return {name: row['exit'] for name, row in zip(self.CASES, rows)}

    def test_only_the_hosts_open_popup_leaves_the_update_early(self):
        got = self.run_cases(through('campaign_popup_pause'))
        self.assertEqual({n for n, e in got.items() if e == 'leave'}, self.LEAVES)
        # every other case continues with the flags of the replayed stock test (ZF set only for a stopped World)
        self.assertEqual({n for n, z in self.zero.items() if z and got[n] == 'run'}, {'no popup, world stopped'})

    def test_the_stock_update_ran_behind_the_popup(self):
        old = self.run_cases(before('campaign_popup_pause'))
        self.assertEqual({n for n, e in old.items() if e == 'run'}, set(self.CASES))

    def test_the_continuation_is_the_stock_branch(self):
        image = through('campaign_popup_pause')
        at = offset(image, layer.NEXT, 6)
        self.assertEqual(image[at:at + 6], bytes.fromhex('0f84df010000'))


if __name__ == '__main__':
    unittest.main()
