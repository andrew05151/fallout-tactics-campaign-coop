"""Alpha 04 Hotfix 4: dismissing a failed transition resets the Guest for a new join.  Shipped bytes under qemu-i386."""
import unittest

from tests.layer_base import before, imgemu, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_entry_reconnect as reconnect
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_guest_rejoin_reset as R
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_session_lifecycle as lifecycle
from tools.campaign_session_lifecycle import offset

LAYER = 'campaign_guest_rejoin_reset'
J = R.RECONNECT
SEEN = 0x1540f80                          # scratch words for the probe: ECX, EDX, call count
MENU_VALUE = 0x13572468
NEXT = R.SITE + len(R.OLD)
SITES = (R.SITE, R.F12_SITE)             # Enter / Space / click, and F12
KEPT = ('eax', 'ecx', 'edx', 'ebx', 'ebp', 'esi', 'edi')
VALUES = (0x1111, 0x3333, 0x4444, 0x2222, 0x7777, 0x5555, 0x6666)
PROBE = (f' mov dword ptr [{SEEN:#x}],ecx\n mov dword ptr [{SEEN + 4:#x}],edx\n inc dword ptr [{SEEN + 8:#x}]\n'
         ' mov eax,1\n mov ecx,0\n mov edx,0\n mov esi,0\n mov edi,0\n ret\n')


def probe():
    machine, _ = emitter.assemble('.intel_syntax noprefix\n.section .text,"ax"\n.global probe\nprobe:\n' + PROBE,
                                  R.RESET, 'probe')
    return ((R.RESET, machine),)


def dismiss(image, states, site=R.SITE):
    cases = []
    for state, role in states:
        code = (f' mov dword ptr [{J:#x}],{state}\n mov dword ptr [{J + 4:#x}],{role}\n'
                f' mov dword ptr [{R.MENU:#x}],{MENU_VALUE:#x}\n mov dword ptr [{R.CARD_STATE:#x}],2\n'
                f' mov dword ptr [{SEEN:#x}],0\n mov dword ptr [{SEEN + 4:#x}],0\n mov dword ptr [{SEEN + 8:#x}],0\n')
        code += ''.join(f' mov {register},{value:#x}\n' for register, value in zip(KEPT, VALUES))
        cases.append(code + f' stc\n jmp {site:#x}\n')
    record = (f' mov eax,[{R.CARD_STATE:#x}]', f' mov eax,[{SEEN + 8:#x}]', f' mov eax,[{SEEN:#x}]',
              f' mov eax,[{SEEN + 4:#x}]', ' mov eax,[kept_flags]\n and eax,1') + tuple(
                  f' mov eax,[regs+{4 * imgemu.REGS.index(register)}]' for register in KEPT)
    return imgemu.run(image, cases, {'next': site + len(R.OLD)}, record, patches=probe())


class RejoinStructure(unittest.TestCase):
    def test_changes_two_spans_and_appends_one_page(self):
        old, new = before(LAYER), through(LAYER)
        starts = [offset(old, site, len(R.OLD)) for site in SITES]
        allowed = {i for start in starts for i in range(start, start + len(R.OLD))}
        changed = {i for i in range(0x1000, len(old)) if new[i] != old[i]}
        self.assertTrue(changed <= allowed, sorted(changed - allowed)[:8])
        self.assertEqual(len(new) - len(old), hotfix.PAGE)
        self.assertEqual([new[start] for start in starts], [0xe8, 0xe8])

    def test_registered(self):
        self.assertIn(R, product.LAYERS)
        self.assertTrue(set(R.HOOK_SPANS) <= set(product.hook_spans()))

    def test_a_second_application_is_refused(self):
        with self.assertRaises(ValueError):
            R._append(through(LAYER))

    def test_the_addresses_are_the_games(self):
        self.assertEqual(R.RECONNECT, reconnect.DATA)
        from tools import campaign_coop_flow as flow
        self.assertEqual(R.MENU, flow.DATA + 8)


class RejoinBehaviour(unittest.TestCase):
    STATES = ((13, 2), (13, 1), (2, 2), (1, 2), (0, 2), (7, 2), (13, 0))

    def test_the_reset_runs_only_for_a_guest_whose_transition_failed(self):
        """Both dismissals; during active loading (any other state) the key only hides the card, as before."""
        for site in SITES:
            for (state, role), row in zip(self.STATES, dismiss(through(LAYER), self.STATES, site)):
                with self.subTest(site=hex(site), state=state, role=role):
                    card, calls, menu, kind, carry, *registers = row['values']
                    wanted = (state, role) == (13, 2)
                    self.assertEqual((row['exit'], row['stack'], card, carry), ('next', 0, 3, 1))
                    self.assertEqual((calls, menu, kind), (1, MENU_VALUE, R.JOIN) if wanted else (0, 0, 0))
                    self.assertEqual(tuple(registers), VALUES)

    def test_the_real_reset_clears_the_stuck_transition(self):
        """With the guards the game has at its join screen, the reset leaves a state a new join can record."""
        from tools import campaign_coop_flow as flow
        episode = lifecycle.DATA
        bunker, world_map = 0x15a3000, 0x1561000
        entry = reconnect.host.entry.DATA
        capture = lifecycle.pairing.session.capture.DATA
        code = (f' mov dword ptr [{J:#x}],13\n mov dword ptr [{J + 4:#x}],2\n mov dword ptr [{J + 220:#x}],0\n'
                f' mov dword ptr [{bunker:#x}],6\n mov dword ptr [{world_map:#x}],3\n'
                f' mov dword ptr [0x948000],1\n mov dword ptr [0x8bc384],0\n mov dword ptr [{flow.DATA + 24:#x}],0\n'
                f' mov dword ptr [{R.MENU:#x}],{MENU_VALUE:#x}\n mov dword ptr [{entry + 36:#x}],0\n'
                f' mov dword ptr [{capture + 36:#x}],0\n mov dword ptr [{capture + 60:#x}],0\n'
                f' mov dword ptr [0x91f0a0],0\n mov dword ptr [{episode + 48:#x}],offset own_pid\n'
                f' mov dword ptr [{R.CARD_STATE:#x}],2\n')
        record = (f' mov eax,[{J:#x}]', f' mov eax,[{bunker:#x}]', f' mov eax,[{world_map:#x}]',
                  f' mov eax,[{episode + 4:#x}]', f' mov eax,[{R.CARD_STATE:#x}]')
        for site in SITES:
            with self.subTest(site=hex(site)):
                case = code + f' jmp {site:#x}\n' + 'own_pid:\n mov eax,1234\n ret\n'
                row = imgemu.run(through(LAYER), [case], {'next': site + len(R.OLD)}, record)[0]
                self.assertEqual((row['exit'], row['stack']), ('next', 0))
                self.assertEqual(row['values'], [0, 0, 0, 1, 3])

    def test_the_real_reset_still_refuses_while_a_game_is_alive(self):
        from tools import campaign_coop_flow as flow
        code = (f' mov dword ptr [{J:#x}],13\n mov dword ptr [{J + 4:#x}],2\n mov dword ptr [0x948000],1\n'
                f' mov dword ptr [{R.MENU:#x}],{MENU_VALUE:#x}\n mov dword ptr [0x8bc384],0x12345678\n'
                f' mov dword ptr [{flow.DATA + 24:#x}],0\n mov dword ptr [{R.CARD_STATE:#x}],2\n jmp {R.SITE:#x}\n')
        row = imgemu.run(through(LAYER), [code], {'next': NEXT},
                         (f' mov eax,[{J:#x}]', f' mov eax,[{R.CARD_STATE:#x}]'))[0]
        self.assertEqual((row['exit'], row['values']), ('next', [13, 3]))


if __name__ == '__main__':
    unittest.main()
