"""Release V1 OB-2: ``campaign_empty_view_encounter`` on the composed image under qemu-i386.

The page runs from the viewport render seam (``0x65ac14``) to the Bunker page it chains into.  The World, GameMain, Client, viewport,
Player records, rosters and soldiers are small fakes; the roster validator and resolver and the stock CenterView are replaced (CenterView
counts its calls and keeps the soldier id it was given).
"""
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_empty_view_encounter as V
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

HOST_ID, GUEST_ID, SECOND_ID = 0x10001, 0x10002, 0x10003
DATA = f'''
world: .zero 0x900
game: .zero 0x200
client: .zero 0x300
view: .zero 0x300
players: .zero {39 * 349}
head1: .zero 12
node1: .zero 12
node1b: .zero 12
head38: .zero 12
node38: .zero 12
actors: .zero {4 * 0x300}
centres: .long 0
centred: .long 0
'''
HELPERS = f'''validate:
 mov eax,1
 ret
resolve:
 cmp eax,{HOST_ID:#x}
 mov eax,offset actors
 je 1f
 mov eax,offset actors+0x300
 ret
1: ret
centre:
 mov eax,[esp+4]
 mov eax,[eax]
 mov [centred],eax
 inc dword ptr [centres]
 ret 4
readable:
 mov eax,1
 ret
'''
RECORD = [' mov eax,[centres]', ' mov eax,[centred]', f' mov eax,[{V.V:#x}]', f' mov eax,[{V.V + 16:#x}]', ' mov eax,[regs]',
          ' mov eax,[regs+24]', ' mov eax,offset world', ' mov eax,offset view', ' mov eax,offset players+349']
NAMES = ('centres', 'centred', 'state_world', 'made', 'eax', 'esi', 'world', 'view', 'player1')


def hook(address, label):
    return f' mov byte ptr [{address:#x}],0xe9\n mov eax,offset {label}\n sub eax,{address + 5:#x}\n mov [{address + 1:#x}],eax\n'


def player(owner, count, head, node, actor_id):
    """A Player record with ``count`` (0 or 1) soldiers: head -> node."""
    at = f'players+{owner * 349}'
    text = f' mov dword ptr [{at}+0x4f],{count}\n mov dword ptr [{at}+0x4b],offset {head}\n mov byte ptr [{at}+8],0\n'
    text += f' mov dword ptr [{head}],offset {node if count else head}\n'
    text += f' mov dword ptr [{node}],offset {head}\n mov dword ptr [{node}+8],{actor_id:#x}\n'
    return text


def actor(index, hp, actor_id):
    at = f'actors+{index * 0x300}'
    return f' mov dword ptr [{at}+0x281],{hp}\n mov byte ptr [{at}+0x16c],0\n mov dword ptr [{at}+0x146],{actor_id:#x}\n'


def setup(*, coop=1, context=4, role=38, host=1, guest=0, host_hp=50, guest_hp=50, tick=100, client_role=None, movie=0,
          mode=0, cine=0, reset=True, admitted=3, world='offset world'):
    bank = V.BANKS.get(context, V.BANKS[4])
    lines = [f' mov dword ptr [{V.COOP:#x}],{coop}', f' mov dword ptr [{V.CONTEXT:#x}],{context}',
             f' mov dword ptr [{bank:#x}],{admitted}', f' mov dword ptr [{bank + 164:#x}],{admitted}',
             f' mov dword ptr [{bank + 16:#x}],{world}', f' mov dword ptr [{bank + 20:#x}],offset client',
             f' mov dword ptr [{V.WORLD:#x}],{world}', f' mov dword ptr [{V.GAME:#x}],offset game',
             f' mov byte ptr [world+0x60],1', f' mov byte ptr [world+{V.MULTIPLAYER:#x}],1', f' mov byte ptr [world+0x2da],{cine}',
             f' mov dword ptr [world+{V.TICK_COUNT:#x}],{tick}', f' mov dword ptr [world+0x733],offset players',
             f' mov dword ptr [game],{V.GAME_VTABLE:#x}', f' mov dword ptr [game+0x156],{mode}',
             ' mov dword ptr [game+0xfe],offset client', f' mov dword ptr [client],{V.CLIENT_VTABLE:#x}',
             f' mov byte ptr [client+0x10b],{client_role or role}', f' mov dword ptr [view],{V.VIEW_VTABLE:#x}',
             ' mov dword ptr [view+0xfa],offset client', ' mov dword ptr [view+0x14],offset game', ' mov byte ptr [view+0xf9],1',
             f' mov dword ptr [view+0xfe],offset players+{role * 349}', ' mov dword ptr [view+0xc3],0',
             ' mov dword ptr [view+0xc7],0', ' mov dword ptr [view+0xcb],800', ' mov dword ptr [view+0xcf],480']
    lines += [f' mov dword ptr [{a:#x}],{movie}' for a in V.MOVIE_HOLDS[:1]] + [f' mov dword ptr [{a:#x}],0' for a in V.MOVIE_HOLDS[1:]]
    text = '\n'.join(lines) + '\n' + player(1, host, 'head1', 'node1', HOST_ID) + player(38, guest, 'head38', 'node38', GUEST_ID)
    text += actor(0, host_hp, HOST_ID) + actor(1, guest_hp, GUEST_ID)
    if reset:
        text += ''.join(f' mov dword ptr [{V.V + k:#x}],0\n' for k in range(0, V.STATE_BYTES, 4))
        text += ' mov dword ptr [centres],0\n mov dword ptr [centred],0\n'
    text += ''.join(hook(a, label) for a, label in ((V.VALIDATE, 'validate'), (V.RESOLVE, 'resolve'), (V.CENTRE_VIEW, 'centre'),
                                                  (V.READABLE, 'readable')))
    return text + f' mov eax,offset players+{role * 349}\n mov esi,offset view\n jmp {V.SITE:#x}\n'


class EmptyViewEncounter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base, cls.image = release_v1_images('campaign_empty_view_encounter')
        cls.exits = {'bunker_page': V.previous(cls.base)}

    def run_cases(self, *cases):
        rows = imgemu.run(self.image, list(cases), self.exits, RECORD, data=DATA, helpers=HELPERS)
        return [dict(zip(NAMES, r['values']), exit=r['exit'], stack=r['stack']) for r in rows]

    def assertChained(self, row, role=38):
        """The Bunker page is entered as the stock seam was: EAX the local Player, ESI the viewport, the stack unchanged."""
        self.assertEqual((row['exit'], row['stack'], row['esi']), ('bunker_page', 0, row['view']))
        self.assertEqual(row['eax'], row['player1'] - 349 + role * 349)

    def test_one_page_one_site_and_a_second_application_is_refused(self):
        self.assertEqual(len(self.image) - len(self.base), hotfix.PAGE)
        with self.assertRaises(ValueError):
            V._append(self.image)
        at = offset(self.base, V.SITE, 5)
        changed = [i for i in range(0x1000, len(self.base)) if self.base[i] != self.image[i]]
        self.assertTrue(changed)
        self.assertTrue(all(at <= i < at + 5 for i in changed))

    def test_a_player_without_soldiers_is_centred_on_the_partner_once(self):
        guest, again = self.run_cases(setup(), setup(reset=False, tick=101))
        self.assertChained(guest)
        self.assertEqual((guest['centres'], guest['centred']), (1, HOST_ID))
        self.assertEqual(again['centres'], 1)
        host, = self.run_cases(setup(role=1, host=0, guest=1))
        self.assertChained(host, role=1)
        self.assertEqual((host['centres'], host['centred']), (1, GUEST_ID))

    def test_missions_are_covered_and_the_bunker_is_left_to_its_own_page(self):
        first, second = self.run_cases(setup(context=2), setup(context=3))
        self.assertEqual((first['centres'], second['centres']), (1, 1))
        self.assertNotIn(1, V.BANKS)

    def test_a_dead_squad_counts_as_no_soldiers(self):
        row, = self.run_cases(setup(guest=1, guest_hp=0))
        self.assertEqual(row['centred'], HOST_ID)

    def test_a_player_with_a_living_soldier_is_never_moved_even_after_losing_him(self):
        first, later = self.run_cases(setup(guest=1), setup(guest=1, guest_hp=0, tick=900, reset=False))
        self.assertChained(first)
        self.assertEqual((first['centres'], later['centres']), (0, 0))

    def test_a_new_map_centres_again_also_when_the_world_address_is_reused(self):
        rows = self.run_cases(setup(tick=5000), setup(tick=5001, reset=False), setup(tick=12, reset=False),
                              setup(tick=13, reset=False), setup(tick=13 + V.TICK_GAP + 1, reset=False))
        self.assertEqual([r['centres'] for r in rows], [1, 1, 2, 2, 3])

    def test_nothing_happens_outside_a_coop_admitted_local_view(self):
        rows = self.run_cases(*(setup(**change) for change in (
            dict(coop=0), dict(context=0), dict(context=1), dict(context=5), dict(admitted=0), dict(movie=1), dict(cine=1),
            dict(mode=3), dict(client_role=2), dict(host=0))))
        for row in rows:
            self.assertEqual((row['exit'], row['stack'], row['centres']), ('bunker_page', 0, 0))


if __name__ == '__main__':
    unittest.main()
