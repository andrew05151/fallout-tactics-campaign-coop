"""Alpha 04 Hotfix 4: "Exit to Main" on the world map clears the pending departure.  Shipped bytes under qemu-i386."""
import unittest

from tests.layer_base import before, imgemu, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_world_map_quit_disarm as Q
from tools.campaign_session_lifecycle import offset

LAYER = 'campaign_world_map_quit_disarm'
RESULTS = (16, 4, 0, 8)
ROLES = (1, 38, 0)
STATES = (0, 1, 2, 3, 6, 8, 10)


def outcomes(image):
    """{(site, result, role, state): (reconnect state after, stored result, EAX after, zero flag after)}."""
    exits = {f'{site:x}': site + 5 for site in Q.SITES}
    keys, cases = [], []
    for site in Q.SITES:
        for result in RESULTS:
            for role in ROLES:
                for state in STATES:
                    cases.append(f' mov dword ptr [{Q.ROLE:#x}],{role}\n mov dword ptr [{Q.RECONNECT:#x}],{state}\n'
                                 f' mov dword ptr [{Q.RESULT:#x}],0x77\n mov eax,{result}\n cmp eax,eax\n jmp {site:#x}\n')
                    keys.append((site, result, role, state))
    rows = imgemu.run(image, cases, exits,
                      record=(f' mov eax,[{Q.RECONNECT:#x}]', f' mov eax,[{Q.RESULT:#x}]', ' mov eax,[regs]',
                              ' mov eax,[kept_flags]\n and eax,0x40'))
    out = {}
    for key, row in zip(keys, rows):
        assert row['exit'] == f'{key[0]:x}' and row['stack'] == 0, (key, row)
        out[key] = tuple(row['values'])
    return out


class MapQuitStructure(unittest.TestCase):
    def test_changes_six_calls_and_appends_one_page(self):
        old, new = before(LAYER), through(LAYER)
        spans = {offset(old, site, 5) + k for site in Q.SITES for k in range(5)}
        changed = {i for i in range(0x1000, len(old)) if new[i] != old[i]}       # the headers describe the new page
        self.assertTrue(changed <= spans, sorted(changed - spans)[:8])
        self.assertEqual(len(new) - len(old), hotfix.PAGE)
        for site in Q.SITES:
            self.assertEqual(new[offset(new, site, 1)], 0xe8)

    def test_registered(self):
        self.assertIn(Q, product.LAYERS)
        self.assertTrue(set(Q.HOOK_SPANS) <= set(product.hook_spans()))
        self.assertEqual(len(Q.HOOK_SPANS), 6)

    def test_a_second_application_is_refused(self):
        with self.assertRaises(ValueError):
            Q._append(through(LAYER))


class MapQuitBehaviour(unittest.TestCase):
    def test_only_the_hosts_quit_with_a_departure_pending_is_disarmed(self):
        for (site, result, role, state), (after, stored, eax, zero) in outcomes(through(LAYER)).items():
            expected = 0 if (result, role, state) == (16, 1, 2) else state
            self.assertEqual((after, stored, eax, zero), (expected, result, result, 0x40),
                             (hex(site), result, role, state))

    def test_before_the_layer_the_departure_stayed_armed(self):
        old = outcomes(before(LAYER))
        for site in Q.SITES:
            self.assertEqual(old[site, 16, 1, 2][:2], (2, 16))


if __name__ == '__main__':
    unittest.main()
