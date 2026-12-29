"""V1.2 ``campaign_v12_cover_refused``: with no running Game and a failed Load the Host's loading cover takes its ordinary end (whole
image, qemu); and the facts about the Load state that this rests on, read from the composed image.
"""
import re
import struct
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_session_lifecycle as lifecycle
from tools import campaign_v12_cover_refused as layer
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_v12_cover_refused')
COVER, DROPS, FAILURES = 0x1540040, 0x154006c, 0xd1b034      # the cover's state and drop count; the Load's failure count
J = 0x1581dc0
DIRECTION = 0x400
GIVEN = dict(eax=2, ebx=0x11111111, ecx=0x22222222, edx=0x33333333, esi=0x44444444, edi=0x66666666, ebp=0x55555555)


class Structure(unittest.TestCase):
    def test_changes_one_site_and_appends_one_page(self):
        allowed = set()
        for address, length in layer.HOOK_SPANS:
            at = offset(BEFORE, address, length)
            allowed |= set(range(at, at + length))
        changed = {i for i in range(0x1000, len(BEFORE)) if AFTER[i] != BEFORE[i]}
        self.assertTrue(changed and changed <= allowed, sorted(changed - allowed)[:8])
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)
        with self.assertRaises(ValueError):
            layer._append(AFTER)


def writes():
    """Every place in the image that names the Load state word as something it may change: (address, value or None)."""
    out, word = [], struct.pack('<I', layer.LOAD_STATE)
    for match in re.finditer(re.escape(word), AFTER):
        at = match.start()
        two, one = AFTER[at - 2:at], AFTER[at - 1:at]
        if two == b'\xc7\x05':                                       # mov dword [state],imm
            out.append((at - 2, struct.unpack_from('<I', AFTER, at + 4)[0]))
        elif (one == b'\xa3' or two[:1] == b'\x89' and two[1] & 0xc7 == 0x05                       # mov [state],register
              or two in (b'\xff\x05', b'\xff\x0d', b'\x87\x05', b'\x83\x05', b'\x83\x0d', b'\x83\x25', b'\x83\x2d', b'\xc6\x05')):
            out.append((at - 2, None))
    return out


class LoadState(unittest.TestCase):
    def test_the_only_writes_are_0_1_3_and_13(self):
        self.assertEqual({value for _, value in writes()}, {0, 1, 3, layer.FAILED})

    def test_every_write_of_13_counts_a_failure_and_ends_the_load(self):
        failures = [at for at, value in writes() if value == layer.FAILED]
        self.assertTrue(failures)
        count = b'\xff\x05' + struct.pack('<I', FAILURES)
        for at in failures:
            tail = AFTER[at + 10:at + 40]
            if tail[0] == 0xe9:                                      # a later copy of the Load jumps to the first one's end
                address = next(start + at - raw_at for start, _, raw_at, size in imgemu.sections(AFTER) if raw_at <= at < raw_at + size)
                target = offset(AFTER, address + 15 + struct.unpack_from('<i', tail, 1)[0], 16)
                tail = AFTER[target:target + 30]
            self.assertIn(count, tail, hex(at))

    def test_a_new_load_or_join_clears_it_with_the_reconnect_state(self):
        def cleared(address):
            return any(start <= address < start + size for start, size in lifecycle.RANGES)
        self.assertTrue(cleared(layer.LOAD_STATE) and cleared(J))


def run(game, state, *, cover=1, through=False):
    """Enter the hook with every register set.  ``through``: run the cover's real end instead of stopping in front of it."""
    registers = dict(GIVEN)
    case = (f' mov dword ptr [{layer.GAME:#x}],{game}\n mov dword ptr [{layer.LOAD_STATE:#x}],{state}\n'
            f' mov dword ptr [{COVER:#x}],{cover}\n mov dword ptr [{DROPS:#x}],7\n mov [entry_esp],esp\n'
            + (' push offset {back}\n push 0x11111111\n' if through else '')
            + ''.join(f' mov {name},{value}\n' for name, value in registers.items() if name != 'ebx' or not through)
            + f' push {layer.SITE:#x}\n ret\n')
    exits = {'back': layer.BACK} if through else {'back': layer.BACK, 'off': layer.COVER_OFF}
    record = tuple(f' mov eax,[regs+{4 * k}]' for k in range(8)) + (
        ' mov eax,[entry_esp]', ' mov eax,[kept_flags]', f' mov eax,[{COVER:#x}]', f' mov eax,[{DROPS:#x}]', ' mov eax,ebx')
    (row,) = imgemu.run(AFTER, [case], exits, record, data='entry_esp: .long 0\n')
    values = row['values']
    return dict(exit=row['exit'], registers=dict(zip(imgemu.REGS, values[:8])), esp=values[8], flags=values[9], cover=values[10],
                drops=values[11], ebx=values[12], stack=row['stack'])


class Decision(unittest.TestCase):
    def assert_kept(self, seen, ecx):
        expected = dict(GIVEN, ecx=ecx, esp=seen['esp'])
        self.assertEqual({k: hex(seen['registers'][k]) for k in expected}, {k: hex(v) for k, v in expected.items()})
        self.assertEqual(seen['flags'] & DIRECTION, 0)

    def test_no_game_and_a_failed_load_takes_the_ordinary_end(self):
        seen = run(0, layer.FAILED)
        self.assertEqual(seen['exit'], 'off')
        self.assert_kept(seen, 0)

    def test_every_other_case_goes_on_as_before(self):
        for game, state in ((0, 0), (0, 1), (0, 3), (0, 12), (0, 14), (0x1234000, layer.FAILED), (0x1234000, 3), (0x1234000, 1)):
            seen = run(game, state)
            self.assertEqual((seen['exit'], seen['cover'], seen['drops']), ('back', 1, 7), (game, state))
            self.assert_kept(seen, game)

    def test_the_end_it_takes_lifts_a_raised_cover_and_counts_the_drop(self):
        for cover in (1, 2, 3):
            seen = run(0, layer.FAILED, cover=cover, through=True)
            self.assertEqual((seen['exit'], seen['cover'], seen['drops'], seen['ebx'], seen['stack']), ('returned', 0, 8, 0x11111111, 0), cover)
        seen = run(0, layer.FAILED, cover=0, through=True)
        self.assertEqual((seen['cover'], seen['drops']), (0, 7))


if __name__ == '__main__':
    unittest.main()
