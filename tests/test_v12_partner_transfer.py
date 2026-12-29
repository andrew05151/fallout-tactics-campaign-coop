"""V1.2 ``campaign_partner_transfer``: in co-op Host and Guest count as one owner for Steal; everybody else keeps the roll (whole image, qemu)."""
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_partner_transfer as layer
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_partner_transfer')
GIVEN = dict(eax=0x1111aaaa, ebx=0xfffffff0, edx=0x2222bbbb, esi=0x44444444)


def run(actor, target, *, coop=1):
    """Enter at the stock owner comparison with the two owners given; every other register is known."""
    case = (f' mov dword ptr [{layer.COOP:#x}],{coop}\n mov dword ptr [actor+{layer.OWNER}],{actor}\n mov dword ptr [target+{layer.OWNER}],{target}\n'
            ' mov [entry_esp],esp\n' + ''.join(f' mov {name},{value}\n' for name, value in GIVEN.items())
            + f' mov ebp,offset actor\n mov ecx,offset target\n mov edi,0x66666666\n push {layer.SITE - 12:#x}\n ret\n')
    record = tuple(f' mov eax,[regs+{4 * k}]' for k in range(8)) + (' mov eax,[entry_esp]',)
    results = {}
    for name, image in (('before', BEFORE), ('after', AFTER)):
        (row,) = imgemu.run(image, [case], {'success': layer.SUCCESS, 'rolled': layer.ROLLED}, record,
                            data='entry_esp: .long 0\nactor: .space 0x200\ntarget: .space 0x200\n')
        registers = dict(zip(imgemu.REGS, row['values'][:8]))
        assert registers['esp'] == row['values'][8]
        assert {k: registers[k] for k in GIVEN} == GIVEN and registers['edi'] == actor & 0xffffffff
        results[name] = row['exit']
    return results


class Owners(unittest.TestCase):
    def test_the_partner_counts_as_oneself_in_both_directions(self):
        for actor, target in ((1, 38), (38, 1)):
            self.assertEqual(run(actor, target), dict(before='rolled', after='success'))

    def test_ones_own_soldiers_as_before(self):
        for owner in (1, 38, 5):
            self.assertEqual(run(owner, owner), dict(before='success', after='success'))

    def test_everybody_else_keeps_the_roll(self):
        for actor, target in ((1, 0), (38, 0), (1, 2), (38, 39), (1, 37), (38, 0xffffffff), (2, 1), (39, 38), (0, 1), (2, 3)):
            self.assertEqual(run(actor, target), dict(before='rolled', after='rolled'), (actor, target))

    def test_only_in_co_op(self):
        for coop in (0, 2):
            self.assertEqual(run(1, 38, coop=coop), dict(before='rolled', after='rolled'))


class Structure(unittest.TestCase):
    def test_changes_one_site_and_appends_one_page(self):
        at = offset(BEFORE, layer.SITE, 6)
        changed = {i for i in range(0x1000, len(BEFORE)) if AFTER[i] != BEFORE[i]}
        self.assertTrue(changed and changed <= set(range(at, at + 6)))
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)
        with self.assertRaises(ValueError):
            layer._append(AFTER)


if __name__ == '__main__':
    unittest.main()
