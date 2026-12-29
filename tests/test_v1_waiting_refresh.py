"""Release V1 ``campaign_waiting_refresh``: the live throttle of the waiting banner, before and after."""
import unittest

from tests import layer_base
from tools import campaign_waiting_refresh as layer
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = layer_base.release_v1_images('campaign_waiting_refresh')
ENTRY, PAINT, SKIP = 0x16320d2, 0x16320eb, 0x1632141
DRAWN, LAST = 0x15400a0, 0x15400a4


def case(since):
    return f''' mov dword ptr [{DRAWN:#x}],1
 mov dword ptr [{LAST:#x}],1000
 mov eax,{1000 + since}
 jmp {ENTRY:#x}'''


def run(raw, waits):
    return [r['exit'] for r in layer_base.imgemu.run(raw, [case(w) for w in waits], {'paint': PAINT, 'skip': SKIP})]


class WaitingRefreshTest(unittest.TestCase):
    def test_a_picture_every_16_ms_instead_of_every_250_ms(self):
        waits = (0, 15, 16, 33, 249, 250)
        self.assertEqual(run(BEFORE, waits), ['skip'] * 5 + ['paint'])
        self.assertEqual(run(AFTER, waits), ['skip'] * 2 + ['paint'] * 4)

    def test_only_the_limit_changes_and_no_page_is_added(self):
        self.assertEqual(len(AFTER), len(BEFORE))
        at = offset(BEFORE, layer.SITE, 4)
        self.assertEqual([i for i in range(len(BEFORE)) if BEFORE[i] != AFTER[i]], [at])
        with self.assertRaises(ValueError):
            layer._append(AFTER)


if __name__ == '__main__':
    unittest.main()
