"""The Guest executes no World tick while its own script message window is open: the shipped bytes under qemu-i386.

Native finding (Wine pair, 2026-12-02, ``poc/alpha4/sync/SONNET_HANDOFF.md`` section 1): the Guest ran the ticks the Server had issued under
its own window, so its script's next action ran in tick 455 against the Host's 451.  The stock can-step call at ``0x4fc060`` now answers
"cannot step" for the co-op Guest with its message window pointer set (layer 87's report gate); so does the catch-up loop's per-tick call at
``0x4fc0c5`` (Sol High, ``si1`` review question 1), which chains to the route the image already had there (the cinematic layer's stub).

run (from the repository root):  python3 -m unittest tests.test_alpha4_guest_window_pause
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import before, imgemu, through, hotfix as product      # noqa: E402
from tools import campaign_hotfix_layer as hotfix                           # noqa: E402
from tools import campaign_guest_popup_hold as H                            # noqa: E402
from tools import campaign_guest_window_pause as L                          # noqa: E402

DATA = '''
world: .zero 0x800
other: .zero 0x800
client: .zero 0x400
res: .zero 32
'''
RECORD = (f'mov eax,[{L.REFUSED_STEPS:#x}]', f'mov eax,[{L.LAST_REFUSED:#x}]', 'mov eax,[regs+4]', 'mov eax,[regs+12]', 'mov eax,[regs+20]',
          'mov eax,[regs+24]', 'mov eax,[regs+28]', 'mov eax,[res]', 'mov eax,[res+4]', 'mov eax,[res+8]', 'mov eax,[res+12]', 'mov eax,[res+16]', 'mov eax,[res+20]')
V_REFUSED, V_LAST, V_ECX, V_EBX, V_EBP, V_ESI, V_EDI, R_AL, R_EBX, R_EBP, R_ESI, R_EDI, R_ECX = range(13)


def case(role='guest', popup=0x2000, coop=1, mp=1, j=0, same_world=1, vtable=True, player=None, tail=''):
    player = (38 if role == 'guest' else 1) if player is None else player
    return f''' mov dword ptr [{L.REFUSED_STEPS:#x}],0
 mov dword ptr [{L.LAST_REFUSED:#x}],0
 mov dword ptr [{L.COOP:#x}],{coop}
 mov dword ptr [{L.J:#x}],{j}
 mov dword ptr [{L.WORLD:#x}],{'offset world' if same_world else 'offset other'}
 mov byte ptr [world+{L.MULTIPLAYER:#x}],{mp}
 mov dword ptr [world+0x2eb],777
 mov dword ptr [{L.POPUP:#x}],{popup}
 mov dword ptr [client],{L.CLIENT_VTABLE if vtable else 0x824ec4:#x}
 mov dword ptr [client+{L.SERVER:#x}],{0x1234 if role == 'host' else 0}
 mov byte ptr [client+0x10b],{player}
 mov eax,0x11111111
 mov ebx,0x22222222
 mov edx,0x44444444
 mov ebp,0x55555555
 mov esi,offset world
 mov edi,offset client
 mov ecx,offset client
 push offset {{back}}
 jmp STUB
'''


class GuestWindowPause(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = through('campaign_guest_window_pause')
        cls.old = before('campaign_guest_window_pause')
        cls.stub = hotfix.jump_target(cls.image, L.SITE)
        cls.inner_stub = hotfix.jump_target(cls.image, L.INNER)
        cls.previous = hotfix.jump_target(cls.old, L.INNER)          # what the catch-up call reached before this layer
        cls.sites = {'outer': (cls.stub, 'stock_step'), 'inner': (cls.inner_stub, 'previous_route')}

    def run_cases(self, cases, site='outer'):
        stub, _ = self.sites[site]
        exits = {'stock_step': L.CAN_STEP, 'previous_route': self.previous}
        return imgemu.run(self.image, [c.replace('STUB', f'{stub:#x}') for c in cases], exits, RECORD, data=DATA)

    def test_the_site_calls_the_stub_and_everything_else_of_the_update_is_untouched(self):
        at = imgemu.file_offset(self.image, L.SITE - 2)
        old = imgemu.file_offset(self.old, L.SITE - 2)
        self.assertEqual(self.old[old:old + len(L.OLD)], L.OLD)
        self.assertEqual(self.image[at:at + 2], b'\x8b\xcf')                      # mov ecx,edi
        self.assertEqual(self.image[at + 2], 0xe8)
        self.assertEqual(self.image[at + 7:at + 9 + 6], L.OLD[7:])                # test al,al ; je 0x4fc178 are the stock bytes
        self.assertEqual(hotfix.jump_target(self.old, L.SITE), L.CAN_STEP)
        self.assertGreater(self.stub, 0x1000000)
        # the catch-up loop's per-tick question: the stub is called, the surrounding stock bytes are untouched, and the earlier route is the cinematic stub
        at = imgemu.file_offset(self.image, L.INNER - 2)
        old = imgemu.file_offset(self.old, L.INNER - 2)
        self.assertEqual(self.image[at:at + 3], b'\x8b\xcf\xe8')
        self.assertEqual(self.image[at + 7:at + 7 + len(L.INNER_TAIL)], L.INNER_TAIL)
        self.assertEqual(self.old[old + 7:old + 7 + len(L.INNER_TAIL)], L.INNER_TAIL)
        self.assertGreater(self.inner_stub, 0x1000000)
        self.assertNotEqual(self.inner_stub, self.previous)
        self.assertGreater(self.previous, 0x1000000, 'in the composed image the earlier route is an appended layer (the cinematic stub)')

    def test_the_guest_cannot_step_while_its_own_message_window_is_open(self):
        for site in self.sites:
            with self.subTest(site):
                rows = self.run_cases([case(), case(popup=1)], site)
                for row in rows:
                    self.assertEqual((row['exit'], row['stack']), ('returned', 0), 'a plain return with AL = 0 and the argument-less stack')
                    self.assertEqual((row['values'][V_REFUSED], row['values'][V_LAST]), (1, 777))

    def test_the_refusal_answers_zero_and_keeps_the_callers_registers(self):
        call = case().replace('push offset {back}\n jmp STUB\n', '''call STUB
 mov [res],eax
 mov [res+4],ebx
 mov [res+8],ebp
 mov [res+12],esi
 mov [res+16],edi
 mov [res+20],ecx
''')
        for site in self.sites:
            with self.subTest(site):
                row, = self.run_cases([call], site)
                v = row['values']
                self.assertEqual((row['exit'], row['stack']), ('returned', 0))
                self.assertEqual(v[R_AL] & 0xff, 0)
                self.assertEqual((v[R_EBX], v[R_EBP], v[R_ECX]), (0x22222222, 0x55555555, v[R_EDI]))

    def test_every_other_state_reaches_the_stock_step_test_with_the_stock_arguments(self):
        free = {'Host': dict(role='host'), 'window closed': dict(popup=0), 'original multiplayer': dict(coop=0), 'single player': dict(mp=0),
                'transition starting': dict(j=3), 'transition running': dict(j=7), 'transition ending': dict(j=10),
                'another World': dict(same_world=0), 'another object': dict(vtable=False), 'not player 38': dict(player=39)}
        for site, (_, target) in self.sites.items():
            rows = self.run_cases([case(**c) for c in free.values()], site)
            for (name, _), row in zip(free.items(), rows):
                with self.subTest(f'{site}: {name}'):
                    v = row['values']
                    self.assertEqual((row['exit'], row['stack']), (target, 4), 'the return address is still on the stack: a tail jump')
                    self.assertEqual((v[V_REFUSED], v[V_LAST]), (0, 0))
                    self.assertEqual((v[V_ECX], v[V_ESI], v[V_EDI], v[V_EBX], v[V_EBP]), (v[V_EDI], v[V_ESI], v[V_EDI], 0x22222222, 0x55555555))
                    self.assertNotEqual(v[V_ESI], v[V_EDI])

    def test_the_transition_window_is_exactly_the_one_layer_87_uses(self):
        for site, (_, target) in self.sites.items():
            rows = self.run_cases([case(j=j) for j in (0, 2, 3, 10, 11)], site)
            self.assertEqual([r['exit'] for r in rows], ['returned', 'returned', target, target, 'returned'], site)

    def test_the_gate_is_built_from_layer_87s_constants(self):
        for name in ('COOP', 'WORLD', 'POPUP', 'MULTIPLAYER', 'J', 'CLIENT_VTABLE', 'SERVER', 'Q'):
            self.assertEqual(getattr(L, name), getattr(H, name), name)
        self.assertEqual((L.REFUSED_STEPS, L.LAST_REFUSED), (H.Q + 64, H.Q + 68))
        self.assertGreater(H.Q + 64, H.Q + 59, 'the diagnostics do not overlap layer 87 payload (Q+44..Q+59)')

    def test_the_layer_is_followed_by_the_blocking_layers_and_its_sites_are_listed_for_loaded_image_verification(self):
        self.assertEqual(L.HOOK_SPANS, ((0x4fc060, 5), (0x4fc0c5, 5)))
        self.assertIn((0x4fc060, 5), product.hook_spans())
        self.assertIn((0x4fc0c5, 5), product.hook_spans())
        names = [layer.__name__.rsplit('.', 1)[-1] for layer in product.LAYERS]
        first = names.index('campaign_guest_window_pause')
        self.assertEqual(names[first:first + 3],
                         ['campaign_guest_window_pause', 'campaign_blocking_message_ack', 'campaign_field_barter_abort'])


if __name__ == '__main__':
    unittest.main()
