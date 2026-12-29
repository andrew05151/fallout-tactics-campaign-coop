"""Alpha 04 Hotfix 4: the party's vehicle leaves a random encounter with the party.  Shipped bytes under qemu-i386."""
import unittest

from tests.layer_base import before, imgemu, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_vehicle_follows_party as V
from tools.campaign_session_lifecycle import offset

LAYER = 'campaign_vehicle_follows_party'
VEHICLE_PATH = 0x6a2a1f               # first instruction of the stock "save the map as vehicle%02d.sav" branch
MODES = (0, 1, 2, 3, 4)

# slot: (vtable, byte +0x141, Player Index).  Slot 0 is the null entity; slot 6 holds no pointer at all.
ACTOR = 0x80c1d0
ENTITIES = {
    0: (0, 0, 0),
    1: (ACTOR, 0, 1),                 # a soldier: not a vehicle
    2: (V.VEHICLE, 0, 1),             # the Host's vehicle
    3: (V.VEHICLE, 0, 0),             # a map vehicle nobody ever used
    4: (V.VEHICLE, 0, 38),            # the Guest's vehicle
    5: (V.VEHICLE, 1, 1),             # already being removed
    6: None,
    7: (V.VEHICLE, 0, 2),             # someone else's
    8: (V.VEHICLE, 0, 1),             # in the last slot
}
SERIAL = 0x40                         # slot n has serial SERIAL + n
SLOTS = len(ENTITIES)


def handle(slot):
    return slot << 16 | (SERIAL + slot)


def world_data():
    text = 'world: .zero 0x800\nslots: .zero %d\ncampaign: .zero 0x40\ncalls: .long 0\nlog: .zero 64\n' % (8 * SLOTS)
    for slot in ENTITIES:
        text += f'entity{slot}: .zero 0x200\n'
    return text


def world_setup(mode):
    code = (f' mov dword ptr [{V.WORLD:#x}],offset world\n mov dword ptr [world+0x743],offset slots\n'
            f' mov dword ptr [world+0x747],offset slots+{8 * SLOTS}\n mov dword ptr [campaign+0x14],{mode}\n'
            ' mov dword ptr [calls],0\n')
    for slot, entity in ENTITIES.items():
        code += f' mov word ptr [slots+{8 * slot + 6}],{SERIAL + slot}\n'
        if entity is None:
            code += f' mov dword ptr [slots+{8 * slot}],0\n'
            continue
        vtable, removed, owner = entity
        code += (f' mov dword ptr [slots+{8 * slot}],offset entity{slot}\n mov dword ptr [entity{slot}],{vtable:#x}\n'
                 f' mov byte ptr [entity{slot}+0x141],{removed}\n mov dword ptr [entity{slot}+0x163],{owner}\n')
    # stand in for the stock export routine
    code += (f' mov byte ptr [{V.EXPORT:#x}],0xe9\n mov eax,offset fake_export\n sub eax,{V.EXPORT + 5:#x}\n'
             f' mov dword ptr [{V.EXPORT + 1:#x}],eax\n')
    return code


# thiscall(campaign, &handle), ret 4.  Records the handle (0 if the campaign pointer is wrong) and clobbers what the
# calling convention allows.
FAKE = '''fake_export:
 mov eax,[esp+4]
 mov eax,[eax]
 cmp ecx,offset campaign
 je fake_keep
 xor eax,eax
fake_keep:
 mov edx,[calls]
 mov [log+edx*4],eax
 inc dword ptr [calls]
 mov eax,0xdeadbeef
 mov ecx,0xdeadbeef
 mov edx,0xdeadbeef
 ret 4
'''


def ending(image):
    """{mode: (exit, bytes on the stack, [exported handles], ECX, [esp+0x14], EBX, EDI, ESI, EBP)} at the search loop."""
    cases = [world_setup(mode) + ' sub esp,0x60\n mov dword ptr [esp+0x20],offset campaign\n'
             ' mov dword ptr [esp+0x14],0x77\n mov ebx,offset world\n'
             f' mov ecx,{SLOTS}\n xor edi,edi\n mov esi,0x11111111\n mov ebp,0x22222222\n jmp {V.SITE:#x}\n'
             for mode in MODES]
    rows = imgemu.run(
        image, cases, {'search': V.LOOP, 'skip': V.AFTER_LOOP},
        record=(' mov eax,[calls]', ' mov eax,[log]', ' mov eax,[log+4]', ' mov eax,[log+8]', ' mov eax,[log+12]',
                ' mov eax,[regs+4]', ' mov eax,[regs+16]\n mov eax,[eax+0x14]', ' mov eax,[regs+12]\n sub eax,offset world',
                ' mov eax,[regs+28]', ' mov eax,[regs+24]', ' mov eax,[regs+20]'),
        data=world_data(), helpers=FAKE)
    out = {}
    for mode, row in zip(MODES, rows):
        calls, *log = row['values'][:5]
        out[mode] = (row['exit'], row['stack'], log[:calls], *row['values'][5:])
    return out


def save_choice(image):
    cases = [f' mov dword ptr [campaign+0x14],{mode}\n mov esi,offset campaign\n xor edi,edi\n jmp {V.BRANCH_SITE:#x}\n'
             for mode in MODES]
    rows = imgemu.run(image, cases, {'ordinary': V.ORDINARY, 'vehicle': VEHICLE_PATH}, data='campaign: .zero 0x40\n')
    assert all(row['stack'] == 0 for row in rows), rows
    return {mode: row['exit'] for mode, row in zip(MODES, rows)}


class VehicleStructure(unittest.TestCase):
    def test_changes_two_places_and_appends_one_page(self):
        old, new = before(LAYER), through(LAYER)
        spans = {offset(old, site, size) + k for site, size in V.HOOK_SPANS for k in range(size)}
        changed = {i for i in range(0x1000, len(old)) if new[i] != old[i]}       # the headers describe the new page
        self.assertTrue(changed <= spans, sorted(changed - spans)[:8])
        self.assertEqual(len(new) - len(old), hotfix.PAGE)
        for site, size in V.HOOK_SPANS:
            at = offset(new, site, size)
            self.assertEqual(new[at], 0xe9)
            self.assertEqual(new[at + 5:at + size], b'\x90' * (size - 5))

    def test_registered(self):
        self.assertIn(V, product.LAYERS)
        self.assertTrue(set(V.HOOK_SPANS) <= set(product.hook_spans()))

    def test_a_second_application_is_refused(self):
        with self.assertRaises(ValueError):
            V._append(through(LAYER))


class VehicleBehaviour(unittest.TestCase):
    def test_a_random_map_takes_the_partys_vehicles_and_nothing_else(self):
        exit_, stack, exported = ending(through(LAYER))[2][:3]
        self.assertEqual((exit_, stack), ('search', 0x60))
        self.assertEqual(exported, [handle(2), handle(4), handle(8)])

    def test_other_maps_export_nothing(self):
        results = ending(through(LAYER))
        for mode in (0, 1, 3, 4):
            self.assertEqual(results[mode][:3], ('search', 0x60, []), mode)

    def test_the_stock_search_continues_with_the_state_it_expects(self):
        for mode, (exit_, stack, _, ecx, stored, ebx, edi, esi, ebp) in ending(through(LAYER)).items():
            self.assertEqual((ecx, stored, ebx, edi, esi, ebp), (SLOTS, SLOTS, 0, 0, 0x11111111, 0x22222222), mode)

    def test_a_random_map_is_never_saved_as_a_vehicles_own_map(self):
        self.assertEqual(save_choice(through(LAYER)),
                         {0: 'vehicle', 1: 'ordinary', 2: 'ordinary', 3: 'ordinary', 4: 'vehicle'})

    def test_before_the_layer_a_random_map_was(self):
        self.assertEqual(save_choice(before(LAYER)),
                         {0: 'vehicle', 1: 'ordinary', 2: 'vehicle', 3: 'ordinary', 4: 'vehicle'})


if __name__ == '__main__':
    unittest.main()
