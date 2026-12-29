"""Alpha 5 Checkpoint 3 PO-05: the Guest's arrow keys reach the stock world-map key handler (``campaign_guest_map_arrows``).

The composed product image runs under qemu-i386 (the whole-image harness): the layer's ``arrow_gate`` and the REAL accepted first-M1
map layer gate it falls back to (``campaign_map_transition`` ``key``, ``0x156048a``).  Stock continuation ``0x6b6657`` is an exit, so
a key that reaches the stock handler is observed by its exit, and a swallowed key by the gate's own return (``al = 1``, ``ret 0xc``)
and its swallow counter ``[A+36]``.  Every missing toolchain or fixture fails the test (never skipped).
"""
from pathlib import Path
import unittest

from tests.layer_base import before, imgemu, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_guest_map_arrows as P
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

LAYER = 'campaign_guest_map_arrows'
A = 0x1561000                                      # the first-M1 map layer's state: +0 state, +4 role, +12 root window, +36 swallowed keys
ROOT, OTHER = 0x2345678, 0x2345679
GUEST, HOST = 38, 1
STOCK = 0x6b6657
SENTINEL = 0x5a5a5a5a
# stock key codes of the map window's handler (jump table 0x6b6918): arrows 0x18..0x1b, Escape 0x0b, the Ctrl+L chooser 0x4c, Alt+X 0x53
ARROWS = (0x18, 0x19, 0x1a, 0x1b)
OTHERS = (0x0b, 0x0c, 0x17, 0x1c, 0x4c, 0x53, 0x0d, 0x00, 0x30, 0xff, 0x117, 0x11c)
RECORD = [f' mov eax,[{A + 36:#x}]', ' mov eax,[kept_flags]']


def case(key, *, state=2, role=GUEST, ecx=ROOT, root=ROOT, modifiers=0):
    """Call the key-down handler as the engine does: three arguments (key, 0, modifiers), ``this`` in ECX, ``ret 0xc``."""
    return (f' mov dword ptr [{A:#x}],{state}\n mov dword ptr [{A + 4:#x}],{role}\n mov dword ptr [{A + 12:#x}],{root}\n'
            f' mov dword ptr [{A + 36:#x}],0\n mov eax,{SENTINEL:#x}\n mov ecx,{ecx}\n'
            f' push {modifiers}\n push 0\n push {key}\n push offset {{back}}\n jmp {P.SITE:#x}\n')


def run(image, cases):
    return imgemu.run(image, cases, {'stock': STOCK}, RECORD)


class Composition(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = before(LAYER)
        cls.image = through(LAYER)

    def test_one_page_after_its_predecessors_and_a_second_application_is_refused(self):
        self.assertEqual(len(self.image), len(self.base) + hotfix.PAGE)
        P.verify(self.base)
        with self.assertRaises(ValueError):
            P.verify(self.image)
        with self.assertRaises(ValueError):
            P._append(self.image)

    def test_only_the_one_jump_the_page_and_the_tail_change(self):
        machine, patches = P.plan(self.base)
        self.assertEqual([(site, len(new)) for site, new in patches], [(P.SITE, 5)])
        site, new = patches[0]
        at = offset(self.image, site, 7)
        self.assertEqual(self.image[at:at + 5], new)
        self.assertEqual(self.image[at + 5:at + 7], b'\x90\x90')                 # the two nops of the earlier hook are kept
        changed = [i for i in range(len(self.base)) if self.base[i] != self.image[i]]
        outside = [i for i in changed if not at <= i < at + 5]
        headers = min(raw_at for _, _, raw_at, raw_size in imgemu.sections(self.base) if raw_size)
        self.assertLess(len(outside), 64)                                        # PE header size fields only
        self.assertTrue(all(i < headers for i in outside), [hex(i) for i in outside[:8]])
        # the accepted gate and the stock handler are byte-identical
        for address, size in ((P.GATE, len(P.GATE_BYTES)), (STOCK, 0x300)):
            a = offset(self.base, address, size)
            self.assertEqual(self.base[a:a + size], self.image[a:a + size])

    def test_each_accepted_byte_the_layer_relies_on_is_checked(self):
        spans = [(P.SITE, 7), (P.GATE, len(P.GATE_BYTES)), (STOCK, 6), *((a, len(b)) for a, b in {**P.TABLE, **P.CASES}.items()),
                 *((c, 12) for c in P.SETTERS)]
        for address, size in spans:
            for k in (0, size - 1):
                damaged = bytearray(self.base)
                damaged[offset(damaged, address + k, 1)] ^= 0x55
                with self.assertRaises(ValueError, msg=hex(address + k)):
                    P.verify(bytes(damaged))

    def test_the_hook_span_is_registered_and_in_order(self):
        spans = product.hook_spans()
        self.assertIn(P.HOOK_SPANS[0], spans)
        self.assertIn(P, product.LAYERS)
        self.assertEqual(product.LAYERS[product.LAYERS.index(P) - 1].__name__.rsplit('.', 1)[-1], 'campaign_recruits_assignment_layout')

    def test_the_launcher_reads_no_assembler(self):
        header = Path(P.__file__).read_text().split('\ndef build', 1)[0]
        self.assertNotIn('import assemble', header)
        self.assertNotIn('campaign_freeport_debrief_patch', header)

    def test_the_site_jumps_to_the_new_page_and_the_page_is_small(self):
        machine, labels = P.build(hotfix.next_page_address(self.base))
        site, new = P.plan(self.base)[1][0]
        self.assertEqual(site + 5 + int.from_bytes(new[1:5], 'little', signed=True), labels['arrow_gate'])
        self.assertLess(len(machine.rstrip(b'\0')), 0x40)

    def test_the_arrow_codes_are_the_stock_jump_table_entries_of_the_four_setters(self):
        # table 0x6b6918 (index = code - 11) -> cases 0x6b68f8 -> the setter each case calls with 1; no other code reaches a setter
        cases = [int.from_bytes(self.base[offset(self.base, 0x6b68f8 + 4 * k, 4):][:4], 'little') for k in range(8)]
        reached = {code: cases[self.base[offset(self.base, 0x6b6918 + code - 11, 1)]] for code in range(11, 0x54)}
        self.assertEqual(sorted(reached[code] for code in ARROWS), sorted(P.SETTERS))
        for code, case_address in reached.items():
            self.assertEqual(case_address in P.SETTERS, code in ARROWS, hex(code))


class Behaviour(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = through(LAYER)
        cls.old = before(LAYER)

    def test_the_guest_in_its_own_map_modal_runs_the_stock_handler_for_the_four_arrow_keys(self):
        for row, key in zip(run(self.image, [case(k) for k in ARROWS]), ARROWS):
            with self.subTest(key=hex(key)):
                self.assertEqual(row['exit'], 'stock')
                self.assertEqual(row['values'][0], 0)                            # nothing was swallowed
                self.assertEqual(row['stack'], 4 + 12 + 8)                       # return address, three arguments and the replayed SEH pushes

    def test_the_replayed_entry_pushes_and_the_registers_are_the_stock_entrys(self):
        stack = imgemu.run(self.image, [case(0x19)], {'stock': STOCK}, [f' mov eax,[regs+16]\n mov eax,[eax+{4 * k}]' for k in range(5)])[0]
        self.assertEqual(stack['values'][:2] + stack['values'][3:], [0x7f2116, 0xffffffff, 0x19, 0])       # push -1 ; push 0x7f2116 on top of the return address and the arguments

    def test_every_other_key_stays_swallowed_on_the_guests_map_modal(self):
        for row, key in zip(run(self.image, [case(k) for k in OTHERS]), OTHERS):
            with self.subTest(key=hex(key)):
                self.assertEqual(row['exit'], 'returned')
                self.assertEqual(row['values'][0], 1)                            # the gate counted it
                self.assertEqual(row['stack'], 0)                                # ret 0xc popped the three arguments
        for row in run(self.image, [case(k, modifiers=m) for k in (0x4c, 0x53, 0x0b) for m in (8, 0x2000)]):
            self.assertEqual((row['exit'], row['values'][0]), ('returned', 1))

    def test_the_accepted_image_swallowed_the_arrow_keys_too(self):
        for row, key in zip(run(self.old, [case(k) for k in ARROWS]), ARROWS):
            with self.subTest(key=hex(key)):
                self.assertEqual((row['exit'], row['values'][0], row['stack']), ('returned', 1, 0))

    def test_a_host_another_window_or_another_state_is_untouched(self):
        for kwargs in (dict(role=HOST), dict(state=0), dict(state=3), dict(state=1), dict(ecx=OTHER)):
            keys = (0x18, 0x1b, 0x0b, 0x4c)
            new, old = run(self.image, [case(k, **kwargs) for k in keys]), run(self.old, [case(k, **kwargs) for k in keys])
            for key, n, o in zip(keys, new, old):
                with self.subTest(kwargs=kwargs, key=hex(key)):
                    self.assertEqual((n['exit'], n['values'][0], n['stack']), (o['exit'], o['values'][0], o['stack']))
                    self.assertEqual(n['exit'], 'stock')                         # the gate only swallows the Guest's own map modal

    def test_the_gate_still_swallows_when_the_key_code_has_high_bits_the_stock_table_ignores(self):
        # stock masks the key to its low byte, so 0x118 is the arrow 0x18 for the stock handler and for this layer alike
        rows = run(self.image, [case(0x118), case(0x2c), case(0x1ff)])
        self.assertEqual([r['exit'] for r in rows], ['stock', 'returned', 'returned'])


if __name__ == '__main__':
    unittest.main()
