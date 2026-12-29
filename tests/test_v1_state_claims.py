"""Release V1: no two claims in the reserved state block overlap, and the accepted owners' addresses are the listed ones."""
from pathlib import Path
import re
import unittest

from tools import campaign_alpha5_state as state
from tools import campaign_direct_departure, campaign_finale_gate, campaign_silent_ending


class Claims(unittest.TestCase):
    def test_the_documented_ranges_are_disjoint_and_start_at_their_constants(self):
        source = Path(state.__file__).read_text()
        rows = re.findall(r'^(\w+) = BLOCK(?: \+ (0x[0-9a-f]+))?\s*# (0x[0-9a-f]+)\.\.(0x[0-9a-f]+):', source, re.M)
        self.assertEqual(len(rows), len(re.findall(r'^\w+ = BLOCK\b', source, re.M)))         # every claim documents its range
        ranges = sorted((int(first, 16), int(last, 16), name) for name, _, first, last in rows)
        for name, start, first, _ in rows:
            self.assertEqual(int(start or '0', 16), int(first, 16), name)
        for (_, last, left), (first, _, right) in zip(ranges, ranges[1:]):
            self.assertLess(last, first, (left, right))
        self.assertLess(ranges[-1][1], state.SIZE)

    def test_the_accepted_owners_hold_the_listed_addresses(self):
        self.assertEqual((campaign_direct_departure.D, campaign_silent_ending.E, campaign_finale_gate.W),
                         (state.DIRECT_DEPARTURE, state.SILENT_ENDING, state.FINALE_GATE))


if __name__ == '__main__':
    unittest.main()
