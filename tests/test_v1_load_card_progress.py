"""V1.1 ``campaign_load_card_progress``: the Host's card while the campaign travels (whole image, qemu)."""
import struct
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_load_card_progress as layer
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_load_card_progress')
EARLIER = 0xd2c3e0                                        # the faked earlier footer's answer (any address)
NOW = 0xd2c3e4                                            # the faked tick count
DATA = 'said: .long 0\nkept: .long 0\nkept_d: .long 0\n'
CLOCK = 'tick: mov eax,[0xd2c3e4]\n mov ecx,0x77\n mov edx,0x77\n ret\n'      # a Windows call may change ECX and EDX
RECORD = (' mov eax,[said]', ' mov eax,[kept]', ' mov eax,[kept_d]')


def card(*, q=2, role=1, size=1000, sent=1000, bound=50, acked=0, mark=50, base=0, moved=100000, now=105000):
    return (f' mov dword ptr [{layer.Q:#x}],{q}\n mov dword ptr [{layer.Q + 4:#x}],{role}\n mov dword ptr [{layer.Q + 68:#x}],{size}\n'
            f' mov dword ptr [{layer.Q + 72:#x}],{sent}\n mov dword ptr [{layer.Q + 80:#x}],{bound}\n'
            f' mov dword ptr [{layer.ACKED:#x}],{acked}\n mov dword ptr [{layer.MARK:#x}],{mark}\n'
            f' mov dword ptr [{layer.BASE:#x}],{base}\n mov dword ptr [{layer.PROGRESS_AT:#x}],{moved}\n'
            f' mov dword ptr [{NOW:#x}],{now}\n mov dword ptr [{layer.TICK:#x}],offset tick\n')


def counts(states):
    address = hotfix.jump_target(AFTER, layer.COUNT_SITE)
    cases = [card(**s) + f' mov ecx,0x1234\n mov eax,{address:#x}\n call eax\n mov [said],eax\n mov [kept],ecx\n' for s in states]
    rows = imgemu.run(AFTER, cases, {}, RECORD, data=DATA, helpers=CLOCK)
    assert all(row['stack'] == 0 and row['values'][1] == 0x1234 for row in rows), rows
    return [row['values'][0] for row in rows]


def footers(states):
    previous = hotfix.jump_target(BEFORE, layer.FOOTER_SITE)
    address = hotfix.jump_target(AFTER, layer.FOOTER_SITE)
    cases = [card(**s) + f' mov ecx,0x1234\n mov edx,0x5678\n mov eax,{address:#x}\n call eax\n mov [said],eax\n mov [kept],ecx\n mov [kept_d],edx\n' for s in states]
    rows = imgemu.run(AFTER, cases, {}, RECORD, data=DATA, helpers=CLOCK, patches=((previous, b'\xb8' + struct.pack('<I', EARLIER) + b'\xc3'),))
    assert all(row['stack'] == 0 and row['values'][1:] == [0x1234, 0x5678] for row in rows), rows
    return [row['values'][0] for row in rows]


def string_at(address):
    at = offset(AFTER, address, 1)
    return AFTER[at:AFTER.index(b'\0', at)].decode()


class Structure(unittest.TestCase):
    def test_three_small_changes_and_one_page(self):
        spans = {offset(BEFORE, site, size) + k for site, size in layer.HOOK_SPANS for k in range(size)}
        changed = {i for i in range(0x1000, len(BEFORE)) if AFTER[i] != BEFORE[i]}
        self.assertTrue(changed and changed <= spans, sorted(changed - spans)[:8])
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)
        with self.assertRaises(ValueError):
            layer._append(AFTER)

    def test_the_count_row_says_whose_count_it_is(self):
        (label,) = struct.unpack_from('<I', AFTER, offset(AFTER, layer.LABEL_SITE + 1, 4))
        self.assertEqual(string_at(label), layer.LABEL)


class Count(unittest.TestCase):
    def test_while_sending_the_host_shows_what_the_guest_reported(self):
        self.assertEqual(counts([{'acked': 400}, {'acked': 1000}, {'acked': 0}]), [400, 1000, 0])

    def test_before_the_first_report_of_this_delivery_it_shows_nothing_arrived(self):
        # a new binding (mark differs): the word still holds the last transfer's count, or nothing
        self.assertEqual(counts([{'mark': 7, 'acked': 990}, {'base': 990, 'acked': 990}, {'acked': 2000}]), [0, 0, 0])

    def test_the_guest_and_an_acknowledged_delivery_show_the_stored_count(self):
        self.assertEqual(counts([{'role': 2, 'sent': 321, 'acked': 5}, {'q': 5, 'sent': 1000, 'acked': 900}]), [321, 1000])

    def test_a_failed_delivery_does_not_claim_that_everything_arrived(self):
        self.assertEqual(counts([{'q': 13, 'acked': 390}, {'q': 13, 'acked': 990, 'base': 990}]), [390, 0])


class Footer(unittest.TestCase):
    def test_a_transfer_that_moves_is_not_called_a_network_drop(self):
        (address,) = footers([{'acked': 400}])
        self.assertEqual(string_at(address), layer.FOOTER)

    def test_every_other_card_keeps_the_earlier_footer(self):
        cases = [{'acked': 400, 'moved': 100000, 'now': 110000},       # no progress for 10 s: the hint comes back
                 {'acked': 0}, {'acked': 400, 'base': 400}, {'mark': 7, 'acked': 400},        # nothing reported yet
                 {'acked': 400, 'q': 1}, {'acked': 400, 'q': 5}, {'acked': 400, 'role': 2}, {'acked': 400, 'role': 0}]
        for case, address in zip(cases, footers(cases)):
            self.assertEqual(address, EARLIER, case)


if __name__ == '__main__':
    unittest.main()
