"""Release V1 ``campaign_trade_complete``: the live bytes of all four shared-close records, before and after the layer."""
import struct
import unittest

from tests import layer_base
from tools import campaign_trade_complete as layer
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = layer_base.release_v1_images('campaign_trade_complete')

# name, own phase, decoded peer phase, raw peer byte, own window closed, cleaned, completes after the layer
CASES = (
    ('phase 26 as before', 25, 26, 26, 1, 2, True),
    ('the trade record is gone (1)', 25, 1, 1, 1, 2, True),
    ('a debrief opened (2)', 25, 0, 2, 1, 2, True),
    ('a debrief done (3)', 25, 0, 3, 1, 2, True),
    ('still 24', 25, 24, 24, 1, 2, False),
    ('native 0', 25, 0, 0, 1, 2, False),
    ('a phase of another bank', 25, 0, 24 + 9 * 3, 1, 2, False),
    ('window not closed', 25, 1, 1, 0, 0, False),
    ('window not cleaned', 25, 1, 1, 1, 1, False),
    ('phase 23 never completes', 23, 1, 1, 1, 2, False),
    ('phase 21 never completes', 21, 1, 1, 1, 2, False),
    ('phase 19 never completes', 19, 1, 1, 0, 0, False),
)


def advance_entry(raw, record, site):
    """``advance_close`` of the live page holding ``site``: ``mov eax,[D+176] ; cmp dword [D+172],1``."""
    low = site & ~0xfff
    page = raw[offset(raw, low, 4096):][:4096]
    want = b'\xa1' + struct.pack('<I', record + 176) + b'\x83\x3d' + struct.pack('<I', record + 172) + b'\x01'
    assert page.count(want) == 1, hex(record)
    return low + page.find(want)


def run(raw, record, site):
    """Run the live phase routine once per case; (phase, pause held, complete) after each."""
    entry = advance_entry(BEFORE, record, site)
    cases = []
    for _, phase, decoded, byte, closed, cleaned, _ in CASES:
        words = {0: 2, 176: phase, 172: 0, 196: decoded, 264: byte, 184: closed, 208: cleaned, 88: 1, 212: 0}
        setup = ''.join(f' mov dword ptr [{record + at:#x}],{value}\n' for at, value in words.items())
        cases.append(setup + f' push offset {{back}}\n jmp {entry:#x}')
    out = layer_base.imgemu.run(raw, cases, record=[f' mov eax,[{record + 176:#x}]', f' mov eax,[{record + 88:#x}]',
                                                   f' mov eax,[{record + 212:#x}]'])
    return [row['values'] for row in out]


class TradeCompleteTest(unittest.TestCase):
    def test_native_ready_value_completes_the_waiting_game_in_all_four_records(self):
        for record, site in layer.SITES.items():
            for case, after, before in zip(CASES, run(AFTER, record, site), run(BEFORE, record, site)):
                name, phase, decoded, *_, completes = case
                with self.subTest(record=hex(record), case=name):
                    done = [27, 0, 1]
                    self.assertEqual(after, done if completes else [phase, 1, 0])
                    # before the layer only the real phase 26 completed
                    self.assertEqual(before, done if (phase, decoded) == (25, 26) else [phase, 1, 0])

    def test_the_old_image_changes_only_at_the_four_entries(self):
        allowed = set()
        for site in layer.SITES.values():
            at = offset(BEFORE, site, layer.LENGTH)
            allowed.update(range(at, at + layer.LENGTH))
        # the file headers (first page) record the new section size
        changed = [at for at in range(0x1000, len(BEFORE)) if BEFORE[at] != AFTER[at] and at not in allowed]
        self.assertEqual(changed, [])


if __name__ == '__main__':
    unittest.main()
