"""V1.1 ``campaign_sentry_start``: in co-op the first sentry think time comes from the object's handle (whole image, qemu).

The case enters the patched store with what the stock code has there (ESI the object, ST0 the World time plus the drawn offset) and
reads what was stored, the FPU stack, the registers and the flags.

run (from the repository root):  python3 -m unittest tests.test_v1_sentry_start
"""
import struct
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_sentry_start as layer
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_sentry_start')
EXITS = {'next': layer.NEXT}
DATA = 'world: .zero 0x800\nobj: .zero 0x300\nsentinel: .float 42.0\ndrawn: .float 0\ntmp: .long 0\n'
REGISTERS = dict(eax=0x11111111, ecx=0x22222222, edx=0x33333333, ebx=0x44444444, ebp=0x55555555, edi=0x66666666)
FLAGS = 0x8d5                                       # CF PF AF ZF SF OF
TIME = 120.25


def bits(value):
    return struct.unpack('<I', struct.pack('<f', value))[0]


def number(word):
    return struct.unpack('<f', struct.pack('<I', word))[0]


def case(*, coop=1, world=True, mp=1, handle=0x051b0007, drawn=TIME + 0.25, flags=FLAGS):
    sets = ''.join(f' mov {name},{value:#x}\n' for name, value in REGISTERS.items())
    return f''' mov dword ptr [{layer.COOP:#x}],{coop}
 mov dword ptr [{layer.WORLD:#x}],{'offset world' if world else 0}
 mov byte ptr [world+0x7c9],{mp}
 mov dword ptr [world+{layer.TIME:#x}],{bits(TIME):#x}
 mov dword ptr [obj+{layer.ID:#x}],{handle:#x}
 mov dword ptr [obj+{layer.THINK:#x}],0
 mov dword ptr [{layer.STATE:#x}],0
 mov dword ptr [{layer.STATE + 4:#x}],0
 mov dword ptr [drawn],{bits(drawn):#x}
 fninit
 fld dword ptr [sentinel]
 fld dword ptr [drawn]
 mov esi,offset obj
{sets} push {flags:#x}
 popfd
 jmp {layer.SITE:#x}
'''


# in order: the stored time, the value left on the FPU stack, the stack's top afterwards, the counters, the registers, the flags
RECORD = (f' mov eax,[obj+{layer.THINK:#x}]', ' fstp dword ptr [tmp]\n mov eax,[tmp]', ' xor eax,eax\n fnstsw ax\n and eax,0x3800',
          f' mov eax,[{layer.STATE:#x}]', f' mov eax,[{layer.STATE + 4:#x}]', ' mov eax,[regs]', ' mov eax,[regs+4]', ' mov eax,[regs+8]',
          ' mov eax,[regs+12]', ' mov eax,[regs+20]', ' mov eax,[regs+28]', ' mov eax,[regs+24]\n sub eax,offset obj',
          ' mov eax,[kept_flags]\n and eax,0x8d5')
NAMES = ('think', 'below', 'top', 'fixed', 'left', 'eax', 'ecx', 'edx', 'ebx', 'ebp', 'edi', 'esi', 'flags')


def run(cases, image=AFTER):
    rows = imgemu.run(image, cases, EXITS, RECORD, data=DATA)
    for row in rows:
        row.update(zip(NAMES, row['values']))
    return rows


class Structure(unittest.TestCase):
    def test_changes_only_the_store_and_appends_one_page(self):
        spans = {offset(BEFORE, site, size) + k for site, size in layer.HOOK_SPANS for k in range(size)}
        changed = {i for i in range(0x1000, len(BEFORE)) if AFTER[i] != BEFORE[i]}
        self.assertTrue(changed <= spans, sorted(changed - spans)[:8])
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)
        with self.assertRaises(ValueError):
            layer.verify(AFTER)


class SentryStart(unittest.TestCase):
    def assert_kept(self, row):
        self.assertEqual((row['exit'], row['top'], number(row['below'])), ('next', 0, 42.0), 'one value popped, as the stock store')
        self.assertEqual([row[name] for name in REGISTERS], list(REGISTERS.values()))
        self.assertEqual((row['esi'], row['flags']), (0, FLAGS))

    def test_in_coop_both_games_store_the_same_time_whatever_they_drew(self):
        host, guest, recruit = run([case(drawn=TIME + 0.5), case(drawn=TIME + 0.7131), case(handle=0x04420003, drawn=TIME + 0.5)])
        for row in (host, guest, recruit):
            self.assert_kept(row)
            self.assertEqual((row['fixed'], row['left']), (1, 0))
        self.assertEqual(host['think'], guest['think'])
        self.assertAlmostEqual(number(host['think']) - TIME, layer.fraction(0x051b0007), delta=2e-5)
        self.assertAlmostEqual(number(recruit['think']) - TIME, layer.fraction(0x04420003), delta=2e-5)
        self.assertNotEqual(host['think'], recruit['think'])
        cleared = run([case(drawn=TIME + 0.5, flags=0x2)])[0]
        self.assertEqual((cleared['flags'], cleared['think']), (0, host['think']))

    def test_the_first_soldier_of_a_load_is_covered_before_the_multiplayer_byte_is_set(self):
        early, late = run([case(mp=0, drawn=TIME + 0.5), case(mp=1, drawn=TIME + 0.7131)])
        self.assert_kept(early)
        self.assertEqual((early['fixed'], early['left'], early['think']), (1, 0, late['think']))

    def test_the_offset_keeps_the_draws_range_and_is_spread(self):
        handles = [(index << 16) | generation for index in range(1, 2001) for generation in (1, 7)]
        values = [layer.fraction(handle) for handle in handles]
        self.assertTrue(all(0 <= value <= 1.0001 for value in values))
        tenths = [sum(1 for value in values if n / 10 <= value < (n + 1) / 10) for n in range(10)]
        self.assertTrue(all(300 < count < 500 for count in tenths), tenths)
        sample = handles[::137]
        rows = run([case(handle=handle) for handle in sample])
        for handle, row in zip(sample, rows):
            self.assertAlmostEqual(number(row['think']) - TIME, layer.fraction(handle), delta=2e-5)

    def test_outside_coop_the_drawn_value_is_stored_as_before(self):
        kinds = dict(single=dict(coop=0, mp=0), original_multiplayer=dict(coop=0), no_world=dict(world=False),
                     no_handle=dict(handle=0), two=dict(coop=2))
        rows = run([case(**kind) for kind in kinds.values()])
        stock = run([case(**kind) for kind in kinds.values()], BEFORE)
        for name, row, before in zip(kinds, rows, stock):
            with self.subTest(name):
                self.assert_kept(row)
                self.assertEqual(row['think'], bits(TIME + 0.25))
                self.assertEqual((row['think'], row['top'], row['flags'], row['eax'], row['ecx']),
                                 (before['think'], before['top'], before['flags'], before['eax'], before['ecx']))
                self.assertEqual(row['fixed'], 0)


if __name__ == '__main__':
    unittest.main()
