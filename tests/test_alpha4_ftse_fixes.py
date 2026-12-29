"""Alpha 04 Track A Milestone 3 tail layer ``campaign_ftse_fixes``: the selected FTSE combat and perk corrections, checked as exact
in-place edits and, for the arithmetic ones, run as shipped bytes under qemu-i386 on the composed product image."""
import struct
import unittest

from tests.layer_base import before, imgemu, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_ftse_fixes as T
from tools.campaign_session_lifecycle import offset

NAME = 'campaign_ftse_fixes'


def bytes_at(image, address, size):
    at = offset(image, address, size)
    return image[at:at + size]


class Structure(unittest.TestCase):
    def test_changes_exactly_the_listed_bytes_and_appends_no_page(self):
        old, new = before(NAME), through(NAME)
        self.assertEqual(len(new), len(old))
        covered = set()
        for address, was, now in T.EDITS:
            at = offset(old, address, len(was))
            covered |= set(range(at, at + len(was)))
            self.assertEqual(old[at:at + len(was)], was)
            self.assertEqual(new[at:at + len(now)], now)
        self.assertEqual({i for i in range(0x1000, len(old)) if new[i] != old[i]} - covered, set())

    def test_is_registered_and_covered_by_the_frozen_spans(self):
        self.assertIn(T, product.LAYERS)
        self.assertTrue(set(T.HOOK_SPANS) <= set(product.hook_spans()))

    def test_does_not_overlap_any_other_layers_spans(self):
        mine = {(address + k) for address, size in T.HOOK_SPANS for k in range(size)}
        for layer in product.LAYERS[:product.LAYERS.index(T)]:
            for address, size in layer.HOOK_SPANS if hasattr(layer, 'HOOK_SPANS') else ():
                with self.subTest(layer=layer.__name__, address=address):
                    self.assertFalse(mine & {address + k for k in range(size)})

    def test_a_second_application_and_any_changed_stock_byte_are_refused(self):
        with self.assertRaises(ValueError):
            T._append(through(NAME))
        old = before(NAME)
        for address, was, _ in T.EDITS:
            changed = bytearray(old)
            changed[offset(old, address, 1)] ^= 0xff
            with self.subTest(address=address), self.assertRaises(ValueError):
                T.verify(bytes(changed))

    def test_the_taken_and_skipped_fixes(self):
        names = [name for name, _ in T.FIXES]
        self.assertEqual(names, ['sniper', 'crittables', 'bonushth', 'radres', 'poisonres', 'critinjury', 'teamplayer', 'nightperson'])
        sites = {address for address, _, _ in T.EDITS}
        for skipped in (0x6ae3f4, 0x4f6857, 0x56f1f3):                    # enccolor, tagname, night early exit
            self.assertNotIn(skipped, sites)
        self.assertIn(0x571f9e, sites)                                  # the property rename (taken: see test_the_perk_flag_has_its_own_name)


class Jumps(unittest.TestCase):
    """Every relative jump and call the fixes add lands on the instruction the derivation names."""
    def test_the_caves_are_entered_and_left_at_the_right_places(self):
        new = through(NAME)

        def target(address, length=5):
            data = bytes_at(new, address, length)
            return address + length + struct.unpack('<i', data[1:5])[0]
        self.assertEqual(target(0x57ce4c), 0x57d101)                       # team scan: into its cave
        self.assertEqual(target(0x57d10b), 0x57ce51)                       # and back to the replaced compare's successor
        self.assertEqual(target(0x57ced8), 0x57d931)
        self.assertEqual(target(0x57d93b), 0x57cede)
        self.assertEqual(bytes_at(new, 0x57cedd, 5), bytes.fromhex('90747b9090'))
        self.assertEqual(0x57cee0 + 0x7b, 0x57cf5b)                        # the moved "no ally" branch
        self.assertEqual(0x57cf59 + 2 + 0x7f, 0x57cfda)                    # the two perks stay exclusive
        self.assertEqual(0x57cf63 + 0x77, 0x57cfda)
        self.assertEqual(target(0x57cbab), 0x57ddc1)                       # night person: into its cave
        self.assertEqual(target(0x57ddc7), 0x56f040)                       # the stock condition routine
        self.assertEqual(0x57ddcd + 2 + 0x34, 0x57de03)
        self.assertEqual(target(0x57de03), 0x57cbb0)                       # and back after the replaced pushes

    def test_the_caves_were_padding(self):
        old = before(NAME)
        for address, size in ((0x57d101, 15), (0x57d931, 15), (0x57ddc1, 14), (0x57de03, 5), (0x569146, 10)):
            self.assertEqual(bytes_at(old, address, size), b'\x90' * size)

    def test_the_perk_flag_has_its_own_name(self):
        """The actor's perk-flag registration (``push "Team"`` at 0x571f9d) now names a new string; the other users of ``"Team"`` keep it."""
        old, new = before(NAME), through(NAME)
        self.assertEqual(bytes_at(old, 0x571f9d, 5), bytes.fromhex('6828008a00'))             # push 0x8a0028 = "Team"
        self.assertEqual(bytes_at(new, 0x571f9d, 5), bytes.fromhex('6846915600'))             # push 0x569146
        self.assertEqual(bytes_at(new, 0x569146, 10), b'TeamBonus\0')
        self.assertEqual(bytes_at(new, 0x569145, 1), b'\xc3')                                  # the string follows a ret: never executed
        self.assertEqual(bytes_at(old, 0x8a0028, 5), b'Team\0')
        self.assertEqual(bytes_at(new, 0x8a0028, 5), b'Team\0')                                # the literal itself is untouched
        self.assertEqual(bytes_at(new, 0x56913b, 5), bytes.fromhex('6828008a00'))             # the actor's own Team property still reads it
        self.assertEqual(bytes_at(new, 0x569150, 1), bytes.fromhex('68'))                      # the next function starts right after the string


class Constants(unittest.TestCase):
    def test_single_byte_fixes_edit_the_intended_operand(self):
        old, new = before(NAME), through(NAME)
        self.assertEqual(bytes_at(old, 0x8a6c4c, 5), b'Luck\0')
        self.assertEqual(bytes_at(new, 0x8a6c4c, 5), b'luck\0')
        self.assertEqual(bytes_at(old, 0x61c711, 3), bytes.fromhex('83c609'))
        self.assertEqual(bytes_at(new, 0x61c711, 3), bytes.fromhex('83c601'))
        self.assertEqual(bytes_at(old, 0x61300d, 6), bytes.fromhex('db8051010000'))
        self.assertEqual(bytes_at(new, 0x61300d, 6), bytes.fromhex('db8055010000'))

    def test_the_float_constants_the_resistance_fix_reads(self):
        new = through(NAME)
        self.assertEqual(bytes_at(new, 0x7fd594, 4), bytes(4))
        self.assertEqual(bytes_at(new, 0x800730, 4), struct.pack('<f', 0.01))


def floats(rows):
    return [struct.unpack('<f', struct.pack('<I', row['values'][0]))[0] for row in rows]


class Resistance(unittest.TestCase):
    DAMAGE = 200.0
    RESISTANCES = (0, 1, 25, 50, 99, 100, 101, 250)

    @classmethod
    def run_site(cls, image, site, resistance_offset, damage_offset):
        cases = []
        for resistance in cls.RESISTANCES:
            cases.append(f' mov dword ptr [obj+{resistance_offset}],{resistance}\n mov esi,offset obj\n'
                         f' sub esp,0x100\n mov dword ptr [esp+{damage_offset}],{struct.unpack("<I", struct.pack("<f", cls.DAMAGE))[0]:#x}\n'
                         f' mov dword ptr [esp+0xc],0x12345678\n jmp {site:#x}\n')
        record = (' mov eax,[kept_esp]\n mov eax,[eax+0xc]',)
        return imgemu.run(image, cases, {'after': site + 43}, record, data='obj: .zero 0x1000\n')

    def check(self, site, resistance_offset, damage_offset):
        rows = self.run_site(through(NAME), site, resistance_offset, damage_offset)
        for resistance, row, value in zip(self.RESISTANCES, rows, floats(rows)):
            with self.subTest(resistance=resistance):
                self.assertEqual(row['exit'], 'after')
                expected = 0.0 if resistance >= 100 else self.DAMAGE * (1 - resistance / 100)
                self.assertAlmostEqual(value, expected, places=3)

    def test_radiation_resistance_scales_the_damage(self):
        self.check(0x57b544, 0xcb2, 0x68)

    def test_poison_resistance_scales_the_damage(self):
        self.check(0x57bd5b, 0xcb6, 0x44)

    def test_the_stock_bytes_reduced_nothing_below_100(self):
        rows = self.run_site(before(NAME), 0x57b544, 0xcb2, 0x68)
        for resistance, value in zip(self.RESISTANCES, floats(rows)):
            with self.subTest(resistance=resistance):
                self.assertAlmostEqual(value, self.DAMAGE * (1 - resistance // 100), places=3)   # integer percent: 0 below 100

    def test_the_stack_is_balanced(self):
        for resistance, row in zip(self.RESISTANCES, self.run_site(through(NAME), 0x57b544, 0xcb2, 0x68)):
            self.assertEqual(row['stack'], 0x100, resistance)


class InjuryLocation(unittest.TestCase):
    VALUES = tuple(range(0, 40)) + (0x7ffe, 0x7fff, 0x8000, 0xffff, 0x12345678, 0xfffffff8)

    @classmethod
    def run_site(cls, image):
        cases = [f' mov ecx,{value:#x}\n jmp 0x61cb84\n' for value in cls.VALUES]
        return imgemu.run(image, cases, {'after': 0x61cb97}, (' mov eax,[regs+4]',))

    def test_every_location_one_to_eight_is_reachable_and_uniform(self):
        rows = self.run_site(through(NAME))
        seen = []
        for value, row in zip(self.VALUES, rows):
            with self.subTest(value=value):
                self.assertEqual(row['exit'], 'after')
                self.assertEqual(row['values'][0], ((value & 0x7fff) & 7) + 1)
                seen.append(row['values'][0])
        self.assertEqual(set(range(1, 9)), set(seen))

    def test_the_stock_bytes_never_gave_eight_and_gave_zero(self):
        results = {row['values'][0] for row in self.run_site(before(NAME))}
        self.assertIn(0, results)
        self.assertNotIn(8, results)


if __name__ == '__main__':
    unittest.main()
