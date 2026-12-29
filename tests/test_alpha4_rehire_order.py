"""A re-hired soldier's saved list key is cleared by the native hire's insert call: shipped bytes under qemu-i386.

run (from the repository root):  python3 -m unittest tests.test_alpha4_rehire_order
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import before, imgemu, through                      # noqa: E402
from tools import campaign_rehire_order as layer                          # noqa: E402


class Rehire(unittest.TestCase):
    #        coop, index, handle generation, entry generation, vtable
    CASES = {'rehired co-op soldier': (1, 2, 5, 5, layer.ACTOR), 'single player': (0, 2, 5, 5, layer.ACTOR),
             'stale handle': (1, 2, 4, 5, layer.ACTOR), 'outside the registry': (1, 99, 5, 5, layer.ACTOR),
             'not a soldier': (1, 2, 5, 5, 0x80db28)}

    def run_cases(self, image):
        data = 'world: .zero 0x800\nregistry: .zero 80\nunit: .zero 0x200\n'
        cases = []
        for coop, index, generation, held, vtable in self.CASES.values():
            handle = index << 16 | generation
            cases.append(f' mov dword ptr [{layer.COOP:#x}],{coop}\n mov dword ptr [{layer.WORLD:#x}],offset world\n'
                         f' mov dword ptr [world+0x743],offset registry\n mov dword ptr [world+0x747],offset registry+80\n'
                         f' mov dword ptr [registry+16],offset unit\n mov word ptr [registry+22],{held}\n'
                         f' mov dword ptr [unit],{vtable:#x}\n mov dword ptr [unit+{layer.KEY:#x}],3\n'
                         f' mov ecx,0x1111\n mov edx,0x2222\n mov ebx,0x3333\n push {handle:#x}\n jmp {layer.SITE:#x}\n')
        # the call pushes its return address, then the (stubbed) insert is reached with the original registers
        rows = imgemu.run(image, cases, {'insert': layer.INSERT},
                          (f'mov eax,[unit+{layer.KEY:#x}]', 'mov eax,[regs+4]', 'mov eax,[regs+8]', 'mov eax,[regs+12]'),
                          data=data)
        return {name: (row['exit'], row['values']) for name, row in zip(self.CASES, rows)}

    def test_only_the_hired_co_op_soldier_loses_his_key(self):
        got = self.run_cases(through('campaign_rehire_order'))
        for name, (exit_, values) in got.items():
            self.assertEqual(exit_, 'insert', name)
            self.assertEqual(values, [0 if name == 'rehired co-op soldier' else 3, 0x1111, 0x2222, 0x3333], name)

    def test_the_earlier_image_kept_every_key(self):
        got = self.run_cases(before('campaign_rehire_order'))
        self.assertEqual({v[1][0] for v in got.values()}, {3})


if __name__ == '__main__':
    unittest.main()
