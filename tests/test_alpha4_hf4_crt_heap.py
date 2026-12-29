"""Alpha 04 Hotfix 4 tail layer ``campaign_crt_heap_serialized``: the C runtime heap is created without HEAP_NO_SERIALIZE.
Exact in-place edit, and the shipped ``_heap_init`` run under qemu-i386 up to its HeapCreate call."""
import unittest

from tests.layer_base import before, imgemu, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_crt_heap_serialized as H
from tools.campaign_session_lifecycle import offset

NAME = 'campaign_crt_heap_serialized'
CALL = 0x7ac2f3                                     # call [HeapCreate]


def heap_create_arguments(image, mtflag):
    """(flOptions, dwInitialSize, dwMaximumSize) that _heap_init(mtflag) passes to HeapCreate."""
    case = f' push {mtflag}\n push 0\n jmp {H.BLOCK_AT:#x}\n'
    rows = imgemu.run(image, [case], {'heap_create': CALL},
                      record=(' mov eax,[regs+16]\n mov eax,[eax]', ' mov eax,[regs+16]\n mov eax,[eax+4]',
                              ' mov eax,[regs+16]\n mov eax,[eax+8]'))
    row = rows[0]
    assert row['exit'] == 'heap_create', row
    return tuple(row['values'])


class Structure(unittest.TestCase):
    def test_changes_exactly_the_three_bytes_and_appends_no_page(self):
        old, new = before(NAME), through(NAME)
        self.assertEqual(len(new), len(old))
        at = offset(old, H.SITE, len(H.OLD))
        self.assertEqual(old[at:at + 3], H.OLD)
        self.assertEqual(new[at:at + 3], H.NEW)
        self.assertEqual({i for i in range(0x1000, len(old)) if new[i] != old[i]},
                         {at + k for k in range(3) if H.OLD[k] != H.NEW[k]})          # 0f 94 c0 -> 0f 1f 00

    def test_is_registered_and_covered_by_the_frozen_spans(self):
        self.assertIn(H, product.LAYERS)
        self.assertTrue(set(H.HOOK_SPANS) <= set(product.hook_spans()))

    def test_does_not_overlap_any_other_layers_spans(self):
        mine = {H.SITE + k for k in range(len(H.OLD))}
        for layer in product.LAYERS[:product.LAYERS.index(H)]:
            for address, size in getattr(layer, 'HOOK_SPANS', ()):
                with self.subTest(layer=layer.__name__, address=address):
                    self.assertFalse(mine & {address + k for k in range(size)})

    def test_a_second_application_and_a_changed_byte_are_refused(self):
        with self.assertRaises(ValueError):
            H._append(through(NAME))
        old = before(NAME)
        for k in range(len(H.BLOCK)):
            changed = bytearray(old)
            changed[offset(old, H.BLOCK_AT + k, 1)] ^= 0xff
            with self.subTest(k=k), self.assertRaises(ValueError):
                H.verify(bytes(changed))


class Behaviour(unittest.TestCase):
    def test_the_heap_is_created_with_no_options(self):
        self.assertEqual(heap_create_arguments(before(NAME), 0), (1, 0x1000, 0))       # stock: HEAP_NO_SERIALIZE
        self.assertEqual(heap_create_arguments(before(NAME), 1), (0, 0x1000, 0))
        self.assertEqual(heap_create_arguments(through(NAME), 0), (0, 0x1000, 0))
        self.assertEqual(heap_create_arguments(through(NAME), 1), (0, 0x1000, 0))


if __name__ == '__main__':
    unittest.main()
