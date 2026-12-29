"""Release V1: random encounters only use the four natural skin presets (``tools/campaign_encounter_skin_tones.py``)."""
import struct
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_encounter_skin_tones as layer
from tools.campaign_session_lifecycle import offset

PRESETS = 0x8bd2e0
NATURAL = ((255, 200, 120), (200, 150, 90), (125, 80, 20), (50, 30, 10))


class SkinTones(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = release_v1_images('campaign_encounter_skin_tones')

    def test_one_instruction_changes_and_a_second_application_is_refused(self):
        self.assertEqual(len(self.after), len(self.before))
        at = offset(self.before, layer.SITE, 3)
        self.assertEqual([i for i in range(len(self.before)) if self.before[i] != self.after[i]], [at + 2])
        with self.assertRaises(ValueError):
            layer._append(self.after)

    def test_every_possible_draw_picks_a_natural_preset(self):
        # Run the live bytes from the mask to the preset read, for all eight rests the draw can leave; the presets are built at
        # start-up by 0x61d8c0, so its pushed values give the colour of each index.
        cases = [f' mov ecx,{rest}\n jmp {layer.SITE:#x}\n' for rest in range(8)]
        rows = imgemu.run(self.after, cases, {'read': 0x6ae3fa}, record=[' mov eax,[regs]'])     # EAX = index * 5
        self.assertEqual([row['values'][0] // 5 for row in rows], [0, 1, 2, 3, 0, 1, 2, 3])
        start = offset(self.after, 0x61d8c0, 0x60)
        code = self.after[start:start + 0x60]
        for index, colour in enumerate(NATURAL):
            # push g1; push b; push g; push r is how 0x61d490(ptr, r, g, b, ...) receives the four first presets
            push = bytes([0x68]) + struct.pack('<I', PRESETS + 20 * index)
            at = code.index(push)
            values, i = [], at
            while len(values) < 3:
                i = max(j for j in range(i) if code[j] in (0x6a, 0x68) and (code[j] == 0x6a and j + 2 == i or code[j] == 0x68 and j + 5 == i))
                values.append(code[i + 1] if code[i] == 0x6a else struct.unpack_from('<I', code, i + 1)[0])
            self.assertEqual(tuple(values), colour, index)


if __name__ == '__main__':
    unittest.main()
