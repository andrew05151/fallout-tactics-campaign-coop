"""Alpha 5 Checkpoint 3 package BO: the Guest's encounter lightning bolt (``campaign_guest_encounter_bolt``).

The layer's two routines run on the composed image under qemu-i386 (the expansion investigation's whole-image harness): the Host's
stamp (``host_word``, which extends Hotfix 3's modal word with the value 3 while the world window's counter is positive) and the Guest's
per-frame routine (``bolt``, which drives only the Guest world window's display counter from that word).  The accepted pages it
extends are proved by content, a second application is refused, and only the two sites, the new page and the tail size fields change.
A missing toolchain or fixture fails the test (never skipped).
"""
import struct
import unittest
from pathlib import Path

from tests.layer_base import before, imgemu, index, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_alpha5_state as alpha5
from tools import campaign_guest_encounter_bolt as B
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_map_prompt as prompt
from tools.campaign_session_lifecycle import offset

LAYER = 'campaign_guest_encounter_bolt'
S = B.BOLT
COOP, J, TICK, W = B.COOP, B.J, B.TICK, B.W
FLAG_WORD, FLAG_TICK = B.FLAG_WORD, B.FLAG_TICK
COUNTER, VTABLE = B.COUNTER, B.WORLD_WINDOW_VTABLE
HOST, GUEST = 1, 2
PREVIOUS = 0x16ce015                                           # the chain the Guest routine jumps on to (the no-contact branch)
MODAL_WORD = 0xd2c3c0                                          # the spare state word the stand-in for layer 12's routine reads
DATA = '''
now: .long 5000
win: .zero 0x400
win2: .zero 0x400
'''
HELPERS = '''
tick_stub:
 mov eax,[now]
 ret
'''
STATE = [f' mov eax,[{S + 4 * i:#x}]' for i in range(8)]
REGISTERS = [' mov eax,ebx', ' mov eax,ecx', ' mov eax,edx', ' mov eax,esi', ' mov eax,edi', ' mov eax,ebp']
# a stand-in for layer 12's Host routine: mov eax,[MODAL_WORD] ; mov [W+152],eax ; ret
MODAL_STUB = b'\xa1' + struct.pack('<I', MODAL_WORD) + b'\xa3' + struct.pack('<I', W + 152) + b'\xc3'


def setup(role=GUEST, coop=1, seq=7, flag=3, age=100, now=5000, counter=0, window='win', vtable=VTABLE):
    """A Guest on the world map: window at W+20, the last applied sequence, the modal word and the age of its arrival."""
    return (f' mov dword ptr [{COOP:#x}],{coop}\n mov dword ptr [{J + 4:#x}],{role}\n mov dword ptr [{TICK:#x}],offset tick_stub\n'
            f' mov dword ptr [now],{now}\n mov dword ptr [{W + 52:#x}],{seq}\n mov dword ptr [{FLAG_WORD:#x}],{flag}\n'
            f' mov dword ptr [{FLAG_TICK:#x}],{now - age}\n mov dword ptr [{W + 20:#x}],offset {window}\n'
            f' mov dword ptr [win],{vtable}\n mov dword ptr [win2],{vtable}\n mov dword ptr [win+{COUNTER}],{counter}\n mov dword ptr [win2+{COUNTER}],0\n'
            + ''.join(f' mov dword ptr [{S + 4 * i:#x}],0\n' for i in range(8)))


def armed(window='win', elapsed=0, now=5000):
    """The layer already holds the counter of ``window``, the bolt having started ``elapsed`` ms ago."""
    return (f' mov dword ptr [{S:#x}],1\n mov dword ptr [{S + 4:#x}],offset {window}\n mov dword ptr [{S + 8:#x}],1\n'
            f' mov dword ptr [{S + 20:#x}],{now - elapsed}\n')


def host(modal=0, counter=0, role=HOST, window='win'):
    """A Host on the world map whose layer 12 routine (the stand-in) reports ``modal``."""
    return (f' mov dword ptr [{J + 4:#x}],{role}\n mov dword ptr [{MODAL_WORD:#x}],{modal}\n mov dword ptr [{W + 20:#x}],offset {window}\n'
            f' mov dword ptr [win+{COUNTER}],{counter}\n mov dword ptr [{W + 152:#x}],0x77\n'
            + ''.join(f' mov dword ptr [{S + 4 * i:#x}],0\n' for i in range(8)))


class Composition(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = before(LAYER)
        cls.image = through(LAYER)

    def test_it_follows_the_refusal_notice_layer_and_adds_one_page(self):
        self.assertEqual(product.LAYERS[index(LAYER) - 1].__name__.rsplit('.', 1)[-1], 'campaign_refusal_notice')
        self.assertEqual(len(self.image), len(self.base) + hotfix.PAGE)

    def test_the_accepted_pages_it_extends_are_exact_and_a_second_application_is_refused(self):
        B.verify(self.base)
        self.assertEqual(B.previous_branch(self.base), PREVIOUS)
        self.assertEqual(B.modal_routine(self.base), hotfix.jump_target(self.base, prompt.SEND_SITE))
        with self.assertRaises(ValueError):
            B.verify(self.image)
        with self.assertRaises(ValueError):
            B._append(self.image)

    def test_each_accepted_seam_is_checked_by_content(self):
        seams = [(B.SITE, 1), (prompt.STAMP_VERSION, 1), (prompt.VALIDATE_VERSION, 1), (prompt.VALIDATE_SITE + 3, 1), (prompt.VALIDATE_SITE + 5, 1),
                 (prompt.APPLY_SITE, 1), (0x6bc20b, 1), (0x6bcdea, 1), (prompt.SEND_SITE, 1), (prompt.SEND_SITE + 5, 1), (B.modal_routine(self.base), 1),
                 (B.modal_routine(self.base) + 3, 1)]
        for address, size in seams:
            damaged = bytearray(self.base)
            damaged[offset(damaged, address, size)] ^= 0x55
            with self.assertRaises(ValueError, msg=hex(address)):
                B.verify(bytes(damaged))

    def test_the_literal_constants_are_the_accepted_layers_and_the_stock_window(self):
        self.assertEqual((B.W, B.EXPIRY_MS, B.FLAG_WORD, B.FLAG_TICK), (prompt.W, prompt.EXPIRY_MS, prompt.FLAG_WORD, prompt.FLAG_TICK))
        self.assertEqual(B.WORLD_WINDOW_VTABLE, prompt.WORLD_WINDOW)
        self.assertEqual(B.BOLT, alpha5.BLOCK + 0x380)
        alpha5.verify_free(self.base, B.BOLT, B.BOLT_BYTES)
        self.assertEqual((B.BOLT_VALUE, B.FLASH_WORD, B.STEP_MS), (8, 3, 190))
        self.assertEqual(prompt.BANNER_SITE, 0x16321e8)                                  # layer 12's banner branch, the site this layer re-points the jump of

    def test_the_value_3_is_accepted_by_both_validators_and_never_produced_by_layer_12(self):
        at = offset(self.base, prompt.VALIDATE_SITE + 3, 3)
        self.assertEqual(self.base[at:at + 3], b'\x03\x0f\x87')                          # cmp dword ptr [esi+0x38],3 ; ja bad
        machine, _ = prompt.build(hotfix.next_page_address(before('campaign_map_prompt')))
        self.assertEqual(machine.count(b'\xbb\x03\x00\x00\x00'), 0)                      # mov ebx,3 would be the only way to produce it
        self.assertEqual(machine.count(b'\xbb\x01\x00\x00\x00') + machine.count(b'\xbb\x02\x00\x00\x00'), 2)

    def test_the_sites_are_one_jump_and_one_re_pointed_call_into_the_new_page(self):
        page = hotfix.next_page_address(self.base)
        self.assertEqual(self.image[offset(self.image, B.SITE, 1)], 0xe9)
        self.assertTrue(page <= hotfix.jump_target(self.image, B.SITE) < page + hotfix.PAGE)
        self.assertEqual(self.image[offset(self.image, B.SEND_SITE, 1)], 0xe8)
        self.assertTrue(page <= hotfix.jump_target(self.image, B.SEND_SITE) < page + hotfix.PAGE)
        at = offset(self.image, B.SEND_SITE + 5, 5)
        self.assertEqual(self.image[at:at + 5], b'\x90' * 5)                             # layer 12's padding is untouched
        self.assertEqual(B.HOOK_SPANS, ((B.SITE, 5), (B.SEND_SITE + 1, 4)))
        spans = product.hook_spans()
        self.assertIn(B.HOOK_SPANS, [spans[i:i + 2] for i in range(len(spans) - 1)])     # registered together, in order

    def test_only_the_two_sites_the_new_page_and_the_tail_size_fields_change(self):
        base, image = self.base, self.image
        changed = [i for i in range(len(base)) if base[i] != image[i]]
        first, second = offset(base, B.SITE, 5), offset(base, B.SEND_SITE + 1, 4)
        sites = set(range(first, first + 5)) | set(range(second, second + 4))
        others = [i for i in changed if i not in sites]
        self.assertTrue(all(i < 0x1000 for i in others), [hex(i) for i in others])
        self.assertLessEqual(len(others), 16)

    def test_the_launcher_reads_no_assembler(self):
        header = Path(B.__file__).read_text().split('\ndef build', 1)[0]
        self.assertNotIn('import assemble', header)
        self.assertNotIn('campaign_freeport_debrief_patch', header)

    def test_the_layer_never_calls_the_stock_sequence_and_never_writes_the_hosts_window_or_the_marker_flag(self):
        page = hotfix.next_page_address(self.base)
        machine, labels = B.build(self.base, page)
        self.assertNotIn(struct.pack('<I', 0x6bcaa0), machine)                              # never the Host's pre-encounter sequence
        self.assertNotIn(bytes.fromhex('c6 81 01 01 00 00'.replace(' ', '')), machine)        # no write to +0x101 through ECX ...
        self.assertNotIn(bytes.fromhex('c6 86 01 01 00 00'.replace(' ', '')), machine)        # ... or ESI
        host_part = machine[labels['host_word'] - page:labels['bolt'] - page]
        for opcode in (b'\xc7\x81', b'\x89\x81', b'\xc7\x86', b'\x89\x86'):
            self.assertNotIn(opcode + struct.pack('<I', COUNTER), host_part)                  # the Host routine never writes the world window


class Emulated(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = before(LAYER)
        cls.image = through(LAYER)
        cls.page = hotfix.next_page_address(cls.base)
        cls.labels = B.build(cls.base, cls.page)[1]
        cls.modal = B.modal_routine(cls.base)
        cls.ok = (prompt.readable(), b'\xb8\x01\x00\x00\x00\xc3')                          # readable: always 1 (the real helper calls IsBadReadPtr)
        cls.bad = (prompt.readable(), b'\x31\xc0\xc3')                                      # readable: always 0

    def run_cases(self, cases, record=(), readable=None):
        return imgemu.run(self.image, cases, {'previous': PREVIOUS}, list(record), data=DATA, helpers=HELPERS,
                          patches=[readable or self.ok, (self.modal, MODAL_STUB)])

    def guest(self, prefix):
        return prefix + ' mov ebx,0x11\n mov ecx,0x22\n mov edx,0x33\n mov esi,0x44\n mov edi,0x55\n mov ebp,0x66\n stc\n jmp ' + f'{self.labels["bolt"]:#x}\n'

    def host_case(self, prefix):
        return prefix + ' mov ebx,0x11\n mov esi,0x44\n mov edi,0x55\n mov ebp,0x66\n call ' + f'{self.labels["host_word"]:#x}\n'

    COUNTERS = [f' mov eax,[win+{COUNTER}]', f' mov eax,[win2+{COUNTER}]']

    # ------------------------------------------------------------------ the Guest's routine
    def test_every_register_and_the_flags_reach_the_previous_branch_unchanged_and_the_stack_is_balanced(self):
        rows = self.run_cases([self.guest(setup()), self.guest(setup(role=HOST)), self.guest(setup(coop=0)), self.guest(setup(flag=0)),
                               self.guest(setup(flag=1)), self.guest(setup(vtable=0x1234))], record=REGISTERS)
        for row in rows:
            self.assertEqual(row['exit'], 'previous')
            self.assertEqual(row['values'][:6], [0x11, 0x22, 0x33, 0x44, 0x55, 0x66])
            self.assertEqual(row['stack'], 0)

    def test_the_routine_saves_and_restores_the_flags_and_every_register_around_its_work(self):
        machine, labels = B.build(self.base, self.page)
        start = labels['bolt'] - self.page
        self.assertEqual(machine[start:start + 3], b'\x9c\x60\xfc')                       # pushfd ; pushad ; cld
        out = labels['out'] - self.page
        self.assertEqual(machine[out:out + 3], b'\x61\x9d\xe9')                           # popad ; popfd ; jmp previous
        self.assertEqual(hotfix.jump_target(self.image, labels['out'] + 2), PREVIOUS)

    def test_the_flash_starts_at_1_and_marks_the_window(self):
        row, = self.run_cases([self.guest(setup(flag=3))], record=self.COUNTERS + STATE)
        self.assertEqual(row['values'][0], 1)                                               # 1 + 0 / 190
        self.assertEqual(row['values'][1], 0)
        self.assertEqual(row['values'][2], 1)                                               # held by this layer
        self.assertNotEqual(row['values'][3], 0)                                            # the window it set
        self.assertEqual(row['values'][4], 1)                                               # one show
        self.assertEqual(row['values'][7], 5000)                                            # the tick the bolt started
        self.assertEqual(row['values'][8], 1)                                               # one frame seen

    def test_the_flash_steps_with_the_hosts_pace_and_holds_at_8(self):
        steps = [(0, 1), (189, 1), (190, 2), (379, 2), (380, 3), (570, 4), (760, 5), (950, 6), (1140, 7), (1329, 7), (1330, 8), (1500, 8), (9000, 8)]
        rows = self.run_cases([self.guest(setup(flag=3) + armed(elapsed=ms)) for ms, _ in steps], record=[f' mov eax,[win+{COUNTER}]'])
        self.assertEqual([row['values'][0] for row in rows], [counter for _, counter in steps])

    def test_a_prompt_holds_the_counter_at_8_at_once_and_a_started_flash_ends_in_it(self):
        fresh, flash = self.run_cases([self.guest(setup(flag=1)), self.guest(setup(flag=1) + armed(elapsed=300))], record=self.COUNTERS + STATE)
        for row in (fresh, flash):
            self.assertEqual(row['values'][0], 8)
            self.assertEqual(row['values'][2], 1)
        self.assertEqual(fresh['values'][4], 1)
        self.assertEqual(flash['values'][4], 1)                                             # a flash that goes on into the prompt is not shown twice

    def test_a_second_frame_changes_nothing_and_never_shows_twice(self):
        once, twice = self.run_cases([self.guest(setup(flag=3)), self.guest(setup(flag=3) + armed(elapsed=0))], record=[f' mov eax,[win+{COUNTER}]', f' mov eax,[{S + 8:#x}]'])
        self.assertEqual(once['values'], [1, 1])
        self.assertEqual(twice['values'], [1, 1])

    def test_it_takes_back_only_what_it_set_when_the_word_goes_away_goes_stale_or_is_the_menu(self):
        record = [f' mov eax,[win+{COUNTER}]'] + STATE
        cases = [setup(flag=0), setup(flag=3, age=2501), setup(flag=1, age=2501), setup(flag=2), setup(seq=0)]
        for row in self.run_cases([self.guest(c + armed() + f' mov dword ptr [win+{COUNTER}],8\n') for c in cases], record=record):
            self.assertEqual(row['values'][0], 0)                                             # counter back to 0
            self.assertEqual(row['values'][1], 0)                                             # no longer held
            self.assertEqual(row['values'][3], 1)                                             # the one show it had
            self.assertEqual(row['values'][4], 1)                                             # one clear
        not_ours, = self.run_cases([self.guest(setup(flag=0, counter=8))], record=record)    # a counter this layer did not set stays
        self.assertEqual(not_ours['values'][0], 8)
        self.assertEqual(not_ours['values'][1], 0)

    # ------------------------------------------------------------------ Neon L1: the refusal reason bits (2..3) never drive the bolt
    def test_a_refusal_reason_never_starts_or_freezes_the_bolt(self):
        """campaign_refusal_reasons ORs ``reason << 2`` into the modal word for four seconds after a refusal.  Word 5 (the prompt bit and
        reason 1) is the Host's refusal message box, not an encounter prompt: no bolt.  Word 7 (a real flash and reason 1) keeps the
        flash animation (before the fix the held value 8 froze it).  Words 4 and 6 carry no bolt bit (reason with nothing / the menu)."""
        record = self.COUNTERS + STATE
        refused, with_menu, reason_only, flash, flash_later, flash_held = self.run_cases([
            self.guest(setup(flag=5)), self.guest(setup(flag=6)), self.guest(setup(flag=4)),
            self.guest(setup(flag=7)), self.guest(setup(flag=7) + armed(elapsed=380)), self.guest(setup(flag=7) + armed(elapsed=9000))], record=record)
        for row in (refused, with_menu, reason_only):
            self.assertEqual(row['values'][0], 0)                                           # the window's counter stays 0
            self.assertEqual(row['values'][2], 0)                                           # nothing held
            self.assertEqual(row['values'][4], 0)                                           # nothing shown
        self.assertEqual(flash['values'][0], 1)                                             # the flash starts at 1, as for word 3
        self.assertEqual(flash_later['values'][0], 3)                                       # and steps with the Host's pace
        self.assertEqual(flash_held['values'][0], 8)

    def test_a_refusal_that_arrives_while_the_bolt_is_held_takes_back_only_what_the_layer_set(self):
        record = [f' mov eax,[win+{COUNTER}]'] + STATE
        ours, = self.run_cases([self.guest(setup(flag=5) + armed() + f' mov dword ptr [win+{COUNTER}],8\n')], record=record)
        self.assertEqual(ours['values'][:2], [0, 0])                                         # taken back
        self.assertEqual(ours['values'][4], 1)                                               # one clear
        theirs, = self.run_cases([self.guest(setup(flag=5, counter=8))], record=record)      # a counter this layer did not set stays
        self.assertEqual(theirs['values'][:2], [8, 0])

    def test_the_masked_modal_bits_keep_every_other_word_as_before(self):
        rows = self.run_cases([self.guest(setup(flag=word)) for word in (1, 3, 0, 2)], record=[f' mov eax,[win+{COUNTER}]'])
        self.assertEqual([row['values'][0] for row in rows], [8, 1, 0, 0])

    def test_the_bound_is_the_banners(self):
        fresh, stale = self.run_cases([self.guest(setup(flag=1, age=2500)), self.guest(setup(flag=1, age=2501))], record=[f' mov eax,[win+{COUNTER}]'])
        self.assertEqual((fresh['values'][0], stale['values'][0]), (8, 0))

    def test_a_replaced_window_is_never_written_by_the_clear_and_is_not_marked_by_the_old_start(self):
        record = self.COUNTERS + STATE
        cleared, forgot = self.run_cases([
            self.guest(setup(flag=0, window='win2') + armed() + f' mov dword ptr [win+{COUNTER}],8\n'),            # the old window is gone in the game: not written
            self.guest(setup(flag=3, window='win2') + armed(elapsed=900) + f' mov dword ptr [win+{COUNTER}],8\n')], record=record)
        self.assertEqual(cleared['values'][:2], [8, 0])
        self.assertEqual(cleared['values'][2], 0)                                           # the mark is dropped
        self.assertEqual(cleared['values'][5], 0)                                           # nothing cleared
        self.assertEqual(forgot['values'][:2], [8, 0])                                      # nothing written to either window
        self.assertEqual(forgot['values'][2], 0)                                            # the next frame starts afresh on the new window

    def test_the_guest_only_in_a_coop_session_and_never_the_host(self):
        record = [f' mov eax,[win+{COUNTER}]'] + STATE
        for row in self.run_cases([self.guest(setup(role=HOST)), self.guest(setup(role=0)), self.guest(setup(role=3)), self.guest(setup(coop=0))], record=record):
            self.assertEqual(row['values'], [0] * 9)
            self.assertEqual(row['exit'], 'previous')

    def test_an_unreadable_or_foreign_window_is_never_written_and_is_counted(self):
        record = [f' mov eax,[win+{COUNTER}]'] + STATE
        unreadable, = self.run_cases([self.guest(setup(flag=3))], record=record, readable=self.bad)
        foreign, = self.run_cases([self.guest(setup(flag=3, vtable=0x12345678))], record=record)
        null, = self.run_cases([self.guest(setup(flag=3).replace(f'offset win\n mov dword ptr [win],{VTABLE}', f'0\n mov dword ptr [win],{VTABLE}', 1))], record=record)
        for row in (unreadable, foreign):
            self.assertEqual(row['values'][0], 0)
            self.assertEqual(row['values'][1], 0)                                              # not held
            self.assertEqual(row['values'][4], 0)
            self.assertEqual(row['values'][5], 1)                                              # counted as skipped
        self.assertEqual(null['values'][0], 0)

    def test_a_positive_counter_that_is_not_this_layers_is_left_alone(self):
        record = [f' mov eax,[win+{COUNTER}]'] + STATE
        row, = self.run_cases([self.guest(setup(flag=3, counter=3))], record=record)
        self.assertEqual(row['values'][0], 3)
        self.assertEqual(row['values'][1], 0)

    # ------------------------------------------------------------------ the Host's stamp
    def test_the_host_word_becomes_3_only_while_the_counter_is_positive_and_nothing_else_is_reported(self):
        cases = [(0, 1), (0, 5), (0, 8), (0, 9), (0, 0), (0, -1), (1, 8), (1, 3), (2, 3), (2, 0), (1, 0)]
        rows = self.run_cases([self.host_case(host(modal=m, counter=c)) for m, c in cases], record=[f' mov eax,[{W + 152:#x}]', f' mov eax,[{S + 28:#x}]'])
        self.assertEqual([row['values'][0] for row in rows], [3, 3, 3, 3, 0, 0, 1, 1, 2, 2, 1])
        self.assertEqual([row['values'][1] for row in rows], [1, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0])

    def test_the_host_word_is_the_hosts_only_and_needs_a_window(self):
        rows = self.run_cases([self.host_case(host(role=GUEST, counter=5)), self.host_case(host(role=0, counter=5)),
                               self.host_case(host(counter=5).replace(f'mov dword ptr [{W + 20:#x}],offset win', f'mov dword ptr [{W + 20:#x}],0'))],
                              record=[f' mov eax,[{W + 152:#x}]', f' mov eax,[{S + 28:#x}]'])
        for row in rows:
            self.assertEqual(row['values'], [0, 0])

    def test_the_host_word_keeps_every_register_the_caller_needs_and_never_touches_the_window(self):
        row, = self.run_cases([self.host_case(host(modal=0, counter=4))], record=REGISTERS + [f' mov eax,[win+{COUNTER}]', f' mov eax,[{W + 152:#x}]'])
        self.assertEqual(row['values'][0], 0x11)                                            # EBX (the routine's contract)
        self.assertEqual(row['values'][3:6], [0x44, 0x55, 0x66])                            # ESI, EDI, EBP
        self.assertEqual(row['values'][6], 4)                                               # the Host's counter is only read
        self.assertEqual(row['values'][7], 3)
        self.assertEqual(row['stack'], 0)


if __name__ == '__main__':
    unittest.main()
