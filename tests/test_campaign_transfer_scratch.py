"""The preparation layer that moves the interaction scratch out of the campaign transfer buffer, on the composed image.

run (from the repository root):  python3 -m unittest tests.test_campaign_transfer_scratch
"""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import hotfix, index, unfixed                            # noqa: E402
from tools import campaign_load_delivery as delivery                      # noqa: E402
from tools import campaign_load_payload as payload                        # noqa: E402
from tools import campaign_transfer_scratch as L                          # noqa: E402


class Scratch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = unfixed(index('campaign_transfer_scratch'))
        cls.old = hotfix.fixed_base(raw)
        cls.new = hotfix.fixed_base(L._append(raw))

    def test_the_old_scratch_was_inside_the_buffer_and_the_new_one_is_not(self):
        self.assertEqual(L.BUFFER, delivery.BUFFER)
        self.assertLess(delivery.BUFFER, L.OLD)
        self.assertLess(L.OLD - delivery.BUFFER, payload.MAX_ENVELOPE)
        self.assertEqual(L.OLD - delivery.BUFFER, 1900544)
        self.assertLessEqual(L.NEW + L.SPAN, delivery.BUFFER)
        self.assertGreater(L.NEW, delivery.DATA + 0x4000)

    def test_every_reference_moves_by_one_constant_and_nothing_else_changes(self):
        found = L.sites(self.old)
        self.assertEqual(len(found), L.COUNT)
        self.assertEqual(L.sites(self.new), [])
        self.assertEqual([v for _, v in found if v % 4], [])
        changed = {i for i in range(0x1000, len(self.old)) if self.old[i] != self.new[i]}   # below: PE headers
        expected = set()
        for address, value in found:
            at = L.offset(self.old, address, 4)
            self.assertEqual(struct.unpack_from('<I', self.new, at)[0] - L.NEW, value - L.OLD)
            expected.update(range(at, at + 4))
        self.assertLessEqual(changed, expected)

    @staticmethod
    def injected_words(raw, low, high):
        """4-byte aligned addresses in [low, high) found at any byte of the injected code (the original code cannot know the
        section; unaligned values are instruction bytes read across a boundary, and every scratch word is aligned)."""
        pe = struct.unpack_from('<I', raw, 60)[0]
        count, optional = struct.unpack_from('<H', raw, pe + 6)[0], struct.unpack_from('<H', raw, pe + 20)[0]
        found = set()
        for index in range(count):
            at = pe + 24 + optional + 40 * index
            _, rva, size, start = struct.unpack_from('<IIII', raw, at + 8)
            if rva < 0x500000 or not struct.unpack_from('<I', raw, at + 36)[0] & 0x20000000:
                continue
            body = raw[start:start + size]
            for shift in range(4):
                words = memoryview(body)[shift:shift + (len(body) - shift) // 4 * 4].cast('I')
                found.update(word for word in words if low <= word < high and not word % 4)
        return found

    def test_the_new_scratch_was_unused(self):
        self.assertEqual(self.injected_words(self.old, L.NEW, L.NEW + L.SPAN), set())

    def test_no_injected_code_still_points_at_the_old_scratch(self):
        self.assertTrue(self.injected_words(self.old, L.OLD, L.OLD + L.SPAN))
        self.assertEqual(self.injected_words(self.new, L.OLD, L.OLD + L.SPAN), set())

    @staticmethod
    def section_of(raw, address):
        """(name, characteristics, file offset or None, virtual size, raw size) of the section that holds ``address``."""
        pe = struct.unpack_from('<I', raw, 60)[0]
        count, optional = struct.unpack_from('<H', raw, pe + 6)[0], struct.unpack_from('<H', raw, pe + 20)[0]
        base = struct.unpack_from('<I', raw, pe + 52)[0]
        for index in range(count):
            at = pe + 24 + optional + 40 * index
            name = raw[at:at + 8].rstrip(b'\0').decode()
            virtual, rva, size, start = struct.unpack_from('<IIII', raw, at + 8)
            characteristics = struct.unpack_from('<I', raw, at + 36)[0]
            if base + rva <= address < base + rva + max(virtual, size):
                return name, characteristics, base + rva, start, virtual, size
        raise AssertionError('Address not in any section')

    def test_the_new_scratch_is_zero_filled_writable_memory_of_the_carrier_section(self):
        name, characteristics, rva_base, start, virtual, size = self.section_of(self.new, L.NEW)
        self.assertEqual(name, self.section_of(self.new, delivery.BUFFER)[0])        # the same section as the carrier buffer
        self.assertTrue(characteristics & 0x80000000)                              # writable
        self.assertLessEqual(L.NEW + L.SPAN, rva_base + virtual)
        file_at = start + (L.NEW - rva_base)
        if L.NEW - rva_base < size:                                                # initialised bytes must be zero
            self.assertEqual(self.new[file_at:file_at + min(L.SPAN, size - (L.NEW - rva_base))].count(0), min(L.SPAN, size - (L.NEW - rva_base)))

    def test_a_second_application_is_refused(self):
        with self.assertRaises(ValueError):
            L.plan(self.new)


if __name__ == '__main__':
    unittest.main()
