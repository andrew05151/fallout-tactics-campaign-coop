"""V1.3: a dead soldier of an unclaimed seat is kept (``tools/campaign_dead_guest_soldiers.py``)."""
import struct
import unittest

from tests import layer_base
from tools import campaign_dead_guest_soldiers as layer
from tools import campaign_hotfix_layer as hotfix

BEFORE, AFTER = layer_base.release_v1_images('campaign_dead_guest_soldiers')
imgemu = layer_base.imgemu
ALIVE = 0x56df50                        # the Actor's alive test, run as it is in the image
WORLD_POINTER, DEATH_POINTER = 0x8bc564, 0x8bc71c
EXITS = {'kept': layer.KEEP, 'removed': layer.REMOVE_CALL}
UNIT_ID = 5243102
def text(label, value):
    """One of the game's wide strings: the length before the first character."""
    return f' .long {len(value)}\n{label}: .short ' + ', '.join(str(ord(char)) for char in value) + ', 0\n .balign 4\n'


DATA = ('world: .zero 0x800\nunit: .zero 0x1000\nvtable: .zero 0x600\n'
        + text('death', 'Death') + text('other_death', 'Death') + text('breathe', 'Breathe'))
RECORD = [f' mov eax,[unit+{layer.OWNER:#x}]', ' mov eax,[regs]', ' mov eax,[regs+4]', ' mov eax,[regs+12]', ' mov eax,[regs+20]',
          ' mov eax,[regs+24]', ' mov eax,[regs+28]', ' mov eax,offset vtable', ' mov eax,offset unit']


def unit(*, coop=1, hp=30, flag=0, animation='breathe', owner=38, excluded=0):
    """A unit at the removal of an unclaimed seat's units; ``excluded``: the id the World's own alive exception names."""
    return (f' mov dword ptr [{WORLD_POINTER:#x}],offset world\n mov dword ptr [{DEATH_POINTER:#x}],offset death\n'
            f' mov word ptr [world+0x513],{excluded & 0xffff}\n mov word ptr [world+0x515],{excluded >> 16}\n'
            + ('' if coop is None else f' mov dword ptr [{layer.COOP:#x}],{coop}\n') +
            f' mov dword ptr [vtable+{layer.ALIVE_SLOT:#x}],{ALIVE:#x}\n mov dword ptr [unit],offset vtable\n'
            f' mov dword ptr [unit+0x146],{UNIT_ID}\n mov dword ptr [unit+{layer.OWNER:#x}],{owner}\n'
            f' mov dword ptr [unit+0x281],{hp}\n mov byte ptr [unit+0xf96],{flag}\n mov dword ptr [unit+0xf8a],offset {animation}\n'
            f' mov ebx,offset world\n mov ebp,offset unit\n mov esi,0x51515151\n mov edi,0x00070003\n jmp {layer.SITE:#x}\n')


def run(cases, image=AFTER):
    return imgemu.run(image, cases, EXITS, RECORD, data=DATA)


class Dead(unittest.TestCase):
    def test_every_form_of_not_alive_is_kept_on_controller_0(self):
        cases = [unit(hp=0, flag=1, animation='death'), unit(hp=0), unit(hp=-4), unit(flag=1),
                 unit(animation='death'), unit(animation='other_death'), unit(hp=0, owner=1)]
        for row in run(cases):
            self.assertEqual((row['exit'], row['values'][0]), ('kept', 0))

    def test_the_image_before_the_layer_and_the_original_game_remove_the_same_units(self):
        stock = (layer_base.ROOT / 'game/app/BOS.exe').read_bytes()
        for image, coop in ((BEFORE, 1), (stock, None)):        # the original has no co-op word
            for row in run([unit(hp=0, flag=1, animation='death', coop=coop), unit(coop=coop)], image):
                self.assertEqual((row['exit'], row['values'][0]), ('removed', 38))

    def test_registers_and_stack_at_the_kept_exit(self):
        row = run([unit(hp=0)])[0]
        owner, eax, ecx, ebx, ebp, esi, edi, vtable, address = row['values']
        self.assertEqual(row['stack'], 0)
        self.assertEqual((ebp, esi, edi), (address, 0x51515151, 0x00070003))
        self.assertNotEqual(ebx, 0)


class Living(unittest.TestCase):
    def test_removed_as_before_with_the_registers_of_the_original(self):
        cases = [unit(), unit(animation='breathe', hp=1), unit(hp=0, excluded=UNIT_ID)]
        for new, old in zip(run(cases), run(cases, BEFORE)):
            self.assertEqual(new['exit'], 'removed')
            self.assertEqual(old['exit'], 'removed')
            self.assertEqual(new['stack'], old['stack'])
            self.assertEqual(new['values'][0], 38)
            # EAX = the vtable, ECX = the unit: the remaining original instruction is the removal call
            self.assertEqual(new['values'][1:3], [new['values'][7], new['values'][8]])
            self.assertEqual(new['values'][1:7], old['values'][1:7])


class Elsewhere(unittest.TestCase):
    def test_outside_co_op_the_dead_are_removed_as_before(self):
        cases = [unit(hp=0, coop=0), unit(hp=0, coop=2), unit(animation='death', coop=0)]
        for row in run(cases):
            self.assertEqual((row['exit'], row['values'][0]), ('removed', 38))

    def test_a_unit_already_on_controller_0_passes_once_at_most(self):
        row = run([unit(hp=0, owner=0)])[0]
        self.assertEqual((row['exit'], row['values'][0]), ('removed', 0))


class Sites(unittest.TestCase):
    def test_only_the_hook_changes_and_a_second_application_is_refused(self):
        changed = {i for i, (a, b) in enumerate(zip(BEFORE, AFTER)) if a != b}
        at = imgemu.file_offset(BEFORE, layer.SITE)
        pe = struct.unpack_from('<I', BEFORE, 60)[0]
        headers = set(range(pe, struct.unpack_from('<I', BEFORE, pe + 24 + 60)[0]))
        self.assertEqual(changed - set(range(at, at + 5)) - headers, set())
        self.assertEqual(BEFORE[at:at + 5], layer.SITE_OLD)
        self.assertEqual(AFTER[at], 0xe9)
        self.assertEqual(len(AFTER), len(BEFORE) + hotfix.PAGE)
        with self.assertRaises(ValueError):
            layer._append(AFTER)


if __name__ == '__main__':
    unittest.main()
