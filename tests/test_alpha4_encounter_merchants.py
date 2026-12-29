"""The T01-T04 encounter merchants hold the original shared conversation (comprehensive review of ``bi3``, B2): shipped bytes under qemu-i386.

The click-line dispatch, the presenter admission, the qualification and setup dispatchers, the session end and the resets run against the
composed image.  Readability, actor lookup, member scan and the three mission-identity checks are recording stubs, as in the field barter test.

run (from the repository root):  python3 -m unittest tests.test_alpha4_encounter_merchants
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import before, imgemu, through                      # noqa: E402
from tests import test_alpha4_field_barter as field_test                  # noqa: E402
from tools import campaign_encounter_merchants as L                       # noqa: E402
from tools import campaign_field_barter as field                          # noqa: E402
from tools import campaign_guest_transition_reset as guest_reset          # noqa: E402
from tools import campaign_host_transition_reset as host_reset            # noqa: E402
from tools import campaign_hotfix_layer as hotfix                         # noqa: E402
from tools import campaign_transition_reset_chain as transition           # noqa: E402

D, F, E = L.D, L.F, L.E
SLOT = field_test.SLOT
INITIATOR, MERCHANT = field_test.INITIATOR, field_test.MERCHANT
NAMES = {'state': L.STATE, 'eworld': L.EWORLD, 'eclient': L.ECLIENT, 'saved': L.SAVED_CONTEXT, 'previous': L.PREVIOUS_CLIENT,
         'admitted': L.ADMITTED, 'ends': L.ENDS, 'last': L.LAST, 'refusals': L.REFUSALS, 'forced': L.FORCED, 'gate': L.GATE_REFUSED,
         'mark': L.MARK, 'routed': L.ROUTED, 'drained': L.DRAINED, 'context': L.CONTEXT, 'words': L.BUNKER_WORDS, 'd': D,
         'epoch': D + 0x100, 'count': D + 0x104, 'waive': L.direct.WAIVE}
RECORD = tuple(f'mov eax,[{a:#x}]' for a in NAMES.values()) + ('mov eax,offset world', 'mov eax,offset client', 'mov eax,[ret_eax]')
EXTRA = ('world', 'client', 'ret')
NODE_NAMES = ('Farmer', 'Hermit', 'Trader', 'Merchant', 'Farmers', 'Farme', 'farmer', 'Boss', '')


def text(label, name):
    return f'{label}: .byte ' + ','.join(map(str, (name + '\0').encode('utf-16-le'))) + '\n'


DATA = field_test.DATA + 'node: .zero 64\n' + ''.join(text(f'text{n}', name) for n, name in enumerate(NODE_NAMES))


def clean():
    return ''.join(f' mov dword ptr [{E + 4 * n:#x}],0\n' for n in range(24)) + f' mov dword ptr [{F:#x}],0\n'


def world(context=4, code=0x5401, **kw):
    return field_test.world_state(context=context, **kw) + f' mov dword ptr [{L.AUTHORED:#x}],{code}\n mov dword ptr [{D + 0x100:#x}],0\n'


def bound(context=1, words='offset client'):
    """The state a successful admission leaves, before the Bunker's own record exists."""
    return f''' mov dword ptr [{L.STATE:#x}],1
 mov dword ptr [{L.EWORLD:#x}],offset world
 mov dword ptr [{L.EGAME:#x}],offset game
 mov dword ptr [{L.ECLIENT:#x}],offset client
 mov dword ptr [{L.PREVIOUS_CLIENT:#x}],0x1111
 mov dword ptr [{L.SAVED_CONTEXT:#x}],4
 mov dword ptr [{L.CONTEXT:#x}],{context}
 mov dword ptr [{L.BUNKER_WORDS:#x}],{words}
 mov dword ptr [{L.SEEN_ADMISSIONS:#x}],5
'''


def record(state=2, held=0, phase=0x1a, epoch=0, owner='offset world'):
    return f''' mov dword ptr [{D:#x}],{state}
 mov dword ptr [{D + 4:#x}],{owner}
 mov dword ptr [{D + 8:#x}],offset game
 mov dword ptr [{D + 0x58:#x}],{held}
 mov dword ptr [{D + 0xb8:#x}],1
 mov dword ptr [{D + 0xd0:#x}],2
 mov dword ptr [{D + 0xd4:#x}],1
 mov dword ptr [{D + 0xd8:#x}],0
 mov dword ptr [{D + 0xb0:#x}],{phase}
 mov dword ptr [{D + 0x100:#x}],{epoch}
'''


class EncounterMerchants(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = through('campaign_encounter_merchants')
        cls.old = before('campaign_encounter_merchants')
        cls.previous, cls.theirs, cls.stock, cls.transition = L.verify(cls.old)
        cls.labels = L.build(hotfix.next_page_address(cls.old), cls.previous, cls.theirs)[1]

    def run_cases(self, cases, exits):
        patches = [(address, b'\xff\x25' + (SLOT + 4 * n).to_bytes(4, 'little')) for n, address in enumerate(field_test.STUBS)]
        prefix = ''.join(f' mov dword ptr [{SLOT + 4 * n:#x}],offset {name}\n' for n, name in enumerate(field_test.STUBS.values()))
        rows = imgemu.run(self.image, [prefix + clean() + case for case in cases], exits, RECORD, data=DATA,
                          helpers=field_test.HELPERS, patches=patches)
        for row in rows:
            row['v'] = dict(zip(tuple(NAMES) + EXTRA, row['values']))
        return rows

    def click(self, name='Farmer', kind=1, extra='', **kw):
        return (world(**kw) + extra + f''' mov byte ptr [node],{kind}
 mov dword ptr [node+1],offset text{NODE_NAMES.index(name)}
 mov ebp,offset node
 jmp {L.CLICK:#x}
''')

    def test_only_the_four_authored_merchants_own_nodes_reach_the_stock_conversation(self):
        talk = {f'T0{n}': dict(name=L.MERCHANTS[n], code=0x5400 + n) for n in L.MERCHANTS}
        other = {'another name': dict(name='Boss'), "another special's merchant": dict(name='Hermit'), 'a longer name': dict(name='Farmers'),
                 'a shorter name': dict(name='Farme'), 'another case': dict(name='farmer'), 'no name': dict(name=''),
                 'a kind 0 node': dict(kind=0), 'T00': dict(code=0x5400), 'T05': dict(code=0x5405), 'a Z special': dict(code=0x5a01),
                 'no special': dict(code=0), 'a Bunker': dict(context=1), 'a story': dict(context=3), 'original multiplayer': dict(coop=0),
                 'single player World': dict(mp=0)}
        cases = {**talk, **other}
        rows = self.run_cases([self.click(**c) for c in cases.values()], {'talk': L.click_line.KIND_ONE, 'prior': self.previous[L.CLICK]})
        for (name, case), row in zip(cases.items(), rows):
            with self.subTest(name):
                eligible = name in talk
                self.assertEqual((row['exit'], row['stack']), ('talk' if eligible else 'prior', 0))
                self.assertEqual((row['v']['mark'], row['v']['routed']), (int(eligible), int(eligible)))

    def present(self, extra='', marked=True, initiator=INITIATOR, **kw):
        mark = (f' mov dword ptr [{L.MARK:#x}],1\n mov dword ptr [{L.MARK_WORLD:#x}],offset world\n'
                f' mov dword ptr [{L.MARK_TICK:#x}],777\n') if marked else ''
        return (world(**kw) + mark + extra + f''' sub esp,0x40
 mov dword ptr [esp+0xc],{initiator}
 mov dword ptr [esp+0x10],{MERCHANT}
 lea edi,[game+0xfa]
 jmp {L.PRESENT:#x}
''')

    def present_rows(self, cases):
        return self.run_cases([self.present(**c) for c in cases.values()], {'conversation': L.BUNKER_GATE, 'prior': self.previous[L.PRESENT]})

    def test_the_presenter_binds_the_bunker_conversation_for_an_eligible_merchant(self):
        cases = {'Host soldier': {}, 'Guest soldier': dict(actor_owner=38),
                 'after a finished encounter conversation': dict(extra=record(epoch=0)),
                 "another World's record": dict(extra=record(held=1, owner='offset other_world'))}
        rows = self.present_rows(cases)
        for name, row in zip(cases, rows):
            with self.subTest(name):
                v = row['v']
                self.assertEqual((row['exit'], row['stack']), ('conversation', 0x40), v['last'])
                self.assertEqual((v['state'], v['context'], v['saved'], v['previous'], v['last'], v['admitted'], v['mark']),
                                 (1, 1, 4, 0x1111, 0, 1, 0))
                self.assertEqual((v['eworld'], v['eclient'], v['words']), (v['world'], v['client'], v['client']))
        self.assertEqual((rows[3]['v']['d'], rows[3]['v']['epoch']), (0, 1), 'a record of another World is dropped by the stock reset')

    def test_every_other_case_keeps_the_stock_presenter_route_untouched(self):
        cases = {'not routed by the click': dict(marked=False), 'a stale route': dict(extra=f' mov dword ptr [{L.MARK_TICK:#x}],776\n'),
                 'a transition': dict(j=5), 'a window open': dict(window=0x1234), 'a field barter bound': dict(extra=f' mov dword ptr [{F:#x}],1\n'),
                 'already bound': dict(extra=f' mov dword ptr [{L.STATE:#x}],1\n'), 'the session bound is spent': dict(extra=f' mov dword ptr [{D + 0x100:#x}],0x19\n'),
                 'not a player soldier': dict(actor_owner=2), 'merchant is a player soldier': dict(merchant_owner=38),
                 'merchant owner 1': dict(merchant_owner=1), 'merchant owner 0': dict(merchant_owner=0), 'merchant dead': dict(hp=0),
                 'merchant refuses to trade': dict(barter=0), 'qualification fails': dict(tw=0), 'members not found': dict(members=0),
                 'no Game': dict(game_ok=0)}
        rows = self.present_rows(cases)
        for (name, case), row in zip(cases.items(), rows):
            with self.subTest(name):
                v = row['v']
                self.assertEqual((row['exit'], row['stack']), ('prior', 0x40))
                self.assertEqual((v['state'], v['admitted']), (int(name == 'already bound'), 0))
                self.assertEqual((v['context'], v['words']), (4, 0x1111), 'a refusal gives the context and the Client word back')

    def test_an_admission_the_bunker_gate_refused_leaves_nothing_bound(self):
        cases = [world(context=1) + bound() + record(state=2) + f' mov dword ptr [{D + 0x104:#x}],5\n jmp {L.RETURNED:#x}\n',
                 world(context=1) + bound() + record(state=1, held=1, phase=0x13) + f' mov dword ptr [{D + 0x104:#x}],6\n jmp {L.RETURNED:#x}\n',
                 world(context=1) + f' jmp {L.RETURNED:#x}\n',
                 world(context=1) + bound() + f' mov dword ptr [{D:#x}],0\n mov dword ptr [{D + 0x104:#x}],6\n jmp {L.RETURNED:#x}\n']
        refused, admitted, unbound, late = self.run_cases(cases, {'prior': self.previous[L.RETURNED]})
        self.assertEqual((late['v']['state'], late['v']['gate'], late['v']['context'], late['v']['words']), (0, 1, 4, 0x1111),
                         'the setup can refuse after the reset has already counted: the record is not there')
        self.assertEqual((refused['v']['state'], refused['v']['gate'], refused['v']['context'], refused['v']['words']), (0, 1, 4, 0x1111))
        self.assertEqual((admitted['v']['state'], admitted['v']['gate'], admitted['v']['context']), (1, 0, 1))
        self.assertEqual((unbound['v']['state'], unbound['v']['gate'], unbound['v']['context']), (0, 0, 1))

    def head(self, extra='', esi='world', **kw):
        return world(context=1, **kw) + bound() + extra + f' mov esi,offset {esi}\n jmp {L.HEAD:#x}\n'

    def test_the_conversation_ends_only_when_the_record_is_finished_and_nothing_is_open(self):
        cases = {'finished': dict(extra=record()), 'finished with no close phase': dict(extra=record(phase=0)),
                 'record already reset': dict(extra=f' mov dword ptr [{D:#x}],0\n'), 'held': dict(extra=record(held=1)),
                 'being presented': dict(extra=record(state=1, held=1, phase=0x13)), 'conversation window': dict(extra=record(), window=0x1234),
                 'conversation mode': dict(extra=record(), game_mode=0xc), 'barter mode': dict(extra=record(), game_mode=6),
                 'closing phase': dict(extra=record(phase=0x14)),
                 'never finished': dict(extra=record(phase=0x14) + f' mov dword ptr [{L.DRAINED:#x}],{L.DRAIN_LIMIT - 1}\n'),
                 'another World updating': dict(extra=record(), esi='other_world'),
                 'a new World': dict(extra=record() + f' mov dword ptr [{L.EWORLD:#x}],0x1234\n'),
                 'a new Game': dict(extra=record() + f' mov dword ptr [{L.EGAME:#x}],0x1234\n')}
        rows = self.run_cases([self.head(**c) for c in cases.values()], {'prior': self.previous[L.HEAD]})
        v = {name: row['v'] for name, row in zip(cases, rows)}
        for name, row in zip(cases, rows):
            self.assertEqual((row['exit'], row['stack']), ('prior', 0), name)
        for name in ('finished', 'finished with no close phase', 'record already reset', 'never finished'):
            self.assertEqual((v[name]['state'], v[name]['context'], v[name]['words'], v[name]['d'], v[name]['ends']), (0, 4, 0x1111, 0, 1), name)
        self.assertEqual((v['finished']['epoch'], v['never finished']['forced']), (1, 1))
        for name in ('held', 'being presented', 'conversation window', 'conversation mode', 'barter mode', 'closing phase', 'another World updating'):
            self.assertEqual((v[name]['state'], v[name]['context'], v[name]['ends'], v[name]['d'] != 0), (1, 1, 0, True), name)
        self.assertEqual(v['closing phase']['drained'], 1)
        for name in ('a new World', 'a new Game'):
            self.assertEqual((v[name]['state'], v[name]['context'], v[name]['words'], v[name]['d']), (0, 4, 0x1111, 2), name)

    def test_the_reset_and_the_transition_jump_drop_the_binding_once(self):
        self.assertEqual(hotfix.jump_target(self.image, L.RESET), self.labels['reset'])
        self.assertEqual(hotfix.jump_target(self.image, self.transition), self.labels['crossing'])
        cases = [world(context=1) + bound() + f' jmp {L.RESET:#x}\n',
                 world(context=2) + bound(context=2, words='0x4444') + f' jmp {L.RESET:#x}\n',
                 world(context=4) + f' jmp {L.RESET:#x}\n']
        a, b, c = self.run_cases(cases, {'prior': self.previous[L.RESET]})
        self.assertEqual((a['exit'], a['v']['state'], a['v']['context'], a['v']['words']), ('prior', 0, 4, 0x1111))
        self.assertEqual((b['v']['state'], b['v']['context'], b['v']['words']), (0, 2, 0x4444), "a next session's own values stay")
        self.assertEqual((c['v']['state'], c['v']['context'], c['v']['words']), (0, 4, 0x1111))

    def test_both_complete_transition_wrappers_put_the_encounters_context_back_not_the_borrowed_one(self):
        guest = f' jmp {transition.GUEST_STUB:#x}\n'
        host = f' jmp {transition.HOST_STUB:#x}\n'
        cases, expected = {}, {}
        for wrapper, entry, kw in (('Guest', guest, dict(j=7)), ('Host', host, {})):
            for name, setup, want in (('conversation bound, destination not yet published', bound(context=1), 4),
                                      ('the destination already published its context', bound(context=2), 2),
                                      ('the destination has its own Client word', bound(context=1, words='0x4444'), 1),
                                      ('a real Bunker, nothing borrowed', '', 1)):
                cases[f'{wrapper}: {name}'] = (world(context=1, **kw) + setup + record(held=1)
                                               + f' mov dword ptr [{L.direct.WAIVE:#x}],offset world\n' + entry)
                expected[f'{wrapper}: {name}'] = (want, 0, 0)
        rows = self.run_cases(list(cases.values()), {'join': guest_reset.ORIGINAL_JOIN, 'armed': host_reset.SITE + len(host_reset.OLD)})
        for name, row in zip(cases, rows):
            with self.subTest(name):
                self.assertEqual(row['exit'], 'join' if name.startswith('Guest') else 'armed')
                self.assertEqual((row['v']['context'], row['v']['state'], row['v']['waive']), expected[name])

    def test_the_bunker_admission_asks_this_record_for_qualification_and_setup(self):
        call = hotfix.jump_target(self.image, L.QUALIFY_CALL)
        self.assertEqual(call, self.theirs['qualify'], "the one remaining direct qualification goes through layer 86's dispatcher")
        self.assertEqual(hotfix.jump_target(self.image, self.stock), self.labels['qualify'])
        tail = f' call {call:#x}\n mov [ret_eax],eax\n'
        rows = self.run_cases([world(context=1) + bound() + tail, world(context=1, tw=0) + bound() + tail,
                               world(context=1) + bound() + f' mov dword ptr [{L.EWORLD:#x}],0x1234\n' + tail,
                               world(context=1) + tail], {'bunker': field.QUALIFY})
        self.assertEqual([(r['exit'], r['v']['ret']) for r in rows[:3]], [('returned', 1), ('returned', 0), ('returned', 0)])
        self.assertEqual(rows[3]['exit'], 'bunker', "unbound: the Bunker's own qualification, as before")
        setup = hotfix.jump_target(self.image, L.SETUP_CALL)
        self.assertEqual(setup, self.labels['setup'])
        entry = f' mov ebp,offset world\n mov eax,{INITIATOR}\n jmp {setup:#x}\n'
        rows = self.run_cases([world(context=1) + bound() + entry, world(context=1) + entry,
                               world(context=1) + bound() + f' mov dword ptr [{L.EWORLD:#x}],0x1234\n' + entry],
                              {'untested': self.theirs['setup'], 'previous': self.previous[L.SETUP_CALL]})
        self.assertEqual([r['exit'] for r in rows], ['untested', 'previous', 'previous'])

    def test_the_layer_is_one_page_and_refuses_reapplication(self):
        machine, patches = L.plan(self.old)
        self.assertEqual(len(machine), hotfix.PAGE)
        sites = {a for a, _ in patches}
        self.assertEqual(len(sites), len(patches))
        self.assertTrue({a for a, _ in L.HOOK_SPANS} <= sites)
        with self.assertRaises(ValueError):
            L.plan(L._append(self.old))


if __name__ == '__main__':
    unittest.main()
