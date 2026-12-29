"""A merchant click queued while the shared barter was opening is not run again after Done (comprehensive review of ``bi3``, N1):
shipped bytes under qemu-i386.

The admission's success tail, the World update head and the order loop's dispatch run against the composed image; the stock order append (entered below the
order gate) and the actor's order handler are recording stubs.

run (from the repository root):  python3 -m unittest tests.test_alpha4_barter_queued_click
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import before, imgemu, through                      # noqa: E402
from tests import test_alpha4_field_barter as field_test                  # noqa: E402
from tools import campaign_barter_queued_click as L                       # noqa: E402
from tools import campaign_field_barter as field                          # noqa: E402
from tools import campaign_hotfix_layer as hotfix                         # noqa: E402

F = field.F
SLOT = 0x3800f00
INITIATOR, MERCHANT, OTHER = 0x05390570, 0x023f0096, 0x02400096          # entity index = high word
ADMISSION = 7                                                            # F+20 of the session
ACTOR = INITIATOR >> 16
DATA = field_test.DATA + '''
unit: .zero 8
unit_vtable: .zero 0x900
order: .zero 32
sent: .zero 32
sent_handle: .long 0
sent_client: .long 0
sends: .long 0
runs: .long 0
run_record: .long 0
'''
HELPERS = field_test.HELPERS + '''
s_append: pop esi
 pop ebp
 pop ebx
 pop ecx
 mov [sent_client],ecx
 mov eax,[esp+4]
 mov eax,[eax]
 mov [sent_handle],eax
 push esi
 push edi
 mov esi,[esp+16]
 mov edi,offset sent
 mov ecx,27
 rep movsb
 pop edi
 pop esi
 inc dword ptr [sends]
 ret 8
s_order: inc dword ptr [runs]
 mov eax,[esp+4]
 mov [run_record],eax
 ret 4
'''
SLOTS = tuple(f'mov eax,[{L.N + L.SLOT_BYTES * n + k:#x}]' for n in range(L.SLOTS) for k in (0, 4, 8, 12))
NAMED = ('armed', 'appended', 'skipped', 'markers', 'released', 'sends', 'runs', 'run_record', 'handle', 'client', 'sent0', 'sent3',
         'world', 'order', 'sent_to', 'pending', 'pending3')
RECORD = tuple(f'mov eax,[{a:#x}]' for a in (L.ARMED, L.APPENDED, L.SKIPPED, L.MARKERS, L.RELEASED)) + (
    'mov eax,[sends]', 'mov eax,[runs]', 'mov eax,[run_record]', 'mov eax,[sent_handle]', 'mov eax,offset client',
    'mov eax,[sent]', 'mov eax,[sent+3]', 'mov eax,offset world', 'mov eax,offset order', 'mov eax,[sent_client]',
    f'mov eax,[{L.PENDING:#x}]', f'mov eax,[{L.PENDING + 12:#x}]') + SLOTS


def clean():
    return (''.join(f' mov dword ptr [{L.N + 4 * n:#x}],0\n' for n in range(L.RECORD_BYTES // 4))
            + ''.join(f' mov dword ptr [{v}],0\n' for v in ('sends', 'runs', 'run_record', 'sent_handle', 'sent_client', 'sent', 'sent+3'))
            + ' mov dword ptr [unit],offset unit_vtable\n mov dword ptr [unit_vtable+0x7f8],offset s_order\n')


def slot(n=0, world='offset world', actor=ACTOR, merchant=MERCHANT, skipped=0):
    at = L.N + L.SLOT_BYTES * n
    return (f' mov dword ptr [{at:#x}],{world}\n mov dword ptr [{at + 4:#x}],{actor}\n mov dword ptr [{at + 8:#x}],{merchant}\n'
            f' mov dword ptr [{at + 12:#x}],{skipped}\n')


class QueuedClick(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = through('campaign_barter_queued_click')
        cls.old = before('campaign_barter_queued_click')
        cls.previous, cls.success, cls.transition = L.verify(cls.old)
        cls.mine = L.build(hotfix.next_page_address(cls.old), cls.previous)[1]

    def run_cases(self, cases, exits):
        patches = [(L.ORDER_NEXT, b'\xff\x25' + SLOT.to_bytes(4, 'little'))]
        prefix = f' mov dword ptr [{SLOT:#x}],offset s_append\n' + clean()
        rows = imgemu.run(self.image, [prefix + case for case in cases], exits, RECORD, data=DATA, helpers=HELPERS, patches=patches)
        for row in rows:
            v = dict(zip(NAMED, row['values']))
            flat = row['values'][len(NAMED):]
            v['slots'] = [tuple(flat[4 * n:4 * n + 4]) for n in range(L.SLOTS)]
            row['v'] = v
        return rows

    def admit(self, record='players+0x15d', host_client=1, extra='', **kw):
        """The success tail as layer 86 leaves it: registers restored, EDI the World, ESI the initiator's player record, F the handles."""
        return (field_test.world_state(**kw) + f' mov dword ptr [client+0x248],{host_client}\n mov dword ptr [{F + 28:#x}],2\n'
                f' mov dword ptr [{F + 20:#x}],{ADMISSION}\n'
                f' mov dword ptr [{F + 56:#x}],{INITIATOR}\n mov dword ptr [{F + 60:#x}],{MERCHANT}\n' + extra
                + f' mov edi,offset world\n mov esi,offset {record}\n jmp {self.success:#x}\n')

    def test_the_admission_arms_both_games_and_only_the_initiators_game_owes_the_marker(self):
        cases = {'Host soldier on the Host': dict(), 'Host soldier on the Guest': dict(host_client=0),
                 'Guest soldier on the Guest': dict(record='players+0x33ce', host_client=0),
                 'Guest soldier on the Host': dict(record='players+0x33ce')}
        rows = self.run_cases([self.admit(**c) for c in cases.values()], {'tail': self.previous['success']})
        owed = {'Host soldier on the Host': ADMISSION, 'Host soldier on the Guest': 0, 'Guest soldier on the Guest': ADMISSION,
                'Guest soldier on the Host': 0}
        for name, row in zip(cases, rows):
            with self.subTest(name):
                v = row['v']
                self.assertEqual((row['exit'], row['stack']), ('tail', 0))
                self.assertEqual(v['slots'][0], (v['world'], ACTOR, MERCHANT, 0))
                self.assertEqual((v['armed'], v['appended'], v['sends'], v['pending']), (1, 0, 0, owed[name]),
                                 'nothing is sent while the session is bound')

    def frame(self, state=1, admission=ADMISSION, fworld='offset world', pending=ADMISSION, queues=1, world='offset world', n=0,
              client_ok=1):
        """A World update head with the slot ``n`` of a session this game owes the marker of."""
        return (field_test.world_state() + slot(n) + f' mov dword ptr [{L.PENDING + 4 * n:#x}],{pending}\n'
                f' mov dword ptr [{F:#x}],{state}\n mov dword ptr [{F + 4:#x}],{fworld}\n mov dword ptr [{F + 20:#x}],{admission}\n'
                f' mov byte ptr [client+{L.QUEUES:#x}],{queues}\n'
                + ('' if client_ok else ' mov dword ptr [client],0x111\n') + f' mov esi,{world}\n jmp {self.mine["head"]:#x}\n')

    def test_the_marker_is_sent_once_when_the_session_of_that_admission_has_ended(self):
        cases = {'still bound': dict(), 'closed': dict(state=0), 'another admission is bound': dict(admission=ADMISSION + 1),
                 'a session of another World': dict(fworld='offset other_world'), 'a later slot': dict(state=0, n=3),
                 'the Client queues nothing yet': dict(state=0, queues=0), 'no Client': dict(state=0, client_ok=0),
                 'nothing owed': dict(state=0, pending=0), "the slot's World is gone": dict(state=0, world='offset other_world')}
        rows = self.run_cases([self.frame(**c) for c in cases.values()], {'head': self.previous['head']})
        sends = ('closed', 'another admission is bound', 'a session of another World', 'a later slot')
        left = {'still bound': ADMISSION, 'the Client queues nothing yet': ADMISSION, 'no Client': ADMISSION}
        for (name, case), row in zip(cases.items(), rows):
            with self.subTest(name):
                v = row['v']
                self.assertEqual((row['exit'], row['stack']), ('head', 0))
                self.assertEqual((v['sends'], v['appended']), (int(name in sends),) * 2)
                self.assertEqual(v['pending' if not case.get('n') else 'pending3'], left.get(name, 0))
                self.assertEqual(v['slots'][case.get('n', 0)][0] != 0, True, 'only the executed marker frees the slot')
                if name in sends:
                    self.assertEqual((v['handle'] >> 16, v['sent_to']), (ACTOR, v['client']))
                    self.assertEqual((v['sent0'] & 0xff, v['sent3']), (L.MARKER, MERCHANT))

    def test_the_head_poll_keeps_every_register(self):
        probe = (self.frame(state=0).replace(f' jmp {self.mine["head"]:#x}\n', '')
                 + ' mov eax,0x11\n mov ecx,0x22\n mov edx,0x33\n mov ebx,0x44\n mov ebp,0x55\n mov edi,0x66\n'
                 + f' jmp {self.mine["head"]:#x}\n')
        patches = [(L.ORDER_NEXT, b'\xff\x25' + SLOT.to_bytes(4, 'little'))]
        (row,) = imgemu.run(self.image, [f' mov dword ptr [{SLOT:#x}],offset s_append\n' + clean() + probe],
                            {'head': self.previous['head']},
                            tuple(f'mov eax,[regs+{4 * n}]' for n in (0, 1, 2, 3, 5, 7, 6)) + ('mov eax,offset world', 'mov eax,[sends]'),
                            data=DATA, helpers=HELPERS, patches=patches)
        self.assertEqual(row['values'][:6], [0x11, 0x22, 0x33, 0x44, 0x55, 0x66])
        self.assertEqual((row['values'][6], row['values'][8]), (row['values'][7], 1))

    def test_the_success_tail_keeps_every_register(self):
        probe = (field_test.world_state() + f' mov dword ptr [{F + 56:#x}],{INITIATOR}\n mov dword ptr [{F + 60:#x}],{MERCHANT}\n'
                 ' mov dword ptr [client+0x248],1\n mov eax,0x11\n mov ecx,0x22\n mov edx,0x33\n mov ebx,0x44\n mov ebp,0x55\n'
                 f' mov edi,offset world\n mov esi,offset players+0x15d\n jmp {self.success:#x}\n')
        patches = [(L.ORDER_NEXT, b'\xff\x25' + SLOT.to_bytes(4, 'little'))]
        (row,) = imgemu.run(self.image, [f' mov dword ptr [{SLOT:#x}],offset s_append\n' + clean() + probe],
                            {'tail': self.previous['success']},
                            tuple(f'mov eax,[regs+{4 * n}]' for n in (0, 1, 2, 3, 5)) + ('mov eax,[regs+24]', 'mov eax,offset players+0x15d'),
                            data=DATA, helpers=HELPERS, patches=patches)
        self.assertEqual(row['values'][:5], [0x11, 0x22, 0x33, 0x44, 0x55])
        self.assertEqual(row['values'][5], row['values'][6])

    def test_slots_are_reused_for_the_same_pair_and_filled_in_turn(self):
        other = f' mov dword ptr [{F + 60:#x}],{OTHER}\n'
        again = self.admit(extra=slot(0, skipped=3))
        second = self.admit(extra=slot(0) + other)
        stale = self.admit(extra=slot(0, world='offset other_world', merchant=OTHER))
        full = self.admit(extra=''.join(slot(n, actor=n + 1) for n in range(L.SLOTS)))
        rows = self.run_cases([again, second, stale, full], {'tail': self.previous['success']})
        w = rows[0]['v']['world']
        self.assertEqual(rows[0]['v']['slots'][:2], [(w, ACTOR, MERCHANT, 0), (0, 0, 0, 0)])
        self.assertEqual(rows[1]['v']['slots'][:2], [(w, ACTOR, MERCHANT, 0), (w, ACTOR, OTHER, 0)])
        self.assertEqual(rows[2]['v']['slots'][:2], [(w, ACTOR, MERCHANT, 0), (0, 0, 0, 0)])
        self.assertEqual(rows[3]['v']['slots'][0], (w, ACTOR, MERCHANT, 0))
        self.assertEqual([s[1] for s in rows[3]['v']['slots'][1:]], [2, 3, 4])

    def order(self, kind=L.CLICK, actor=ACTOR, merchant=MERCHANT, setup=None, world='offset world'):
        record = (f' mov byte ptr [order],{kind}\n mov word ptr [order+1],{actor}\n mov dword ptr [order+3],{merchant}\n'
                  f' mov dword ptr [{L.WORLD:#x}],{world}\n')
        return record + (slot() if setup is None else setup) + f' mov ecx,offset unit\n mov edx,offset order\n mov esi,0x1111\n mov edi,0x2222\n mov ebx,0x3333\n jmp {L.DISPATCH:#x}\n'

    def test_only_the_same_actors_click_on_the_same_merchant_is_skipped(self):
        cases = {'the queued click': dict(), 'another soldier': dict(actor=ACTOR + 1), 'another merchant': dict(merchant=OTHER),
                 'a move order': dict(kind=1), 'nothing armed': dict(setup=''), "another World's slot": dict(setup=slot(world='offset other_world')),
                 'a later slot': dict(setup=slot(0, actor=7) + slot(2))}
        rows = self.run_cases([self.order(**c) for c in cases.values()], {'next': L.DISPATCH_NEXT})
        for name, row in zip(cases, rows):
            with self.subTest(name):
                v = row['v']
                skipped = name in ('the queued click', 'a later slot')
                self.assertEqual((row['exit'], row['stack']), ('next', 0))
                self.assertEqual((v['skipped'], v['runs']), (int(skipped), int(not skipped)))
                if not skipped:
                    self.assertEqual(v['run_record'], v['order'])

    def test_the_marker_closes_the_slot_and_never_reaches_an_actor(self):
        cases = {'its marker': dict(kind=L.MARKER), 'a marker nothing waits for': dict(kind=L.MARKER, setup=''),
                 "another soldier's marker": dict(kind=L.MARKER, actor=ACTOR + 1)}
        rows = self.run_cases([self.order(**c) for c in cases.values()], {'next': L.DISPATCH_NEXT})
        for name, row in zip(cases, rows):
            with self.subTest(name):
                v = row['v']
                self.assertEqual((row['exit'], row['stack'], v['runs'], v['markers'], v['skipped']), ('next', 0, 0, 1, 0))
                self.assertEqual(v['slots'][0][0], v['world'] if name == "another soldier's marker" else 0)

    def test_a_slot_whose_marker_never_runs_gives_the_merchant_back(self):
        almost = self.order(setup=slot(skipped=L.BOUND - 2))
        last = self.order(setup=slot(skipped=L.BOUND - 1))
        rows = self.run_cases([almost, last], {'next': L.DISPATCH_NEXT})
        v = [row['v'] for row in rows]
        self.assertEqual((v[0]['slots'][0][3], v[0]['released'], v[0]['slots'][0][0] != 0), (L.BOUND - 1, 0, True))
        self.assertEqual((v[1]['slots'][0][0], v[1]['released'], v[1]['skipped']), (0, 1, 1))

    def test_the_runtime_reset_and_the_transition_jump_drop_every_slot(self):
        self.assertEqual(hotfix.jump_target(self.image, L.RESET), self.mine['reset'])
        self.assertEqual(hotfix.jump_target(self.image, self.transition), self.mine['crossing'])
        self.assertEqual(hotfix.jump_target(self.image, L.HEAD), self.mine['head'])
        filled = ''.join(slot(n) + f' mov dword ptr [{L.PENDING + 4 * n:#x}],{ADMISSION}\n' for n in range(L.SLOTS))
        rows = self.run_cases([filled + f' jmp {self.mine["reset"]:#x}\n', filled + f' jmp {self.mine["crossing"]:#x}\n'],
                              {'reset': self.previous['reset'], 'transition': self.previous['transition']})
        for row, name in zip(rows, ('reset', 'transition')):
            self.assertEqual(row['exit'], name)
            self.assertEqual([s[0] for s in row['v']['slots']], [0] * L.SLOTS)
            self.assertEqual((row['v']['pending'], row['v']['pending3']), (0, 0))

    def test_the_layer_is_one_page_five_patches_and_refuses_reapplication(self):
        machine, patches = L.plan(self.old)
        self.assertEqual(len(machine), hotfix.PAGE)
        self.assertEqual(sorted(a for a, _ in patches), sorted([self.success, L.HEAD, L.DISPATCH, L.RESET, self.transition]))
        self.assertTrue(set(L.HOOK_SPANS) <= {(a, len(d)) for a, d in patches})
        with self.assertRaises(ValueError):
            L.plan(L._append(self.old))


if __name__ == '__main__':
    unittest.main()
