"""Release V1: the partner's soldiers count for the squad perks, Vat Skin reaches enemies (``tools/campaign_squad_perks.py``)."""
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_squad_perks as layer
from tools.campaign_session_lifecycle import offset

EXITS = {'same': layer.SAME, 'vat': layer.VAT_SKIN, 'next': layer.NEXT, 'own': layer.TRAP_OWN, 'foreign': layer.TRAP_FOREIGN}
DATA = '''
world: .zero 0x800
actor: .zero 0x200
other: .zero 0x200
trap: .zero 0x200
vt: .zero 0x600
'''


def setup(coop, multiplayer, stats=layer.ACTOR_STATS):
    return f''' mov dword ptr [{layer.COOP:#x}],{coop}
 mov dword ptr [{layer.WORLD:#x}],offset world
 mov byte ptr [world+{layer.MULTIPLAYER:#x}],{multiplayer}
 mov dword ptr [vt+0x57c],{stats:#x}
 mov dword ptr [other],offset vt
'''


def scan(mine, theirs, coop, multiplayer, stats=layer.ACTOR_STATS):
    return setup(coop, multiplayer, stats) + f''' mov dword ptr [actor+0x163],{mine}
 mov dword ptr [other+0x163],{theirs}
 mov esi,offset actor
 mov ecx,offset other
 mov edx,{theirs}
 mov eax,0x11
 mov ebx,0x22
 mov ebp,0x33
 mov edi,0x44
 jmp {layer.SITE:#x}
'''


def trap(soldier, owner, coop):
    return setup(coop, 1) + f''' mov dword ptr [trap+0x163],{owner}
 mov eax,offset trap
 mov ecx,{soldier}
 jmp {layer.TRAP:#x}
'''


# (mine, theirs, co-op word, World multiplayer flag) -> where the loop goes
SCAN = (
    ((1, 1, 1, 1), 'same'), ((38, 38, 1, 1), 'same'), ((1, 38, 1, 1), 'same'), ((38, 1, 1, 1), 'same'),     # co-op: one squad
    ((1, 2, 1, 1), 'vat'), ((2, 1, 1, 1), 'vat'), ((38, 3, 1, 1), 'vat'), ((3, 4, 1, 1), 'vat'),             # co-op: enemies, Vat Skin
    ((1, 38, 0, 0), 'vat'), ((1, 2, 0, 0), 'vat'), ((5, 5, 0, 0), 'same'),                                   # single player
    ((1, 38, 0, 1), 'next'), ((1, 2, 0, 1), 'next'), ((1, 1, 0, 1), 'same'),                                 # competitive multiplayer: stock
)
TRAPS = (((1, 1, 1), 'own'), ((1, 38, 1), 'own'), ((38, 1, 1), 'own'), ((1, 2, 1), 'foreign'), ((2, 38, 1), 'foreign'),
         ((1, 38, 0), 'foreign'), ((2, 2, 0), 'own'))


class SquadPerks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = release_v1_images('campaign_squad_perks')

    def test_the_two_sites_were_stock_and_a_second_application_is_refused(self):
        for site, old in ((layer.SITE, layer.OLD), (layer.TRAP, layer.TRAP_OLD)):
            at = offset(self.before, site, len(old))
            self.assertEqual(self.before[at:at + len(old)], old)
            self.assertEqual(self.after[offset(self.after, site, 1)], 0xe9)
        with self.assertRaises(ValueError):
            layer._append(self.after)

    def test_which_units_count_in_the_scan(self):
        rows = imgemu.run(self.after, [scan(*args) for args, _ in SCAN], EXITS,
                          record=[' mov eax,[regs]', ' mov eax,[regs+12]', ' mov eax,[regs+20]', ' mov eax,[regs+28]'], data=DATA)
        for (args, expected), row in zip(SCAN, rows):
            with self.subTest(mine=args[0], theirs=args[1], coop=args[2], multiplayer=args[3]):
                self.assertEqual(row['exit'], expected)
                self.assertEqual(row['values'], [0x11, 0x22, 0x33, 0x44])     # EAX, EBX, EBP, EDI live at every target

    def test_a_vehicle_of_another_controller_is_not_asked_for_vat_skin(self):
        rows = imgemu.run(self.after, [scan(1, 2, 1, 1, stats=0x58f960), scan(1, 38, 1, 1, stats=0x58f960)], EXITS, data=DATA)
        self.assertEqual([r['exit'] for r in rows], ['next', 'same'])       # the partner's counts as one's own, as before for one's own

    def test_the_partners_trap_counts_as_own_in_coop_only(self):
        rows = imgemu.run(self.after, [trap(*args) for args, _ in TRAPS], EXITS, data=DATA)
        self.assertEqual([r['exit'] for r in rows], [expected for _, expected in TRAPS])


if __name__ == '__main__':
    unittest.main()
