"""``campaign_arrival_retirement``: from the Bunker / non-Bunker branch through the success tail of the completed-entry retirement, run as shipped bytes under qemu-i386 on the
composed product image through this layer.  Native evidence: ``poc/alpha4/ALPHA4_HUMAN_PLAYTEST_FINDINGS.md`` (Bunker Beta ->
Mission 4 -> ending: the Guest held with the departure record reading 6, the Host's next arrival timing out on an old clock).
"""
import unittest

from tests.layer_base import accepted_layers
from tests.layer_base import before, imgemu, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_arrival_retirement as L
from tools.campaign_session_lifecycle import offset

J_TARGET = 0x1581fbc
BRANCH = 0x15ed765                                              # cmp [J_TARGET],1 ; jne SITE
COMMITTED = 0x15a3280


BLOCKS = ((L.B, 32), (L.R, 256), (L.PRIOR, 51), (L.W, 128))      # the blocks, and lengths, of the Bunker-only branch
EDGES = tuple(base + 4 * i for base, count in BLOCKS for i in (1, count - 1, count))      # inside, last, first past


def case(*, state=6, target=3, lease=3, held=1):
    """A successful arrival at the branch that separates a Bunker from every other destination."""
    words = [(address, 0x5000 + n) for n, address in enumerate(EDGES)]
    words += [(L.B, state), (L.R, lease), (L.W + 0x50, held), (COMMITTED, 3), (L.DEADLINE_ARMED, 1), (COMMITTED + 4, 0x2222),
              (J_TARGET, target), (L.ENTRY, 0x3333), (0x1581d40, 0x4444)]
    return ''.join(f' mov dword ptr [{a:#x}],{v}\n' for a, v in words) + f' jmp {BRANCH:#x}\n'


RECORD = tuple(f' mov eax,[{a:#x}]' for a in (COMMITTED, L.DEADLINE_ARMED, COMMITTED + 4, L.ENTRY, 0x1581d40, L.B, L.R) + EDGES)
KEPT = [0x5000 + n for n in range(len(EDGES))]
SPENT = [value if n % 3 == 2 else 0 for n, value in enumerate(KEPT)]      # inside and last cleared, the word past each block kept


class ArrivalRetirement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = through('campaign_arrival_retirement')
        cls.stock = before('campaign_arrival_retirement')

    def rows(self, image, form):
        row, = imgemu.run(image, [case(**form)], {'retired': 0x15ed836}, RECORD, data='', helpers='')
        self.assertEqual(row['exit'], 'retired')
        committed, armed, start, entry, host, state, lease, *edges = row['values']
        return dict(committed=committed, armed=armed, start=start, tail=(entry, host), state=state, lease=lease, edges=edges)

    def test_the_layer_changes_one_branch_target_and_appends_one_page(self):
        old, new = self.stock, self.image
        self.assertEqual(len(new), len(old) + 4096)
        at = offset(old, L.SITE, len(L.OLD))
        differing = [i for i in range(0x1000, len(old)) if new[i] != old[i]]
        self.assertTrue(set(differing) <= set(range(at, at + len(L.OLD))), 'only the retirement tail and the tail size fields differ')
        self.assertIs(accepted_layers()[-22], L)
        self.assertEqual(L.HOOK_SPANS, ((L.SITE, len(L.OLD)),))

    def test_before_the_layer_a_mission_arrival_keeps_the_departure_leftovers(self):
        got = self.rows(self.stock, {})
        self.assertEqual((got['armed'], got['state'], got['lease'], got['edges']), (1, 6, 3, KEPT))
        self.assertEqual(got['tail'], (0, 0))

    def test_a_mission_arrival_spends_the_departure(self):
        for target, lease in ((2, 3), (3, 3), (4, 0)):
            with self.subTest(target=target, lease=lease):
                got = self.rows(self.image, dict(target=target, lease=lease))
                self.assertEqual((got['armed'], got['state'], got['lease'], got['edges']), (0, 0, 0, SPENT))
                self.assertEqual((got['committed'], got['start']), (3, 0x2222), 'the destination and the start tick are left')
                self.assertEqual(got['tail'], (0, 0), 'the stock tail still clears its own records')

    def test_what_is_not_a_completed_retired_departure_is_left(self):
        for name, form in {'record 0': dict(state=0), 'record 3': dict(state=3), 'record 4': dict(state=4),
                           'lease still active': dict(lease=2), 'provider callback held': dict(held=2)}.items():
            with self.subTest(name=name):
                got = self.rows(self.image, form)
                self.assertEqual((got['armed'], got['state'], got['lease']), (0, form.get('state', 6), form.get('lease', 3)))
                self.assertEqual(got['edges'], KEPT)


if __name__ == '__main__':
    unittest.main()
