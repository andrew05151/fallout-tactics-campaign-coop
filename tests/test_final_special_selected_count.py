"""Final campaign content preparation: ``campaign_special_selected_count`` on the composed image under qemu-i386.

The page runs as emitted from the stock ``Selected`` test of the per-player unit count (``0x4e1480``) to one of its three continuations: the
stock selected count (``0x4e1494``, single player), the stock ``Alive`` body (``0x4e12ed``, a co-op authored special) or the stock zero exit
(``0x4e1e0e``, every other multiplayer World).  A missing toolchain fails the test (never skipped).
"""
import glob
import struct
import unittest
import zipfile

from tests.layer_base import before, imgemu
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_special_selected_count as X
from tools import mission_preservation as mission
from tools import mission_story_audit as audit
from tools.campaign_session_lifecycle import offset

EXITS = {'single': X.SINGLE, 'alive': X.ALIVE, 'zero': X.ZERO}
DATA = '''
world: .zero 0x900
'''
REGISTERS = (0x11111111, 0x22222222, 0x33333333, 0x44444444, 0x55555555, 0x66666666)      # eax ecx ebx ebp esi edi as set by the case
RECORD = [' mov eax,[regs]', ' mov eax,[regs+4]', ' mov eax,[regs+8]', ' mov eax,[regs+12]', ' mov eax,[regs+16]', ' mov eax,[regs+20]',
          ' mov eax,[regs+24]', ' mov eax,[regs+28]', ' mov eax,offset world']
NAMES = ('eax', 'ecx', 'edx', 'ebx', 'esp', 'ebp', 'esi', 'edi', 'world')


def setup(*, coop=1, context=4, authored=0x5a08, mp=1):
    lines = [f' mov dword ptr [{a:#x}],{v}' for a, v in ((X.COOP, coop), (X.CONTEXT, context), (X.AUTHORED, authored))]
    lines += [f' mov dword ptr [{X.WORLD:#x}],offset world', f' mov byte ptr [world+{X.MULTIPLAYER:#x}],{mp}', ' sub esp,0x80']
    lines += [f' mov {reg},{value:#x}' for reg, value in zip(('eax', 'ecx', 'ebx', 'ebp', 'esi', 'edi'), REGISTERS)]
    lines += [' mov edx,0x77777777', f' jmp {X.SITE:#x}']
    return '\n'.join(lines) + '\n'


def selected_types():
    """Every original special map that holds a ``Selected`` quantity type: {code: count}."""
    found = {}
    for archive in sorted(glob.glob(str(audit.CORE / '*.bos'))):
        with zipfile.ZipFile(archive) as members:
            for name in members.namelist():
                low = name.lower()
                if low.startswith('campaigns/missions/special/mission') and low.endswith('.mis'):
                    count = mission.parse(members.read(name)).payload.count(b'\x08\x00\x00\x00Selected')
                    if count:
                        found[low.rsplit('mission', 1)[1][:-4].upper()] = count
    return found


class SpecialSelectedCount(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = before('campaign_special_selected_count')
        cls.image = X._append(cls.base)

    def run_cases(self, *cases):
        rows = imgemu.run(self.image, list(cases), EXITS, RECORD, data=DATA)
        return [dict(zip(NAMES, r['values']), exit=r['exit'], stack=r['stack']) for r in rows]

    def assertFrame(self, row):
        """The page leaves the function's frame and its callee-saved registers as found."""
        self.assertEqual(row['stack'], 0x80)
        self.assertEqual((row['ebx'], row['ebp'], row['esi'], row['edi']), REGISTERS[2:])

    # -- the image ------------------------------------------------------------------------------------------------------------------------------
    def test_one_page_one_site_and_a_second_application_is_refused(self):
        self.assertEqual(len(self.image) - len(self.base), hotfix.PAGE)
        with self.assertRaises(ValueError):
            X._append(self.image)
        spans = [(offset(self.base, a, n), n) for a, n in X.HOOK_SPANS]
        changed = [i for i in range(0x1000, len(self.base)) if self.base[i] != self.image[i]]
        self.assertTrue(changed)
        self.assertEqual([i for i in changed if not any(a <= i < a + n for a, n in spans)], [])

    def test_the_site_is_the_multiplayer_exit_of_the_stock_selected_count(self):
        X.verify(self.base)
        at = offset(self.base, X.SITE, len(X.OLD))
        self.assertEqual(self.base[at:at + len(X.OLD)], X.OLD)
        # jne 0x4e1e0e: the stock multiplayer answer is the zero exit
        self.assertEqual(X.SITE + 14 + 6 + struct.unpack_from('<i', X.OLD, 16)[0], X.ZERO)

    # -- the count ------------------------------------------------------------------------------------------------------------------------------
    def test_an_authored_special_in_coop_takes_the_stock_alive_count_of_the_zone(self):
        for row in self.run_cases(*(setup(authored=code) for code in (0x5a08, 0x5a01, 0x5a1b, 0x5401))):
            self.assertEqual(row['exit'], 'alive')
            self.assertFrame(row)

    def test_single_player_keeps_the_stock_selected_count_with_its_registers(self):
        for row in self.run_cases(setup(mp=0), setup(mp=0, coop=0, context=0, authored=0)):
            self.assertEqual(row['exit'], 'single')
            self.assertFrame(row)
            self.assertEqual(row['edx'], row['world'])             # mov edx,[World] as the stock test
            self.assertEqual(row['eax'] & 0xff, 0)                # al = [World+0x7c9] = 0

    def test_every_other_multiplayer_world_keeps_the_stock_zero(self):
        rows = self.run_cases(*(setup(**change) for change in (
            dict(coop=0), dict(coop=2), dict(context=0), dict(context=1), dict(context=2), dict(context=3), dict(context=5), dict(authored=0),
            dict(coop=0, context=0, authored=0))))
        for row in rows:
            self.assertEqual(row['exit'], 'zero')
            self.assertFrame(row)

    def test_before_this_layer_a_coop_authored_special_counted_zero(self):
        rows = imgemu.run(self.base, [setup()], EXITS, RECORD, data=DATA)
        self.assertEqual(rows[0]['exit'], 'zero')

    # -- the data -------------------------------------------------------------------------------------------------------------------------------
    def test_z08_attack_zone_two_is_the_only_selected_count_of_the_special_maps(self):
        self.assertEqual(selected_types(), {'Z08': 1})


if __name__ == '__main__':
    unittest.main()
