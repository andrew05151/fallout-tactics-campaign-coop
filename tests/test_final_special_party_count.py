"""Final campaign content preparation: ``campaign_special_party_count`` on the composed image under qemu-i386.

The page runs as emitted from the stock evaluator's loop exit (``0x6910de``) to its next instruction (``0x6910e4``, the harness exit), with the
evaluator's frame (player-record list, zone, sum in EBP) prepared by the case.  The stock per-player count ``0x4e0e20`` is replaced by a stub that
records its record, arguments and stack and returns a fixed count.  A missing toolchain fails the test (never skipped).
"""
import struct
import unittest

from tests.layer_base import before, imgemu
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_special_party_count as X
from tools.campaign_session_lifecycle import offset

EXITS = {'resume': X.RESUME}
SLOT = imgemu.HARNESS_DATA + 4 * len(EXITS) + 32            # free word in the harness exit table's zero tail
GUEST_COUNT, SUM = 7, 5
DATA = f'''
world: .zero 0x900
players: .zero {(X.GUEST + 2) * X.STRIDE}
condition: .zero 64
calls: .long 0
seen: .zero 16
listed: .zero 256
'''
HELPERS = f'''
count_stub:
 inc dword ptr [calls]
 mov [seen],ecx
 mov eax,[esp+4]
 mov [seen+4],eax
 mov eax,[esp+8]
 mov [seen+8],eax
 mov [seen+12],esp
 mov eax,{GUEST_COUNT}
 ret 8
'''


def record(n):
    return f'players+{n * X.STRIDE:#x}'


def setup(listed=(1,), *, coop=1, context=4, authored=0x5a01, mp=1, world=True, players=True, records=X.GUEST + 1, begin=True):
    lines = [f' mov dword ptr [{a:#x}],{v}' for a, v in ((X.COOP, coop), (X.CONTEXT, context), (X.AUTHORED, authored))]
    lines += [f' mov dword ptr [{SLOT:#x}],offset count_stub', ' mov dword ptr [calls],0', ' mov dword ptr [seen],0',
              f' mov dword ptr [{X.WORLD:#x}],{"offset world" if world else 0}', f' mov byte ptr [world+{X.MULTIPLAYER:#x}],{mp}',
              f' mov dword ptr [world+{X.PLAYERS:#x}],{"offset players" if players else 0}',
              f' mov dword ptr [world+{X.PLAYERS_END:#x}],offset players+{records * X.STRIDE:#x}']
    lines += [f' mov dword ptr [listed+{4 * i}],offset {record(n)}' for i, n in enumerate(listed)]
    lines += [' sub esp,0x40', f' mov dword ptr [esp+{X.LIST:#x}],{"offset listed" if begin else 0}',
              f' mov dword ptr [esp+{X.LIST_END:#x}],offset listed+{4 * len(listed)}',
              f' mov ebp,{SUM}', ' mov edi,offset condition', ' mov eax,0x11111111', ' mov ecx,0x22222222', ' mov ebx,0x33333333',
              ' mov esi,0x44444444', ' mov edx,0x55555555', f' jmp {X.SITE:#x}']
    return '\n'.join(lines) + '\n'


RECORD = [' mov eax,[regs+20]', ' mov eax,[calls]', ' mov eax,[seen]', ' mov eax,[seen+4]', ' mov eax,[seen+8]', ' mov eax,[seen+12]',
          ' mov eax,[regs]', ' mov eax,[regs+4]', ' mov eax,[regs+8]', ' mov eax,[regs+12]', ' mov eax,[regs+16]', ' mov eax,[regs+24]',
          ' mov eax,[regs+28]', ' mov eax,[0x82ea44]', ' mov eax,offset players', ' mov eax,offset condition']
NAMES = ('sum', 'calls', 'record', 'type', 'zone', 'stub_esp', 'eax', 'ecx', 'edx', 'ebx', 'esp', 'esi', 'edi', 'expected_edx', 'players',
         'condition')


class SpecialPartyCount(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = before('campaign_special_party_count')
        cls.image = X._append(cls.base)
        cls.patches = [(X.COUNT, b'\xff\x25' + struct.pack('<I', SLOT))]

    def run_cases(self, *cases):
        rows = imgemu.run(self.image, list(cases), EXITS, RECORD, data=DATA, helpers=HELPERS, patches=self.patches)
        return [dict(zip(NAMES, r['values']), exit=r['exit'], stack=r['stack']) for r in rows]

    def assertKept(self, row):
        """Every register as found except the sum, EDX holds the displaced load, and the stack is the evaluator's."""
        self.assertEqual(row['exit'], 'resume')
        self.assertEqual((row['eax'], row['ecx'], row['ebx'], row['esi'], row['edi']),
                         (0x11111111, 0x22222222, 0x33333333, 0x44444444, row['condition']))
        self.assertEqual(row['edx'], row['expected_edx'])
        self.assertEqual(row['stack'], 0x40)

    # -- the image ------------------------------------------------------------------------------------------------------------------------------
    def test_one_page_one_site_and_a_second_application_is_refused(self):
        self.assertEqual(len(self.image) - len(self.base), hotfix.PAGE)
        with self.assertRaises(ValueError):
            X._append(self.image)
        spans = [(offset(self.base, a, n), n) for a, n in X.HOOK_SPANS]
        changed = [i for i in range(0x1000, len(self.base)) if self.base[i] != self.image[i]]
        self.assertTrue(changed)
        self.assertEqual([i for i in changed if not any(a <= i < a + n for a, n in spans)], [])

    def test_the_site_is_the_stock_evaluator_of_quantity_player(self):
        """Vtable 0x82c02c (ConditionQuantityCheckPlayer) slot 8 is the evaluator whose loop exit the layer patches."""
        at = offset(self.base, 0x82c02c + 8 * 4, 4)
        self.assertEqual(struct.unpack_from('<I', self.base, at)[0], 0x691060)
        X.verify(self.base)

    # -- the count ------------------------------------------------------------------------------------------------------------------------------
    def test_player_one_in_an_authored_special_adds_the_guests_count_once(self):
        host, host_later = self.run_cases(setup((1,)), setup((2, 1, 3)))
        for row in (host, host_later):
            self.assertKept(row)
            self.assertEqual((row['sum'], row['calls']), (SUM + GUEST_COUNT, 1))
            self.assertEqual(row['record'], row['players'] + X.GUEST * X.STRIDE)
            self.assertEqual(row['type'], row['condition'] + X.TYPE)
            # the zone is the evaluator's local at [esp+0x24]; the stub saw its own return address at [esp]
            self.assertEqual(row['zone'], row['esp'] + X.ZONE)
            self.assertEqual(row['stub_esp'], row['esp'] - X.FRAME - 12)

    def test_a_list_without_player_one_or_with_the_guest_already_is_stock(self):
        rows = self.run_cases(setup(()), setup((2,)), setup((3, 4)), setup((1, X.GUEST)), setup((X.GUEST, 1)), setup(tuple(range(X.GUEST + 1))),
                              setup((1,), begin=False))
        for row in rows:
            self.assertKept(row)
            self.assertEqual((row['sum'], row['calls']), (SUM, 0))

    def test_outside_an_authored_special_in_coop_it_is_stock(self):
        rows = self.run_cases(*(setup((1,), **change) for change in (
            dict(coop=0), dict(coop=2), dict(context=3), dict(context=1), dict(context=0), dict(authored=0), dict(mp=0), dict(world=False),
            dict(players=False), dict(records=X.GUEST))))
        for row in rows:
            self.assertKept(row)
            self.assertEqual((row['sum'], row['calls']), (SUM, 0))

    def test_any_authored_selector_counts_the_party(self):
        rows = self.run_cases(*(setup((1,), authored=code) for code in (0x5a01, 0x5a09, 0x5a1b, 0x5401)))
        for row in rows:
            self.assertKept(row)
            self.assertEqual((row['sum'], row['calls']), (SUM + GUEST_COUNT, 1))


if __name__ == '__main__':
    unittest.main()
