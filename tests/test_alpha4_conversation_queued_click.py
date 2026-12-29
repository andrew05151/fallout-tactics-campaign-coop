"""An NPC click queued while a shared conversation was opening is not run again after it closed (layer
``campaign_conversation_queued_click``): shipped bytes under qemu-i386.

The four admission tails, the World update head, the reset and the transition jump run against the composed image; the skip and the
marker's sending and execution are layer N1's own routes in the same image (its append and the actor's order handler are recording stubs).

run (from the repository root):  python3 -m unittest tests.test_alpha4_conversation_queued_click
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import before, imgemu, through                      # noqa: E402
from tests import test_alpha4_barter_queued_click as n1_test              # noqa: E402
from tests import test_alpha4_field_barter as field_test                  # noqa: E402
from tools import campaign_barter_queued_click as queued                  # noqa: E402
from tools import campaign_conversation_queued_click as L                 # noqa: E402
from tools import campaign_field_barter as field                          # noqa: E402
from tools import campaign_hotfix_layer as hotfix                         # noqa: E402

F = field.F
SLOT = n1_test.SLOT
ACTOR_HANDLE, NPC, OTHER_NPC = 0x05390570, 0x023f0096, 0x02400096
ACTOR = ACTOR_HANDLE >> 16
ADMISSION = 9
CONTEXTS = tuple(L.TAILS)
ENTRIES = tuple(f'mov eax,[{L.P + 16 * n + k:#x}]' for n in range(L.SLOTS) for k in (0, 4, 8, 12))
SLOTS = tuple(f'mov eax,[{L.N + 16 * n + k:#x}]' for n in range(L.SLOTS) for k in (0, 4, 8, 12))
PENDINGS = tuple(f'mov eax,[{L.N_PENDING + 4 * n:#x}]' for n in range(L.SLOTS))
NAMED = ('armed', 'handed', 'dropped', 'sends', 'sent0', 'sent3', 'sent_handle', 'world', 'game', 'skipped', 'markers', 'runs')
RECORD = (f'mov eax,[{L.ARMED:#x}]', f'mov eax,[{L.HANDED:#x}]', f'mov eax,[{L.DROPPED:#x}]', 'mov eax,[sends]', 'mov eax,[sent]',
          'mov eax,[sent+3]', 'mov eax,[sent_handle]', 'mov eax,offset world', 'mov eax,offset game', f'mov eax,[{queued.SKIPPED:#x}]',
          f'mov eax,[{queued.MARKERS:#x}]', 'mov eax,[runs]') + ENTRIES + SLOTS + PENDINGS


def clean():
    return (n1_test.clean() + ''.join(f' mov dword ptr [{L.P + 4 * n:#x}],0\n' for n in range(L.RECORD_BYTES // 4))
            + ''.join(f' mov dword ptr [{d + a:#x}],0\n' for d in CONTEXTS for a in (0, 8, L.D_HOLD, L.D_INITIATOR, L.D_ADMISSIONS, 0x3c)))


def bound(d, initiator=1, admission=ADMISSION, state=1, hold=0, actor=ACTOR_HANDLE, npc=NPC, world='offset world', game='offset game'):
    return (f' mov dword ptr [{d:#x}],{state}\n mov dword ptr [{d + 4:#x}],{world}\n mov dword ptr [{d + 8:#x}],{game}\n'
            f' mov dword ptr [{d + L.D_ACTOR:#x}],{actor}\n mov dword ptr [{d + L.D_NPC:#x}],{npc}\n mov dword ptr [{d + L.D_HOLD:#x}],{hold}\n'
            f' mov dword ptr [{d + L.D_INITIATOR:#x}],{initiator}\n mov dword ptr [{d + L.D_ADMISSIONS:#x}],{admission}\n')


class Conversation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = through('campaign_conversation_queued_click')
        cls.old = before('campaign_conversation_queued_click')
        cls.previous, cls.transition = L.verify(cls.old)
        cls.mine = L.build(hotfix.next_page_address(cls.old), cls.previous)[1]

    def run_cases(self, cases, exits):
        patches = [(queued.ORDER_NEXT, b'\xff\x25' + SLOT.to_bytes(4, 'little'))]
        prefix = f' mov dword ptr [{SLOT:#x}],offset s_append\n' + clean()
        rows = imgemu.run(self.image, [prefix + case for case in cases], exits, RECORD, data=n1_test.DATA, helpers=n1_test.HELPERS,
                          patches=patches)
        for row in rows:
            v = dict(zip(NAMED, row['values']))
            flat = row['values'][len(NAMED):]
            v['entries'] = [tuple(flat[4 * n:4 * n + 4]) for n in range(L.SLOTS)]
            v['slots'] = [tuple(flat[16 + 4 * n:16 + 4 * n + 4]) for n in range(L.SLOTS)]
            v['pending'] = flat[32:36]
            row['v'] = v
        return rows

    def test_every_records_admission_tail_arms_both_games_and_only_the_initiators_game_owes_the_marker(self):
        cases, expect = [], []
        for d in CONTEXTS:
            for initiator in (1, 0):
                cases.append(field_test.world_state() + bound(d, initiator) + ' mov eax,0x11\n mov ecx,0x22\n mov edx,0x33\n mov ebx,0x44\n'
                             f' mov ebp,0x55\n mov esi,0x66\n mov edi,0x77\n jmp {L.TAILS[d]:#x}\n')
                expect.append((d, initiator))
        exits = {f'tail_{d:#x}': L.TAILS[d] + 6 for d in CONTEXTS}
        patches = [(queued.ORDER_NEXT, b'\xff\x25' + SLOT.to_bytes(4, 'little'))]
        record = RECORD + tuple(f'mov eax,[regs+{4 * n}]' for n in (0, 1, 2, 3, 5, 6, 7)) + tuple(f'mov eax,[{d + 0x3c:#x}]' for d in CONTEXTS)
        rows = imgemu.run(self.image, [f' mov dword ptr [{SLOT:#x}],offset s_append\n' + clean() + c for c in cases], exits, record,
                          data=n1_test.DATA, helpers=n1_test.HELPERS, patches=patches)
        for (d, initiator), row in zip(expect, rows):
            with self.subTest(record=hex(d), initiator=initiator):
                values = row['values']
                v = dict(zip(NAMED, values))
                flat = values[len(NAMED):]
                self.assertEqual((row['exit'], row['stack']), (f'tail_{d:#x}', 0))
                self.assertEqual(tuple(flat[16:20]), (v['world'], ACTOR, NPC, 0))                     # N1's slot
                self.assertEqual(tuple(flat[0:4]), (d, ADMISSION, ACTOR, NPC) if initiator else (0, 0, 0, 0))
                self.assertEqual((v['armed'], v['sends']), (1, 0), 'nothing is sent at the admission')
                tail = values[len(RECORD):]
                self.assertEqual(tail[:7], [0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77], 'every register is passed on')
                self.assertEqual(tail[7 + CONTEXTS.index(d)], 1, "the admission's own counter instruction still runs")

    def frame(self, d=0xa45000, n=0, entry=True, slot_world='offset world', actor=ACTOR, npc=NPC, window=0, pending=0, here='offset world', **kw):
        """A World update head with this game owing the marker of slot ``n``."""
        record = dict(dict(state=2), **kw)
        return (field_test.world_state() + bound(d, **record) + n1_test.slot(n, world=slot_world, actor=actor, merchant=npc)
                + (f' mov dword ptr [{L.P + 16 * n:#x}],{d}\n mov dword ptr [{L.P + 16 * n + 4:#x}],{ADMISSION}\n'
                   f' mov dword ptr [{L.P + 16 * n + 8:#x}],{ACTOR}\n mov dword ptr [{L.P + 16 * n + 12:#x}],{NPC}\n' if entry else '')
                + f' mov dword ptr [{L.N_PENDING + 4 * n:#x}],{pending}\n mov dword ptr [game+{L.GAME_WINDOW:#x}],{window}\n'
                f' mov dword ptr [{L.GAME:#x}],offset game\n mov dword ptr [{F:#x}],0\n mov byte ptr [client+{queued.QUEUES:#x}],1\n'
                f' mov esi,{here}\n jmp {self.mine["head"]:#x}\n')

    def test_the_marker_is_handed_over_once_the_conversation_has_ended_and_not_before(self):
        cases = {'still held': dict(hold=1), 'a speech window is up': dict(window=0x1234), 'held and a window': dict(hold=1, window=1),
                 'not yet presented': dict(state=1), 'presented, released, no window': dict(), 'the record is idle': dict(state=0),
                 'another admission is bound': dict(admission=ADMISSION + 1, state=1, hold=1),
                 'the Game is another': dict(game='offset other_world', window=1), 'a mission record': dict(d=0xb45000),
                 'a later slot': dict(n=3)}
        ended = ('presented, released, no window', 'the record is idle', 'another admission is bound', 'the Game is another',
                 'a mission record', 'a later slot')
        rows = self.run_cases([self.frame(**c) for c in cases.values()], {'n1': self.previous['head']})
        for (name, case), row in zip(cases.items(), rows):
            with self.subTest(name):
                v, n = row['v'], case.get('n', 0)
                self.assertEqual((row['exit'], row['stack']), ('n1', 0))
                self.assertEqual(v['handed'], int(name in ended))
                self.assertEqual(v['pending'][n], 0xffffffff if name in ended else 0)
                self.assertEqual(v['entries'][n][0] != 0, name not in ended)
                self.assertEqual(v['slots'][n][0], v['world'], 'only the executed marker frees the slot')

    def test_an_entry_whose_slot_was_cleared_or_taken_over_is_dropped_without_a_marker(self):
        cases = {'the slot was reset': dict(slot_world=0), 'another World': dict(here='offset other_world'),
                 'another actor': dict(actor=ACTOR + 1), 'another NPC': dict(npc=OTHER_NPC),
                 'a barter already owes the marker': dict(pending=4)}
        rows = self.run_cases([self.frame(**c) for c in cases.values()], {'n1': self.previous['head']})
        for (name, case), row in zip(cases.items(), rows):
            with self.subTest(name):
                v = row['v']
                self.assertEqual((row['exit'], v['handed'], v['dropped'], v['entries'][0][0]), ('n1', 0, 1, 0))
                self.assertEqual(v['pending'][0], 4 if case.get('pending') else 0)

    def test_the_composed_head_sends_one_marker_in_the_frame_the_conversation_has_ended(self):
        # from the layer's own head through layer N1's head (the composed route) to the World update head below it
        below = queued.verify(before('campaign_barter_queued_click'))[0]['head']
        rows = self.run_cases([self.frame(), self.frame(hold=1), self.frame(entry=False)], {'below': below})
        ended, held, nothing = (row['v'] for row in rows)
        self.assertEqual((ended['sends'], ended['sent0'] & 0xff, ended['sent3'], ended['sent_handle'] >> 16), (1, queued.MARKER, NPC, ACTOR))
        self.assertEqual(ended['pending'][0], 0)
        self.assertEqual((held['sends'], nothing['sends']), (0, 0))

    def test_the_click_behind_the_admission_is_skipped_and_the_marker_releases_the_slot(self):
        order = lambda kind: (f' mov byte ptr [order],{kind}\n mov word ptr [order+1],{ACTOR}\n mov dword ptr [order+3],{NPC}\n'
                              f' mov dword ptr [{L.WORLD:#x}],offset world\n mov ecx,offset unit\n mov edx,offset order\n jmp {queued.DISPATCH:#x}\n')
        armed = field_test.world_state() + bound(0xa45000) + f' mov dword ptr [{L.GAME:#x}],offset game\n mov dword ptr [back],offset {{back}}\n'
        arm = field_test.world_state() + n1_test.slot(0, merchant=NPC)
        rows = self.run_cases([arm + order(queued.CLICK), arm + order(queued.MARKER),
                               arm + f' mov dword ptr [{L.N:#x}],0\n' + order(queued.CLICK)], {'next': queued.DISPATCH_NEXT})
        click, marker, after = (row['v'] for row in rows)
        self.assertEqual((click['skipped'], click['runs']), (1, 0))
        self.assertEqual((marker['markers'], marker['runs'], marker['slots'][0][0]), (1, 0, 0))
        self.assertEqual((after['skipped'], after['runs']), (0, 1), 'a click made after the marker reaches the actor')

    def test_slots_are_reused_for_the_same_pair_and_filled_in_turn(self):
        tail = L.TAILS[0xa45000]
        case = lambda extra: field_test.world_state() + bound(0xa45000) + extra + f' jmp {tail:#x}\n'
        again = case(n1_test.slot(0, merchant=NPC, skipped=3) + f' mov dword ptr [{L.N_PENDING:#x}],5\n')
        second = case(n1_test.slot(0, merchant=OTHER_NPC))
        full = case(''.join(n1_test.slot(n, actor=n + 1, merchant=NPC) for n in range(L.SLOTS)))
        rows = self.run_cases([again, second, full], {'tail': tail + 6})
        v = [row['v'] for row in rows]
        w = v[0]['world']
        self.assertEqual((v[0]['slots'][:2], v[0]['pending'][0]), ([(w, ACTOR, NPC, 0), (0, 0, 0, 0)], 0))
        self.assertEqual(v[1]['slots'][:2], [(w, ACTOR, OTHER_NPC, 0), (w, ACTOR, NPC, 0)])
        self.assertEqual(v[1]['entries'][1], (0xa45000, ADMISSION, ACTOR, NPC))
        self.assertEqual((v[2]['slots'][0], [s[1] for s in v[2]['slots'][1:]]), ((w, ACTOR, NPC, 0), [2, 3, 4]))

    def test_the_runtime_reset_and_the_transition_jump_drop_every_entry_and_go_on_to_n1(self):
        self.assertEqual(hotfix.jump_target(self.image, L.RESET), self.mine['reset'])
        self.assertEqual(hotfix.jump_target(self.image, self.transition), self.mine['crossing'])
        self.assertEqual(hotfix.jump_target(self.image, L.HEAD), self.mine['head'])
        filled = ''.join(f' mov dword ptr [{L.P + 16 * n:#x}],0xa45000\n' for n in range(L.SLOTS))
        rows = self.run_cases([filled + f' jmp {self.mine["reset"]:#x}\n', filled + f' jmp {self.mine["crossing"]:#x}\n'],
                              {'reset': self.previous['reset'], 'transition': self.previous['transition']})
        for row, name in zip(rows, ('reset', 'transition')):
            self.assertEqual((row['exit'], [e[0] for e in row['v']['entries']]), (name, [0] * L.SLOTS))

    def test_the_layer_is_one_page_seven_patches_and_refuses_reapplication(self):
        machine, patches = L.plan(self.old)
        self.assertEqual(len(machine), hotfix.PAGE)
        self.assertEqual(sorted(a for a, _ in patches), sorted([*L.TAILS.values(), L.HEAD, L.RESET, self.transition]))
        self.assertTrue(set(L.HOOK_SPANS) <= {(a, len(d)) for a, d in patches})
        with self.assertRaises(ValueError):
            L.plan(L._append(self.old))


if __name__ == '__main__':
    unittest.main()
