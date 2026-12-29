"""The paired mission ending (Fable Blocker FB4): the shipped bytes under qemu-i386.

Native finding (Wine pair, 2026-12-01/02): each game ends from its own script; the Host's export stops the World, so a Guest
that had not yet armed its ending never ran it and stayed in the finished mission.  The Host now announces its export
(``ENDED``), the Guest holds its own End Mission until it has arrived and then arms the Game's End Mission timer exactly as
the script action does.

run (from the repository root):  python3 -m unittest tests.test_alpha4_paired_ending
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import before, imgemu, through                      # noqa: E402
from tools import campaign_hotfix_layer as hotfix                         # noqa: E402
from tools import campaign_paired_ending as L                             # noqa: E402

R = L.R
WORLD_ADDR, GAME_ADDR = L.WORLD, L.GAME
HEADER = 0x12e
# Harness data: a World, a Game, a Client, a packet; recording stubs replace the three routines the layer calls out to.
DATA = '''
world: .zero 0x800
other: .zero 0x800
game: .zero 0x400
client: .zero 0x400
packet: .zero 0x80
sends: .long 0
queued: .long 0
writer_result: .long 1
payload_seen: .zero 64
timer_list: .zero 64
'''
HELPERS = '''
s_readable: mov eax,1
 ret
s_serialize: inc dword ptr [sends]
 push esi
 mov esi,[esp+8]
 mov esi,[esi]
 mov eax,[esi]
 mov [payload_seen],eax
 mov eax,[esi+4]
 mov [payload_seen+4],eax
 mov eax,[esi+8]
 mov [payload_seen+8],eax
 mov eax,[esi+12]
 mov [payload_seen+12],eax
 pop esi
 ret 12
s_now: mov eax,1000
 xor edx,edx
 ret
s_queue: inc dword ptr [queued]
 ret 12
s_writer: mov eax,[writer_result]
 ret 8
'''
# The barrier of the context under test and its fields (+0 state, +4 World, +12 Client, +24 partner, +28 Done, +32 consent).


def state(context=2, barrier=1, same_world=1, coop=1, j=0, mp=1, done=1, consent=0, handoff=0, popup=0, received=1,
          sender_ok=1, timer=0, arms=0, game_same=1, bound_world=1, role='guest', peer=0x55, handoff_role=1, handoff_state=4,
          connected=1, t=0, t_world=1):
    b = L.BARRIER[context] if context in L.BARRIER else L.BARRIER[2]
    text = f''' mov dword ptr [sends],0
 mov dword ptr [queued],0
 mov dword ptr [{L.CONTEXT:#x}],{context}
 mov dword ptr [{L.COOP:#x}],{coop}
 mov dword ptr [{L.J:#x}],{j}
 mov dword ptr [{L.WORLD:#x}],{'offset world' if same_world else 'offset other'}
 mov dword ptr [{L.GAME:#x}],offset game
 mov byte ptr [world+{L.MULTIPLAYER:#x}],{mp}
 mov dword ptr [world+0x2eb],777
 mov dword ptr [{b:#x}],{barrier}
 mov dword ptr [{b + 4:#x}],offset world
 mov dword ptr [{b + 12:#x}],offset client
 mov dword ptr [{b + 24:#x}],{peer}
 mov dword ptr [{b + 28:#x}],{done}
 mov dword ptr [{b + 32:#x}],{consent}
 mov dword ptr [{L.B:#x}],{handoff}
 mov dword ptr [{L.B + 4:#x}],offset world
 mov dword ptr [{L.B + 12:#x}],offset client
 mov dword ptr [{L.B + 16:#x}],{handoff_role}
 mov dword ptr [{L.POPUP:#x}],{popup}
 mov dword ptr [game+0xfe],offset client
 mov dword ptr [game+{L.TIMER + 1:#x}],{timer}
 mov dword ptr [{L.R + 12:#x}],{received}
 mov dword ptr [{L.R + 4:#x}],{'offset world' if bound_world else 'offset other'}
 mov dword ptr [{L.R + 8:#x}],{'offset game' if game_same else 0x1234}
 mov dword ptr [{L.R + 16:#x}],{arms}
 mov dword ptr [{L.R + 28:#x}],0
 mov dword ptr [{L.R + 24:#x}],0
 mov dword ptr [{L.R + 32:#x}],0
 mov dword ptr [{L.R + 60:#x}],0
 mov dword ptr [client+0x248],{0 if role == 'guest' else connected}
 mov byte ptr [client+0x10b],{38 if role == 'guest' else 1}
 mov dword ptr [{L.TIMERS + 4:#x}],offset timer_list
 mov dword ptr [{L.T:#x}],{t}
 mov dword ptr [{L.T + 4:#x}],{'offset world' if t_world else 'offset other'}
'''
    if handoff_state != 4:
        text += f' mov dword ptr [{L.B:#x}],{handoff_state}\n'
    return text


EXITS = {'prior_receive': L.PREVIOUS[L.RECEIVE], 'prior_update': L.PREVIOUS[L.UPDATE], 'prior_end': L.PREVIOUS[L.END],
         'prior_reset': L.PREVIOUS[L.RESET], 'skip': L.SKIP}
RECORD = (f'mov eax,[{R + 4:#x}]', f'mov eax,[{R + 12:#x}]', f'mov eax,[{R + 16:#x}]', f'mov eax,[{R + 24:#x}]',
          f'mov eax,[{R + 28:#x}]', f'mov eax,[{R + 32:#x}]', 'mov eax,[sends]', 'mov eax,[queued]',
          f'mov eax,[{L.BARRIER[2] + 32:#x}]', f'mov eax,[game+{L.TIMER + 1:#x}]', 'mov eax,[payload_seen]',
          'mov eax,[payload_seen+4]', 'mov eax,[payload_seen+8]', 'mov eax,[payload_seen+12]', 'mov eax,[regs+8]',
          'mov eax,[regs+4]', f'mov eax,[{R + 60:#x}]', 'mov eax,[regs+24]')
(V_R4, V_RECEIVED, V_ARMS, V_SENDS_R, V_HELD, V_STARTED, V_SENDS, V_QUEUED, V_CONSENT, V_DELAY, P0, P1, P2, P3, V_REGS_EDX,
 V_REGS_ECX, V_LAST, V_REGS_ESI) = range(18)


class PairedEnding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = through('campaign_paired_ending')
        cls.old = before('campaign_paired_ending')
        cls.next = {site: hotfix.jump_target(cls.old, site) for site in (L.RECEIVE, L.UPDATE, L.END, L.RESET)}
        cls.next[L.WRITER] = hotfix.jump_target(cls.old, L.WRITER)
        assert all(cls.next[s] == L.PREVIOUS[s] for s in cls.next)

    def run_cases(self, cases):
        # the previous writer, the chat serializer, the clock, the timer queue and the readability test are recording stubs reached through slots
        slots = {L.PREVIOUS[L.WRITER]: ('s_writer', 0x3800f00), L.SERIALIZE_CHAT: ('s_serialize', 0x3800f04),
                 L.NOW: ('s_now', 0x3800f08), L.QUEUE: ('s_queue', 0x3800f0c), L.READABLE: ('s_readable', 0x3800f10)}
        patches = [(address, b'\xff\x25' + slot.to_bytes(4, 'little')) for address, (_, slot) in slots.items()]
        prefix = ''.join(f' mov dword ptr [{slot:#x}],offset {name}\n' for name, slot in slots.values())
        return imgemu.run(self.image, [prefix + case for case in cases], EXITS, RECORD, data=DATA, helpers=HELPERS,
                          patches=patches)

    def stub(self, site):
        return hotfix.jump_target(self.image, site)

    # ---- the Host's announcement ----
    def writer_case(self, **kw):
        result = kw.pop('result', 1)
        return (state(**kw) + f' mov dword ptr [writer_result],{result}\n mov ecx,offset client\n push 2\n push 1\n'
                f' call {self.stub(L.WRITER):#x}\n')

    def test_the_host_announces_a_successful_export_of_the_handed_off_world(self):
        host = dict(role='host', handoff=4)
        cases = {'announce': dict(host), 'announce story': dict(host, context=3), 'announce Mission 1': dict(host, context=0, handoff=0, t=3), 'announce Mission 1, already Host': dict(host, context=0, handoff=0, t=4),
                 'writer failed': dict(host, result=0), 'original multiplayer': dict(host, coop=0),
                 'handoff not written': dict(host, handoff=3),
                 'handoff of the Guest': dict(host, handoff_role=38), 'another World': dict(host, same_world=0),
                 'context 1': dict(host, context=1), 'Client not connected': dict(host, connected=0)}
        # the Client's connection word: the writer tests [Client+0x248] != 0 (Host), so the Guest value must refuse
        cases['Guest client'] = dict(role='guest')
        cases.update({'Mission 1 handoff running': dict(host, context=0, handoff=0, t=10), 'Mission 1 handoff failed': dict(host, context=0, handoff=0, t=12),
                      'Mission 1 no handoff': dict(host, context=0, handoff=0, t=0), 'Mission 1 another World': dict(host, context=0, handoff=0, t=3, t_world=0),
                      'Mission 1 only the Bunker record': dict(host, context=0, handoff=4, t=0)})
        rows = self.run_cases([self.writer_case(**c) for c in cases.values()])
        for (name, case), row in zip(cases.items(), rows):
            with self.subTest(name):
                self.assertEqual((row['exit'], row['stack']), ('returned', 0))
                if name.startswith('announce'):
                    self.assertEqual(row['values'][V_SENDS], 1)
                    self.assertEqual(row['values'][V_SENDS_R], 1)
                    self.assertEqual(row['values'][P0], 0x31444e45)                      # magic 'END1'
                    self.assertEqual(row['values'][P1], 1)                               # opcode
                    self.assertEqual(row['values'][P2], case.get('context', 2))
                    self.assertEqual(row['values'][P3], 777)                             # World counter
                else:
                    self.assertEqual(row['values'][V_SENDS], 0)

    # ---- the Guest receives it ----
    def receive_case(self, *, magic=0x31444e45, opcode=1, context=2, sender=0x55, header=HEADER, units=L.UNITS, **kw):
        return (state(received=0, context=context, **kw) + f''' mov dword ptr [packet],{header}
 mov dword ptr [packet+4],{sender}
 mov dword ptr [packet+8],{units << 16}
 mov dword ptr [packet+12],0
 mov dword ptr [packet+16],{magic}
 mov dword ptr [packet+20],{opcode}
 mov dword ptr [packet+24],{context}
 mov dword ptr [packet+28],777
 mov ecx,offset client
 push 0
 push offset packet
 call {L.RECEIVE:#x}
''')

    def test_the_guest_accepts_ended_only_from_the_barriers_partner_for_the_admitted_world(self):
        cases = {'accepted': {}, 'accepted in a story': dict(context=3), 'accepted in Mission 1': dict(context=0),
                 'wrong sender': dict(sender=0x56),
                 'no barrier': dict(barrier=0), 'barrier of another World': dict(same_world=0),
                 'Host client': dict(role='host'), 'original multiplayer': dict(coop=0)}
        rows = self.run_cases([self.receive_case(**c) for c in cases.values()])
        for (name, case), row in zip(cases.items(), rows):
            with self.subTest(name):
                self.assertEqual((row['exit'], row['stack']), ('returned', 0), 'a packet of this protocol is always consumed')
                good = name in ('accepted', 'accepted in a story', 'accepted in Mission 1')
                self.assertEqual(row['values'][V_RECEIVED], 1 if good else 0)

    def test_the_packet_context_must_match_the_local_context(self):
        row, = self.run_cases([state(received=0, context=2) + f''' mov dword ptr [packet],{HEADER}
 mov dword ptr [packet+4],0x55
 mov dword ptr [packet+8],{L.UNITS << 16}
 mov dword ptr [packet+12],0
 mov dword ptr [packet+16],{L.MAGIC}
 mov dword ptr [packet+20],1
 mov dword ptr [packet+24],3
 mov ecx,offset client
 push 0
 push offset packet
 call {L.RECEIVE:#x}
'''])
        self.assertEqual((row['exit'], row['values'][V_RECEIVED]), ('returned', 0))

    def test_other_chat_packets_continue_down_the_earlier_chain(self):
        cases = [dict(magic=0x12345678), dict(opcode=2), dict(header=0x2), dict(units=7)]
        rows = self.run_cases([self.receive_case(**c) for c in cases[:1]]
                              + [self.receive_case(magic=L.MAGIC, **{k: v for k, v in c.items() if k != 'magic'}) for c in cases[1:]])
        self.assertEqual(rows[0]['exit'], 'prior_receive')
        self.assertEqual(rows[1]['values'][V_RECEIVED], 0)                                 # opcode 2: consumed, not accepted
        self.assertEqual(rows[2]['exit'], 'prior_receive')
        self.assertEqual(rows[3]['exit'], 'prior_receive')

    # ---- the Guest's ending ----
    def update_case(self, **kw):
        return (state(**kw) + ''' mov eax,0x11111111
 mov ebx,0x22222222
 mov ecx,0x33333333
 mov edx,0x44444444
 mov ebp,0x55555555
 mov esi,offset world
 mov edi,0x66666666
 jmp {}
'''.format(f'{L.UPDATE:#x}'))

    def test_the_guest_arms_the_games_end_mission_timer_once_everything_is_ready(self):
        row, = self.run_cases([self.update_case()])
        v = row['values']
        self.assertEqual((row['exit'], row['stack']), ('prior_update', 0))
        self.assertEqual((v[V_ARMS], v[V_QUEUED], v[V_DELAY], v[V_CONSENT]), (1, 1, 1, 4))
        self.assertEqual(v[V_REGS_EDX], 0x44444444)
        self.assertEqual(v[V_REGS_ECX], 0x33333333)
        self.assertEqual(v[V_REGS_ESI], row['values'][V_REGS_ESI])

    def test_it_waits_for_every_condition_and_never_arms_twice(self):
        wait = {'no ENDED': dict(received=0), 'Done not recorded': dict(done=0), 'message window open': dict(popup=0x2000),
                'timer pending': dict(timer=5), 'handoff started': dict(handoff=3), 'handoff map presented': dict(handoff=6),
                'transition running': dict(j=3), 'transition ending': dict(j=10), 'original multiplayer': dict(coop=0),
                'single player': dict(mp=0), 'barrier not admitted': dict(barrier=0), 'barrier of another World': dict(same_world=0),
                'bound to another World': dict(bound_world=0), 'another Game': dict(game_same=0),
                'consent in another state': dict(consent=3), 'past the arm limit': dict(arms=L.LIMIT)}
        rows = self.run_cases([self.update_case(**c) for c in wait.values()])
        for (name, case), row in zip(wait.items(), rows):
            with self.subTest(name):
                self.assertEqual((row['exit'], row['stack']), ('prior_update', 0))
                self.assertEqual(row['values'][V_QUEUED], 0)

    def test_mission_1_waits_for_its_own_handoff_record(self):
        rows = self.run_cases([self.update_case(context=0, t=0), self.update_case(context=0, t=10), self.update_case(context=0, t=0, handoff=3)])
        self.assertEqual((rows[0]['values'][V_QUEUED], rows[0]['values'][V_STARTED]), (1, 0))     # nothing started: the timer is armed
        self.assertEqual((rows[1]['values'][V_QUEUED], rows[1]['values'][V_STARTED]), (0, 1))     # its handoff has started: left alone
        self.assertEqual((rows[2]['values'][V_QUEUED], rows[2]['values'][V_STARTED]), (1, 0))     # the Bunker record is not Mission 1's

    def test_the_record_is_dropped_when_the_world_it_was_bound_to_is_gone(self):
        rows = self.run_cases([self.update_case(bound_world=0), self.update_case(same_world=0), self.update_case(handoff=3),
                               self.update_case(context=3), self.update_case(j=11), self.update_case(consent=4)])
        self.assertEqual([r['values'][V_RECEIVED] for r in rows[:2]], [1, 0])             # another World's update leaves it; the current World no longer the bound one drops it
        self.assertEqual(rows[2]['values'][V_STARTED], 1)                                 # handoff seen started
        self.assertEqual(rows[3]['values'][V_QUEUED], 1)                                  # context 3 arms too
        self.assertEqual(rows[4]['values'][V_QUEUED], 1)                                  # J 11 is not a transition
        self.assertEqual((rows[5]['values'][V_QUEUED], rows[5]['values'][V_CONSENT]), (1, 4))

    # ---- the Guest's own End Mission ----
    def end_case(self, **kw):
        return state(**kw) + f' mov eax,0x11111111\n mov esi,0x22222222\n jmp {L.END:#x}\n'

    def test_the_guests_own_end_mission_is_held_until_the_host_has_exported(self):
        hold = {'held': dict(received=0), 'held in a story': dict(received=0, context=3),
                'announcement for another World': dict(bound_world=0)}
        go = {'announced': {}, 'Host': dict(role='host', received=0), 'original multiplayer': dict(coop=0, received=0),
              'single player': dict(mp=0, received=0), 'no barrier': dict(barrier=0, received=0),
              'barrier of another World': dict(same_world=0, received=0), 'Mission 1 or Freeport lobby context': dict(context=1, received=0)}
        cases = list(hold.values()) + list(go.values())
        rows = self.run_cases([self.end_case(**c) for c in cases])
        for (name, _), row in zip(list(hold.items()) + list(go.items()), rows):
            with self.subTest(name):
                self.assertEqual(row['stack'], 0)
                if name in hold:
                    self.assertEqual((row['exit'], row['values'][V_HELD]), ('skip', 1))
                else:
                    self.assertEqual((row['exit'], row['values'][V_HELD]), ('prior_end', 0))

    def test_the_reset_clears_the_record_and_continues(self):
        row, = self.run_cases([state() + f' mov dword ptr [{R + 16:#x}],9\n call {L.RESET:#x}\n'])
        self.assertEqual(row['exit'], 'prior_reset')
        self.assertEqual((row['values'][V_R4], row['values'][V_RECEIVED], row['values'][V_ARMS]), (0, 0, 0))

    # ---- structure ----
    def test_five_sites_continue_at_their_previous_targets_and_are_exact(self):
        spans = dict(L.HOOK_SPANS)
        self.assertEqual(set(spans), {L.RECEIVE, L.WRITER, L.UPDATE, L.END, L.RESET})
        page = hotfix.jump_target(self.image, L.UPDATE)
        self.assertEqual(hotfix.jump_target(self.image, L.RECEIVE) // hotfix.PAGE, page // hotfix.PAGE)
        for site in (L.RECEIVE, L.WRITER, L.UPDATE, L.END, L.RESET):
            self.assertNotEqual(hotfix.jump_target(self.image, site), L.PREVIOUS[site])

    def test_a_second_application_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'earlier route'):
            L.plan(self.image)

    def test_an_image_with_changed_ending_bytes_is_refused(self):
        raw = bytearray(self.old)
        at = imgemu.file_offset(raw, L.QUEUE)
        raw[at] ^= 0xff
        with self.assertRaisesRegex(ValueError, 'ending seam'):
            L.verify(bytes(raw))


if __name__ == '__main__':
    unittest.main()
