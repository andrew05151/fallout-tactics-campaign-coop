"""V1.2 ``campaign_recruit_pool_lost_companion``: a Stitch or Farsight who died before the first visit to Bunker Alpha is not added to
the recruit pool there.  The shipped bytes of the pool layer and this one under qemu-i386 (whole image), from the pool's hook
(``0x15ff050``, key and operation as the Bunker's script add passes them), with the game's roster checks and the three native methods faked.

A companion who died in Mission 1 and one who died in an encounter on the first journey leave the same state (in neither squad, no record),
so one case stands for both.
"""
import struct
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_recruit_pool_lost_companion as L
from tools import campaign_terminal_recruit_pool as pool
from tools.campaign_session_lifecycle import offset

LAYER = 'campaign_recruit_pool_lost_companion'
D, S, COOP, CONTEXT, WORLD, GAMEMAIN = pool.DATA, 0xa1fd80, 0x948000, 0xd02000, 0x8bc564, 0x8bc384
CAMPAIGN_POINTER = 0x8bdd2c
ENTRY, NATIVE_SET, NATIVE_SNAPSHOT, STRING = 0x15ff050, 0x6a6b00, 0x6a7050, 0x6c8bf0
# Where the faked methods count, inside the reserved state block (not this layer's: it keeps no state).
ADDED, SNAPSHOTS, SNAPSHOT_ID, ACTION, CHARS = 0xd2c3f0, 0xd2c3f4, 0xd2c3f8, 0xd2c3fc, 0xd2c40c
REMOVE_LITERAL = 0x89dee0
HM09, HF03, HF11 = 'entities/recruits/hm09.ent', 'entities/recruits/hf03.ent', 'entities/recruits/hf11.ent'
KEYS = {'hm09': HM09, 'hf03': HF03, 'hf11': HF11, 'main': 'entities/special/prefab/hm01.ent', 'add': 'add', 'remove': 'remove'}


def word(address):
    return struct.pack('<I', address)


def fakes():
    roster = pool.roster.code()[1]
    return ((roster['resolve'], b'\xc3'),                                  # an actor's handle is its address
            (roster['validate'], b'\xb8\x01\x00\x00\x00\xc3'), (roster['readable'], b'\xb8\x01\x00\x00\x00\xc3'),
            (NATIVE_SET, b'\xff\x05' + word(ADDED) + b'\xc2\x08\x00'),
            (NATIVE_SNAPSHOT, b'\xff\x05' + word(SNAPSHOTS) + b'\x8b\x44\x24\x04\xa3' + word(SNAPSHOT_ID) + b'\xc2\x08\x00'),
            (STRING, b'\x8b\x44\x24\x04\xa3' + word(ACTION) + b'\xc7\x01' + word(CHARS) + b'\x8b\xc1\xc2\x08\x00'))


def qstring(name, text):
    units = ','.join(str(ord(c)) for c in text + '\0')
    return f' .long 1,0,{len(text)}\ns_{name}: .word {units}\n .balign 4\n'


DATA = (''.join(qstring(name, text) for name, text in KEYS.items())
        + 'key_ref: .long 0\naction_ref: .long 0\nworld: .zero 0x800\nplayers: .zero 349*39\ngamemain: .zero 0x120\nclient: .zero 0x300\n'
        # a recorded dead recruit keeps its saved Actor: the object the pool layer checks before it honours the record
        + ' .long 20\nstream_body: .ascii "<entity>\\0" "2\\0"\n .long 5\n .ascii "Actor"\n .balign 4\n'
        + 'stream: .long 0x7fde04,1,0,stream_body,20\n'
        + 'campaign: .zero 0x200\nrecords: .zero 8\nrecord: .zero 20\nhead1: .zero 4\nhead38: .zero 4\n'
        + 'node1a: .zero 12\nnode1b: .zero 12\nnode38a: .zero 12\nnode38b: .zero 12\n'
        + ''.join(f'actor_{name}: .zero 0x300\n' for name in ('hm09', 'hf03', 'hf11', 'main')))


def case(add, *, host=('main',), guest=('main',), record=None, op='add', role=1, coop=1, context=1, gamemode=0x801ac8):
    """One script add of ``add`` in an admitted Bunker with these two squads and, if given, one record (name, status)."""
    text = (f' mov dword ptr [{COOP:#x}],{coop}\n mov dword ptr [{CONTEXT:#x}],{context}\n mov dword ptr [{S:#x}],3\n'
            f' mov dword ptr [{S + 164:#x}],3\n mov dword ptr [{S + 16:#x}],offset world\n mov dword ptr [{S + 20:#x}],offset client\n'
            f' mov dword ptr [{WORLD:#x}],offset world\n mov byte ptr [world+0x60],1\n mov dword ptr [world+0x733],offset players\n'
            f' mov dword ptr [{GAMEMAIN:#x}],offset gamemain\n mov dword ptr [gamemain],{gamemode:#x}\n'
            f' mov dword ptr [gamemain+0xfe],offset client\n mov dword ptr [client],0x824ec0\n mov byte ptr [client+0x10b],{role}\n'
            f' mov dword ptr [{CAMPAIGN_POINTER:#x}],offset campaign\n mov dword ptr [campaign+0x181],offset records\n'
            f' mov dword ptr [{CHARS - 12:#x}],100\n'
            + ''.join(f' mov dword ptr [{a:#x}],0\n' for a in (ADDED, SNAPSHOTS, SNAPSHOT_ID, ACTION))
            + ''.join(f' mov dword ptr [{D + k:#x}],0\n' for k in range(0, 128, 4))
            + ''.join(f' mov dword ptr [actor_{n}+0x199],offset s_{n}\n' for n in ('hm09', 'hf03', 'hf11', 'main')))
    for index, squad, label in ((1, host, 'a'), (38, guest, 'b')):
        nodes = [f'node{index}a', f'node{index}b'][:len(squad)]
        text += (f' mov dword ptr [players+{index * 349 + 0x4b}],offset head{index}\n mov dword ptr [players+{index * 349 + 0x4f}],'
                 f'{len(squad)}\n')
        previous = f'head{index}'
        for node, name in zip(nodes, squad):
            text += f' mov dword ptr [{previous}],offset {node}\n mov dword ptr [{node}+8],offset actor_{name}\n'
            previous = node
        text += f' mov dword ptr [{previous}],offset head{index}\n'
    if record is None:
        text += ' mov dword ptr [records],offset records\n mov dword ptr [records+4],offset records\n'
    else:
        name, status = record
        text += (' mov dword ptr [records],offset record\n mov dword ptr [records+4],offset record\n'
                 ' mov dword ptr [record],offset records\n mov dword ptr [record+4],offset records\n'
                 ' mov dword ptr [record+8],offset stream\n'
                 f' mov dword ptr [record+12],{status}\n mov dword ptr [record+16],offset s_{name}\n')
    return (text + f' mov dword ptr [key_ref],offset s_{add}\n mov dword ptr [action_ref],offset s_{op}\n'
            f' push offset action_ref\n push offset key_ref\n mov ecx,offset campaign\n call {ENTRY:#x}\n')


RECORD = (f' mov eax,[{ADDED:#x}]', f' mov eax,[{SNAPSHOTS:#x}]', f' mov eax,[{ACTION:#x}]', f' mov eax,[{SNAPSHOT_ID:#x}]',
          ' mov eax,offset actor_hm09', ' mov eax,offset actor_hf03', f' mov eax,[{D + 56:#x}]')


def images():
    return release_v1_images(LAYER)


def run(cases, image=None):
    """Each case as 'added' (the native add ran), 'taken' (the squad member recorded as in a squad) or 'nothing'."""
    rows = imgemu.run(image or images()[1], cases, (), RECORD, data=DATA, patches=fakes())
    out = []
    for row in rows:
        added, snapshots, action, who, hm09, hf03, dead_kept = row['values']
        assert (row['exit'], row['stack']) == ('returned', 0), row
        if (added, snapshots) == (1, 0):
            out.append('added')
        elif (added, snapshots) == (0, 1) and action == REMOVE_LITERAL:
            out.append('taken ' + {hm09: 'hm09', hf03: 'hf03'}[who])
        elif (added, snapshots) == (0, 0):
            out.append('nothing, recorded dead' if dead_kept else 'nothing')
        else:
            raise AssertionError(row)
    return out


class Structure(unittest.TestCase):
    def test_changes_only_its_site_and_appends_one_page(self):
        before, after = images()
        at = offset(before, L.SITE, len(L.OLD))
        changed = {i for i, (a, b) in enumerate(zip(before, after)) if a != b and i >= 0x1000}
        self.assertTrue(changed)
        self.assertLessEqual(changed, set(range(at, at + len(L.OLD))))
        self.assertEqual(len(after) - len(before), 4096)
        with self.assertRaises(ValueError):
            L._append(after)


class Decision(unittest.TestCase):
    def test_a_companion_in_neither_squad_without_a_record_is_not_added(self):
        cases = [case('hf03', guest=('main', 'hm09')), case('hm09', guest=('main', 'hf03')),       # one dead
                 case('hf03'), case('hm09'),                                                       # both dead
                 case('hf03', host=('main', 'hm09'), guest=())]                                    # the Guest's squad is gone
        self.assertEqual(run(cases), ['nothing'] * 5)
        # before this layer each was added: the offered-again companion
        self.assertEqual(run(cases, images()[0]), ['added'] * 5)

    def test_a_living_companion_of_either_player_is_recorded_as_taken_as_before(self):
        cases = [case('hf03', guest=('main', 'hf03')), case('hm09', host=('main', 'hm09')), case('hm09', guest=('hm09', 'hf03')),
                 case('hf03', guest=('hm09', 'hf03')), case('hf03', host=('hf03',), guest=())]
        expected = ['taken hf03', 'taken hm09', 'taken hm09', 'taken hf03', 'taken hf03']
        self.assertEqual(run(cases), expected)
        self.assertEqual(run(cases, images()[0]), expected)

    def test_an_existing_record_is_decided_as_before(self):
        cases = [case('hf03', record=('hf03', 0)), case('hf03', record=('hf03', 2)), case('hm09', record=('hm09', 3)),
                 case('hf03', record=('hf03', 2), guest=('hf03',))]
        expected = ['added', 'added', 'nothing, recorded dead', 'taken hf03']
        self.assertEqual(run(cases), expected)
        self.assertEqual(run(cases, images()[0]), expected)
        # the record of the other companion is no record of this one
        self.assertEqual(run([case('hf03', record=('hm09', 3))]), ['nothing'])

    def test_other_recruits_and_other_operations_are_unchanged(self):
        cases = [case('hf11'), case('hf03', op='remove'), case('hm09', op='remove')]
        self.assertEqual(run(cases), ['added'] * 3)
        self.assertEqual(run(cases, images()[0]), ['added'] * 3)

    def test_both_games_decide_the_same(self):
        squads = (dict(), dict(guest=('main', 'hf03')), dict(host=('main', 'hm09'), guest=('hf03',)), dict(record=('hf03', 0)))
        cases = [case(add, role=role, **squad) for role in (1, 38) for squad in squads for add in ('hm09', 'hf03', 'hf11')]
        got = run(cases)
        self.assertEqual(got[:len(got) // 2], got[len(got) // 2:])
        self.assertEqual(got[:6], ['nothing', 'nothing', 'added', 'nothing', 'taken hf03', 'added'])

    def test_it_does_not_run_outside_a_co_op_bunker(self):
        cases = [case('hf03', coop=0), case('hf03', context=0), case('hf03', context=4), case('hf03', gamemode=0x801000),
                 case('hf03', role=2)]
        self.assertEqual(run(cases), ['added'] * 5)
        self.assertEqual(run(cases, images()[0]), ['added'] * 5)


if __name__ == '__main__':
    unittest.main()
