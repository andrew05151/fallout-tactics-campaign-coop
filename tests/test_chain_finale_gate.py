"""M16-M20: the end of the Calculator (``campaign_finale_gate``) on the composed image under qemu-i386.

The film action's stock step, the turn gate, the Save writer's call and the shared Warrior-loss condition with the original ``alive`` test run as emitted; the
film's start, the previous turn request and the previous Save writer are replaced by counting stubs.  A missing toolchain fails the test (never skipped).
"""
import struct
import unittest

from tests.layer_base import before, imgemu
from tools import campaign_finale_gate as X
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

W = X.W
STARTS, TURNS, SAVES = (X.alpha5.BLOCK + 0x7c0 + 4 * i for i in range(3))                    # test counters (loader-zeroed block, free)
SLOT = X.alpha5.BLOCK + 0x7d0
NEXT_TURN, NEXT_SAVE = X.TURN + 5, X.SAVE + 5
CONDITION, WARRIOR, OTHER = 0x691bf0, 0x00050003, 0x00060002
SELECTOR = f'FOTCoopWarrior:{WARRIOR:08X}'
DATA = f'''
world: .zero 0x900
client: .zero 0x300
game: .zero 0x200
action: .zero 64
sentinel: .long node_a, node_b
 .zero 16
node_a: .long node_b, sentinel
 .zero 64
node_b: .long sentinel, node_a
 .zero 64
handles: .zero 128
server: .zero 0x200
roster: .long seat_a, seat_b
 .zero 16
seat_a: .long seat_b, roster
 .zero 64
seat_b: .long roster, seat_a
 .zero 64
warrior: .zero 0x1200
other: .zero 0x1200
results: .zero 64
condition: .long 0
 .long selector
 .byte 2
 .long 0
 .balign 4
 .long 1,{len(SELECTOR)},{len(SELECTOR)}
selector: .byte {','.join(str(b) for b in (SELECTOR + chr(0)).encode('utf-16-le'))}
'''
HELPERS = f'''
readable_stub:
 xor eax,eax
 ret 8
start_stub:
 inc dword ptr [{STARTS:#x}]
 ret
turn_stub:
 inc dword ptr [{TURNS:#x}]
 mov al,1
 ret
save_stub:
 inc dword ptr [{SAVES:#x}]
 mov al,1
 ret {X.SAVE_ARGUMENTS}
'''


def setup(*, coop=1, context=3, story=26, mp=1, w=(0, 0, 0), tick=1000, own=1, peer=1, count=2, extracted=0, started=0, server=1, seats=(1, 1),
          gone=0):
    lines = [f' mov dword ptr [{a:#x}],{v}' for a, v in (
        (X.COOP, coop), (X.CONTEXT, context), (X.STORY, story), (STARTS, 0), (TURNS, 0), (SAVES, 0),
        (W, w[0]), (W + 8, w[2]), (W + 12, 0), (W + 16, 0), (W + 20, 0), (W + 24, 0), (W + 28, gone))]
    lines += [f' mov dword ptr [{X.WORLD:#x}],offset world', f' mov dword ptr [{W + 4:#x}],{"offset world" if w[1] == 1 else w[1]}',
              f' mov byte ptr [world+{X.MULTIPLAYER:#x}],{mp}', f' mov dword ptr [world+{X.TICK:#x}],{tick}',
              f' mov dword ptr [{X.GAME:#x}],offset game', ' mov dword ptr [game+0xfe],offset client',
              f' mov byte ptr [world+{X.EXTRACTED:#x}],{extracted}', ' mov byte ptr [world+0x319],0',
              ' mov dword ptr [0x7fc13c],offset readable_stub',
              f' mov dword ptr [{SLOT:#x}],offset start_stub', f' mov dword ptr [{SLOT + 4:#x}],offset turn_stub',
              f' mov dword ptr [{SLOT + 8:#x}],offset save_stub',
              f' mov dword ptr [client+0x146],{count}', ' mov dword ptr [client+0x142],offset sentinel', ' mov dword ptr [client+0x130],0x1111',
              f' mov byte ptr [client+0x104],{own}',
              # the Host's Server and its own member list (seat +8 and +0xf: an active member)
              f' mov dword ptr [client+{X.SERVER:#x}],{"offset server" if server else 0}', f' mov dword ptr [server],{X.message.SERVER_VTABLE:#x}',
              ' mov dword ptr [server+0xdb],offset roster', ' mov byte ptr [seat_a+8],1', ' mov byte ptr [seat_b+8],1',
              f' mov byte ptr [seat_a+0xf],{seats[0]}', f' mov byte ptr [seat_b+0xf],{seats[1]}',
              # the ring: the partner's record first or second does not matter; here the own one is first
              ' mov dword ptr [node_a+0x35],0x1111', ' mov dword ptr [node_b+0x35],0x2222', f' mov byte ptr [node_b+9],{peer}', ' mov byte ptr [node_a+9],77',
              f' mov dword ptr [action],{X.FILM_TABLE:#x}', f' mov byte ptr [action+4],{started}', ' mov byte ptr [action+5],0', ' mov byte ptr [action+6],1',
              ' mov dword ptr [action+7],0']
    return '\n'.join(lines) + '\n'


REGISTERS = ' mov ebx,0x33333333\n mov ebp,0x55555555\n'
FILM = REGISTERS + ' mov esi,0x44444444\n mov edi,0x66666666\n mov ecx,offset action\n mov eax,[ecx]\n call dword ptr [eax+0x28]\n movzx eax,al\n mov [results],eax\n'
TURN = REGISTERS + f' mov esi,offset world\n mov edi,offset client\n mov ecx,edi\n jmp {X.TURN:#x}\n'
SAVE = REGISTERS + f' mov esi,0x44444444\n mov edi,0x66666666\n push 5\n push 4\n push 3\n push 2\n push 1\n mov ecx,0x77777777\n jmp {X.SAVE:#x}\n'
WORDS = [f' mov eax,[{W + 4 * i:#x}]' for i in range(7)]
RECORD = WORDS + [' movzx eax,byte ptr [regs]', ' mov eax,[results]', ' movzx eax,byte ptr [action+4]',
                  f' mov eax,[{STARTS:#x}]', f' mov eax,[{TURNS:#x}]', f' mov eax,[{SAVES:#x}]',
                  ' mov eax,[regs+12]', ' mov eax,[regs+20]', ' mov eax,[regs+24]', ' mov eax,offset world', ' mov eax,[regs+28]', ' mov eax,offset client',
                  ' mov eax,[results+4]', ' mov eax,[results+8]', f' mov eax,[{W + 28:#x}]']
NAMES = ('state', 'w_world', 'w_tick', 'refusals', 'waits', 'releases', 'saves_refused', 'al', 'finished', 'started', 'starts', 'turns', 'saves',
         'ebx', 'ebp', 'esi', 'world', 'edi', 'client', 'trace', 'trace2', 'gone')


class FinaleGate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = before('campaign_finale_gate')
        cls.image = X._append(cls.base)
        prior = X.verify(cls.base)
        jump = lambda i: b'\xff\x25' + struct.pack('<I', SLOT + 4 * i)
        cls.patches = [(X.EXECUTE, jump(0)), (prior[X.TURN], jump(1)), (prior[X.SAVE], jump(2))]

    def run_cases(self, *cases):
        rows = imgemu.run(self.image, list(cases), {'turn': NEXT_TURN, 'save': NEXT_SAVE}, RECORD, data=DATA, helpers=HELPERS, patches=self.patches)
        return [dict(zip(NAMES, r['values']), exit=r['exit'], stack=r['stack']) for r in rows]

    # -- the image ------------------------------------------------------------------------------------------------------------------------------
    def test_one_page_three_sites_and_a_second_application_is_refused(self):
        self.assertEqual(len(self.image) - len(self.base), hotfix.PAGE)
        with self.assertRaises(ValueError):
            X._append(self.image)
        spans = [(offset(self.base, a, n), n) for a, n in X.HOOK_SPANS]
        changed = [i for i in range(0x1000, len(self.base)) if self.base[i] != self.image[i]]
        self.assertTrue(changed)
        self.assertEqual([i for i in changed if not any(a <= i < a + n for a, n in spans)], [])

    # -- the film action ------------------------------------------------------------------------------------------------------------------------
    def test_the_first_attempt_is_always_refused_and_the_next_one_after_a_release_starts_the_film(self):
        first, settled, released, late, other = self.run_cases(
            setup(own=26, peer=25) + FILM, setup(own=1, peer=1) + FILM, setup(w=(2, 1, 999)) + FILM, setup(w=(2, 1, 998)) + FILM, setup(w=(2, 0x1234, 999)) + FILM)
        for row in (first, settled, late, other):            # also with both bytes at rest: the two games must not differ in this answer
            self.assertEqual((row['finished'], row['started'], row['starts']), (0, 0, 0))
            self.assertEqual((row['state'], row['w_world'], row['w_tick'], row['refusals']), (1, row['world'], 1000, 1))
        self.assertEqual((released['started'], released['starts'], released['state'], released['refusals']), (1, 1, 0, 0))
        for row in (first, released):
            self.assertEqual((row['exit'], row['stack']), ('returned', 0))

    def test_every_other_film_and_a_started_one_are_stock(self):
        rows = self.run_cases(*(setup(**change) + FILM for change in (dict(story=24), dict(story=0), dict(context=2), dict(coop=0), dict(mp=0))))
        for row in rows:
            self.assertEqual((row['started'], row['starts'], row['state'], row['refusals']), (1, 1, 0, 0))
        running, = self.run_cases(setup(started=1) + FILM)
        self.assertEqual((running['starts'], running['state'], running['refusals']), (0, 0, 0))

    # -- the turn gate ------------------------------------------------------------------------------------------------------------------------
    def test_no_turn_until_both_ready_bytes_are_at_rest(self):
        waiting = [(25, 24), (26, 25), (26, 27), (27, 26), (27, 1), (1, 26), (1, 27), (1, 19), (1, 2), (1, 3), (1, 0), (19, 19)]
        for row in self.run_cases(*(setup(w=(1, 1, 999), own=a, peer=b) + TURN for a, b in waiting)):
            self.assertEqual((row['exit'], row['al'], row['turns'], row['state'], row['waits']), ('turn', 0, 0, 1, 1))
            self.assertEqual((row['ebx'], row['ebp'], row['esi'], row['edi'], row['stack']), (0x33333333, 0x55555555, row['world'], row['client'], 0))
        for row in self.run_cases(*(setup(w=(1, 1, 999), own=1, peer=b) + TURN for b in (1, 4, 5, 18))):
            self.assertEqual((row['exit'], row['al'], row['turns'], row['state'], row['releases']), ('turn', 1, 1, 2, 1))
            self.assertEqual((row['ebx'], row['ebp'], row['esi'], row['edi'], row['stack']), (0x33333333, 0x55555555, row['world'], row['client'], 0))

    def test_without_a_partner_turns_go_on_and_the_film_stays_unstarted(self):
        alone, film = self.run_cases(setup(w=(1, 1, 999), own=26, peer=25, count=1) + TURN, setup(w=(1, 1, 999), own=26, count=1) + FILM)
        self.assertEqual((alone['al'], alone['turns'], alone['state'], alone['releases']), (1, 1, 1, 0))
        self.assertEqual((film['starts'], film['started'], film['state']), (0, 0, 1))

    def test_the_host_goes_on_when_its_server_has_lost_the_partner_whose_leave_record_still_waits_for_a_turn(self):
        """Native finding: the Client's list keeps the Guest (two members, byte 25) until a turn runs the leave record."""
        G = X.GONE
        wait, last, go, back = self.run_cases(*(setup(w=(1, 1, 999), own=26, peer=25, seats=s, gone=n) + TURN for s, n in (((1, 0), 0), ((1, 0), G - 2), ((1, 0), G - 1), ((1, 1), G - 1))))
        for row in (wait, last, back):
            self.assertEqual((row['al'], row['turns'], row['state'], row['waits']), (0, 0, 1, 1))
        self.assertEqual((go['al'], go['turns'], go['state'], go['releases']), (1, 1, 1, 0))          # the turn runs, the film stays unstarted
        self.assertEqual([r['gone'] for r in (wait, last, go, back)], [1, G - 1, G, 0])
        for row in (wait, go):
            self.assertEqual((row['ebx'], row['ebp'], row['esi'], row['edi'], row['stack']), (0x33333333, 0x55555555, row['world'], row['client'], 0))

    def test_a_release_is_asked_again_until_its_turn_is_taken(self):
        """Sol review 2, defect 1: released, the request still has no turn, then the Guest is lost: the next turn must not start the film."""
        G, released = X.GONE, (2, 1, 999)
        still, lost, gone, busy, alone = self.run_cases(
            setup(w=released) + TURN, setup(w=released, seats=(1, 0)) + TURN, setup(w=released, seats=(1, 0), gone=G - 1) + TURN,
            setup(w=released, peer=26) + TURN, setup(w=released, count=1) + TURN)
        self.assertEqual((still['al'], still['turns'], still['state'], still['releases']), (1, 1, 2, 0))          # nothing changed: the release stands
        for row in (lost, busy):
            self.assertEqual((row['al'], row['turns'], row['state'], row['waits']), (0, 0, 1, 1))                 # taken back, and waiting again
        for row in (gone, alone):
            self.assertEqual((row['al'], row['turns'], row['state'], row['waits']), (1, 1, 1, 0))                 # the turn with the leave runs, the film is not released
        for row in (still, lost, gone):
            self.assertEqual((row['ebx'], row['ebp'], row['esi'], row['edi'], row['stack']), (0x33333333, 0x55555555, row['world'], row['client'], 0))

    def test_a_turn_that_carried_the_leave_does_not_start_the_film(self):
        film, = self.run_cases(setup(w=(2, 1, 999), count=1) + FILM)
        self.assertEqual((film['starts'], film['started'], film['state'], film['refusals']), (0, 0, 1, 1))

    def test_a_release_that_was_not_used_never_holds_a_later_turn(self):
        """Another conversation came first: its open window (byte 19) must not meet the gate."""
        row, = self.run_cases(setup(w=(2, 1, 998), own=19, peer=19) + TURN)
        self.assertEqual((row['al'], row['turns'], row['state'], row['waits']), (1, 1, 0, 0))

    def test_the_guest_has_no_server_and_decides_by_its_own_list(self):
        waits, goes = self.run_cases(setup(w=(1, 1, 999), own=26, peer=25, server=0, seats=(1, 0)) + TURN, setup(w=(1, 1, 999), server=0) + TURN)
        self.assertEqual((waits['al'], waits['turns'], goes['al'], goes['turns'], goes['state']), (0, 0, 1, 1, 2))

    def test_an_idle_gate_another_world_and_another_mission_are_passed(self):
        idle, stale, story = self.run_cases(setup(own=26) + TURN, setup(w=(1, 0x1234, 999), own=26) + TURN, setup(w=(1, 1, 999), own=26, story=0) + TURN)
        for row in (idle, stale, story):
            self.assertEqual((row['al'], row['turns'], row['state'], row['waits']), (1, 1, 0, 0))

    def test_a_close_protocol_of_ten_thousand_frames_delays_the_film_and_never_stops_it(self):
        """Sol's case: the 26/27 exchange takes longer than the former three seconds.  One game's view: refused film, frames with 26/25, then 27, then 1 on both."""
        turn = f' mov esi,offset world\n mov edi,offset client\n mov ecx,edi\n call turn_once\n'
        case = setup(own=26, peer=25) + FILM + f'''
 mov dword ptr [results+4],0
 mov ebx,10000
7:{turn} add [results+4],eax
 dec ebx
 jnz 7b
 mov byte ptr [node_b+9],27
{turn} add [results+4],eax
 mov byte ptr [client+0x104],1
{turn} add [results+4],eax
 mov byte ptr [node_b+9],1
{turn} mov [results+8],eax
 inc dword ptr [world+{X.TICK:#x}]
''' + FILM
        helpers = HELPERS + f'''
turn_once:
 push 0
 push offset turn_back
 jmp {hotfix.jump_target(self.image, X.TURN):#x}
turn_back:
 add esp,4
 movzx eax,al
 ret
'''
        row, = imgemu.run(self.image, [case], {}, RECORD, data=DATA, helpers=helpers, patches=self.patches)
        row = dict(zip(NAMES, row['values']))
        self.assertEqual((row['trace'], row['trace2'], row['waits'], row['turns']), (0, 1, 10002, 1))
        self.assertEqual((row['started'], row['starts'], row['state'], row['refusals'], row['releases']), (1, 1, 0, 1, 1))

    # -- Save -----------------------------------------------------------------------------------------------------------------------------------
    def test_no_save_after_the_extractor_took_its_user(self):
        refused, = self.run_cases(setup(extracted=1) + SAVE)
        self.assertEqual((refused['exit'], refused['al'], refused['saves'], refused['saves_refused'], refused['stack']), ('save', 0, 0, 1, 0))
        for row in self.run_cases(*(setup(**change) + SAVE for change in (dict(), dict(extracted=1, story=25), dict(extracted=1, coop=0), dict(extracted=1, mp=0),
                                                                          dict(extracted=1, context=2)))):
            self.assertEqual((row['exit'], row['al'], row['saves'], row['saves_refused'], row['stack']), ('save', 1, 1, 0, 0))
        self.assertEqual((refused['ebx'], refused['ebp'], refused['esi']), (0x33333333, 0x55555555, 0x44444444))

    # -- the defeat rule --------------------------------------------------------------------------------------------------------------------------
    def test_only_the_warrior_who_used_the_extractor_may_die(self):
        """F3 on the emitted rule: ``FOTCoopWarrior:<id>``, Alive, equals 0.  1 = the Warrior is lost (defeat)."""
        def case(user, hp, mission_flag=0):
            lines = [f' mov dword ptr [world+0x743],offset handles', ' mov dword ptr [world+0x747],offset handles+64', f' mov dword ptr [{X.WORLD:#x}],offset world']
            for name, full, owner, life in (('warrior', WARRIOR, 1, hp), ('other', OTHER, 38, 50)):
                index, generation = full >> 16, full & 0xffff
                lines += [f' mov dword ptr [handles+{8 * index}],offset {name}', f' mov word ptr [handles+{8 * index + 6}],{generation}',
                          f' mov dword ptr [{name}],0x80c1d0', f' mov dword ptr [{name}+0x146],{full:#x}', f' mov dword ptr [{name}+0x163],{owner}',
                          f' mov dword ptr [{name}+0x281],{life}', f' mov dword ptr [{name}+0xf8a],offset selector', f' mov byte ptr [{name}+0xf96],{int(life <= 0)}']
            lines += [f' mov word ptr [world+0x513],{user & 0xffff}', f' mov word ptr [world+0x515],{user >> 16}', ' mov dword ptr [0x8bc71c],offset empty_text',
                      f' mov ecx,offset condition\n call {CONDITION:#x}\n mov [results],eax']
            return setup(extracted=mission_flag) + '\n'.join(lines) + '\n'
        data = DATA + '\n .long 1,0,0\nempty_text: .long 0\n'
        cases = (('the Warrior used it and died', WARRIOR, -9999, 0), ('the Guest used it, an enemy killed the Warrior', OTHER, 0, 1),
                 ('the General gave the brain, an enemy killed the Warrior', 0, 0, 1), ('nobody died, the Guest used it', OTHER, 80, 0), ('nobody used it', 0, 80, 0))
        rows = imgemu.run(self.image, [case(user, hp) for _, user, hp, _ in cases], {}, [' movzx eax,byte ptr [results]'], data=data, helpers=HELPERS + '''
''', patches=self.patches)
        self.assertEqual([(name, r['values'][0]) for (name, *_), r in zip(cases, rows)], [(name, lost) for name, _, _, lost in cases])


if __name__ == '__main__':
    unittest.main()
