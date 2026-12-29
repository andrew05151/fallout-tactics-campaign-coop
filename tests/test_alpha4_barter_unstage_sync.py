"""Layer campaign_barter_unstage_sync: the click guard, the quantity point and the receive checks of the live Bunker
barter page (shipped bytes under qemu-i386; the scope, ready and send routines are replaced by recording stubs).

run (from the repository root):  python3 -m unittest tests.test_alpha4_barter_unstage_sync
"""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import imgemu, before, through                      # noqa: E402
from tools import campaign_barter_unstage_sync as L                       # noqa: E402
from tools import campaign_barter_unstage_guard as guard                  # noqa: E402
from tools import campaign_hotfix_layer as hotfix                         # noqa: E402
from tools.campaign_session_lifecycle import offset                       # noqa: E402

M = 'campaign_barter_unstage_sync'
S, T = L.S, L.T
FLAG = 0x15bf000            # not used: stub answers live in the harness data
WORLD, GAME = 0x8bc564, 0x8bc384
HOOKED = (L.ACTIVE_SCOPE, L.SCOPE, L.READY, L.SEND)
DATA = '''
active_answer: .long 0
scope_answer: .long 0
ready_answer: .long 0
sends: .long 0
world: .zero 0x800
game: .zero 0x200
window: .zero 0x200
'''
HELPERS = '''
s_active: mov eax,[active_answer]
 ret
s_scope: mov eax,[scope_answer]
 mov ecx,0x11111111
 ret
s_ready: mov eax,[ready_answer]
 ret
s_send: inc dword ptr [sends]
 ret
'''
PARENT = 0x4444
ACTOR, NPC, ITEM = 0x260001, 0x600014, 0x1230045


def setup(active=1, scope=1, ready=1, applying=0, closing=0, initiator=1, merchant=1):
    text = (f' mov dword ptr [active_answer],{active}\n mov dword ptr [scope_answer],{scope}\n'
            f' mov dword ptr [ready_answer],{ready}\n mov dword ptr [sends],0\n'
            f' mov dword ptr [{T:#x}],{applying}\n mov dword ptr [{S + 188:#x}],{closing}\n'
            f' mov dword ptr [{S + 172:#x}],{initiator}\n mov dword ptr [{S + 600:#x}],{merchant}\n'
            f' mov dword ptr [{S + 12:#x}],{ACTOR}\n mov dword ptr [{S + 16:#x}],{NPC}\n'
            f' mov dword ptr [{S + 4:#x}],offset world\n mov dword ptr [{S + 8:#x}],offset game\n'
            f' mov dword ptr [{WORLD:#x}],offset world\n mov dword ptr [{GAME:#x}],offset game\n'
            f' mov byte ptr [world+0x7c9],1\n mov dword ptr [{L.WINDOW:#x}],offset window\n'
            f' mov dword ptr [window+0xb7],{PARENT}\n mov dword ptr [{T + 44:#x}],0\n')
    for off in (48, 100, 112, 116, 120, 124):
        text += f' mov dword ptr [{T + off:#x}],0\n'
    return text


def entry_case(caller, **state):
    # reached by a call from `caller`: the click guard returns to the caller, which is an exit here
    return setup(**state) + f' push 3\n push {ITEM}\n push {ACTOR}\n push 1\n push {PARENT}\n push {caller:#x}\n jmp {L.SITE:#x}\n'


def quantity_case(caller, quantity=2, parent=PARENT, side=1, actor=ACTOR, **state):
    # the frame of 0x457290 at the quantity point: 0x60 bytes of locals/saves, the return address, five arguments
    return (setup(**state)
            + f' push {quantity}\n push {ITEM}\n push {actor}\n push {side}\n push {parent}\n push {caller:#x}\n'
            + f' sub esp,0x60\n mov edi,{quantity}\n xor ebx,ebx\n cmp edi,ebx\n jmp {L.QUANTITY:#x}\n')


CLICK = guard.CLICK_RETURNS[0]
EXITS = {'stock': L.CONTINUE, 'returned_to_click': CLICK, 'returned_internal': 0x401000,
         'q_continue': L.QUANTITY_CONTINUE, 'q_zero': L.QUANTITY_ZERO, 'q_leave': L.EPILOGUE}
RECORD = ('mov eax,[sends]', f'mov eax,[{T + 44:#x}]', f'mov eax,[{T + 48:#x}]', f'mov eax,[{T + 100:#x}]',
          f'mov eax,[{T + 112:#x}]', f'mov eax,[{T + 116:#x}]', f'mov eax,[{T + 120:#x}]', f'mov eax,[{T + 124:#x}]')


def fs_reads(raw):
    """The replayed ``mov eax,fs:0`` instructions of the layer-1 guard and of this layer's entry stub."""
    pattern, found = bytes.fromhex('64a100000000'), []
    for start, size in ((hotfix.jump_target(raw, L.SITE), hotfix.PAGE),
                        (hotfix.jump_target(before(M), L.SITE), hotfix.PAGE)):
        page = raw[offset(raw, start, 1):][:size] if raw[:2] and _mapped(raw, start) else b''
        at = page.find(pattern)
        if at >= 0:
            found.append(start + at)
    return sorted(set(found))


def _mapped(raw, address):
    try:
        offset(raw, address, 1)
        return True
    except ValueError:
        return False


class UnstageSync(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = before(M), through(M)

    def run_cases(self, raw, cases):
        patches = [(address, b'\x31\xc0\x90\x90\x90\x90') for address in fs_reads(raw)]   # no SEH segment under qemu
        stubs = ('s_active', 's_scope', 's_ready', 's_send')
        # each hooked routine jumps through a harness-data slot that the case fills with its stub
        slots = [0x3800f00 + 4 * i for i in range(len(HOOKED))]
        for address, slot in zip(HOOKED, slots):
            patches.append((address, b'\xff\x25' + struct.pack('<I', slot)))
        prefix = ''.join(f' mov dword ptr [{slot:#x}],offset {name}\n' for slot, name in zip(slots, stubs))
        rows = imgemu.run(raw, [prefix + text for _, text in cases], EXITS, RECORD, data=DATA, helpers=HELPERS,
                          patches=patches)
        return {name: row for (name, _), row in zip(cases, rows)}

    def test_entry_lets_only_a_ready_initiating_click_reach_the_stock_move(self):
        cases = (('click', entry_case(CLICK)), ('not_initiator', entry_case(CLICK, initiator=0)),
                 ('not_ready', entry_case(CLICK, ready=0)), ('bad_scope', entry_case(CLICK, scope=0)),
                 ('closing', entry_case(CLICK, closing=1)), ('internal', entry_case(0x401000)),
                 ('outside_barter', entry_case(CLICK, active=0, merchant=0)))
        old, new = self.run_cases(self.before, cases), self.run_cases(self.after, cases)
        self.assertEqual(old['click']['exit'], 'returned_to_click')          # before: always blocked during barter
        self.assertEqual(new['click']['exit'], 'stock')
        for name in ('not_initiator', 'not_ready', 'bad_scope', 'closing'):
            self.assertEqual(new[name]['exit'], 'returned_to_click', name)
            self.assertEqual(new[name]['values'][1], 1, name)                # counted as rejected by the layer-1 guard
        self.assertEqual(new['internal'], old['internal'])
        self.assertEqual(new['internal']['exit'], 'stock')
        self.assertEqual(new['outside_barter'], old['outside_barter'])

    def test_quantity_point_sends_opcode_2_and_makes_no_local_move(self):
        cases = (('click', quantity_case(CLICK)),
                 ('npc_side', quantity_case(CLICK, side=0, actor=NPC, quantity=7)),
                 ('wrong_parent', quantity_case(CLICK, parent=PARENT + 4)),
                 ('wrong_actor', quantity_case(CLICK, actor=0x99)), ('wrong_side', quantity_case(CLICK, side=2)),
                 ('cancelled', quantity_case(CLICK, quantity=0)), ('not_ready', quantity_case(CLICK, ready=0)),
                 ('applying', quantity_case(CLICK, applying=1)), ('internal', quantity_case(0x401000)),
                 ('internal_zero', quantity_case(0x401000, quantity=0)), ('outside', quantity_case(CLICK, active=0)))
        new = self.run_cases(self.after, cases)
        sent = new['click']
        self.assertEqual(sent['exit'], 'q_leave')
        self.assertEqual(sent['values'], [1, 0, 1, 2, 1, ACTOR, ITEM, 2])
        self.assertEqual(new['npc_side']['values'][3:], [2, 0, NPC, ITEM, 7])
        for name in ('wrong_parent', 'wrong_actor', 'wrong_side', 'cancelled', 'not_ready'):
            self.assertEqual((new[name]['exit'], new[name]['values'][0]), ('q_leave', 0), name)
        for name in ('applying', 'internal', 'outside'):
            self.assertEqual((new[name]['exit'], new[name]['values'][0]), ('q_continue', 0), name)
        self.assertEqual((new['internal_zero']['exit'], new['internal_zero']['values'][0]), ('q_zero', 0))
        self.assertEqual(sent['stack'], new['applying']['stack'])

    def test_receive_conditions_treat_opcode_2_as_a_move(self):
        raw = self.after
        self.assertEqual(raw[offset(raw, L.OPCODE_CHECK, 9):][:9], b'\x90' * 9)
        for site in L.FIELD_CHECKS:
            new = raw[offset(raw, site, 9):][:9]
            self.assertEqual(new[:6], L.OLD_CHECK[site][:6])
            self.assertEqual((new[6], new[7], new[8]), (2, 0x77, L.OLD_CHECK[site][8]))
        apply = hotfix.jump_target(raw, L.APPLY_CALL)
        cases = [(str(op), f' mov dword ptr [{T + 164:#x}],{op}\n jmp {apply:#x}\n') for op in (1, 2)]
        rows = imgemu.run(raw, [text for _, text in cases], {'stage': L.STAGE_MOVE, 'unstage': L.SITE})
        self.assertEqual([row['exit'] for row in rows], ['stage', 'unstage'])

    def test_an_image_with_other_receive_bytes_is_refused(self):
        raw = bytearray(self.before)
        raw[offset(raw, L.OPCODE_CHECK, 1)] = 0x90
        with self.assertRaises(ValueError):
            L.verify(bytes(raw))


if __name__ == '__main__':
    unittest.main()
