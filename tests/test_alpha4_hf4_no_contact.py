"""Alpha 04 Hotfix 4: "please wait" when the Host's departure never reached the Guest.  Shipped bytes under qemu-i386."""
import struct
import unittest

from tests.layer_base import before, imgemu, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_entry_reconnect as reconnect
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_map_prompt as prompt
from tools import campaign_map_updates as updates
from tools import campaign_no_contact_notice as N
from tools.campaign_session_lifecycle import offset

LAYER = 'campaign_no_contact_notice'
SAVE_STRING = 0x1632fd7
HELPERS = 'fake_tick:\n mov eax,[now]\n mov ecx,0xdddd\n mov edx,0xeeee\n ret\n'
DATA = 'now: .long 0\nsaved: .long 0\nframe: .zero 32\n'


def clock(now):
    return f' mov dword ptr [{N.TICK:#x}],offset fake_tick\n mov dword ptr [now],{now:#x}\n'


def run(cases, exits, record):
    return imgemu.run(through(LAYER), cases, exits, record, data=DATA, helpers=HELPERS)


class Structure(unittest.TestCase):
    def test_changes_four_spans_and_appends_one_page(self):
        old, new = before(LAYER), through(LAYER)
        allowed = set()
        for site, bytes_ in N.SITES:
            start = offset(old, site, len(bytes_))
            allowed |= set(range(start, start + len(bytes_)))
        changed = {i for i in range(0x1000, len(old)) if new[i] != old[i]}
        self.assertTrue(changed <= allowed, sorted(changed - allowed)[:8])
        self.assertEqual(len(new) - len(old), hotfix.PAGE)

    def test_registered(self):
        self.assertIn(N, product.LAYERS)
        self.assertTrue(set(N.HOOK_SPANS) <= set(product.hook_spans()))

    def test_a_second_application_is_refused(self):
        with self.assertRaises(ValueError):
            N._append(through(LAYER))

    def test_the_addresses_are_the_games(self):
        self.assertEqual((N.W, N.RECONNECT, N.TICK), (updates.DATA, reconnect.DATA, prompt.TICK))
        self.assertGreaterEqual(N.HEARD, prompt.FLAG_TICK + 4)

    def test_both_sentences_are_in_the_image(self):
        image = through(LAYER)
        for text in (N.BANNER_TEXT, N.HOST_TEXT):
            self.assertEqual(image.count(text.encode() + b'\0'), 1)


class Arrival(unittest.TestCase):
    def test_every_arriving_update_is_stamped_and_the_mailbox_starts_as_before(self):
        code = clock(0x12345) + (' mov ebx,0x2222\n mov esi,0x5555\n mov edi,0x6666\n mov ebp,0x7777\n'
                                 f' jmp {N.QUEUE_SITE:#x}\n')
        record = (f' mov eax,[{N.HEARD:#x}]',) + tuple(
            f' mov eax,[regs+{4 * imgemu.REGS.index(r)}]' for r in ('eax', 'ecx', 'edx', 'ebx', 'esi', 'edi', 'ebp'))
        row = run([code], {'next': N.QUEUE_SITE + len(N.QUEUE_OLD)}, record)[0]
        self.assertEqual((row['exit'], row['stack']), ('next', 0))
        self.assertEqual(row['values'], [0x12345, 0, 0, 2, 0x2222, 0x5555, 0x6666, 0x7777])


class GuestBanner(unittest.TestCase):
    def evaluate(self, rows):
        """rows: (applied, heard, now, flags[, tick of the flags]). Returns (banner kind, ebx, arrival word afterwards)."""
        cases = []
        for i, (applied, heard, now, flags, *flagged) in enumerate(rows):
            cases.append(clock(now) + (
                f' mov dword ptr [{N.APPLIED:#x}],{applied}\n mov dword ptr [{N.HEARD:#x}],{heard:#x}\n'
                f' mov dword ptr [{prompt.FLAG_WORD:#x}],{flags}\n'
                f' mov dword ptr [{prompt.FLAG_TICK:#x}],{flagged[0] if flagged else heard:#x}\n'
                f' mov ebx,0x4444\n call ev_{i}\n mov [saved],eax\n jmp {{back}}\n'
                f'ev_{i}:\n push ebx\n mov ebx,0\n jmp {N.BANNER_SITE:#x}\n'))
        out = run(cases, {}, (' mov eax,[saved]', ' mov eax,ebx', f' mov eax,[{N.HEARD:#x}]'))
        self.assertTrue(all(row['stack'] == 0 for row in out), out)
        self.assertTrue(all(row['values'][1] == 0x4444 for row in out), out)
        return [tuple(row['values']) for row in out]

    def kinds(self, rows):
        return [values[0] for values in self.evaluate(rows)]

    def test_six_seconds_of_silence_shows_the_banner(self):
        self.assertEqual(self.kinds([(5, 1000, 6999, 0), (5, 1000, 7000, 0), (5, 1000, 90000, 0),
                                     (5, 0xfffff000, 0x2000, 0)]), [0, 3, 3, 3])

    def test_the_first_look_at_a_map_visit_starts_the_clock(self):
        # Nothing has arrived yet (the page is cleared between visits): no banner, and the time is noted.
        out = self.evaluate([(0, 0, 90000, 0)])
        self.assertEqual((out[0][0], out[0][2]), (0, 90000))

    def test_an_outage_before_the_first_update_is_shown_after_fifteen_seconds(self):
        self.assertEqual(self.kinds([(0, 1000, 7000, 0), (0, 1000, 15999, 0), (0, 1000, 16000, 0)]), [0, 0, 3])

    def test_an_update_that_arrives_after_the_clock_was_read_is_not_silence(self):
        # The arrival word is later than the tick just read: a negative age, not four billion milliseconds.
        self.assertEqual(self.kinds([(5, 1001, 1000, 0), (5, 1001, 1000, 2, 1000), (0, 1001, 1000, 0)]), [0, 2, 0])

    def test_the_encounter_and_menu_banners_are_unchanged_while_updates_arrive(self):
        self.assertEqual(self.kinds([(5, 1000, 1100, 1), (5, 1000, 1100, 2), (5, 1000, 1100, 0)]), [1, 2, 0])

    def test_an_old_prompt_gives_way_to_the_silence_banner(self):
        self.assertEqual(self.kinds([(5, 1000, 20000, 1)]), [3])


class BannerText(unittest.TestCase):
    def test_each_kind_gets_its_own_sentence(self):
        after = N.TEXT_SITE + 16
        cases = [f' mov ebp,offset frame\n mov dword ptr [frame+16],{kind}\n jmp {N.TEXT_SITE:#x}\n' for kind in (1, 2, 3)]
        out = run(cases, {'next': after}, (' mov eax,[regs]', ' mov esi,[regs]\n mov eax,[esi]'))
        self.assertEqual([row['exit'] for row in out], ['next'] * 3)
        self.assertEqual([out[0]['values'][0], out[1]['values'][0]], [N.ENCOUNTER_STRING, SAVE_STRING])
        self.assertEqual(out[2]['values'][1], struct.unpack('<I', N.BANNER_TEXT[:4].encode())[0])


class HostFooter(unittest.TestCase):
    def footer(self, rows):
        """rows: (reconnect state, now[, transition count]), drawn in order on one running game.  True where the waiting
        sentence is shown."""
        cases = []
        for row in rows:
            state, now, episode = row if len(row) == 3 else (*row, 1)
            cases.append(clock(now) + f' mov dword ptr [{N.RECONNECT:#x}],{state}\n'
                         f' mov dword ptr [{N.EPISODE:#x}],{episode}\n mov ecx,0x1234\n mov edx,0x5678\n'
                         f' jmp {N.FOOTER_SITE:#x}\n')
        out = run(cases, {'next': N.FOOTER_SITE + 5},
                  (' mov eax,[regs]', ' mov eax,[regs+4]', ' mov eax,[regs+8]', ' mov esi,[regs]\n mov eax,[esi]'))
        shown = []
        for row in out:
            pointer, ecx, edx, first = row['values']
            self.assertEqual((row['exit'], row['stack'], ecx, edx), ('next', 0, 0x1234, 0x5678))
            waiting = first == struct.unpack('<I', N.HOST_TEXT[:4].encode())[0]
            self.assertTrue(waiting or pointer == N.HOST_FOOTER)
            shown.append(waiting)
        return shown

    def test_shown_after_thirty_seconds_of_waiting_for_the_guest(self):
        times = [100000 + 1000 * i for i in range(33)]
        shown = self.footer([(8, t) for t in times])
        self.assertEqual(shown, [t - 100000 >= 30000 for t in times])

    def test_a_card_that_is_redrawn_rarely_still_counts_the_whole_wait(self):
        times = [100000 + 4000 * i for i in range(10)]
        shown = self.footer([(8, t) for t in times])
        self.assertEqual(shown, [t - 100000 >= 30000 for t in times])

    def test_the_next_transition_starts_counting_again(self):
        shown = self.footer([(8, 100000, 1), (8, 135000, 1), (8, 200000, 2), (8, 201000, 2), (8, 231000, 2)])
        self.assertEqual(shown, [False, True, False, False, True])

    def test_another_state_of_the_same_transition_starts_counting_again(self):
        shown = self.footer([(8, 100000), (8, 135000), (6, 140000), (8, 200000), (8, 201000)])
        self.assertEqual(shown, [False, True, False, False, False])


if __name__ == '__main__':
    unittest.main()
