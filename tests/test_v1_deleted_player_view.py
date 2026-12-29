"""Release V1 ``campaign_deleted_player_view``: a Player deleted with its World has no observers (whole image, qemu)."""
import struct
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_deleted_player_view as layer
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_deleted_player_view')
WALK, HOSTILE = 0x4e0830, 0x4e0100               # the observer walk (stand-in: notes the Player) ; the relation test (stand-in: no)
FAKE = 0xd2e000                                  # harness scratch: +0 walks, +4 last Player, +8 and +12 the stand-ins
PATCHES = ((WALK, b'\xff\x25' + struct.pack('<I', FAKE + 8)), (HOSTILE, b'\xff\x25' + struct.pack('<I', FAKE + 12)))
HELPERS = f'''walk:
 inc dword ptr [{FAKE:#x}]
 mov [{FAKE + 4:#x}],ecx
 ret 4
hostile:
 xor eax,eax
 ret
'''
STRIDE = layer.STRIDE
DATA = f'world: .zero 0x800\nold: .zero {3 * STRIDE}\nplayers: .zero {39 * STRIDE}\nout: .zero 16\n'.replace('out: .zero 16\n', 'list: .zero 16\n')


def observers(raw, player, *, count=39, multiplayer=0, team=1, load=0):
    """0x5093b0 of a World with ``count`` Players, asked about ``player``: walks, the last walked Player, drops, the stack and registers."""
    begin, end = ('offset players', f'offset players+{count * STRIDE}') if count else (0, 0)
    text = [f'mov dword ptr [{at:#x}],{value}' for at, value in (
        (FAKE, 0), (FAKE + 4, 0), (FAKE + 8, 'offset walk'), (FAKE + 12, 'offset hostile'), (layer.DROPS, 0), (0xd2c000, load))]
    text += [f'mov dword ptr [world+{layer.BEGIN:#x}],{begin}', f'mov dword ptr [world+{layer.END:#x}],{end}',
             f'mov byte ptr [world+0x7c9],{multiplayer}', 'mov dword ptr [world+0x79c],1']
    text += [f'mov word ptr [players+{n * STRIDE + 0x39}],{team if n in (1, 38) else 0}' for n in range(39)]
    text += [f'mov dword ptr [players+{n * STRIDE + 0x4b}],offset list' for n in range(39)]
    text += ['mov ebx,0x11', 'mov esi,0x22', 'mov edi,0x33', 'mov ebp,0x44', 'push offset list', f'push {player}', 'mov ecx,offset world',
             f'call {layer.METHOD:#x}', 'jmp {back}']
    record = [f' mov eax,[{FAKE:#x}]', f' mov eax,[{FAKE + 4:#x}]\n test eax,eax\n jz 1f\n sub eax,offset players\n1:', f' mov eax,[{layer.DROPS:#x}]',
              ' mov eax,ebx', ' mov eax,esi', ' mov eax,edi', ' mov eax,ebp']
    row = imgemu.run(raw, [''.join(f' {line}\n' for line in text)], {}, record, data=DATA, helpers=HELPERS, patches=PATCHES)[0]
    assert (row['exit'], row['stack'], row['values'][3:]) == ('returned', 0, [0x11, 0x22, 0x33, 0x44]), row
    return tuple(row['values'][:3])


class Structure(unittest.TestCase):
    def test_changes_two_routes_and_appends_one_page(self):
        spans = {offset(BEFORE, site, size) + k for site, size in layer.HOOK_SPANS for k in range(size)}
        changed = {i for i in range(0x1000, len(BEFORE)) if AFTER[i] != BEFORE[i]}
        self.assertTrue(changed and changed <= spans, sorted(changed - spans)[:8])
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)
        with self.assertRaises(ValueError):
            layer._append(AFTER)


class Observers(unittest.TestCase):
    def test_a_player_of_the_world_is_handled_as_before(self):
        for n in (0, 1, 38):
            for multiplayer in (0, 1):
                for load in (0, 4):
                    with self.subTest(player=n, multiplayer=multiplayer, load=load):
                        player = f'offset players+{n * STRIDE}'
                        self.assertEqual(observers(AFTER, player, multiplayer=multiplayer, load=load),
                                         observers(BEFORE, player, multiplayer=multiplayer, load=load))
        self.assertEqual(observers(AFTER, f'offset players+{STRIDE}'), (1, STRIDE, 0))                        # single player: its own
        self.assertEqual(observers(AFTER, f'offset players+{STRIDE}', multiplayer=1), (2, 38 * STRIDE, 0))    # co-op: the whole team's

    def test_a_deleted_player_was_walked_and_is_not_now(self):
        for name, player, count in (('old list', f'offset old+{STRIDE}', 39), ('new World with two', f'offset players+{2 * STRIDE}', 2),
                                    ('no Players', f'offset old+{STRIDE}', 0), ('inside a record', 'offset players+4', 39)):
            with self.subTest(name):
                self.assertEqual(observers(BEFORE, player, count=count)[0], 1)
                self.assertEqual(observers(AFTER, player, count=count), (0, 0, 1))

    def test_no_player_is_still_no_player(self):
        self.assertEqual(observers(BEFORE, 0), (0, 0, 0))
        self.assertEqual(observers(AFTER, 0), (0, 0, 0))


class Getter(unittest.TestCase):
    """``0x65af20``: the remembered Player of a map view (no manager behind the view: a lookup finds what the World's list allows)."""
    def ask(self, raw, remembered, *, world='offset world', count=39, helper=0):
        begin, end = ('offset players', f'offset players+{count * STRIDE}') if count else (0, 0)
        text = [f'mov dword ptr [{layer.WORLD:#x}],{world}', f'mov dword ptr [{layer.DROPS:#x}],0', f'mov dword ptr [0x1581c00],{helper}',
                f'mov dword ptr [world+{layer.BEGIN:#x}],{begin}', f'mov dword ptr [world+{layer.END:#x}],{end}',
                f'mov dword ptr [view+0xfe],{remembered}', 'mov dword ptr [view+0xfa],offset manager', 'mov dword ptr [manager+0x130],0x7777',
                'mov ebx,0x11', 'mov esi,0x22', 'mov edi,0x33', 'mov ebp,0x44', 'mov edx,0x55', 'mov ecx,offset view', f'jmp {layer.GETTER:#x}']
        record = [' mov eax,[regs]\n test eax,eax\n jz 1f\n sub eax,offset players-1\n1:', f' mov eax,[{layer.DROPS:#x}]', ' mov eax,[regs+4]\n sub eax,offset view',
                  ' mov eax,[regs+8]', ' mov eax,ebx', ' mov eax,esi', ' mov eax,edi', ' mov eax,ebp']
        # 0x65af29 (test eax,eax ; push edi) is the first instruction after the guards; EAX = what they left of the memory
        row = imgemu.run(raw, [''.join(f' {line}\n' for line in text)], {'asked': 0x65af29}, record, data=DATA + 'view: .zero 0x200\nmanager: .zero 0x200\n',
                         patches=PATCHES, helpers=HELPERS)[0]
        self.assertEqual((row['exit'], row['stack'], row['values'][2:]), ('asked', 12, [0, 0x55, 0x11, 0x22, 0x33, 0x44]))
        return tuple(row['values'][:2])

    def test_a_player_of_the_world_stays_remembered(self):
        for n in (0, 1, 38):
            for helper in (0, 4):
                self.assertEqual(self.ask(AFTER, f'offset players+{n * STRIDE}', helper=helper), (n * STRIDE + 1, 0))
        self.assertEqual(self.ask(AFTER, 0), (0, 0))

    def test_a_deleted_player_is_forgotten(self):
        for name, keywords in (('old list', dict(remembered=f'offset old+{STRIDE}')), ('no Players', dict(remembered='offset players', count=0)),
                               ('no World', dict(remembered='offset players', world=0)), ('shorter list', dict(remembered=f'offset players+{2 * STRIDE}', count=2))):
            with self.subTest(name):
                self.assertEqual(self.ask(AFTER, **keywords), (0, 1))
                self.assertNotEqual(self.ask(BEFORE, **keywords)[0], 0)                # the older guard acts only during an automatic area change
                self.assertEqual(self.ask(BEFORE, **keywords, helper=4), (0, 1))       # and then with the same result


if __name__ == '__main__':
    unittest.main()
