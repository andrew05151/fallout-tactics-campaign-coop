"""Field merchants trade through the shared barter session (Fable Blocker FB3): the shipped bytes under qemu-i386.

The layer admits a click on a non-hostile merchant by a human player's soldier in contexts 2-4: both games bind a field record,
write the session record the Bunker conversation would have left, and the stock context-1 owner gate then opens the window on both.
The qualification twin, the six re-pointed barter routes, the window capture and the session end are checked here against the
live bytes; the routines the layer calls out to that need a real World (readability, actor lookup, member scan, the three
mission-identity checks) are recording stubs reached through entry patches.

run (from the repository root):  python3 -m unittest tests.test_alpha4_field_barter
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import before, imgemu, through                      # noqa: E402
from tools import campaign_hotfix_layer as hotfix                         # noqa: E402
from tools import campaign_field_barter as L                              # noqa: E402

F, D, B = L.F, L.D, L.B
DATA = '''
world: .zero 0x900
players: .zero 0x3700
actors: .zero 0x800
game: .zero 0x400
vtable: .zero 0x500
client: .zero 0x400
dlist: .zero 64
win_a: .zero 16
win_b: .zero 16
other_world: .zero 0x900
calls: .long 0
ret_eax: .long 0xdead
actor_owner: .long 1
merchant_owner: .long 3
merchant_hp: .long 40
barter_ok: .long 1
members_ok: .long 1
tw_ok: .long 1
'''
HELPERS = '''
s_readable: mov eax,1
 ret
s_actor: mov eax,offset actors
 ret
s_merchant: mov eax,offset actors+0x400
 ret
s_members: mov dword ptr [0xa1ffe0],0x55
 mov eax,[members_ok]
 ret
s_zero: xor eax,eax
 ret
s_one: mov eax,[tw_ok]
 ret
s_nzero: mov eax,1
 test eax,eax
 ret
s_barter_ok: mov eax,[barter_ok]
 ret
'''
STUBS = {L.READABLE: 's_readable', L.RESOLVE_ACTOR: 's_actor', L.RESOLVE_NPC: 's_merchant', L.MEMBERS: 's_members',
         0x1673051: 's_zero', 0x167401f: 's_zero', 0x1674039: 's_zero', 0x1554000: 's_one'}
SLOT = 0x3800f00


def world_state(context=2, mp=1, coop=1, j=0, popup=0, bound=0, game_mode=0, window=0, game_ok=1, owner=1, client_peer=1,
                actor_owner=1, merchant_owner=3, hp=40, barter=1, members=1, tw=1, speech=0, same_world=0):
    return f''' mov dword ptr [{L.CONTEXT:#x}],{context}
 mov dword ptr [{L.COOP:#x}],{coop}
 mov dword ptr [{L.J:#x}],{j}
 mov dword ptr [{L.POPUP:#x}],{popup}
 mov dword ptr [{L.WORLD:#x}],offset world
 mov dword ptr [{L.GAME:#x}],{'offset game' if game_ok else 0}
 mov byte ptr [world+{L.MULTIPLAYER:#x}],{mp}
 mov dword ptr [world+0x2eb],777
 mov dword ptr [world+0x733],offset players
 mov dword ptr [world+0x737],offset players+0x352b
 mov dword ptr [world+0x747],offset dlist+0x40
 mov dword ptr [world+0x743],offset dlist
 mov dword ptr [game+0xfe],offset client
 mov dword ptr [game],0x801ac8
 mov dword ptr [game+0xfa],0x801a58
 mov dword ptr [client],0x824ec0
 mov dword ptr [client+9],0x824d34
 mov dword ptr [client+0x248],0
 mov dword ptr [players+0x15d],0x80942c
 mov dword ptr [players+0x33ce],0x80942c
 mov dword ptr [players+0x15d+0x159],2
 mov dword ptr [players+0x33ce+0x159],2
 mov byte ptr [players+0x15d+4],1
 mov byte ptr [players+0x33ce+4],1
 mov dword ptr [players+0x15d+0x3b],1
 mov dword ptr [players+0x33ce+0x3b],0x26
 mov word ptr [players+0x15d+0x39],1
 mov dword ptr [game+0x136],{window}
 mov dword ptr [game+0x156],{game_mode}
 mov dword ptr [client+0x130],{client_peer}
 mov dword ptr [{L.BUNKER_WORDS:#x}],0x1111
 mov dword ptr [{F:#x}],{bound}
 mov dword ptr [{F + 4:#x}],{'offset world' if same_world else 0}
 mov dword ptr [{F + 36:#x}],0
 mov dword ptr [{F + 44:#x}],0
 mov dword ptr [{F + 48:#x}],0
 mov dword ptr [{F + 20:#x}],0
 mov dword ptr [players+0x15d+0x31],1
 mov dword ptr [players+0x33ce+0x31],0x55
 mov dword ptr [players+0x18e],1
 mov dword ptr [players+0x33ff],0x55
 mov dword ptr [actors+0x163],{actor_owner}
 mov dword ptr [actors+0x400+0x163],{merchant_owner}
 mov dword ptr [actors+0x400+0x281],{hp}
 mov dword ptr [actors+0x400],offset vtable
 mov dword ptr [vtable+0x3f8],offset s_barter_ok
 mov dword ptr [barter_ok],{barter}
 mov dword ptr [members_ok],{members}
 mov dword ptr [tw_ok],{tw}
 mov dword ptr [{D:#x}],0
 mov dword ptr [{B:#x}],0
 mov dword ptr [{D + 0x104:#x}],5
'''


EXITS = {'prior_gate': L.PREVIOUS[L.GATE], 'bunker_gate': L.CONTEXT1_GATE, 'prior_update': L.PREVIOUS[L.UPDATE],
         'prior_reset': L.PREVIOUS[L.RESET_CALL], 'qualify_stock': L.QUALIFY, 'window_return': L.WINDOW_RETURN, 'bunker_route': 0xa46a8a, 'router': 0xd00000}
RECORD = ('mov eax,[%d]' % F, 'mov eax,[%d]' % (F + 4), 'mov eax,[%d]' % (F + 36), 'mov eax,[%d]' % (F + 44),
          'mov eax,[%d]' % (F + 48), 'mov eax,[%d]' % L.BUNKER_WORDS, 'mov eax,[%d]' % D, 'mov eax,[%d]' % (D + 4),
          'mov eax,[%d]' % (D + 12), 'mov eax,[%d]' % (D + 16), 'mov eax,[%d]' % (D + 0x58), 'mov eax,[%d]' % B,
          'mov eax,[%d]' % (F + 20), 'mov eax,[%d]' % (F + 16), 'mov eax,[regs+28]', 'mov eax,[regs+24]', 'mov eax,[%d]' % (F + 24),
          'mov eax,[%d]' % (F + 40), 'mov eax,[%d]' % (D + 0xa0), 'mov eax,[%d]' % (D + 0xe8), 'mov eax,[%d]' % (D + 0xb0),
          'mov eax,[%d]' % (F + 32), 'mov eax,[%d]' % (B + 16), 'mov eax,[%d]' % (B + 24), 'mov eax,[ret_eax]', 'mov eax,[%d]' % L.CONTEXT, 'mov eax,[%d]' % (F + 28))
(V_F, V_FWORLD, V_WHY, V_REFUSED, V_ABORTS, V_WORDS, V_D, V_DWORLD, V_HANDLE, V_MERCHANT, V_HOLD, V_B, V_ADMITS, V_PREV, V_EDI,
 V_ESI, V_CLOSES, V_CAPTURED, V_CLIENT, V_SLOT, V_B0, V_POLLS, V_BWIN, V_BFAIL, V_RET, V_CTX, V_SAVED) = range(len(RECORD))
INITIATOR, MERCHANT = 0x36f0006, 0x570002


class FieldBarter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = through('campaign_field_barter')
        cls.old = before('campaign_field_barter')

    def run_cases(self, cases):
        patches = [(address, b'\xff\x25' + (SLOT + 4 * n).to_bytes(4, 'little')) for n, address in enumerate(STUBS)]
        prefix = ''.join(f' mov dword ptr [{SLOT + 4 * n:#x}],offset {name}\n' for n, name in enumerate(STUBS.values()))
        return imgemu.run(self.image, [prefix + case for case in cases], EXITS, RECORD, data=DATA, helpers=HELPERS, patches=patches)

    def click(self, **kw):
        record = kw.pop('record', 'players+0x15d')
        initiator, merchant = kw.pop('handles', (INITIATOR, MERCHANT))
        return (world_state(**kw) + f''' sub esp,0x40
 mov dword ptr [esp+0x14],{initiator}
 mov dword ptr [esp+0x18],{merchant}
 mov edi,offset world
 mov esi,offset {record}
 lea ebx,[game+0xfa]
 mov ebp,0x5a5a5a5a
 jmp {L.GATE:#x}
''')

    CASES = {'admitted': {}, 'admitted by the Guest soldier': dict(record='players+0x33ce', actor_owner=38),
             'admitted in a story': dict(context=3), 'admitted in the finale': dict(context=4),
             'context 0': dict(context=0), 'context 1': dict(context=1), 'original multiplayer': dict(coop=0),
             'single player World': dict(mp=0), 'transition': dict(j=5),
             'already bound': dict(bound=1),
             # FB5: this game's own window words are not part of the decision, so a game with one set admits exactly as its twin does
             'admitted with a local message window word': dict(popup=0x2000), 'admitted with a local conversation window': dict(window=0x1234),
             'admitted with the barter window mode': dict(game_mode=6),
             'admitted with all three local words': dict(popup=0x2000, window=0x1234, game_mode=6),
             'no Game': dict(game_ok=0), 'not a player soldier': dict(record='players+0x2ba'),
             'merchant is a player soldier': dict(merchant_owner=38), 'merchant owner 1': dict(merchant_owner=1),
             'merchant dead': dict(hp=0), 'merchant refuses to trade': dict(barter=0), 'members not found': dict(members=0),
             'twin fails': dict(tw=0)}

    def test_admission_binds_the_session_and_leaves_the_stock_gate_to_open_the_window(self):
        rows = self.run_cases([self.click(**c) for c in self.CASES.values()])
        for (name, case), row in zip(self.CASES.items(), rows):
            with self.subTest(name):
                v = row['values']
                self.assertEqual(row['stack'], 0x40, 'the gate is left with the stack it was entered with')
                if name.startswith('admitted'):
                    self.assertEqual(row['exit'], 'bunker_gate')
                    self.assertEqual((v[V_F], v[V_D], v[V_B], v[V_HOLD], v[V_ADMITS], v[V_REFUSED]), (1, 2, 1, 1, 1, 0))
                    self.assertEqual((v[V_DWORLD], v[V_HANDLE], v[V_MERCHANT]), (v[V_FWORLD], INITIATOR, MERCHANT))
                    self.assertEqual(v[V_WORDS], v[V_CLIENT - V_CLIENT + V_WORDS])
                    self.assertNotEqual(v[V_WORDS], 0x1111, 'the Bunker client word is held at this Client for the session')
                    self.assertEqual(v[V_PREV], 0x1111, 'and its previous value kept for the end of the session')
                    self.assertEqual(v[V_B0], 0x13)
                    self.assertEqual(v[V_CTX], 1, 'the Bunker context for the length of the session')
                    self.assertEqual(v[V_SAVED], case.get('context', 2), 'and the story context kept for the end')
                    self.assertEqual(v[V_EDI], v[V_FWORLD], 'EDI is still the World')
                    self.assertNotEqual(v[V_ESI], 0)
                else:
                    self.assertEqual(row['exit'], 'prior_gate', 'everything refused reaches the guard exactly as before')
                    self.assertEqual((v[V_F], v[V_D], v[V_B]), (case.get('bound', 0), 0, 0))
                    self.assertEqual(v[V_CTX], case.get('context', 2), 'a refusal leaves the context alone')
                    self.assertEqual(v[V_WORDS], 0x1111, 'a refused click leaves the Bunker client word alone')

    def test_a_further_call_in_a_bound_world_ends_at_the_stock_refusal(self):
        def call(**kw):
            return (world_state(**kw) + f''' push {MERCHANT}
 push {INITIATOR}
 push {L.WINDOW_RETURN:#x}
 push 0x5a5a5a5a
 push 0x5a5a5a5a
 push offset players+0x15d
 push offset world
 mov edi,offset world
 mov esi,offset players+0x15d
 lea ebx,[game+0xfa]
 jmp {L.GATE:#x}
''')
        cases = {'story context swapped': dict(bound=1, same_world=1, context=1), 'unswapped': dict(bound=1, same_world=1)}
        rows = self.run_cases([call(**c) for c in cases.values()])
        for (name, case), row in zip(cases.items(), rows):
            v = row['values']
            self.assertEqual((row['exit'], row['stack']), ('window_return', 0), name)
            self.assertEqual((v[V_F], v[V_REFUSED], v[V_WHY], v[V_ABORTS]), (1, 1, 0x83, 0), 'refused with the session untouched: nothing opens, nothing is released')
            self.assertEqual(v[V_CTX], case.get('context', 2))

    BOUND = f''' mov dword ptr [{F:#x}],1
 mov dword ptr [{F + 4:#x}],offset world
 mov dword ptr [{F + 8:#x}],offset game
 mov dword ptr [{F + 12:#x}],offset client
 mov dword ptr [{F + 16:#x}],0x1111
 mov dword ptr [{L.BUNKER_WORDS:#x}],offset client
 mov dword ptr [{D:#x}],2
 mov dword ptr [{D + 0x58:#x}],1
 mov dword ptr [{B:#x}],1
 mov dword ptr [{F + 28:#x}],3
 mov dword ptr [{L.CONTEXT:#x}],1
 mov dword ptr [{F + 32:#x}],0
 mov dword ptr [{F + 40:#x}],0
 mov dword ptr [game+0x11a],offset win_a
 mov dword ptr [game+0x11e],offset win_b
 mov dword ptr [win_a],0x7ff758
 mov dword ptr [win_b],0x7ff8ec
'''

    def update_case(self, bound='', world='world', **kw):
        return (world_state(**kw) + self.BOUND + bound + f' mov esi,offset {world}\n mov ebx,0x22222222\n jmp {L.UPDATE:#x}\n')

    def test_the_update_captures_the_two_windows_then_ends_the_session_when_they_are_gone(self):
        cases = {'waiting for the window': dict(game_mode=0), 'window open': dict(game_mode=6),
                 'window open, no card yet': dict(game_mode=6, window=5),
                 'open and still held': dict(bound=f' mov dword ptr [{B:#x}],2\n mov dword ptr [{F + 40:#x}],1\n', game_mode=6),
                 'closed, still held': dict(bound=f' mov dword ptr [{B:#x}],2\n mov dword ptr [{F + 40:#x}],1\n', game_mode=0),
                 'closed, hold released': dict(bound=f' mov dword ptr [{B:#x}],2\n mov dword ptr [{F + 40:#x}],1\n'
                                                     f' mov dword ptr [{D + 0x58:#x}],0\n', game_mode=0),
                 'another World': dict(world='other_world'), 'times out': dict(bound=f' mov dword ptr [{F + 32:#x}],{L.ABORT_TICKS + 1}\n'),
                 'not bound': dict(bound=f' mov dword ptr [{F:#x}],0\n', game_mode=6), 'transition': dict(j=5, game_mode=6)}
        rows = self.run_cases([self.update_case(**c) for c in cases.values()])
        v = {name: row['values'] for name, row in zip(cases, rows)}
        for name, row in zip(cases, rows):
            self.assertEqual((row['exit'], row['stack']), ('prior_update', 0), name)
        self.assertEqual((v['waiting for the window'][V_B], v['waiting for the window'][V_F]), (1, 1))
        self.assertEqual((v['window open'][V_B], v['window open'][V_CAPTURED], v['window open'][V_F]), (2, 1, 1))
        self.assertEqual((v['open and still held'][V_F], v['open and still held'][V_D]), (1, 2))
        self.assertEqual((v['closed, still held'][V_F], v['closed, still held'][V_D]), (1, 2))
        done = v['closed, hold released']
        self.assertEqual((done[V_F], done[V_D], done[V_B], done[V_CLOSES], done[V_WORDS]), (0, 0, 0, 1, 0x1111))
        self.assertEqual((done[V_CTX], done[V_SAVED]), (3, 0), 'the story context is back, once')
        for name in ('another World', 'transition', 'times out'):
            self.assertEqual((v[name][V_F], v[name][V_D], v[name][V_WORDS], v[name][V_CTX]), (0, 0, 0x1111, 3), name)
        self.assertEqual((v['not bound'][V_F], v['not bound'][V_B], v['not bound'][V_CTX]), (0, 1, 1), 'an unbound record is not touched')

    def windows_case(self, bound='', **kw):
        return (world_state(**kw) + self.BOUND + bound + f' lea ebx,[game+0xfa]\n mov eax,0x1\n jmp {L.WINDOWS:#x}\n')

    def test_the_stock_window_return_captures_the_windows_in_the_click_tick(self):
        cases = {'open': dict(game_mode=6), 'not open': dict(game_mode=0), 'conversation window': dict(game_mode=6, window=5),
                 'not bound': dict(bound=f' mov dword ptr [{F:#x}],0\n', game_mode=6),
                 'already captured': dict(bound=f' mov dword ptr [{B:#x}],2\n', game_mode=6)}
        rows = self.run_cases([self.windows_case(**c) for c in cases.values()])
        v = {name: row['values'] for name, row in zip(cases, rows)}
        for name, row in zip(cases, rows):
            self.assertEqual((row['exit'], row['stack']), ('window_return', 0), name)
            self.assertEqual(row['values'][V_F] if name != 'not bound' else 0, row['values'][V_F] if name != 'not bound' else 0)
        self.assertEqual((v['open'][V_B], v['open'][V_CAPTURED], v['open'][V_BWIN]), (2, 1, v['open'][V_BWIN]))
        self.assertNotEqual(v['open'][V_BWIN], 0)
        for name in ('not open', 'conversation window'):
            # the stock call opened no pair of windows: the session ends in that tick (the World is held from here, no later update would time it out)
            w = v[name]
            self.assertEqual((w[V_F], w[V_D], w[V_B], w[V_CAPTURED], w[V_ABORTS], w[V_WORDS], w[V_CTX], w[V_SAVED]), (0, 0, 0, 0, 1, 0x1111, 3, 0), name)
        self.assertEqual((v['not bound'][V_B], v['not bound'][V_CAPTURED]), (1, 0))
        self.assertEqual(v['already captured'][V_B], 2)

    def test_the_session_reset_drops_a_bound_session_and_restores_the_bunker_word(self):
        cases = [world_state() + self.BOUND + f' jmp {L.RESET_CALL:#x}\n', world_state() + f' jmp {L.RESET_CALL:#x}\n']
        a, b = self.run_cases(cases)
        self.assertEqual((a['exit'], a['values'][V_F], a['values'][V_WORDS], a['values'][V_CTX]), ('prior_reset', 0, 0x1111, 3))
        self.assertEqual((b['exit'], b['values'][V_F], b['values'][V_WORDS]), ('prior_reset', 0, 0x1111))

    def refused_case(self, bound=True, extra=''):
        return (world_state() + (self.BOUND if bound else '') + extra + f''' push 0
 push 0
 push {L.WINDOW_RETURN:#x}
 push 0x1111
 push 0x2222
 push 0x3333
 push 0x4444
 jmp {L.REFUSED:#x}
''')

    def test_every_refusal_of_the_stock_barter_ends_a_session_bound_in_that_call(self):
        cases = {'bound, not captured': self.refused_case(), 'bound and captured': self.refused_case(extra=f' mov dword ptr [{F + 40:#x}],1\n'),
                 'not bound': self.refused_case(bound=False), 'bound, merchant state moved on': self.refused_case(extra=f' mov dword ptr [{B:#x}],2\n')}
        rows = self.run_cases(list(cases.values()))
        v = {name: row for name, row in zip(cases, rows)}
        for name, row in v.items():
            self.assertEqual((row['exit'], row['stack']), ('window_return', 0), name)
        w = v['bound, not captured']['values']
        self.assertEqual((w[V_F], w[V_D], w[V_B], w[V_ABORTS], w[V_WORDS], w[V_CTX], w[V_SAVED]), (0, 0, 0, 1, 0x1111, 3, 0))
        for name in ('bound and captured', 'bound, merchant state moved on'):
            self.assertEqual((v[name]['values'][V_F], v[name]['values'][V_ABORTS]), (1, 0), name)
        self.assertEqual((v['not bound']['values'][V_F], v['not bound']['values'][V_ABORTS]), (0, 0))

    def test_the_end_gives_back_only_what_is_still_the_sessions(self):
        # a transition may already have written the next session's own context and Client word: the end must not put the old ones over them
        keep = f' mov dword ptr [{L.CONTEXT:#x}],2\n mov dword ptr [{L.BUNKER_WORDS:#x}],0x4444\n'
        cases = [world_state() + self.BOUND + keep + f' jmp {L.RESET_CALL:#x}\n',
                 world_state() + self.BOUND + f' jmp {L.RESET_CALL:#x}\n']
        a, b = self.run_cases(cases)
        self.assertEqual((a['exit'], a['values'][V_F], a['values'][V_WORDS], a['values'][V_CTX], a['values'][V_SAVED]), ('prior_reset', 0, 0x4444, 2, 0))
        self.assertEqual((b['values'][V_WORDS], b['values'][V_CTX]), (0x1111, 3))

    def test_the_qualification_is_the_twin_while_bound_and_the_bunkers_own_otherwise(self):
        target = hotfix.jump_target(self.image, L.QUALIFY_CALLS[0])
        tail = f' call {target:#x}\n mov [ret_eax],eax\n'
        rows = self.run_cases([world_state() + self.BOUND + tail, world_state() + tail, world_state(tw=0) + self.BOUND + tail,
                               world_state() + self.BOUND + f' mov dword ptr [{F + 4:#x}],0x1234\n' + tail])
        self.assertEqual([r['exit'] for r in rows], ['returned', 'qualify_stock', 'returned', 'returned'])
        self.assertEqual(rows[0]['values'][V_RET], 1)
        self.assertEqual(rows[2]['values'][V_RET], 0)
        self.assertEqual(rows[3]['values'][V_RET], 0, 'a record bound to another World never qualifies')

if __name__ == '__main__':
    unittest.main()
