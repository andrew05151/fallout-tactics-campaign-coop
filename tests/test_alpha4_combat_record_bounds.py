"""The combat record's weapon handle is bounded by the World's registry: shipped bytes under qemu-i386.

Native: reproduced twice at 0x56609e after Mardin (Wine pair, 2026-11-30).

run (from the repository root):  python3 -m unittest tests.test_alpha4_combat_record_bounds
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import imgemu, through                              # noqa: E402
from tools import campaign_combat_record_bounds as layer                  # noqa: E402


class Bounds(unittest.TestCase):
    def test_only_indices_inside_the_registry_are_compared(self):
        image = through('campaign_combat_record_bounds')
        data = 'world: .zero 0x800\nregistry: .zero 80\n'                 # ten entries
        indices = (0, 1, 9, 10, 2704, 0xffff)
        cases = [(f' mov dword ptr [{layer.WORLD:#x}],offset world\n'
                  f' mov dword ptr [world+0x743],offset registry\n mov dword ptr [world+0x747],offset registry+80\n'
                  f' mov eax,offset registry\n mov ecx,{0xabcd0000 | index:#x}\n mov edx,0x1234\n mov ebx,0x55\n'
                  f' jmp {layer.SITE:#x}\n') for index in indices]
        rows = imgemu.run(image, cases, {'compare': layer.COMPARE, 'stale': layer.STALE},
                          ('mov eax,[regs+4]', 'mov eax,[regs+8]', 'mov eax,[regs+12]'), data=data)
        for index, row in zip(indices, rows):
            self.assertEqual(row['exit'], 'compare' if index < 10 else 'stale', index)
            self.assertEqual(row['values'], [index, 0x1234, 0x55], index)       # ECX masked as before; EDX, EBX kept


if __name__ == '__main__':
    unittest.main()
