"""The Host's World waits while the Guest has a script message window open: the shipped bytes under qemu-i386.

Native finding (Wine pair, 2026-12-02, ``evidence/v5``): with the Host's window closed at once and the Guest's left open for 30 s the
Host's script ran the next action 430 World ticks before the Guest's.  The Guest reports its window on the chat transport; the Host
leaves its World update while it is open.

run (from the repository root):  python3 -m unittest tests.test_alpha4_guest_popup_hold
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import before, imgemu, through                      # noqa: E402
from tools import campaign_hotfix_layer as hotfix                         # noqa: E402
from tools import campaign_guest_popup_hold as L                          # noqa: E402

Q = L.Q
HEADER = 0x12e
DATA = '''
world: .zero 0x800
other: .zero 0x800
client: .zero 0x400
packet: .zero 0x80
sends: .long 0
payload_seen: .zero 16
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
'''
EXITS = {'prior_receive': L.PREVIOUS[L.RECEIVE], 'prior_update': L.PREVIOUS[L.UPDATE], 'prior_reset': L.PREVIOUS[L.RESET],
         'leave': L.LEAVE, 'done': L.DONE, 'after': L.CLOSER_CALL + 5}
RECORD = (f'mov eax,[{Q:#x}]', f'mov eax,[{Q + 4:#x}]', f'mov eax,[{Q + 8:#x}]', f'mov eax,[{Q + 12:#x}]',
          f'mov eax,[{Q + 16:#x}]', f'mov eax,[{Q + 20:#x}]', f'mov eax,[{Q + 24:#x}]', f'mov eax,[{Q + 28:#x}]',
          f'mov eax,[{Q + 32:#x}]', 'mov eax,[sends]', 'mov eax,[payload_seen]', 'mov eax,[payload_seen+4]',
          'mov eax,[payload_seen+8]', 'mov eax,[payload_seen+12]', 'mov eax,[regs+8]', 'mov eax,[regs+4]', 'mov eax,[regs+20]')
(V_FLAG, V_WORLD, V_STAMP, V_LAST, V_LAST_AT, V_POLLS, V_SENT, V_RECEIVES, V_HOLDS, V_SENDS, P0, P1, P2, P3, V_EDX, V_ECX,
 V_EBP) = range(17)


def state(role='host', coop=1, mp=1, j=0, same_world=1, flag=0, bound=1, polls=100, stamp=90, last=0, last_at=0, popup=0,
          vtable=True, client=True):
    return f''' mov dword ptr [{L.COOP:#x}],{coop}
 mov dword ptr [{L.J:#x}],{j}
 mov dword ptr [{L.WORLD:#x}],{'offset world' if same_world else 'offset other'}
 mov byte ptr [world+{L.MULTIPLAYER:#x}],{mp}
 mov dword ptr [world+0x2eb],777
 mov dword ptr [{L.POPUP:#x}],{popup}
 mov dword ptr [sends],0
 mov dword ptr [client],{L.CLIENT_VTABLE if vtable else 0x824ec4:#x}
 mov dword ptr [client+{L.SERVER:#x}],{0x1234 if role == 'host' else 0}
 mov byte ptr [client+0x10b],{1 if role == 'host' else 38}
 mov dword ptr [{Q:#x}],{flag}
 mov dword ptr [{Q + 4:#x}],{'offset world' if bound else 'offset other'}
 mov dword ptr [{Q + 8:#x}],{stamp}
 mov dword ptr [{Q + 12:#x}],{last}
 mov dword ptr [{Q + 16:#x}],{last_at}
 mov dword ptr [{Q + 20:#x}],{polls}
 mov dword ptr [{Q + 24:#x}],0
 mov dword ptr [{Q + 28:#x}],0
 mov dword ptr [{Q + 32:#x}],0
'''


class GuestPopupHold(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = through('campaign_guest_popup_hold')
        cls.old = before('campaign_guest_popup_hold')
        assert all(hotfix.jump_target(cls.old, s) == L.PREVIOUS[s] for s in L.PREVIOUS)

    def run_cases(self, cases):
        slots = {L.SERIALIZE_CHAT: ('s_serialize', 0x3800f04), L.READABLE: ('s_readable', 0x3800f10)}
        patches = [(address, b'\xff\x25' + slot.to_bytes(4, 'little')) for address, (_, slot) in slots.items()]
        prefix = ''.join(f' mov dword ptr [{slot:#x}],offset {name}\n' for name, slot in slots.values())
        return imgemu.run(self.image, [prefix + case for case in cases], EXITS, RECORD, data=DATA, helpers=HELPERS,
                          patches=patches)

    def update_case(self, **kw):
        return (state(**kw) + f''' mov eax,0x11111111
 mov ebx,0x22222222
 mov ecx,0x33333333
 mov edx,0x44444444
 mov ebp,0x55555555
 mov esi,offset world
 mov edi,0x66666666
 mov dword ptr [esp+{L.ARGUMENT:#x}],offset client
 jmp {L.UPDATE:#x}
''')

    # ---- the Host leaves while the Guest's window is open ----
    def test_the_host_leaves_the_world_update_while_the_guests_window_is_open(self):
        hold = {'open': dict(flag=1), 'open at the stale limit': dict(flag=1, polls=89 + L.STALE),
                'open after admission': dict(flag=1, j=11), 'open at J 2': dict(flag=1, j=2)}
        free = {'closed': dict(flag=0), 'stale report': dict(flag=1, polls=90 + L.STALE),
                'another World': dict(flag=1, bound=0), 'original multiplayer': dict(flag=1, coop=0),
                'single player': dict(flag=1, mp=0), 'transition starting': dict(flag=1, j=3),
                'transition ending': dict(flag=1, j=10), 'another World current': dict(flag=1, same_world=0),
                'another object': dict(flag=1, vtable=False)}
        rows = self.run_cases([self.update_case(**c) for c in list(hold.values()) + list(free.values())])
        for (name, _), row in zip(list(hold.items()) + list(free.items()), rows):
            with self.subTest(name):
                self.assertEqual(row['stack'], 0)
                if name in hold:
                    self.assertEqual((row['exit'], row['values'][V_HOLDS], row['values'][V_FLAG]), ('leave', 1, 1))
                else:
                    self.assertEqual((row['exit'], row['values'][V_HOLDS]), ('prior_update', 0))
        stale = dict(zip(list(hold) + list(free), rows))
        self.assertEqual(stale['stale report']['values'][V_FLAG], 0)             # dropped, not held again
        self.assertEqual(stale['another World']['values'][V_FLAG], 0)

    def test_a_frame_that_is_passed_on_keeps_every_register(self):
        row, = self.run_cases([self.update_case(flag=0)])
        v = row['values']
        self.assertEqual((row['exit'], v[V_EDX], v[V_ECX]), ('prior_update', 0x44444444, 0x33333333))

    # ---- the Guest reports its window ----
    def test_the_guest_reports_when_its_window_opens_and_closes_and_repeats_while_open(self):
        cases = {'opens': dict(popup=0x2000), 'closes': dict(popup=0, last=1, last_at=95),
                 'open, report fresh': dict(popup=0x2000, last=1, last_at=100 - L.REFRESH + 2),
                 'open, report due': dict(popup=0x2000, last=1, last_at=100 - L.REFRESH + 1),
                 'closed, nothing to say': dict(popup=0), 'transition': dict(popup=0x2000, j=4),
                 'original multiplayer': dict(popup=0x2000, coop=0), 'single player': dict(popup=0x2000, mp=0),
                 'another World current': dict(popup=0x2000, same_world=0)}
        rows = self.run_cases([self.update_case(role='guest', **c) for c in cases.values()])
        v = {name: row['values'] for name, row in zip(cases, rows)}
        for name, row in zip(cases, rows):
            with self.subTest(name):
                self.assertEqual((row['exit'], row['stack']), ('prior_update', 0))
        sent = {name for name, values in v.items() if values[V_SENDS]}
        self.assertEqual(sent, {'opens', 'closes', 'open, report due'})
        self.assertEqual((v['opens'][P0], v['opens'][P1], v['opens'][P2], v['opens'][P3]), (L.MAGIC, 1, 1, 777))
        self.assertEqual((v['closes'][P0], v['closes'][P1], v['closes'][P2]), (L.MAGIC, 1, 2))
        self.assertEqual((v['opens'][V_LAST], v['closes'][V_LAST]), (1, 0))
        self.assertEqual(v['open, report due'][V_LAST_AT], 101)

    def test_the_host_never_sends_and_a_guest_with_another_client_value_stays_quiet(self):
        rows = self.run_cases([self.update_case(role='host', popup=0x2000),
                               self.update_case(role='guest', popup=0x2000, vtable=False)])
        self.assertEqual([r['values'][V_SENDS] for r in rows], [0, 0])

    # ---- the Host receives it ----
    def receive_case(self, *, magic=L.MAGIC, version=1, opcode=1, header=HEADER, units=L.UNITS, **kw):
        return (state(**kw) + f''' mov dword ptr [packet],{header}
 mov dword ptr [packet+4],0x55
 mov dword ptr [packet+8],{units << 16}
 mov dword ptr [packet+12],0
 mov dword ptr [packet+16],{magic}
 mov dword ptr [packet+20],{version}
 mov dword ptr [packet+24],{opcode}
 mov dword ptr [packet+28],777
 mov ecx,offset client
 push 0
 push offset packet
 call {L.RECEIVE:#x}
''')

    def test_the_host_records_the_guests_open_and_closed_reports(self):
        cases = {'open': {}, 'closed': dict(opcode=2, flag=1), 'unknown opcode': dict(opcode=3, flag=1)}
        rows = self.run_cases([self.receive_case(**c) for c in cases.values()])
        v = {name: row['values'] for name, row in zip(cases, rows)}
        for name, row in zip(cases, rows):
            with self.subTest(name):
                self.assertEqual((row['exit'], row['stack']), ('returned', 0))
        self.assertEqual((v['open'][V_FLAG], v['open'][V_WORLD], v['open'][V_STAMP], v['open'][V_RECEIVES]), (1, v['open'][V_WORLD], 100, 1))
        self.assertNotEqual(v['open'][V_WORLD], 0)
        self.assertEqual((v['closed'][V_FLAG], v['closed'][V_RECEIVES]), (0, 1))
        self.assertEqual((v['unknown opcode'][V_FLAG], v['unknown opcode'][V_RECEIVES]), (1, 1))      # consumed, not acted on

    def test_only_a_host_in_a_multiplayer_world_accepts_a_report(self):
        cases = {'Guest client': dict(role='guest'), 'original multiplayer': dict(coop=0), 'single player': dict(mp=0),
                 'another object': dict(vtable=False), 'wrong version': dict(version=2)}
        rows = self.run_cases([self.receive_case(**c) for c in cases.values()])
        for (name, _), row in zip(cases.items(), rows):
            with self.subTest(name):
                self.assertEqual((row['exit'], row['stack'], row['values'][V_FLAG]), ('returned', 0, 0), 'consumed, never accepted')

    def test_other_chat_packets_continue_down_the_earlier_chain(self):
        rows = self.run_cases([self.receive_case(magic=0x12345678), self.receive_case(header=0x2), self.receive_case(units=7)])
        for row in rows:
            self.assertEqual((row['exit'], row['values'][V_FLAG]), ('prior_receive', 0))

    def test_the_reset_clears_the_record_and_continues(self):
        row, = self.run_cases([state(flag=1, last=1, last_at=5, stamp=7) + f' call {L.RESET:#x}\n'])
        v = row['values']
        self.assertEqual(row['exit'], 'prior_reset')
        self.assertEqual((v[V_FLAG], v[V_WORLD], v[V_STAMP], v[V_LAST], v[V_LAST_AT]), (0, 0, 0, 0, 0))

    # ---- the closer's Done call (V8) ----
    def closer_case(self, ended=1, same_world=1, context=2, **kw):
        return (state(**kw) + f""" mov dword ptr [{L.CONTEXT:#x}],{context}
 mov dword ptr [{L.ENDED + 12:#x}],{ended}
 mov dword ptr [{L.ENDED + 4:#x}],{'offset world' if same_world else 'offset other'}
 mov eax,0x11111111
 mov ecx,0x33333333
 push 0
 jmp {L.CLOSER_CALL:#x}
""")

    def test_the_guest_ending_closer_closes_a_window_only_after_the_host_has_ended(self):
        cases = {'ended': {}, 'ended, story': {}, 'not ended': dict(ended=0), 'ended for another World': dict(same_world=0),
                 'ENDED in another state': dict(ended=2), 'ended, Mission 1 context': dict(ended=1, context=0),
                 'not ended, Mission 1 context': dict(ended=0, context=0), 'not ended, Bunker context': dict(ended=0, context=1),
                 'not ended, story context 3': dict(ended=0, context=3), 'not ended, context 4': dict(ended=0, context=4)}
        rows = self.run_cases([self.closer_case(role='guest', **c) for c in cases.values()])
        for (name, _), row in zip(cases.items(), rows):
            with self.subTest(name):
                closes = name in ('ended', 'ended, story', 'ended, Mission 1 context', 'not ended, Bunker context',
                                  'not ended, context 4')
                if closes:
                    self.assertEqual((row['exit'], row['stack']), ('done', 8))        # the handler is entered with its argument and the return address on the stack
                    self.assertEqual((row['values'][V_ECX]), 0x33333333)
                else:
                    self.assertEqual((row['exit'], row['stack']), ('after', 0))      # ret 4: argument popped, window left open
                    self.assertEqual(row['values'][V_ECX], 0x33333333)

    # ---- structure ----
    def test_four_sites_continue_at_their_previous_targets_and_are_exact(self):
        self.assertEqual(dict(L.HOOK_SPANS), {L.RECEIVE: 7, L.UPDATE: 5, L.RESET: 5, L.CLOSER_CALL: 5})
        page = hotfix.jump_target(self.image, L.UPDATE)
        self.assertEqual(hotfix.jump_target(self.image, L.RECEIVE) // hotfix.PAGE, page // hotfix.PAGE)
        for site in L.PREVIOUS:
            self.assertNotEqual(hotfix.jump_target(self.image, site), L.PREVIOUS[site])
        self.assertEqual(hotfix.jump_target(self.old, L.CLOSER_CALL), L.DONE)
        self.assertEqual(hotfix.jump_target(self.image, L.CLOSER_CALL) // hotfix.PAGE, page // hotfix.PAGE)

    def test_a_second_application_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'earlier route'):
            L.plan(self.image)

    def test_the_state_record_is_unused_by_the_earlier_image(self):
        # the record lies in zero-filled writable BSS beyond the file's raw data: nothing of the earlier image names it
        for name in ('campaign_field_barter', 'campaign_paired_ending'):
            module = __import__(f'tools.{name}', fromlist=[name])
            self.assertNotIn('0xf00000', Path(module.__file__).read_text(), name)


if __name__ == '__main__':
    unittest.main()
