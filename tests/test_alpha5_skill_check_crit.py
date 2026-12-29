"""Alpha 5 Skill-Check Hotfix 1 layer ``campaign_skill_check_crit``: the stock skill check ``0x60fdf0`` starts its result
flags from zero instead of the uninitialized stack byte ``[esp+0x18]``.

Checked as exact in-place edits on the accepted rc16 image, and run as shipped bytes under qemu-i386 (the existing whole-image
emulator): for success, critical success, failure, critical failure, the Jinxed / Fear the Reaper clamp and the robot path, the
patched function gives the designed result whatever byte was left in the slot, and the original function gives the same result
when the slot happens to be clean.  Springfield desynchronization report: ``poc/alpha5/ALPHA5_SPRINGFIELD_DESYNC_INVESTIGATION.md``.
"""
from hashlib import sha256
from pathlib import Path
import unittest
from tests.layer_base import LATER_LAYERS, later_span_count          # the M16-M20 and final-content preparation layers follow the accepted ones

from tests.layer_base import before, imgemu, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_roster_format as fmt
from tools import campaign_skill_check_crit as T
from tools.campaign_session_lifecycle import offset

NAME = 'campaign_skill_check_crit'
RC16_IMAGE_SHA = '0a8e9ccfacd6cf8c041b69d915363df588585b8e47bbb24d48d469d4fdeebf46'   # accepted Alpha 5 rc16 BOS.exe
SKILL_CHECK = 0x60fdf0
RNG_ACCESSOR = 0x505b00                  # returns the World's generator (World+0x729); replaced in the mapped copy only
WORLD_POINTER = 0x8bc564


def bytes_at(image, address, size):
    at = offset(image, address, size)
    return image[at:at + size]


class Structure(unittest.TestCase):
    def test_it_starts_from_the_accepted_rc16_image(self):
        self.assertEqual(sha256(before(NAME)).hexdigest(), RC16_IMAGE_SHA)
        self.assertIn(RC16_IMAGE_SHA, fmt.ALPHA31_HOTFIX3_PRIOR_IMAGES)        # rc16 saves and checkpoints stay loadable
        # The image after this layer is the accepted Skill-Check Hotfix 1 image; the pin now names the M16-M20 preparation image (the
        # product with the layers that follow), and Hotfix 1 stays a producer whose saves and checkpoints load.
        hotfix1 = '3267ef085aa00ab2d3fd3d5f4e0aeaab1360b953d4e489b0e1ebc7087b5f2905'
        self.assertEqual(sha256(through(NAME)).hexdigest(), hotfix1)
        self.assertIn(hotfix1, fmt.ALPHA31_HOTFIX3_PRIOR_IMAGES)
        self.assertNotEqual(hotfix1, fmt.ALPHA31_HOTFIX1_IMAGE_SHA)

    def test_changes_exactly_the_three_loads_and_appends_no_page(self):
        old, new = before(NAME), through(NAME)
        self.assertEqual(len(new), len(old))
        covered = set()
        for address, was, now in T.EDITS:
            at = offset(old, address, len(was))
            covered |= set(range(at, at + len(was)))
            self.assertEqual(old[at:at + len(was)], bytes.fromhex('8a5c2418'))       # mov bl,byte ptr [esp+0x18]
            self.assertEqual(new[at:at + len(now)], bytes.fromhex('b3009090'))       # mov bl,0 ; nop ; nop
        self.assertEqual([address for address, _, _ in T.EDITS], [0x60fe51, 0x60ff22, 0x610023])
        self.assertEqual({i for i in range(len(old)) if new[i] != old[i]}, covered)
        self.assertEqual(len(covered), 12)

    def test_the_stock_function_is_unchanged_up_to_rc16(self):
        stock = before('campaign_barter_unstage_guard')        # the accepted Alpha 3.1 image the hotfix layers start from
        rc16 = before(NAME)
        self.assertEqual(bytes_at(stock, SKILL_CHECK, 0x246), bytes_at(rc16, SKILL_CHECK, 0x246))

    def test_is_the_last_layer_and_covered_by_the_frozen_spans(self):
        self.assertIs(product.LAYERS[-1 - len(LATER_LAYERS)], T)      # the M16-M20 preparation layers follow it
        self.assertEqual(T.HOOK_SPANS, ((0x60fe51, 4), (0x60ff22, 4), (0x610023, 4)))
        later = later_span_count()
        self.assertEqual(product.hook_spans()[-3 - later:-later], T.HOOK_SPANS)

    def test_does_not_overlap_any_other_layers_spans(self):
        mine = {address + k for address, size in T.HOOK_SPANS for k in range(size)}
        later = later_span_count()
        others = product.hook_spans()[:-3 - later] + product.hook_spans()[len(product.hook_spans()) - later:]
        for address, size in others:
            with self.subTest(address=hex(address)):
                self.assertFalse(mine & {address + k for k in range(size)})

    def test_a_second_application_and_any_changed_neighbour_are_refused(self):
        with self.assertRaises(ValueError):
            T._append(through(NAME))
        old = before(NAME)
        for address, prefix, suffix in T.SITES:
            for moved in (address - len(bytes.fromhex(prefix)), address, address + 4 + len(bytes.fromhex(suffix)) - 1):
                changed = bytearray(old)
                changed[offset(old, moved, 1)] ^= 0xff
                with self.subTest(address=hex(moved)), self.assertRaises(ValueError):
                    T.verify(bytes(changed))

    def test_the_launcher_reads_no_assembler(self):
        source = Path(T.__file__).read_text()
        self.assertNotIn('assemble', source)


def trunc(a, b):
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


def designed(chance, crit, roll, robot, beta, jinxed, reaper):
    """The result the original formulas compute (margin, flags): 0x01 success, 0x02 critical."""
    if chance >= 0:
        return chance, 0x01 | (0x02 if roll <= trunc(chance, 10) + crit else 0)
    if robot and not beta:
        return chance, 0x00
    threshold = 1 - trunc(crit, 5) - trunc(chance, 10)
    if jinxed or reaper:
        threshold = max(min(2 * threshold, 25), 5)
    return chance, 0x02 if roll <= threshold else 0x00


def lcg(state):
    return (state * 214013 + 2531011) & 0xffffffff


def seed_for(roll):
    seed = 0
    while (lcg(seed) >> 16 & 0x7fff) % 100 + 1 != roll:
        seed += 1
    return seed


# chance (skill minus first roll), critical chance, robot humanoid, Beta Software, Jinxed, Fear the Reaper
SITUATIONS = ((50, 5, 0, 0, 0, 0), (8, 5, 0, 0, 0, 0), (95, 10, 0, 0, 0, 0), (0, 0, 0, 0, 0, 0),
              (-1, 5, 0, 0, 0, 0),             # Stitch's Springfield First Aid: a critical failure was impossible by design
              (-5, 0, 0, 0, 0, 0), (-45, 0, 0, 0, 0, 0), (-20, 12, 0, 0, 0, 0),
              (-20, 5, 0, 0, 1, 0), (-95, 0, 0, 0, 0, 1), (-200, 0, 0, 0, 1, 0),
              (-20, 5, 1, 0, 0, 0), (-20, 0, 1, 1, 0, 0), (60, 0, 1, 0, 0, 0))
ROLLS = tuple(range(1, 27)) + (50, 99, 100)
DATA = '''sk_world: .zero 0x1000
sk_table: .long sk_obj, 0
sk_obj: .long sk_vtable
sk_vtable: .zero 0x57c
 .long sk_perks_get
sk_perks: .zero 0x200
sk_result: .zero 8
'''
HELPERS = 'sk_perks_get: mov eax,offset sk_perks\n ret\n'


def run(image, slot):
    cases, expected = [], []
    for chance, crit, robot, beta, jinxed, reaper in SITUATIONS:
        for roll in ROLLS:
            seed = seed_for(roll)
            cases.append(f' mov dword ptr [{WORLD_POINTER:#x}],offset sk_world\n mov dword ptr [sk_world+0x729],{seed}\n'
                         f' mov dword ptr [sk_world+0x743],offset sk_table\n mov byte ptr [sk_perks+0x141],{robot}\n'
                         f' mov byte ptr [sk_perks+0x13c],{beta}\n mov byte ptr [sk_perks+0x12c],{jinxed}\n'
                         f' mov byte ptr [sk_perks+0x135],{reaper}\n mov dword ptr [sk_result],0x5a5a5a5a\n'
                         f' mov dword ptr [sk_result+4],0x5a5a5a5a\n push {crit}\n push {chance}\n push 0\n push offset sk_result\n'
                         f' mov dword ptr [esp-8],{slot * 0x01010101:#x}\n mov eax,{SKILL_CHECK:#x}\n call eax\n add esp,16\n')
            expected.append((designed(chance, crit, roll, robot, beta, jinxed, reaper), lcg(seed)))
    rows = imgemu.run(image, cases, {}, (' mov eax,[sk_result]', ' movzx eax,byte ptr [sk_result+4]', ' mov eax,[sk_world+0x729]',
                                         ' movzx eax,byte ptr [sk_result+5]'),
                      data=DATA, helpers=HELPERS, patches=((RNG_ACCESSOR, bytes.fromhex('8d8129070000c3')),))   # lea eax,[ecx+0x729]; ret
    return list(zip(cases, rows, expected))


class Outcomes(unittest.TestCase):
    """The shipped function, entered with the uninitialized slot set to a chosen byte."""

    def check(self, image, slot, equal=True):
        differing = 0
        for _, row, ((margin, flags), state) in run(image, slot):
            self.assertEqual(row['exit'], 'returned')
            self.assertEqual(row['stack'], 0)
            got_margin, got_flags, got_state, untouched = row['values']
            self.assertEqual(got_margin, margin & 0xffffffff)
            self.assertEqual(got_state, state)                   # exactly one draw from the World generator, as before
            self.assertEqual(untouched, 0x5a)                    # only the flags byte is written after the margin
            if equal:
                self.assertEqual(got_flags, flags)
            differing += got_flags != flags
        return differing

    def test_the_original_function_with_a_clean_slot_gives_the_designed_results(self):
        self.check(before(NAME), 0x00)

    def test_the_patched_function_gives_the_designed_results_whatever_was_left_in_the_slot(self):
        for slot in (0x00, 0xff, 0xfd, 0x02):
            with self.subTest(slot=hex(slot)):
                self.check(through(NAME), slot)

    def test_the_original_function_reads_the_leftover(self):
        """The defect the hotfix removes: with bit 0x02 left in the slot every success and every failure is critical."""
        self.assertGreater(self.check(before(NAME), 0x02, equal=False), 0)
        rows = run(before(NAME), 0x02)
        self.assertTrue(all(row['values'][1] & 0x02 for _, row, _ in rows))

    def test_the_situations_cover_every_outcome(self):
        outcomes = {designed(chance, crit, roll, robot, beta, jinxed, reaper)[1]
                    for chance, crit, robot, beta, jinxed, reaper in SITUATIONS for roll in ROLLS}
        self.assertEqual(outcomes, {0x00, 0x01, 0x02, 0x03})
        self.assertEqual(designed(-1, 5, 1, 0, 0, 0, 0), (-1, 0x00))        # Stitch: no critical failure even on a 1
        self.assertEqual(designed(-20, 5, 5, 0, 0, 1, 0), (-20, 0x02))       # Jinxed: the threshold is raised to 5
        self.assertEqual(designed(-200, 0, 25, 0, 0, 1, 0), (-200, 0x02))    # and capped at 25
        self.assertEqual(designed(-200, 0, 26, 0, 0, 1, 0), (-200, 0x00))


if __name__ == '__main__':
    unittest.main()
