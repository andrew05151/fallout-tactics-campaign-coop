"""A direct Bunker click on a merchant trades through the shared barter (comprehensive review of ``bi3``, B1): shipped bytes under qemu-i386.

Layer 86's admission runs against the composed image with the same recording stubs as its own test; the live Bunker gate runs from its entry.

run (from the repository root):  python3 -m unittest tests.test_alpha4_bunker_direct_barter
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import before, imgemu, through                      # noqa: E402
from tests import test_alpha4_field_barter as field_test                  # noqa: E402
from tools import campaign_bunker_direct_barter as L                      # noqa: E402
from tools import campaign_field_barter as field                          # noqa: E402
from tools import campaign_hotfix_layer as hotfix                         # noqa: E402

F, D, B, M = field.F, field.D, field.B, L.M
SLOT = field_test.SLOT
INITIATOR, MERCHANT = field_test.INITIATOR, field_test.MERCHANT
NAMES = {'f': F, 'saved': F + 28, 'why': F + 36, 'context': L.CONTEXT, 'd': D, 'held': D + 0x58, 'b': B, 'epoch': D + 0x100,
         'b0': D + 0xb0, 'words': field.BUNKER_WORDS, 'waive': L.WAIVE, 'admitted': L.ADMITTED, 'refusals': L.REFUSALS, 'waived': L.WAIVED,
         'talk': L.CONVERSATIONAL}
RECORD = tuple(f'mov eax,[{a:#x}]' for a in NAMES.values()) + ('mov eax,offset world', 'mov eax,offset client', 'mov eax,[regs+28]',
                                                               'mov eax,[kept_result]')
EXTRA = ('world', 'client', 'edi', 'result')
DATA = field_test.DATA + 'kept_result: .long 0\n'
HELPERS = field_test.HELPERS + 's_ret: ret\n'


def clean():
    return ''.join(f' mov dword ptr [{M + 4 * n:#x}],0\n' for n in range(8)) + ' mov dword ptr [kept_result],0\n'


def conversation(state=2, held=0, epoch=2, phase=0x1a, world='offset world'):
    """The record a Bunker conversation leaves: held while it runs, finished once both closes are applied."""
    return f''' mov dword ptr [{D:#x}],{state}
 mov dword ptr [{D + 4:#x}],{world}
 mov dword ptr [{D + 8:#x}],offset game
 mov dword ptr [{D + 0x58:#x}],{held}
 mov dword ptr [{D + 0xb8:#x}],1
 mov dword ptr [{D + 0xd0:#x}],2
 mov dword ptr [{D + 0xd4:#x}],1
 mov dword ptr [{D + 0xd8:#x}],0
 mov dword ptr [{D + 0xb0:#x}],{phase}
 mov dword ptr [{D + 0x100:#x}],{epoch}
'''


class BunkerDirectBarter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = through('campaign_bunker_direct_barter')
        cls.old = before('campaign_bunker_direct_barter')
        cls.labels, cls.context, (cls.success, cls.head, cls.transition) = L.verify(cls.old)
        cls.mine = L.build(hotfix.next_page_address(cls.old), cls.labels, cls.context, cls.head)[1]

    def run_cases(self, cases, exits):
        patches = [(address, b'\xff\x25' + (SLOT + 4 * n).to_bytes(4, 'little')) for n, address in enumerate(field_test.STUBS)]
        patches.append((0x65af20, b'\xff\x25' + (SLOT + 4 * len(field_test.STUBS)).to_bytes(4, 'little')))
        names = list(field_test.STUBS.values()) + ['s_ret']
        prefix = ''.join(f' mov dword ptr [{SLOT + 4 * n:#x}],offset {name}\n' for n, name in enumerate(names))
        rows = imgemu.run(self.image, [prefix + clean() + case for case in cases], exits, RECORD, data=DATA, helpers=HELPERS, patches=patches)
        for row in rows:
            row['v'] = dict(zip(tuple(NAMES) + EXTRA, row['values']))
        return rows

    def click(self, extra='', **kw):
        record = kw.pop('record', 'players+0x15d')
        kw.setdefault('context', 1)
        return (field_test.world_state(**kw) + extra + f''' sub esp,0x40
 mov dword ptr [esp+0x14],{INITIATOR}
 mov dword ptr [esp+0x18],{MERCHANT}
 mov edi,offset world
 mov esi,offset {record}
 lea ebx,[game+0xfa]
 jmp {self.labels['admit']:#x}
''')

    def test_a_direct_bunker_click_binds_the_shared_session(self):
        cases = {'nothing was said yet': dict(), 'by the Guest soldier': dict(record='players+0x33ce', actor_owner=38),
                 'after a finished conversation': dict(extra=conversation()),
                 'after a finished conversation with no close phase': dict(extra=conversation(phase=0)),
                 'last session of the bound': dict(extra=f' mov dword ptr [{D + 0x100:#x}],0x18\n'),
                 'story context': dict(context=2), 'encounter context': dict(context=4)}
        rows = self.run_cases([self.click(**c) for c in cases.values()],
                              {'bunker_gate': field.CONTEXT1_GATE, 'guard': field.PREVIOUS[field.GATE]})
        for (name, case), row in zip(cases.items(), rows):
            with self.subTest(name):
                v = row['v']
                context = case.get('context', 1)
                self.assertEqual((row['exit'], row['stack']), ('bunker_gate', 0x40))
                self.assertEqual((v['f'], v['d'], v['held'], v['b'], v['b0'], v['context'], v['saved']), (1, 2, 1, 1, 0x13, 1, context))
                self.assertEqual((v['words'], v['edi']), (v['client'], v['world']))
                self.assertEqual((v['waive'], v['admitted'], v['talk']), (v['world'] if context == 1 else 0, int(context == 1), 0))
        self.assertEqual(rows[2]['v']['epoch'], 3, 'the finished record is replaced by the stock reset, as a new conversation would')

    def test_a_conversational_barter_and_every_ineligible_click_keep_the_previous_route(self):
        cases = {'a held conversation': dict(extra=conversation(held=1)),
                 'a conversation being presented': dict(extra=conversation(state=1, held=1, phase=0x13)),
                 'a conversation in its middle phase': dict(extra=conversation(phase=0x14)),
                 "another World's record": dict(extra=conversation(world='offset other_world')),
                 'the session bound is spent': dict(extra=f' mov dword ptr [{D + 0x100:#x}],0x19\n'),
                 'context 0': dict(context=0), 'context 5': dict(context=5), 'original multiplayer': dict(coop=0),
                 'single player World': dict(mp=0), 'not a merchant': dict(barter=0), 'merchant dead': dict(hp=0),
                 'merchant is a player soldier': dict(merchant_owner=38), 'not a player soldier': dict(record='players+0x2ba'),
                 'members not found': dict(members=0), 'twin fails': dict(tw=0)}
        rows = self.run_cases([self.click(**c) for c in cases.values()],
                              {'bunker_gate': field.CONTEXT1_GATE, 'guard': field.PREVIOUS[field.GATE]})
        v = {name: row['v'] for name, row in zip(cases, rows)}
        for name, row in zip(cases, rows):
            with self.subTest(name):
                self.assertEqual((row['exit'], row['stack']), ('guard', 0x40))
                self.assertEqual((v[name]['f'], v[name]['b'], v[name]['words']), (0, 0, 0x1111))
                self.assertEqual((v[name]['waive'], v[name]['admitted']), (0, 0), 'a refused click arms nothing')
        for name in ('a held conversation', 'a conversation being presented'):
            self.assertEqual((v[name]['held'], v[name]['talk'], v[name]['waive'], v[name]['b0'] != 0), (1, 1, 0, True),
                             'the conversation record is left as it is')

    def gate(self, exit_site, coop=1, mp=1, world='offset world'):
        return f''' mov dword ptr [{L.COOP:#x}],{coop}
 mov dword ptr [{L.WORLD:#x}],{world}
 mov byte ptr [world+{L.MULTIPLAYER:#x}],{mp}
 mov eax,0x1234
 pushfd
 pushad
 mov eax,0x5678
 jmp {exit_site:#x}
'''

    def test_the_live_gate_opens_nothing_in_co_op_without_a_shared_session(self):
        cases = {'co-op': {}, 'original multiplayer': dict(coop=0), 'single player World': dict(mp=0), 'no World': dict(world=0)}
        rows = self.run_cases([self.gate(L.UNQUALIFIED, **c) for c in cases.values()], {'compare': L.COMPARE, 'refused': L.REFUSED})
        for (name, case), row in zip(cases.items(), rows):
            with self.subTest(name):
                self.assertEqual((row['exit'], row['stack']), ('refused' if name == 'co-op' else 'compare', 0))
                self.assertEqual(row['v']['refusals'], int(name == 'co-op'))

    def test_the_live_gate_entered_without_an_armed_merchant_refuses(self):
        entry = (field_test.world_state(context=1) + f''' lea ebx,[game+0xfa]
 mov dword ptr [{B:#x}],0
 mov eax,0x1234
 push 0x77
 jmp {L.LIVE_GATE:#x}
''')
        (row,) = self.run_cases([entry], {'compare': L.COMPARE, 'refused': L.REFUSED})
        self.assertEqual((row['exit'], row['stack'], row['v']['refusals']), ('refused', 4, 1))

    def test_a_qualified_session_still_overrides_the_owner_comparison(self):
        # the success tail: EAX (the initiator's record) lands in the frame's saved EAX, the success counter moves, the comparison follows
        case = f''' pushfd
 pushad
 mov eax,0x5678
 jmp {L.QUALIFIED:#x}
'''
        # at the comparison EAX is the stored value: record it through the harness register dump
        rows = self.run_cases([f' mov dword ptr [0xa4525c],4\n' + case], {'compare': L.COMPARE})
        row = rows[0]
        self.assertEqual((row['exit'], row['stack']), ('compare', 0))
        after = imgemu.run(self.image, [f' mov dword ptr [0xa4525c],4\n' + case], {'compare': L.COMPARE},
                           ('mov eax,[regs]', 'mov eax,[0xa4525c]'))[0]['values']
        self.assertEqual(tuple(after), (0x5678, 5))

    def test_the_conversation_after_a_direct_barter_skips_the_client_number_test_once(self):
        target = hotfix.jump_target(self.image, L.SETUP_CALL)
        self.assertEqual(target, self.mine['setup'])

        def call(waive='offset world', context=1):
            return f''' mov dword ptr [{L.CONTEXT:#x}],{context}
 mov dword ptr [{L.WAIVE:#x}],{waive}
 mov ebp,offset world
 mov eax,{INITIATOR}
 jmp {target:#x}
'''
        cases = {'waived': call(), 'nothing traded directly': call(waive=0), "another World's mark": call(waive='offset other_world'),
                 'not a Bunker': call(context=2)}
        rows = self.run_cases(list(cases.values()), {'untested': self.labels['setup'], 'tested': field.SETUP})
        v = {name: row for name, row in zip(cases, rows)}
        self.assertEqual((v['waived']['exit'], v['waived']['v']['waive'], v['waived']['v']['waived']), ('untested', 0, 1))
        for name in ('nothing traded directly', "another World's mark", 'not a Bunker'):
            self.assertEqual((v[name]['exit'], v[name]['v']['waived']), ('tested', 0), name)

    def test_the_runtime_reset_and_the_transition_jump_drop_the_mark(self):
        self.assertEqual(hotfix.jump_target(self.image, L.RESET), self.mine['reset'])
        self.assertEqual(hotfix.jump_target(self.image, self.transition), self.mine['reset'])
        (row,) = self.run_cases([f' mov dword ptr [{L.WAIVE:#x}],offset world\n jmp {L.RESET:#x}\n'], {'head': self.head})
        self.assertEqual((row['exit'], row['v']['waive']), ('head', 0))

    def test_only_layer_86s_success_tail_arms_the_mark(self):
        self.assertEqual(hotfix.jump_target(self.image, self.success), self.mine['admitted'])
        tail = lambda saved: f' mov dword ptr [{F + 28:#x}],{saved}\n mov edi,offset world\n jmp {self.success:#x}\n'
        bunker, story = self.run_cases([tail(1), tail(2)], {'gate': field.CONTEXT1_GATE})
        self.assertEqual((bunker['exit'], bunker['stack'], bunker['v']['waive'] == bunker['v']['world'], bunker['v']['admitted']),
                         ('gate', 0, True, 1))
        self.assertEqual((story['exit'], story['v']['waive'], story['v']['admitted']), ('gate', 0, 0))

    def test_the_layer_is_one_page_seven_patches_and_refuses_reapplication(self):
        machine, patches = L.plan(self.old)
        self.assertEqual(len(machine), hotfix.PAGE)
        self.assertEqual(sorted(a for a, _ in patches),
                         sorted([self.context[0], L.QUALIFIED, L.UNQUALIFIED, L.SETUP_CALL, self.success, L.RESET, self.transition]))
        self.assertTrue(set(L.HOOK_SPANS) <= {(a, len(d)) for a, d in patches})
        with self.assertRaises(ValueError):
            L.plan(L._append(self.old))


if __name__ == '__main__':
    unittest.main()
