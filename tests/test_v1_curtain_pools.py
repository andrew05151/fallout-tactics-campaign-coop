"""Release V1 loading curtains (``campaign_curtain_pools``): the whole selection chain of the composed image runs under
qemu-i386 with the game's file calls modelled.  Each modelled read tags its buffer with the file it came from, so a case
reports which picture the curtain would draw, before and after the layer.  A missing toolchain fails the test.
"""
from pathlib import Path
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_alpha4_progression as progression
from tools import campaign_alpha5_state as alpha5
from tools import campaign_curtain_art_table as art
from tools import campaign_curtain_destination as destination
from tools import campaign_curtain_locations as locations
from tools import campaign_curtain_pools as L
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_loading_curtain as curtain
from tools.campaign_session_lifecycle import offset

ROOT = Path(__file__).resolve().parents[1]
D, J = curtain.DATA, curtain.J
O_BMP = D + curtain.O_BMP
ENTRY_SOURCES = (1, 4, 6)                              # a departure from a Bunker, an encounter, a loaded map
ALL_FILES = ('curtain.bmp', 'curtain_1.bmp', 'curtain_2.bmp', 'curtain_3.bmp',
             *(f'curtain_{key}.bmp' for key in (*art.ALPHA4_ART, *art.V1_ART)))


def tag(name):
    value = 0
    for char in (art.ASSET_DIR + name).encode():
        value = (value * 31 + char) & 0xffffffff
    return value


NAMES_BY_TAG = {tag(name): name for name in ALL_FILES}
NAMES_BY_TAG[0] = 'original'                           # the curtain's own buffer: curtain.bmp, the general background
BUNKERS = tuple(f'bunker{n:02d}' for n in range(1, 6))
LATE = {stem: f'curtain_{key}.bmp' for stem, key in art.V1_STORY.items()}
EARLIER = ('mission04', 'mission05', 'mission06', 'mission07', 'mission09', 'mission10', 'mission11', 'mission12',
           'mission15', 'mission16', 'mission17')
BUNKER_NAMES = tuple(L.name_of(path) for path in art.BUNKER_POOL)
ENCOUNTER_NAMES = tuple(L.name_of(path) for path in art.ENCOUNTER_POOL)


def position(stem):
    return tuple(float(v) for v in progression.MARKER_POSITIONS[stem])


def paint(raise_, **state):
    """One paint of the curtain: the words the selection reads."""
    base = dict(role=1, j=3, source=1, target=1, committed=1, lobby_state=2, counter=5, context=0, story=0, host_load=0,
                guest_load=0, seq=1, nonce=0x1234567, pos=(0.0, 0.0), fail=0)
    base.update(state)
    return dict(base, raise_=raise_)


def words(row):
    x, y = row['pos']
    return {D + curtain.O_RAISE: row['raise_'], J: row['j'], J + 4: row['role'], destination.J_SOURCE: row['source'],
            destination.J_TARGET: row['target'], destination.COMMITTED: row['committed'],
            destination.LOBBY_STATE: row['lobby_state'], destination.LOBBY_COUNTER: row['counter'],
            destination.LOBBY_CONTEXT: row['context'], L.STORY: row['story'], alpha5.SEAMLESS: row['host_load'],
            alpha5.SEAMLESS + 4: row['guest_load'], J + 16: row['seq'], J + 40: row['nonce'],
            locations.SEEN_X: locations.bits(x) if x else 0, locations.SEEN_Y: locations.bits(y) if y else 0,
            D + curtain.O_GOT: destination.BMP_SIZE, O_BMP: 'offset original'}


def run(image, rows, allocated=False):
    """Per row: (picture drawn, files opened so far); with ``allocated`` the number of buffers allocated."""
    entry = hotfix.jump_target(image, L.SITE)
    setup = [f' mov dword ptr [{0x7fc090:#x}],offset virtual_alloc\n mov dword ptr [{0x7fc0e4:#x}],offset read_file\n'
             f' mov dword ptr [{0x7fc118:#x}],offset create_file\n mov dword ptr [{0x7fc178:#x}],offset close_handle\n'
             f' mov dword ptr [{0x7fc18c:#x}],offset get_size\n mov edi,offset original\n call header\n']
    cases = []
    for i, row in enumerate(rows):
        body = setup[0] if i == 0 else ''
        body += ''.join(f' mov dword ptr [{a:#x}],{v if isinstance(v, str) else hex(v & 0xffffffff)}\n' for a, v in words(row).items())
        body += f' mov dword ptr [fail],{row["fail"]}\n mov ebx,0x22222222\n mov esi,0x55555555\n mov edi,0x66666666\n'
        body += f' call {entry:#x}\n cmp ebx,0x22222222\n jne broken\n cmp esi,0x55555555\n jne broken\n'
        body += ' cmp edi,0x66666666\n jne broken\n jmp {back}\n'
        cases.append(body)
    helpers = f'''
broken:
 mov eax,1
 mov ebx,9
 int 0x80
create_file:
 push esi
 push edi
 mov esi,[esp+12]
 xor edi,edi
tag_next:
 movzx eax,byte ptr [esi]
 test eax,eax
 jz tag_done
 imul edi,edi,31
 add edi,eax
 inc esi
 jmp tag_next
tag_done:
 mov [opened],edi
 inc dword ptr [opens]
 pop edi
 pop esi
 mov eax,0x1234
 cmp dword ptr [fail],1
 jne created
 mov eax,-1
created:
 ret 28
get_size:
 mov eax,{destination.BMP_SIZE}
 cmp dword ptr [fail],2
 jne sized
 mov eax,100
sized:
 ret 8
virtual_alloc:
 mov eax,[next_bitmap]
 add dword ptr [next_bitmap],0x100
 ret 16
read_file:
 push edi
 mov edi,[esp+12]
 call header
 mov eax,[opened]
 mov [edi+54],eax
 cmp dword ptr [fail],3
 jne read_good
 mov dword ptr [edi+18],640
read_good:
 mov eax,[esp+20]
 mov ecx,[esp+16]
 mov [eax],ecx
 pop edi
 mov eax,1
 ret 20
header:
 mov word ptr [edi],0x4d42
 mov dword ptr [edi+10],54
 mov dword ptr [edi+14],40
 mov dword ptr [edi+18],800
 mov dword ptr [edi+22],600
 mov word ptr [edi+26],1
 mov word ptr [edi+28],24
 mov dword ptr [edi+30],0
 mov dword ptr [edi+46],0
 mov dword ptr [edi+54],0
 ret
close_handle:
 mov eax,1
 ret 4
'''
    data = f'''fail: .long 0
opened: .long 0
opens: .long 0
next_bitmap: .long offset allocations
original: .zero 256
allocations: .zero 0x4000
'''
    rows_out = imgemu.run(image, cases, record=(f' mov eax,[{O_BMP:#x}]\n mov eax,[eax+54]', ' mov eax,[opens]',
                                              ' mov eax,[next_bitmap]\n sub eax,offset allocations'),
                          helpers=helpers, data=data)
    result = []
    for row, got in zip(rows, rows_out):
        picture, opens, used = got['values']
        if got['exit'] != 'returned' or got['stack'] != 0:
            raise AssertionError((row, got))
        result.append((NAMES_BY_TAG[picture], opens))
    return used // 0x100 if allocated else result


def allocations(image, rows):
    """How many bitmap buffers the run allocated."""
    return run(image, rows, allocated=True)


def pictures(image, rows):
    return [name for name, _ in run(image, rows)]


class Curtain(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = release_v1_images('campaign_curtain_pools')

    def host(self, raise_, stem, committed, **more):
        """A Host departure from the map: the committed destination, the party standing on its marker."""
        return paint(raise_, committed=committed, pos=position(stem) if stem else (0.0, 0.0), **more)

    def guest_then_lobby(self, raise_, stem, context, story=0, **more):
        """The Guest: provisional from its remembered position, then the Host's lobby header (state 8)."""
        pos = position(stem) if stem else (0.0, 0.0)
        return [paint(raise_, role=2, j=5, pos=pos, **more),
                paint(raise_, role=2, j=8, pos=pos, counter=6, context=context, story=story, **more),
                paint(raise_, role=2, j=9, pos=pos, counter=6, context=context, story=story, **more)]


class Story(Curtain):
    def test_earlier_destinations_show_the_same_file_as_today(self):
        rows = []
        for n, stem in enumerate(EARLIER + ('mission02', 'mission03')):
            context = 2 if stem == 'mission02' else 3
            story = 0 if stem in ('mission02', 'mission03') else int(stem[7:])
            rows.append(self.host(100 + 2 * n, stem, 2 if context == 2 else 3))
            rows.append(paint(100 + 2 * n, j=8, committed=2 if context == 2 else 3, context=context, story=story,
                              pos=position(stem)))
            rows += self.guest_then_lobby(101 + 2 * n, stem, context, story)
        old, new = pictures(self.before, rows), pictures(self.after, rows)
        for row, a, b in zip(rows, old, new):
            self.assertEqual(b, a, row)
        self.assertIn('curtain_mission11.bmp', new)
        self.assertIn('curtain_2.bmp', new)

    def test_late_missions_show_their_new_picture_before_and_after_the_lobby_and_on_every_kind_of_visit(self):
        rows, wanted = [], []
        for n, (stem, name) in enumerate(LATE.items()):
            story = int(stem[7:])
            for source in (1, 2, 3, 4, 6):
                group = [self.host(200 + 100 * n + source, stem, 3, source=source)]
                group.append(paint(200 + 100 * n + source, j=8, source=source, committed=3, context=3, story=story,
                                   pos=position(stem)))
                group += self.guest_then_lobby(250 + 100 * n + source, stem, 3, story, source=source, target=1)
                rows += group
                wanted += [name] * len(group)
        self.assertEqual(pictures(self.after, rows), wanted)

    def test_every_story_mission_has_a_picture_of_its_own(self):
        missions = sorted(int(stem[7:]) for stem in progression.MARKER_POSITIONS if stem.startswith('mission'))
        self.assertEqual(missions, [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 15, 16, 17, 19, 21, 22, 23, 24, 25, 26])
        # Mission 1 starts from the menu and has no curtain; Freeport and Rock Falls are chosen by their lobby context
        own = [L.NAMES[L.STORY_INDEX[n]] for n in missions if n >= 4]
        own += [L.NAMES[0], L.NAMES[L.STORY_INDEX[0]]]
        self.assertEqual(len(set(own)), len(missions) - 1)
        rows = [self.host(1, 'mission08', 3, seq=2)] + self.guest_then_lobby(2, 'mission08', 3, 8, seq=3)
        self.assertEqual(pictures(self.after, rows), ['curtain_mission08.bmp'] * 4)

    def test_the_story_word_names_the_destination_whatever_the_position(self):
        # a Co-op Load from Bunker Gamma into Jefferson: the old selection kept Gamma's picture
        rows = [paint(7, j=8, host_load=7, source=1, committed=1, context=3, story=10, pos=position('bunker03'))]
        self.assertEqual(pictures(self.before, rows), ['curtain_bunker03.bmp'])
        self.assertEqual(pictures(self.after, rows), ['curtain_mission10.bmp'])


class Pools(Curtain):
    def test_every_bunker_takes_the_pool_and_the_guest_keeps_its_first_guess(self):
        for n, stem in enumerate(BUNKERS):
            first = 300 + 10 * n
            rows = [self.host(first, stem, 1, seq=first), paint(first, j=8, context=1, seq=first, pos=position(stem))]
            rows += self.guest_then_lobby(first + 1, stem, 1, seq=first)
            got = pictures(self.after, rows)
            self.assertIn(got[0], BUNKER_NAMES, stem)
            self.assertEqual(got, [got[0]] * len(rows), stem)        # one picture: Host and Guest, guess and final

    def test_encounters_random_and_special_take_their_own_pool(self):
        rows = [self.host(1, None, 4, seq=9), paint(1, j=8, context=4, seq=9, committed=4)]
        rows += self.guest_then_lobby(2, None, 4, seq=9)
        got = pictures(self.after, rows)
        self.assertIn(got[0], ENCOUNTER_NAMES)
        self.assertEqual(got, [got[0]] * len(rows))

    def test_no_picture_twice_in_a_row_and_every_picture_turns_up(self):
        for context, committed, names in ((1, 1, BUNKER_NAMES), (4, 4, ENCOUNTER_NAMES)):
            rows = [paint(n, j=8, context=context, committed=committed, seq=n, pos=position('bunker02'))
                    for n in range(1, 121)]
            got = pictures(self.after, rows)
            self.assertTrue(set(got) <= set(names), set(got) - set(names))
            self.assertEqual(set(got), set(names))
            self.assertFalse([n for n in range(1, len(got)) if got[n] == got[n - 1]])

    def test_the_same_transition_raised_again_keeps_its_picture(self):
        rows = [paint(1, j=8, context=1, seq=4), paint(2, j=8, context=1, seq=4), paint(3, j=8, context=1, seq=4)]
        self.assertEqual(len(set(pictures(self.after, rows))), 1)

    def test_a_guest_load_shows_the_bunker_picture_until_the_destination_is_known(self):
        stale = position('mission07')
        rows = [paint(1, role=2, j=5, guest_load=2, pos=stale, seq=3),
                paint(1, role=2, j=8, guest_load=2, pos=stale, seq=3, counter=6, context=1)]
        first, final = pictures(self.after, rows)
        self.assertIn(first, BUNKER_NAMES)
        self.assertEqual(final, first)                               # a Bunker Load does not change the picture
        rows = [paint(2, role=2, j=5, guest_load=2, pos=stale, seq=3),
                paint(2, role=2, j=8, guest_load=2, pos=stale, seq=3, counter=6, context=3, story=21)]
        self.assertEqual(pictures(self.after, rows)[1], 'curtain_mission21.bmp')
        # without a Load the Guest's guess still follows the position, and a failed Load (state 13) is not one
        self.assertEqual(pictures(self.after, [paint(3, role=2, j=5, pos=stale)]), ['curtain_mission07.bmp'])
        self.assertEqual(pictures(self.after, [paint(4, j=5, host_load=13, committed=3, pos=stale)]),
                         ['curtain_mission07.bmp'])

    def test_the_first_return_to_bunker_alpha_has_no_map_position_and_still_takes_the_pool(self):
        got = pictures(self.after, [paint(1, source=2, target=1, committed=0)])
        self.assertIn(got[0], BUNKER_NAMES)

    def test_a_world_map_load_and_unknown_contexts(self):
        rows = [paint(1, j=8, host_load=7, context=6, pos=position('mission09'))]
        self.assertEqual(pictures(self.after, rows), ['original'])
        for context in (0, 5):
            rows = [paint(2 + context, j=8, context=context, pos=position('mission09'))]
            self.assertEqual(pictures(self.after, rows), pictures(self.before, rows), context)


class Failure(Curtain):
    def test_a_missing_or_damaged_file_keeps_todays_choice_and_is_not_read_again(self):
        for fail in (1, 2, 3):
            rows = [paint(1, j=8, context=4, committed=4, fail=fail), paint(1, j=8, context=4, committed=4, fail=fail)]
            old = run(self.before, rows)
            new = run(self.after, rows)
            self.assertEqual([name for name, _ in new], [name for name, _ in old], fail)
            self.assertEqual(new[1][1] - new[0][1], old[1][1] - old[0][1], fail)        # nothing read on the next paint

    def test_each_pool_reuses_one_buffer(self):
        rows = [paint(n, j=8, context=4, committed=4, seq=n) for n in range(1, 40)]
        rows += [paint(n, j=8, context=1, seq=n, pos=position('bunker02')) for n in range(40, 80)]
        self.assertLessEqual(allocations(self.after, rows) - allocations(self.before, rows), 2)


class Composition(Curtain):
    def test_one_call_and_one_page_change_and_the_layer_cannot_be_applied_twice(self):
        start = offset(self.before, L.SITE, 5)
        changed = {i for i in range(0x1000, len(self.before)) if self.after[i] != self.before[i]}
        self.assertTrue(changed <= set(range(start, start + 5)), sorted(changed)[:8])
        self.assertEqual(len(self.after) - len(self.before), hotfix.PAGE)
        self.assertEqual(L.HOOK_SPANS, ((L.SITE, 5),))
        with self.assertRaises(ValueError):
            L.plan(self.after)


class Art(unittest.TestCase):
    def test_every_picture_of_the_pools_and_stories_is_shipped_and_loads(self):
        shipped = {'curtain.bmp', 'curtain_1.bmp', 'curtain_2.bmp', 'curtain_3.bmp',
                   *(f'curtain_{key}.bmp' for key in (*art.ALPHA4_ART, *art.V1_ART))}
        self.assertEqual((len(BUNKER_NAMES), len(ENCOUNTER_NAMES)), (8, 19))
        self.assertEqual(len(set(BUNKER_NAMES + ENCOUNTER_NAMES)), 27)
        for name in BUNKER_NAMES + ENCOUNTER_NAMES + tuple(L.name_of(p) for p in L.NAMES):
            self.assertIn(name, shipped)
        story = {L.name_of(path) for path in L.NAMES}
        self.assertFalse(story & set(BUNKER_NAMES + ENCOUNTER_NAMES))
        for key in art.V1_ART:
            bmp = art.v1_bmp(key, (ROOT / art.v1_member(key)).read_bytes())
            self.assertEqual((bmp[:2], len(bmp)), (b'BM', art.BMP_BYTES), key)
        with self.assertRaises(ValueError):
            art.v1_bmp('mission21', (ROOT / art.v1_member('mission22')).read_bytes())

    def test_the_defeat_pictures_are_a_pool_of_their_own(self):
        self.assertEqual([L.name_of(path) for path in art.DEFEAT_POOL],
                         [f'curtain_defeat_{name}.bmp' for name in ('aftermath', 'oops', 'rage', 'your_fault')])
        self.assertFalse(set(art.DEFEAT_POOL) & {*art.BUNKER_POOL, *art.ENCOUNTER_POOL, *L.NAMES})

    def test_the_owners_bunker_sources_are_the_pinned_ones(self):
        readme = {'bunker_motor_pool': '8dc8a8d5e0561f289e64fa90502ea802dd68872fc1235fbd53668b217daa26e8',
                  'bunker_sick_bay': 'acb137c24c370110c30db096074f5e0f42c494d246814e9b45e19e106cbe79a5',
                  'bunker_quartermaster': '6ecdf09d7f85f504d18e02503086ca73290020a9e16b088dbf21cf19a7c7e675',
                  'bunker_firing_range': 'ee4a823da2784f8da4ed28c6ceddb201bcfc21a5939d3df2ff9a32acb1c2368c'}
        self.assertEqual({key: art.V1_ART[key][1] for key in readme}, readme)


if __name__ == '__main__':
    unittest.main()
