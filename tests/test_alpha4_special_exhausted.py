"""Alpha 04 Track A tail layer ``campaign_special_exhausted``: the clamp of the pending-special index, run as shipped bytes under
qemu-i386 on the composed product image (and, for the defect, on the image as the layer finds it)."""
import unittest

from tests.layer_base import before, imgemu, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_special_exhausted as T
from tools.campaign_session_lifecycle import offset

NAME = 'campaign_special_exhausted'
KEEP, ABORT = 0x6bb01a, 0x6bb03b
THIS = 0x7777                                   # the roll object saved at [esp+0x18]
# the clamped index the stock code holds at [eax] when it reaches the site
INDEXES = (0, 1, 5, 0x7fffffff, -1, -2, -0x80000000)


class Structure(unittest.TestCase):
    def test_changes_only_its_twelve_bytes_and_appends_no_page(self):
        old, new = before(NAME), through(NAME)
        self.assertEqual(len(new), len(old))
        at = offset(old, T.SITE, len(T.OLD))
        self.assertEqual({i for i in range(0x1000, len(old)) if new[i] != old[i]} - set(range(at, at + len(T.OLD))), set())
        self.assertEqual(new[at:at + len(T.NEW)], T.NEW)
        self.assertEqual(len(T.NEW), len(T.OLD))
        self.assertEqual(T.plan(old), [(T.SITE, T.NEW)])

    def test_is_registered_and_covered_by_the_frozen_spans(self):
        self.assertIn(T, product.LAYERS)
        self.assertTrue(set(T.HOOK_SPANS) <= set(product.hook_spans()))

    def test_a_second_application_is_refused(self):
        with self.assertRaises(ValueError):
            T._append(through(NAME))

    def test_the_stock_context_is_checked(self):
        old = bytearray(before(NAME))
        for address in (T.SITE, 0x6bb00b, 0x6bb01a, T.ABORT):
            changed = bytearray(old)
            changed[offset(old, address, 1)] ^= 0xff
            with self.subTest(address=address), self.assertRaises(ValueError):
                T.verify(bytes(changed))


class Clamp(unittest.TestCase):
    @staticmethod
    def run_site(image):
        cases = []
        for value in INDEXES:
            cases.append(f' mov dword ptr [esp+0x18],{THIS:#x}\n mov dword ptr [esp+0x1c],0\n mov dword ptr [slot],{value & 0xffffffff:#x}\n'
                         ' mov esi,0x4444\n mov eax,offset slot\n cmp dword ptr [eax],0\n'
                         f' jmp {T.SITE:#x}\n')
        record = tuple(f' mov eax,[regs+{4 * imgemu.REGS.index(r)}]' for r in ('eax', 'esi'))
        rows = imgemu.run(image, cases, {'keep': KEEP, 'abort': ABORT}, record, data='slot: .zero 8\n')
        return [(row['exit'], row['stack'], row['values']) for row in rows]

    def test_a_non_negative_index_continues_as_before(self):
        rows = self.run_site(through(NAME))
        for value, (exit_name, stack, values) in zip(INDEXES, rows):
            if value >= 0:
                with self.subTest(index=value):
                    self.assertEqual((exit_name, stack), ('keep', 0))
                    self.assertEqual(values, [value, THIS])          # eax = the index itself, esi = the roll object

    def test_an_empty_pool_ends_the_roll_through_the_existing_exit(self):
        rows = self.run_site(through(NAME))
        for value, (exit_name, stack, values) in zip(INDEXES, rows):
            if value < 0:
                with self.subTest(index=value):
                    self.assertEqual((exit_name, stack), ('abort', 0))
                    self.assertEqual(values[1], THIS)                # the exit writes [esi+0x116], so esi must be the roll object

    def test_the_stock_bytes_clamp_the_empty_pool_to_record_zero(self):
        rows = self.run_site(before(NAME))
        for value, (exit_name, stack, values) in zip(INDEXES, rows):
            with self.subTest(index=value):
                self.assertEqual((exit_name, stack), ('keep', 0))
                self.assertEqual(values[0], max(value, 0))           # index -1 becomes 0: the record of a pool that holds nothing


if __name__ == '__main__':
    unittest.main()
