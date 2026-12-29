"""Alpha 04 Hotfix 4: the room request interval.  Shipped bytes under qemu-i386."""
import unittest

from tests.layer_base import before, imgemu, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_join_discovery_interval as J
from tools.campaign_session_lifecycle import offset

LAYER = 'campaign_join_discovery_interval'
GUID = 0x11223344


def arguments(image):
    """Run from the patched instruction to the one after it: (timeout argument, copied field, ECX, EAX unchanged,
    bytes pushed, zero flag preserved)."""
    case = (' sub esp,0x80\n mov eax,offset guid\n xor edx,edx\n cmp edx,edx\n'
            f' jmp {J.SITE:#x}\n')
    rows = imgemu.run(image, [case], {'resume': J.RESUME},
                      record=(' mov eax,[regs+16]\n mov eax,[eax]', ' mov eax,[regs+16]\n mov eax,[eax+0x44]',
                              ' mov eax,[regs+4]', ' mov eax,[regs]\n sub eax,offset guid', ' mov eax,[kept_flags]\n and eax,0x40'),
                      data=f'guid: .long {GUID:#x}\n')
    row = rows[0]
    assert row['exit'] == 'resume', row
    timeout, field, ecx, moved, zero = row['values']
    return timeout, field, ecx, moved, row['stack'] - 0x80, zero


class JoinIntervalStructure(unittest.TestCase):
    def test_changes_one_span_and_appends_one_page(self):
        old, new = before(LAYER), through(LAYER)
        start = offset(old, J.SITE, len(J.OLD))
        changed = {i for i in range(0x1000, len(old)) if new[i] != old[i]}
        self.assertTrue(changed <= set(range(start, start + len(J.OLD))), sorted(changed)[:8])
        self.assertEqual(len(new) - len(old), hotfix.PAGE)
        self.assertEqual(new[start], 0xe9)

    def test_registered(self):
        self.assertIn(J, product.LAYERS)
        self.assertTrue(set(J.HOOK_SPANS) <= set(product.hook_spans()))

    def test_a_second_application_is_refused(self):
        with self.assertRaises(ValueError):
            J._append(through(LAYER))


class JoinIntervalBehaviour(unittest.TestCase):
    def test_only_the_timeout_argument_differs(self):
        old, new = arguments(before(LAYER)), arguments(through(LAYER))
        self.assertEqual(old, (0, GUID, GUID, 0, 4, 0x40))
        self.assertEqual(new, (J.INTERVAL, GUID, GUID, 0, 4, 0x40))


if __name__ == '__main__':
    unittest.main()
