"""World-map updates across different mission-end ticks: the shipped bytes under qemu-i386.

Native: Guest map frozen after mission endings (Wine pair, 2026-11-30); aligning the Guest tick by hand made it apply.

run (from the repository root):  python3 -m unittest tests.test_alpha4_map_tick_latch
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import before, imgemu, through                      # noqa: E402
from tools import campaign_map_tick_latch as layer                        # noqa: E402


class Latch(unittest.TestCase):
    #        packet tick, own tick, applied sequence, latched tick
    CASES = {'same tick': (100, 100, 0, 0), 'same tick later': (100, 100, 7, 55),
             'first update of a visit': (101, 100, 0, 0), 'first update replaces an old latch': (200, 150, 0, 101),
             'later update of the latched Host': (101, 100, 7, 101), 'another tick later': (102, 100, 7, 101),
             'unlatched later': (101, 100, 7, 0)}

    def run_cases(self, image):
        data = 'packet: .zero 64\n'
        cases = [(f' mov dword ptr [packet+12],{p}\n mov dword ptr [{layer.TICK:#x}],{own}\n'
                  f' mov dword ptr [{layer.APPLIED:#x}],{seq}\n mov dword ptr [{layer.LATCH:#x}],{latch}\n'
                  f' mov esi,offset packet\n mov ecx,0x1234\n jmp {layer.SITE:#x}\n')
                 for p, own, seq, latch in self.CASES.values()]
        rows = imgemu.run(image, cases, {'next': layer.NEXT, 'bad': layer.BAD},
                          (f'mov eax,[{layer.LATCH:#x}]', 'mov eax,[regs+4]'), data=data)
        return {name: (row['exit'], row['values']) for name, row in zip(self.CASES, rows)}

    def test_the_host_tick_of_the_first_update_is_followed(self):
        got = self.run_cases(through('campaign_map_tick_latch'))
        self.assertEqual({n for n, (e, _) in got.items() if e == 'next'},
                         {'same tick', 'same tick later', 'first update of a visit',
                          'first update replaces an old latch', 'later update of the latched Host'})
        self.assertEqual(got['first update of a visit'][1], [101, 0x1234])
        self.assertEqual(got['first update replaces an old latch'][1], [200, 0x1234])
        self.assertEqual(got['another tick later'][1], [101, 0x1234])

    def test_the_earlier_page_accepted_only_the_same_tick(self):
        old = self.run_cases(before('campaign_map_tick_latch'))
        self.assertEqual({n for n, (e, _) in old.items() if e == 'next'}, {'same tick', 'same tick later'})


if __name__ == '__main__':
    unittest.main()
