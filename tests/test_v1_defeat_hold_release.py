"""Release V1 ``campaign_defeat_hold_release``: a Guest holding its own losing result ends after 20 s without the Host's (whole image, qemu).

The native TeamVictory body, the mission end (``0x4fd210``), the chat send (``0x6347f0``), the team-by-name call
(``0x68c610``, which re-enters TeamVictory with the named team) and the copies' memory-readability probe are stand-ins that
count.  Everything between them is the image's own code, with a World, two Player records, GameMain and a Client that satisfy
the copy's own ``scope``.
"""
import struct
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_defeat_hold_release as layer
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_defeat_hold_release')
FAKE = 0xd2e000                     # harness scratch: +0 natives, +4 mission ends, +8 sends, +12 named victories, +16.. pointers
FAKED = ((0x161e09f, 0x10), (0x4fd210, 0x14), (0x6347f0, 0x18), (0x68c610, 0x1c), (0x15543a7, 0x20))
FREEPORT_NATIVE = 0x15c2093         # the Freeport copy's ``native_round``
PATCHES = tuple((at, b'\xff\x25' + struct.pack('<I', FAKE + slot)) for at, slot in FAKED + ((FREEPORT_NATIVE, 0x10),))
R, HOST, GUEST, ENEMY = layer.R, 1, 2, 2
ROUTES = {'story': dict(route=4, R=0xc46800, S=0xc1fd80, A=0xc46000, tick_entry=0x161e119, receive=0x161e9df, next=0x15ce850, magic=0x334e4554),
          'freeport': dict(route=2, R=0x15b8800, S=0xb1fd80, A=0x15b8000, tick_entry=0x15c210d, receive=0x15c2986, next=0x15b4458, magic=0x354e4554)}
COPY = {c['name']: c for c in layer.COPIES}
EXITS = {'finished': 0x4fc178, 'story next': 0x15ce850, 'freeport next': 0x15b4458, 'world built': 0x16e116a}
START, TICK0 = 1000000, 5000

HELPERS = '''tick:
 mov eax,[now]
 ret
native:
 mov eax,[ecx+0x2eb]
 add eax,150
 mov [ecx+0x2d5],eax
 inc dword ptr [0xd2e000]
 ret 4
ender:
 inc dword ptr [0xd2e004]
 inc dword ptr [ecx+0x2d1]
 ret
send:
 inc dword ptr [0xd2e008]
 ret 12
named:
 mov eax,[ecx+0xb]
 sub eax,0x1000
 push eax
 mov ecx,dword ptr [0x8bc564]
 mov eax,0x4fcff0
 call eax
 inc dword ptr [0xd2e00c]
 ret
yes:
 mov eax,1
 ret
'''
DATA = ('now: .long 0\nworld: .zero 0x1000\nworld2: .zero 0x1000\nplayers: .zero 39*0x15d+64\ngamemain: .zero 0x200\n'
        'client: .zero 0x400\nclient2: .zero 0x400\nlink: .zero 0x100\nserver: .zero 0x100\npacket: .zero 0x200\n')


def lines(*items):
    return ''.join(' ' + item + '\n' for item in items)


def client(name, role):
    out = [f'mov dword ptr [{name}],0x824ec0', f'mov dword ptr [{name}+9],0x824d34', f'mov dword ptr [{name}+4],offset link']
    if role == HOST:
        out += [f'mov byte ptr [{name}+0x10b],1', f'mov word ptr [{name}+0x138],1', f'mov dword ptr [{name}+0x130],1',
                f'mov dword ptr [{name}+0x248],offset server', 'mov dword ptr [server],0x825260', 'mov dword ptr [link],0x83366c',
                f'mov dword ptr [link+0x28],offset {name}']
    else:
        out += [f'mov byte ptr [{name}+0x10b],38', f'mov word ptr [{name}+0x138],8', f'mov dword ptr [{name}+0x130],2',
                f'mov dword ptr [{name}+0x248],0', 'mov dword ptr [link],0x832aa4', f'mov dword ptr [link+0x48],offset {name}']
    return out


def setup(copy, role, *, world='world'):
    r = ROUTES[copy]
    out = [f'mov dword ptr [{FAKE + 16 + 4 * i:#x}],offset {name}' for i, name in enumerate(('native', 'ender', 'send', 'named', 'yes'))]
    out += [f'mov dword ptr [{FAKE + 4 * i:#x}],0' for i in range(4)]
    out += [f'mov dword ptr [{COPY[copy]["T"] + 4 * i:#x}],0' for i in range(0x1b0)]
    out += [f'mov dword ptr [{R + 4 * i:#x}],0' for i in range(6)]
    for at, value in ((0x7fc14c, 'offset tick'), (0x948000, 1), (0xd02000, r['route']), (0xc1fe24, 3), (r['R'], 1),
                      (r['R'] + 4, 1), (r['R'] + 16, role), (r['R'] + 20, 'offset client'), (r['R'] + 24, 0x77),
                      (r['R'] + 80, 0x77), (r['S'], 3), (r['S'] + 16, f'offset {world}'), (r['A'], 3),
                      (r['A'] + 4, f'offset {world}'), (0x8bc564, f'offset {world}'), (0x8bc384, 'offset gamemain'),
                      (0xd0e010, 'offset client'), (layer.P + 4, 0)):
        out.append(f'mov dword ptr [{at:#x}],{value}')
    out += [f'mov dword ptr [now],{START}', f'mov dword ptr [{world}+0x2eb],{TICK0}', f'mov byte ptr [{world}+0x7c9],1',
            f'mov dword ptr [{world}+0x7bb],1', f'mov dword ptr [{world}+0x2d1],0', f'mov dword ptr [{world}+0x2d5],0xffffffff',
            f'mov dword ptr [{world}+0x2b9],offset gamemain', f'mov dword ptr [{world}+0x733],offset players',
            f'mov dword ptr [{world}+0x737],offset players+39*0x15d']
    out += [f'mov dword ptr [{world}+0x46d+{i * 18}],{0x1000 + i}' for i in range(9)]
    for index, team in ((1, 1), (2, 2), (38, 8)):
        base = f'players+{index}*0x15d'
        out += [f'mov dword ptr [{base}],0x80942c', f'mov dword ptr [{base}+0x159],2', f'mov byte ptr [{base}+4],1',
                f'mov dword ptr [{base}+0x3b],{index}', f'mov word ptr [{base}+0x39],{team}', f'mov byte ptr [{base}+0x127],0']
    out += ['mov byte ptr [players+2*0x15d+4],0', 'mov dword ptr [gamemain],0x801ac8', 'mov dword ptr [gamemain+0xfe],offset client']
    return lines(*out, *client('client', role))


def report(winner=ENEMY, *, at=0, ticks=0, world='world'):
    """The World reports a result: ``MP - Team Victory`` of ``winner``, ``at`` ms and ``ticks`` World ticks after the start."""
    return lines(f'mov dword ptr [now],{START + at}', f'mov dword ptr [{world}+0x2eb],{TICK0 + ticks}', f'push {winner}',
                 f'mov ecx,offset {world}', 'mov eax,0x4fcff0', 'call eax')


def frame(copy, at, *, ticks=0, world='world', entry=None):
    """One World update's tick hook."""
    return lines(f'mov dword ptr [now],{START + at}', f'mov dword ptr [{world}+0x2eb],{TICK0 + ticks}',
                 f'mov esi,offset {world}', f'jmp {entry or ROUTES[copy]["tick_entry"]:#x}')


def record(copy):
    t = COPY[copy]['T']
    return tuple(f' mov eax,[{at:#x}]' for at in (FAKE, FAKE + 4, FAKE + 8, FAKE + 12, R, t + 32)) \
        + (' mov eax,[world+0x2d5]', ' mov eax,[world+0x2d1]', f' mov eax,[{t + 0x44:#x}]')


NAMES = ('natives', 'ends', 'sends', 'named', 'record', 'state', 'pending', 'rounds', 'refused')


def run(copy, cases, image=AFTER):
    rows = imgemu.run(image, cases, EXITS, record(copy), data=DATA, helpers=HELPERS, patches=PATCHES)
    return [dict(zip(NAMES, row['values']), exit=row['exit']) for row in rows]


class Structure(unittest.TestCase):
    def test_changes_its_five_calls_and_appends_one_page(self):
        spans = {offset(BEFORE, site, size) + k for site, size in layer.HOOK_SPANS for k in range(size)}
        changed = {i for i in range(0x1000, len(BEFORE)) if AFTER[i] != BEFORE[i]}
        self.assertTrue(changed <= spans, sorted(changed - spans)[:8])
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)
        with self.assertRaises(ValueError):
            layer._append(AFTER)


class TheGap(unittest.TestCase):
    """What the accepted code does: the Host looks at its bound before it sends, and the Guest has none."""

    def test_a_host_whose_next_update_is_late_sends_nothing(self):
        for copy in ROUTES:
            with self.subTest(copy):
                late = run(copy, [setup(copy, HOST) + report(), frame(copy, 10000)], BEFORE)[1]
                self.assertEqual((late['exit'], late['sends'], late['ends'], late['state']), ('finished', 0, 1, 3))
                timely = run(copy, [setup(copy, HOST) + report(), frame(copy, 9999)], BEFORE)[1]
                self.assertEqual((timely['exit'], timely['sends'], timely['ends'], timely['state']), (copy + ' next', 1, 0, 1))

    def test_the_guest_holds_its_loss_without_end(self):
        for copy in ROUTES:
            with self.subTest(copy):
                rows = run(copy, [setup(copy, GUEST) + report(), frame(copy, 600000), report(at=900000)], BEFORE)
                for row in rows:
                    self.assertEqual((row['natives'], row['ends'], row['state']), (0, 0, 0))


class Release(unittest.TestCase):
    def test_after_twenty_seconds_once(self):
        for copy in ROUTES:
            with self.subTest(copy):
                rows = run(copy, [setup(copy, GUEST) + report(), frame(copy, 19999), frame(copy, 20000),
                                  frame(copy, 20016), frame(copy, 90000)])
                held, early, end, again, later = rows
                self.assertEqual((held['natives'], held['record'] > 1), (0, True))
                self.assertEqual((early['exit'], early['ends'], early['state']), (copy + ' next', 0, 0))
                self.assertEqual((end['exit'], end['named'], end['natives'], end['ends'], end['sends'], end['record'], end['state']),
                                 ('finished', 1, 1, 1, 0, 1, 3))
                for row in (again, later):
                    self.assertEqual((row['exit'], row['ends'], row['natives'], row['state']), (copy + ' next', 1, 1, 3))

    def test_one_report_is_enough_while_the_host_runs_on(self):
        """A one-shot trigger reports once; the Host's World runs on for hundreds of ticks and its result never arrives."""
        for copy in ROUTES:
            with self.subTest(copy):
                rows = run(copy, [setup(copy, GUEST) + report(), frame(copy, 19999, ticks=299), frame(copy, 20000, ticks=300)])
                self.assertEqual((rows[1]['ends'], rows[2]['ends'], rows[2]['exit']), (0, 1, 'finished'))

    def test_repeated_reports_keep_the_first_time(self):
        cases = [setup('story', GUEST) + report()] + [report(at=1000 * n, ticks=15 * n) for n in range(1, 19)]
        cases += [frame('story', 19999, ticks=300), frame('story', 20000, ticks=300)]
        rows = run('story', cases)
        self.assertEqual((rows[-2]['ends'], rows[-1]['ends'], rows[-1]['exit']), (0, 1, 'finished'))

    def test_from_the_world_updates_own_entry(self):
        rows = run('story', [setup('story', GUEST) + report(), frame('story', 20000, entry=0x4fbf76)])
        self.assertEqual((rows[1]['exit'], rows[1]['ends']), ('finished', 1))

    def test_the_missions_team_victory_action(self):
        """The action of "COOP - Warrior lost" / "COOP - Shared squad lost": the enemy team by name (``0x68c610``)."""
        action = lines('mov dword ptr [packet+0xb],0x1002', 'mov ecx,offset packet', 'mov eax,0x68c610', 'call eax')
        rows = run('story', [setup('story', GUEST) + action, frame('story', 19999), frame('story', 20000)])
        self.assertEqual((rows[0]['natives'], rows[0]['record'] > 1), (0, True))
        self.assertEqual((rows[1]['ends'], rows[2]['ends'], rows[2]['natives'], rows[2]['exit']), (0, 1, 1, 'finished'))

    def test_a_host_result_after_the_end_is_consumed_and_ignored(self):
        for copy in ROUTES:
            with self.subTest(copy):
                packet = lines('mov dword ptr [packet],0x12e', f'mov dword ptr [packet+16],{ROUTES[copy]["magic"]}',
                               'push 0x104', 'push offset packet', 'mov ecx,offset client',
                               f'mov eax,{ROUTES[copy]["receive"]:#x}', 'call eax')
                rows = run(copy, [setup(copy, GUEST) + report(), frame(copy, 20000), packet, frame(copy, 20100)])
                self.assertEqual((rows[2]['exit'], rows[2]['refused'], rows[2]['ends'], rows[2]['sends'], rows[2]['state']),
                                 ('returned', 1, 1, 0, 3))
                self.assertEqual((rows[3]['ends'], rows[3]['natives']), (1, 1))


class Unchanged(unittest.TestCase):
    def test_the_one_team_rule_is_not_held(self):
        """Squad wiped as the stock rules see it (``0x4fd320``): the rule marks the round as played before it reports, so the
        copy's ``scope`` is already over and the Guest ends by itself, as before.  The held results are the missions' own
        ``MP - Team Victory`` actions ("COOP - Shared squad lost", "COOP - Warrior lost", scripted failures)."""
        wiped = lines('mov byte ptr [players+1*0x15d+4],0', 'mov byte ptr [players+38*0x15d+4],0',
                      'mov byte ptr [players+2*0x15d+4],1', 'mov ecx,offset world', 'mov eax,0x4fd320', 'call eax')
        cases = [setup('story', GUEST) + wiped, frame('story', 25000)]
        before, after = run('story', cases, BEFORE), run('story', cases, AFTER)
        for old, new in zip(before, after):
            old.pop('record'), new.pop('record')
            self.assertEqual(old, new)
        self.assertEqual((after[0]['natives'], after[1]['ends']), (1, 0))

    def test_ordinary_defeat_on_both_sides(self):
        """The Host sends, is acknowledged and finishes; the Guest applies the queued result: identical with and without."""
        for copy in ROUTES:
            t = COPY[copy]['T']
            host = [setup(copy, HOST) + report(), frame(copy, 16), frame(copy, 300),
                    lines(f'mov dword ptr [{t + 52:#x}],1') + frame(copy, 320)]
            queued = lines(f'mov dword ptr [{t + 0x144:#x}],{ENEMY}', f'mov dword ptr [{t + 136:#x}],1')
            guest = [setup(copy, GUEST) + report(), queued + frame(copy, 100), frame(copy, 30000)]
            for cases in (host, guest):
                with self.subTest(copy=copy, side=len(cases)):
                    before, after = run(copy, cases, BEFORE), run(copy, cases, AFTER)
                    for old, new in zip(before, after):
                        old.pop('record'), new.pop('record')
                        self.assertEqual(old, new)
                    self.assertEqual((after[-1]['ends'], after[-1]['state']), (1, 3))

    def test_a_victory_is_never_held_or_touched(self):
        for copy in ROUTES:
            for role in (HOST, GUEST):
                for winner in (1, 8):
                    with self.subTest(copy=copy, role=role, winner=winner):
                        rows = run(copy, [setup(copy, role) + report(winner), frame(copy, 25000)])
                        self.assertEqual((rows[0]['natives'], rows[0]['record']), (1, 0))
                        if role == GUEST:
                            self.assertEqual((rows[1]['ends'], rows[1]['named'], rows[1]['state']), (0, 0, 0))

    def test_a_victory_after_a_held_loss_stays_a_victory(self):
        won = lines('mov byte ptr [players+1*0x15d+0x127],1', 'mov byte ptr [players+38*0x15d+0x127],1')
        rows = run('story', [setup('story', GUEST) + report(), report(1, at=500) + won, frame('story', 30000)])
        self.assertEqual((rows[2]['ends'], rows[2]['named'], rows[2]['natives'], rows[2]['pending']), (0, 0, 1, TICK0 + 150))

    def test_the_host_keeps_no_record(self):
        rows = run('story', [setup('story', HOST) + report(), frame('story', 30000)])
        self.assertEqual([row['record'] for row in rows], [0, 0])


class OtherEnding(unittest.TestCase):
    """The Guest's game knows the mission is ending otherwise, while the Host may have dropped the loss: no defeat of its own."""

    def cases(self):
        world = 'offset world'
        yield 'debrief of a story success', [(0xc46fc0, 1), (0xc46fc4, world)]
        yield 'debrief of a Freeport success', [(0x15b8fc0, 1), (0x15b8fc4, world)]
        yield 'silent ending', [(layer.silent.E, 1), (layer.silent.E + 4, world)]
        yield "the Host's committed end received", [(layer.paired.R + 12, 1), (layer.paired.R + 4, world)]
        yield 'encounter exit agreed', [(layer.EXIT, 3), (layer.EXIT + 4, world)]
        yield 'co-op transition running', [(layer.paired.J, 5)]

    def held_then(self, words, extra=''):
        state = lines(*(f'mov dword ptr [{at:#x}],{value}' for at, value in words)) + extra
        rows = run('story', [setup('story', GUEST) + report(), state + frame('story', 25000),
                             lines(*(f'mov dword ptr [{at:#x}],0' for at, _ in words)) + 'mov byte ptr [world+0x517],0\n'
                             ' mov dword ptr [gamemain+0x19e],0\n' + frame('story', 25100)])
        self.assertEqual((rows[1]['ends'], rows[1]['named'], rows[1]['state']), (0, 0, 0))
        self.assertEqual((rows[2]['ends'], rows[2]['exit']), (1, 'finished'))

    def test_records_of_an_ending_of_this_world(self):
        for name, words in self.cases():
            with self.subTest(name):
                self.held_then(words)

    def test_end_mission_pending(self):
        self.held_then([], ' mov dword ptr [gamemain+0x19e],1\n')

    def test_brain_extractor_used(self):
        self.held_then([], ' mov byte ptr [world+0x517],1\n')

    def test_a_record_of_another_world_does_not_count(self):
        for name, words in self.cases():
            if name == 'co-op transition running':
                continue
            with self.subTest(name):
                other = [(at, 'offset world2' if value == 'offset world' else value) for at, value in words]
                state = lines(*(f'mov dword ptr [{at:#x}],{value}' for at, value in other))
                rows = run('story', [setup('story', GUEST) + report(), state + frame('story', 25000)])
                self.assertEqual((rows[1]['ends'], rows[1]['exit']), (1, 'finished'))


class EarlierWorld(unittest.TestCase):
    """The World's address is used again: what an earlier World left in the records of an ending does not count for the new one."""

    BUILT = lines('mov esi,offset world', 'mov ebx,1', f'jmp {layer.INIT_SITE:#x}')

    def left(self, address=None, word=0, value=1, world='offset world'):
        records = ((0x15b8fc0, 0, 1), (0xc46fc0, 0, 1), (layer.silent.E, 0, 4), (layer.paired.R, 12, 1), (layer.EXIT, 0, 3))
        if address is not None:
            records = ((address, word, value),)
        return lines(*(f'mov dword ptr [{a + w:#x}],{v}' for a, w, v in records),
                     *(f'mov dword ptr [{a + 4:#x}],{world}' for a, _, _ in records))

    def test_every_record_of_the_release_is_covered(self):
        self.assertEqual([a for a, *_ in layer.ENDING], [0x15b8fc0, 0xc46fc0, layer.silent.E, layer.paired.R, layer.EXIT])

    def test_a_stale_record_does_not_hold_the_guest(self):
        for address, word, value in ((0x15b8fc0, 0, 1), (0xc46fc0, 0, 1), (layer.silent.E, 0, 4), (layer.silent.E, 0, 5),
                                     (layer.paired.R, 12, 1), (layer.EXIT, 0, 3)):
            for copy in ROUTES:
                with self.subTest(record=hex(address), value=value, copy=copy):
                    rows = run(copy, [self.left(address, word, value) + self.BUILT, setup(copy, GUEST) + report(),
                                      frame(copy, 20000)])
                    self.assertEqual(rows[0]['exit'], 'world built')
                    self.assertEqual((rows[2]['ends'], rows[2]['exit']), (1, 'finished'))

    def test_the_same_record_written_in_this_world_refuses(self):
        for address, word, value in ((0x15b8fc0, 0, 1), (0xc46fc0, 0, 1), (layer.silent.E, 0, 4), (layer.paired.R, 12, 1),
                                     (layer.EXIT, 0, 3)):
            with self.subTest(record=hex(address)):
                rows = run('story', [self.left() + self.BUILT, setup('story', GUEST) + report(),
                                     self.left(address, word, value) + frame('story', 25000)])
                self.assertEqual((rows[2]['ends'], rows[2]['named']), (0, 0))

    def worlds_after_a_built_world(self, world, handoff_role=0):
        """The five records' World words after ``world`` was left in them and the World ``world`` was built."""
        words = tuple(f' mov eax,[{a + 4:#x}]' for a, *_ in layer.ENDING) + (' mov eax,[0x15b8fc0]', f' mov eax,[{layer.silent.E:#x}]',
                                                                             ' mov eax,offset world')
        before = lines(f'mov dword ptr [{layer.paired.B + 16:#x}],{handoff_role}')
        rows = imgemu.run(AFTER, [before + self.left(world=world) + self.BUILT], EXITS, words, data=DATA, helpers=HELPERS, patches=PATCHES)
        self.assertEqual(rows[0]['exit'], 'world built')
        return rows[0]['values']

    def test_only_the_world_word_is_taken_out(self):
        values = self.worlds_after_a_built_world('offset world')
        self.assertEqual(values[:7], [0, 0, 0, 0, 0, 1, 4])

    def test_a_guest_that_followed_a_handoff_clears_too(self):
        self.assertEqual(self.worlds_after_a_built_world('offset world', handoff_role=38)[:5], [0, 0, 0, 0, 0])

    def test_another_worlds_record_stays(self):
        values = self.worlds_after_a_built_world('offset world2')
        self.assertNotEqual(values[0], values[-1])
        self.assertEqual(len(set(values[:5])), 1)
        self.assertTrue(values[0])

    def test_a_host_after_its_handoff_keeps_them(self):
        values = self.worlds_after_a_built_world('offset world', handoff_role=HOST)
        self.assertEqual(values[:5], [values[-1]] * 5)


class NotReleased(unittest.TestCase):
    def check(self, between, *, at=25000, ticks=0, copy='story'):
        rows = run(copy, [setup(copy, GUEST) + report(), between + frame(copy, at, ticks=ticks)])
        self.assertEqual((rows[1]['ends'], rows[1]['named'], rows[1]['natives'], rows[1]['state']), (0, 0, 0, 0))

    def test_session_lost_during_the_hold(self):
        for name, change in (('the Guest is alone', 'mov dword ptr [client+0x130],1'),
                             ('no Client', 'mov dword ptr [gamemain+0xfe],0'),
                             ('no co-op', 'mov dword ptr [0x948000],0')):
            with self.subTest(name):
                self.check(lines(change))

    def test_another_client_or_session(self):
        other = lines(*client('client2', GUEST), 'mov dword ptr [gamemain+0xfe],offset client2',
                      'mov dword ptr [0xc46814],offset client2', 'mov dword ptr [0xd0e010],offset client2')
        self.check(other)
        self.check(lines('mov dword ptr [0xc46818],0x78', 'mov dword ptr [0xc46850],0x78'))

    def test_another_world(self):
        move = lines('mov esi,offset world', 'mov edi,offset world2', 'mov ecx,0x400', 'cld', 'rep movsd',
                     'mov dword ptr [0x8bc564],offset world2', 'mov dword ptr [0xc1fd90],offset world2',
                     'mov dword ptr [0xc46004],offset world2')
        rows = run('story', [setup('story', GUEST) + report(), move + frame('story', 25000, world='world2')])
        self.assertEqual((rows[1]['ends'], rows[1]['named'], rows[1]['natives']), (0, 0, 0))

    def test_a_world_built_at_the_same_address(self):
        built = lines('mov esi,offset world', 'xor ebx,ebx', f'jmp {layer.INIT_SITE:#x}')
        rows = run('story', [setup('story', GUEST) + report(), built, frame('story', 25000)])
        self.assertEqual((rows[1]['exit'], rows[1]['record']), ('world built', 0))
        self.assertEqual((rows[2]['ends'], rows[2]['named']), (0, 0))

    def test_while_a_load_of_the_host_is_followed(self):
        for state in (1, 2, 3, 5):
            with self.subTest(state=state):
                self.check(lines(f'mov dword ptr [{layer.P + 4:#x}],{state}'))
        failed = run('story', [setup('story', GUEST) + report(),
                               lines(f'mov dword ptr [{layer.P + 4:#x}],13') + frame('story', 25000)])
        self.assertEqual(failed[1]['ends'], 1)

    def test_a_loss_that_was_gone_counts_anew(self):
        rows = run('story', [setup('story', GUEST) + report(), report(at=60000, ticks=900), frame('story', 60016, ticks=900),
                             frame('story', 79999, ticks=900), frame('story', 80000, ticks=900)])
        self.assertEqual([row['ends'] for row in rows], [0, 0, 0, 0, 1])

    def test_an_end_already_pending(self):
        rows = run('story', [setup('story', GUEST) + report(), lines('mov byte ptr [players+1*0x15d+0x127],1',
                                                                    'mov dword ptr [world+0x2d5],9000') + frame('story', 25000)])
        self.assertEqual((rows[1]['ends'], rows[1]['named'], rows[1]['pending']), (0, 0, 9000))


if __name__ == '__main__':
    unittest.main()
