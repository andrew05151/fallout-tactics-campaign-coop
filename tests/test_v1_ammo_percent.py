"""Release V1: ammunition percentages are rounded, not cut off (``tools/campaign_ammo_percent.py``)."""
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_ammo_percent as layer


class AmmoPercent(unittest.TestCase):
    def test_both_display_conversions_round_to_nearest(self):
        before, after = release_v1_images('campaign_ammo_percent')
        with self.assertRaises(ValueError):
            layer._append(after)
        exits = {f'after{n}': site + 5 for n, site in enumerate(layer.SITES)}

        def case(site, value):
            return f''' fld dword ptr [{value}]
 fmul dword ptr [{0x8018b8:#x}]
 jmp {site:#x}
'''

        data = 'tenth: .float 0.9\nquarter: .float 1.25\n'
        rows = imgemu.run(after, [case(layer.SITES[0], 'tenth'), case(layer.SITES[1], 'quarter')], exits,
                          record=[' mov eax,[regs]'], data=data)
        self.assertEqual([row['exit'] for row in rows], ['after0', 'after1'])
        self.assertEqual([row['values'][0] for row in rows], [(-90) & 0xffffffff, (-125) & 0xffffffff])


if __name__ == '__main__':
    unittest.main()
