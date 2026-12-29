"""The campaign transfer never writes past its native buffer: the delivery size checks, on the composed image, and the Python limits.

run (from the repository root):  python3 -m unittest tests.test_campaign_transfer_bound
"""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import hotfix, index, unfixed                       # noqa: E402
from tools import campaign_load_delivery as delivery                      # noqa: E402
from tools import campaign_load_payload as payload                        # noqa: E402
from tools import campaign_transfer_bound as L                            # noqa: E402
from tools import campaign_transfer_scratch as scratch                    # noqa: E402
from tools.campaign_session_lifecycle import offset                       # noqa: E402

CURTAIN_POINTERS = 0x1540000          # the loading curtain's function pointers, directly above the carrier buffer


class Constants(unittest.TestCase):
    def test_the_limit_is_one_byte_under_the_buffer(self):
        self.assertEqual(delivery.BUFFER, 0xd30000)
        self.assertEqual(payload.CARRIER_BYTES, 0x80ffff)
        self.assertEqual(delivery.BUFFER + payload.CARRIER_BYTES + 1, CURTAIN_POINTERS)       # the Host's extra trailing-data byte fits exactly
        self.assertEqual(payload.MAX_ENVELOPE - payload.CARRIER_BYTES, 17)
        self.assertLess(payload.CARRIER_BYTES, payload.MAX_ENVELOPE)

    def test_the_scratch_the_other_layer_uses_is_below_the_buffer(self):
        self.assertLessEqual(scratch.NEW + scratch.SPAN, delivery.BUFFER)


class Producer(unittest.TestCase):
    def pair(self, total):
        ownership = 65519
        return bytes(total - payload.HEADER.size - ownership), bytes(ownership)

    def test_an_envelope_of_exactly_the_limit_is_framed_and_one_more_byte_is_refused(self):
        package, ownership = self.pair(payload.CARRIER_BYTES)
        self.assertEqual(len(payload._pack_validated(package, ownership, compress=False)), payload.CARRIER_BYTES)
        package, ownership = self.pair(payload.CARRIER_BYTES + 1)
        with self.assertRaises(ValueError):
            payload._pack_validated(package, ownership, compress=False)

    def test_a_larger_package_that_compresses_under_the_limit_is_framed(self):
        package, ownership = bytes(payload.MAX_PACKAGE), bytes(100)           # 8 MiB of zeros compresses to a few KiB
        self.assertLess(len(payload._pack_validated(package, ownership, compress=True)), 100000)

    def test_decode_refuses_an_envelope_over_the_limit_before_anything_else(self):
        with self.assertRaises(ValueError) as caught:
            payload.decode(bytes(payload.CARRIER_BYTES + 1), bytes(32))
        self.assertIn('Bounded envelope', str(caught.exception))

    def test_the_delivery_header_accepts_the_limit_and_refuses_one_more(self):
        args = (delivery.SEND_MAGIC, bytes(range(1, 17)), 1, 1, bytes(range(1, 17)))
        digests = (bytes(32), bytes(32))
        delivery.local_header(*args, payload.CARRIER_BYTES, *digests)
        with self.assertRaises(ValueError):
            delivery.local_header(*args, payload.CARRIER_BYTES + 1, *digests)


class Layer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = unfixed(index('campaign_transfer_bound'))
        cls.old = raw
        cls.new = L._append(raw)

    def immediate(self, raw, va, kind):
        before = 6 if kind == 'cmp-memory' else 1
        return struct.unpack_from('<I', raw, offset(raw, va - before, before + 4) + before)[0]

    def test_six_checks_hold_the_old_limit_and_then_the_carrier_limit(self):
        self.assertEqual(len(L.SITES), 6)
        for va, kind in L.SITES:
            self.assertEqual(self.immediate(self.old, va, kind), payload.MAX_ENVELOPE, hex(va))
            self.assertEqual(self.immediate(self.new, va, kind), payload.CARRIER_BYTES, hex(va))

    def test_nothing_but_those_immediates_changes(self):
        self.assertEqual(len(self.old), len(self.new))
        expected = set()
        for va, kind in L.SITES:
            at = offset(self.old, va, 4)
            expected.update(range(at, at + 4))
        changed = {i for i in range(len(self.old)) if self.old[i] != self.new[i]}
        self.assertEqual(changed, {i for i in expected if self.old[i] != self.new[i]})
        self.assertGreaterEqual(len(changed), len(L.SITES))

    def test_no_executable_word_equal_to_the_old_limit_remains_in_the_delivery_pages(self):
        old_word = struct.pack('<I', payload.MAX_ENVELOPE)
        pages = sorted({va & ~0xfff for va, _ in L.SITES})
        for label, raw, expected in (('before', self.old, 6), ('after', self.new, 0)):
            count = 0
            for page in pages:
                at = offset(raw, page, 4096)
                count += raw[at:at + 4096].count(old_word)
            self.assertEqual(count, expected, label)

    def test_the_patched_sites_are_hook_spans(self):
        spans = hotfix.hook_spans()
        for va, _ in L.SITES:
            self.assertIn((va, 4), spans)

    def test_a_second_application_is_refused(self):
        with self.assertRaises(ValueError):
            L._append(self.new)


if __name__ == '__main__':
    unittest.main()
