"""Alpha 5 Checkpoint 3 (SE) tail layer ``campaign_special_admit``: the native recognizer of the authored special encounters admits
exactly the listed originals, in both spellings (mission path and cache path), run as shipped bytes under qemu-i386 on the composed
product image; Z13 (no such original) and every unknown or malformed name stay refused."""
import struct
import unittest

from tests.layer_base import before, imgemu, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_authored_alpha31 as authored
from tools import campaign_checkpoint as checkpoint
from tools import campaign_special_admit as T
from tools.campaign_session_lifecycle import offset

NAME = 'campaign_special_admit'
READABLE = 0x15a286e
MISSION = 'campaigns/missions/special/'
CACHE = 'user/$$current$$/'
ALL_DEFERRED = {13, 18, 19, 22, 23, 24}
RETURN_TRUE = bytes.fromhex('b801000000c3')            # mov eax,1 ; ret  (the bounded-readable helper, modelled)


def wide(text):
    return text.encode('utf-16-le') + b'\0\0'


def recognize(image, entry, paths):
    """EAX of ``authored_mission`` / ``authored_cache`` (0 = refused, else the packed map number) for each path."""
    data, cases = '', []
    for n, path in enumerate(paths):
        data += f' .align 4\ns{n}: .long {len(path)}\n .byte ' + ','.join(map(str, wide(path))) + '\n'
        cases.append(f' mov esi,offset s{n}+4\n call {entry:#x}\n mov [res],eax\n')
    rows = imgemu.run(image, cases, {}, ('mov eax,[res]',), data=data + 'res: .long 0\n',
                      patches=[(READABLE, RETURN_TRUE)])
    return [row['values'][0] for row in rows]


def mission_path(code):
    return f'{MISSION}{checkpoint.special_cache_name(code)[:-4]}.mis'


def cache_path(code):
    return f'{CACHE}{checkpoint.special_cache_name(code)}'


def packed(code):
    return ord(code[0]) << 8 | int(code[1:])


class Structure(unittest.TestCase):
    def test_changes_only_the_immediates_of_the_admitted_pairs_and_appends_no_page(self):
        old, new = before(NAME), through(NAME)
        self.assertEqual(len(new), len(old))
        spans = {offset(old, address, 1) for address, _ in T.plan(old)}
        self.assertEqual(len(spans), len(T.ADMITTED))
        self.assertEqual({i for i in range(0x1000, len(old)) if new[i] != old[i]}, spans)
        for address, data in T.plan(old):
            self.assertEqual(new[offset(old, address, 1)], 0xff)
            self.assertEqual(data, b'\xff')

    def test_is_registered_last_and_covered_by_the_frozen_spans(self):
        self.assertIn(T, product.LAYERS)
        self.assertTrue(set(T.HOOK_SPANS) <= set(product.hook_spans()))

    def test_only_the_natively_verified_codes_are_admitted(self):
        # Z19, Z23, Z24 were entered, played to the exit and left on both games; Z22 faulted on both games while loading the adapted World
        # (two runs) and Z18 needs its team eight moved: both stay refused until that is solved and observed.
        self.assertEqual(T.ADMITTED, (19, 23, 24))
        self.assertEqual(set(T.REFUSED_CHAIN) - set(T.ADMITTED), {13, 18, 22})

    def test_never_admits_z13_and_only_refused_maps(self):
        self.assertNotIn(13, T.ADMITTED)
        self.assertTrue(set(T.ADMITTED) <= ALL_DEFERRED - {13})
        self.assertEqual(set(T.REFUSED_CHAIN), ALL_DEFERRED)

    def test_the_literal_addresses_match_the_assembled_page(self):
        machine, labels = authored.build(T.PAGE)
        capture = labels['capture']
        self.assertEqual(capture['map_selection'], T.PAGE)
        self.assertEqual(capture['authored_z'], T.RANGE_CHECK)
        self.assertEqual(capture['authored_suffix'], T.SUFFIX)
        self.assertEqual(capture['authored_bad'], T.BAD)
        for number, address in T.REFUSED_CHAIN.items():
            at = address - T.PAGE
            self.assertEqual(machine[at:at + 4], bytes((0x83, 0xf8, number, 0x74)))
            self.assertEqual(address + 5 + machine[at + 4], T.BAD)
        self.assertEqual(machine[T.RANGE_CHECK - T.PAGE:][:5], T.RANGE_BYTES)
        self.assertEqual(machine[T.SUFFIX - T.PAGE:][:5], T.SUFFIX_BYTES)
        self.assertEqual(machine[T.BAD - T.PAGE:][:2], T.BAD_BYTES)
        # the pairs are contiguous in the emitted order 13, 18, 19, 22, 23, 24
        self.assertEqual(sorted(T.REFUSED_CHAIN.values()), list(T.REFUSED_CHAIN.values()))
        self.assertEqual(T.REFUSED_CHAIN[24] + 5, T.SUFFIX)

    def test_a_second_application_is_refused(self):
        with self.assertRaises(ValueError):
            T._append(through(NAME))

    def test_the_accepted_context_is_checked(self):
        old = before(NAME)
        probes = [(T.RANGE_CHECK, 0), (T.SUFFIX, 0), (T.BAD, 0)]
        probes += [(address + k, k) for address in T.REFUSED_CHAIN.values() for k in (0, 2, 3, 4)]
        for address, _ in probes:
            changed = bytearray(old)
            changed[offset(old, address, 1)] ^= 0x01
            with self.subTest(address=address), self.assertRaises(ValueError):
                T.verify(bytes(changed))

    def test_a_modified_selection_is_refused(self):
        original = T.ADMITTED
        try:
            for bad in ((13,), (18, 18), (19, 18), (17,), (28,)):
                T.ADMITTED = bad
                with self.subTest(admitted=bad), self.assertRaises(ValueError):
                    T.plan(before(NAME))
        finally:
            T.ADMITTED = original


class Recognizer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.codes = sorted(checkpoint.SPECIAL_LOCATION_NAMES)
        cls.after = through(NAME)
        cls.page = {entry: address for entry, address in ((('mission', 0x1633442)), ('cache', 0x1633455))}

    def expected(self, code, admitted):
        number = int(code[1:])
        return packed(code) if code[0] == 'T' or number not in ALL_DEFERRED or number in admitted else 0

    def test_every_original_special_in_both_spellings_on_the_shipped_image(self):
        self.assertEqual(len(self.codes), 30)
        for entry, make in (('mission', mission_path), ('cache', cache_path)):
            got = recognize(self.after, self.page[entry], [make(code) for code in self.codes])
            for code, value in zip(self.codes, got):
                with self.subTest(entry=entry, code=code):
                    self.assertEqual(value, self.expected(code, T.ADMITTED))

    def test_the_predecessor_image_refuses_all_five_and_admits_the_rest(self):
        got = recognize(before(NAME), self.page['mission'], [mission_path(code) for code in self.codes])
        for code, value in zip(self.codes, got):
            with self.subTest(code=code):
                self.assertEqual(value, self.expected(code, ()))

    def test_unknown_or_malformed_names_are_still_refused(self):
        paths = [f'{MISSION}MissionT05.mis', f'{MISSION}missionZ13.mis', f'{MISSION}missionZ28.mis', f'{MISSION}missionZ00.mis',
                 f'{MISSION}MissionQ01.mis', f'{MISSION}missionZ01.mix', f'{MISSION}missionZ1.mis', f'{MISSION}missionZ30.mis',
                 f'{MISSION}missionZ99.mis', f'{MISSION}missionZ180.mis']
        self.assertEqual(recognize(self.after, self.page['mission'], paths), [0] * len(paths))
        self.assertEqual(recognize(self.after, self.page['cache'], [f'{CACHE}missionZ13.sav', f'{CACHE}missionZ1.sav']), [0, 0])


if __name__ == '__main__':
    unittest.main()
