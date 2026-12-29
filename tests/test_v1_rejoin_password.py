"""Release V1: the Guest's room password serves its automatic rejoins (``tools/campaign_rejoin_password.py``).

The composed image's own bytes run under qemu; only the game's String construction, assignment and free are stand-ins."""
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_rejoin_password as layer
from tools.campaign_session_lifecycle import offset

COOP, J, STATE, KEPT = layer.COOP, layer.J, layer.CURTAIN_STATE, layer.KEPT
FREE, UI, OTHER = 0x6c4e50, 0x1234000, 0x5678000
# A game String is a pointer to its text; the reference count is 12 bytes in front.
DATA = '''
 .long 1,8,3
typed: .word 65,66,67,0
 .long 100,0,0
nil: .word 0
slot: .long 0
desc: .zero 16
row: .zero 0x140
 .zero 64
frame: .zero 16
freed: .long 0
'''
# construct(ecx=slot, text, allocator) ret 8 ; assign(ecx=slot, &source) ret 4 ; free(block)
HELPERS = '''
construct:
 mov dword ptr [ecx],offset nil
 ret 8
assign:
 mov eax,[esp+4]
 mov eax,[eax]
 test eax,eax
 jz no_add
 inc dword ptr [eax-12]
no_add:
 mov edx,[ecx]
 mov [ecx],eax
 test edx,edx
 jz no_drop
 dec dword ptr [edx-12]
no_drop:
 ret 4
free:
 inc dword ptr [freed]
 ret
'''
STUBS = ''.join(f' mov byte ptr [{site:#x}],0xe9\n mov dword ptr [{site + 1:#x}],offset {name}-{site + 5:#x}\n'
                for site, name in ((layer.CONSTRUCT, 'construct'), (layer.ASSIGN, 'assign'), (FREE, 'free')))
# What is read back after each case.
RECORD = [f' mov eax,[{KEPT:#x}]\n sub eax,offset typed',      # 0: the typed String is kept
          ' mov eax,[typed-12]',                               # 1: its reference count
          ' mov eax,[frame-0x14]\n sub eax,offset typed',      # 2: the join's password is that String
          f' mov eax,[{STATE:#x}]',                            # 3: curtain
          f' movzx eax,byte ptr [{layer.RETRY:#x}]',           # 4
          f' movzx eax,byte ptr [{layer.LOWERED:#x}]',         # 5
          f' mov eax,[{layer.USED:#x}]',                       # 6
          f' mov eax,[{layer.ASKED:#x}]',                      # 7
          f' movzx eax,byte ptr [{layer.WANTS:#x}]']           # 8


def setup(kept=False, password=1, coop=1, j=8, role=2, automatic=1, screen=UI, curtain=1, lowered=0, retry=0, holds=False, wants=None,
          row_dead=False):
    """A frame of the stock Join routine.  ``kept``: a password was typed earlier.  ``holds``: this join carries the typed one."""
    refs = 1 if (kept or holds) else 0
    if kept and holds:
        refs = 2
    text = STUBS + f''' mov dword ptr [{COOP:#x}],{coop}
 mov dword ptr [{J:#x}],{j}
 mov dword ptr [{J + 4:#x}],{role}
 mov dword ptr [{J + 184:#x}],{UI}
 mov dword ptr [{J + 220:#x}],{automatic}
 mov dword ptr [{STATE:#x}],{curtain}
 mov byte ptr [{layer.RETRY:#x}],{retry}
 mov byte ptr [{layer.LOWERED:#x}],{lowered}
 mov byte ptr [{layer.WANTS:#x}],{password if wants is None else wants}
 mov dword ptr [{layer.USED:#x}],0
 mov dword ptr [{layer.ASKED:#x}],0
 mov dword ptr [freed],0
 mov dword ptr [typed-12],{refs or 1}
 mov dword ptr [{KEPT:#x}],{'offset typed' if kept else 0}
 mov byte ptr [desc+0xc],{password}
 mov dword ptr [row+0x134],{0 if row_dead else 'offset desc'}
 mov ebp,offset frame
 mov dword ptr [ebp-0x14],{'offset typed' if holds else 'offset nil'}
 mov dword ptr [ebp-0x10],offset stack_top-64
 mov dword ptr [ebp-0x20],offset row
 mov dword ptr [ebp-0x24],{screen}
 mov dword ptr [ebp-4],3
 mov esi,{screen}
 mov edi,offset row
 mov ecx,offset desc
 xor ebx,ebx
'''
    return text


class RejoinPassword(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = release_v1_images('campaign_rejoin_password')
        cls.after_join, cls.chain = layer.verify(cls.before)

    def run_cases(self, cases, exits):
        return imgemu.run(self.after, cases, exits, record=RECORD, data=DATA, helpers=HELPERS)

    def test_only_the_five_sites_change(self):
        self.assertEqual([site for site, _ in layer.HOOK_SPANS], [0x4a987c, 0x4a9945, 0x4a99b4, 0x4a9a0d, 0x16063b8])
        base = offset(self.before, 0x4a9820, 0x200)
        changed = {0x4a9820 + i for i in range(0x200) if self.before[base + i] != self.after[base + i]}
        allowed = {site + i for site, size in layer.HOOK_SPANS for i in range(size)}
        self.assertTrue(changed and changed <= allowed)
        for site, _ in layer.HOOK_SPANS:
            self.assertGreater(hotfix.jump_target(self.after, site), 0x1000000)
        with self.assertRaises(ValueError):
            layer._append(self.after)

    def test_the_automatic_rejoin(self):
        go = f' jmp {layer.DECIDE_SITE:#x}\n'
        rows = self.run_cases([setup(kept=True) + go, setup() + go, setup(curtain=3) + go, setup(kept=True, password=0) + go],
                              {'join': layer.JOIN, 'prompt': layer.PROMPT})
        kept, nothing, hidden, open_room = rows
        # The typed password goes to the join, with a reference of its own; the curtain stays.
        self.assertEqual((kept['exit'], kept['values']), ('join', [0, 2, 0, 1, 1, 0, 1, 0, 1]))
        # Nothing kept: the stock prompt, with the curtain down.
        self.assertEqual((nothing['exit'], nothing['values'][3:]), ('prompt', [3, 0, 1, 0, 1, 1]))
        # A curtain the player hid himself is not raised again afterwards.
        self.assertEqual((hidden['exit'], hidden['values'][3:6]), ('prompt', [3, 0, 0]))
        # A room without a password: straight to the join, nothing touched.
        self.assertEqual((open_room['exit'], open_room['values'][3:]), ('join', [1, 0, 0, 0, 0, 0]))
        self.assertNotEqual(open_room['values'][2], 0)

    def test_every_other_join_prompts_as_before(self):
        go = f' jmp {layer.DECIDE_SITE:#x}\n'
        others = [dict(coop=0), dict(j=7), dict(j=0), dict(role=1), dict(automatic=0), dict(screen=OTHER)]
        rows = self.run_cases([setup(kept=True, **change) + go for change in others], {'join': layer.JOIN, 'prompt': layer.PROMPT})
        for change, row in zip(others, rows):
            with self.subTest(**change):
                self.assertEqual((row['exit'], row['values'][1], row['values'][3:]), ('prompt', 1, [1, 0, 0, 0, 0, 1]))
                self.assertNotEqual(row['values'][2], 0)

    def test_a_successful_join_keeps_or_releases(self):
        go = f' jmp {layer.JOINED_SITE:#x}\n'
        rows = self.run_cases([setup(holds=True) + go,                                     # first, typed join
                               setup(kept=True, holds=True, curtain=3, lowered=1) + go,   # typed again at the rejoin
                               setup(kept=True, holds=True, retry=1) + go,                # the kept one was used
                               setup(kept=True, holds=True, curtain=3) + go,              # curtain hidden with F12
                               setup(kept=True, password=0) + go,                         # another room, without a password
                               setup(kept=True, holds=True, password=0, coop=0) + go],    # competitive multiplayer
                              {'on': self.after_join})
        first, retyped, used, own_hidden, open_room, competitive = [row['values'] for row in rows]
        self.assertEqual(first[:4], [0, 2, 0, 1])
        self.assertEqual(retyped[:6], [0, 2, 0, 0, 0, 0])                   # one reference kept; curtain raised again
        self.assertEqual(used[:5], [0, 2, 0, 1, 0])
        self.assertEqual(own_hidden[3], 3)
        self.assertNotEqual(open_room[0], 0)
        self.assertEqual(open_room[1], 0)                                   # released exactly once
        self.assertEqual(competitive[:2], [0, 2])

    def test_a_failed_join_uncovers_the_message_only_in_the_automatic_rejoin(self):
        """A room without a password too (found natively: the stock message lay under the curtain, unclickable).  A join the
        player clicks, competitive multiplayer, single player and another screen are left alone."""
        go = f' jmp {layer.CAUGHT_SITE:#x}\n'
        others = [dict(coop=0), dict(j=7), dict(j=0), dict(j=13), dict(role=1), dict(automatic=0), dict(screen=OTHER)]
        cases = [setup(password=0) + go]
        for change in others:
            text = setup(password=0, **change) + go
            cases.append(text)
        rows = self.run_cases(cases, {'stock': layer.CAUGHT_SITE + 6})
        self.assertEqual((rows[0]['values'][3:6], rows[0]['values'][7]), ([3, 0, 1], 1))
        for change, row in zip(others, rows[1:]):
            with self.subTest(**change):
                self.assertEqual((row['values'][3:6], row['values'][7]), ([1, 0, 0], 0))

    def test_the_row_is_not_read_after_the_join(self):
        go = f' jmp {layer.DECIDE_SITE:#x}\n'
        rows = self.run_cases([setup(kept=True, wants=0) + go, setup(kept=True, password=0, wants=1) + go],
                              {'join': layer.JOIN, 'prompt': layer.PROMPT})
        self.assertEqual([row['values'][8] for row in rows], [1, 0])             # noted while the description is in hand
        # The list was rebuilt during the join (the row's description is gone): the noted byte decides.
        go = f' jmp {layer.JOINED_SITE:#x}\n'
        rows = self.run_cases([setup(holds=True, row_dead=True) + go, setup(kept=True, row_dead=True, wants=0) + go],
                              {'on': self.after_join})
        typed, open_room = [row['values'] for row in rows]
        self.assertEqual((typed[0], typed[1]), (0, 2))
        self.assertNotEqual(open_room[0], 0)
        self.assertEqual(open_room[1], 0)

    def test_a_failed_join_with_the_kept_password(self):
        go = f' jmp {layer.CAUGHT_SITE:#x}\n'
        registers = [f' mov eax,[regs+{4 * n}]' for n in (1, 2)]                 # ECX, EDX: the two displaced instructions
        rows = imgemu.run(self.after, [setup(kept=True, holds=True, retry=1) + go, setup(kept=True, holds=True) + go],
                          {'stock': layer.CAUGHT_SITE + 6, 'prompt': layer.PROMPT, 'join': layer.JOIN},
                          record=RECORD + registers + [' mov eax,offset frame-0x1c'], data=DATA, helpers=HELPERS)
        refused, other = [row['values'] for row in rows]
        self.assertEqual([row['exit'] for row in rows], ['stock', 'stock'])      # never a second join: the stock catch runs on
        end = offset(self.before, 0x4a99e9, 6)                                   # and the catch's own end is the stock one
        self.assertEqual(self.after[end:end + 6], self.before[end:end + 6])
        # The kept password was in use: forgotten (one reference fewer) and the curtain down before the stock message.
        self.assertNotEqual(refused[0], 0)
        self.assertEqual((refused[1], refused[3:6], refused[7]), (1, [3, 0, 1], 1))
        # Any other failed join of the automatic rejoin: the password stays; the curtain is down for the message all the same.
        self.assertEqual((other[0], other[1], other[3:6], other[7]), (0, 2, [3, 0, 1], 1))
        for values in (refused, other):
            self.assertEqual((values[9], values[10]), (values[11], UI))

    def test_every_way_out_of_the_join(self):
        """Owner's third review (Neon Low): the curtain this layer lowered comes back when the join method is left without a
        connection, so that the reconnect's failure (J 13) shows the same card as for a room without a password.  Each case runs
        from the password test to the method's end; only the game's prompt, join and message are replaced by jumps."""
        out, end = layer.LEFT_SITE, layer.LEFT_SITE + 5                 # every way out of the stock method, and past the hook
        jump = lambda site, to: f' mov byte ptr [{site:#x}],0xe9\n mov dword ptr [{site + 1:#x}],{to - site - 5}\n'
        go = f' jmp {layer.DECIDE_SITE:#x}\n'
        message = jump(layer.CAUGHT_SITE + 6, out)                     # the stock error message, then the catch ends
        refused = jump(layer.JOIN, layer.CAUGHT_SITE) + message        # the join throws
        canceled = jump(layer.PROMPT, out)                             # the player cancels the stock prompt
        typed_wrong = jump(layer.PROMPT, layer.CAUGHT_SITE) + message
        typed_right = jump(layer.PROMPT, layer.JOINED_SITE) + jump(self.after_join, out)
        kept_right = jump(layer.JOIN, layer.JOINED_SITE) + jump(self.after_join, out)
        cases = dict(kept_refused=setup(kept=True) + refused,          # changed password, or any other failure of the join
                     typed_wrong=setup() + typed_wrong,
                     canceled=setup() + canceled,
                     typed_right=setup() + typed_right,
                     kept_right=setup(kept=True) + kept_right,
                     hidden_by_player=setup(curtain=3) + canceled,
                     manual_canceled=setup(j=13, curtain=0) + canceled,
                     open_room_failed=setup(password=0) + refused,
                     open_room_joined=setup(password=0) + kept_right,          # the curtain never moves
                     manual_failed=setup(password=0, j=0, curtain=0) + refused)
        rows = self.run_cases([text + go for text in cases.values()], {'left': end})
        seen = {name: row['values'][3:6] for name, row in zip(cases, rows)}          # curtain, RETRY, LOWERED
        self.assertEqual(seen, dict(kept_refused=[1, 0, 0], typed_wrong=[1, 0, 0], canceled=[1, 0, 0], typed_right=[0, 0, 0],
                                    kept_right=[1, 0, 0], hidden_by_player=[3, 0, 0], manual_canceled=[0, 0, 0],
                                    open_room_failed=[1, 0, 0], open_room_joined=[1, 0, 0], manual_failed=[0, 0, 0]))

    def test_the_session_reset_forgets(self):
        go = f' jmp {layer.RESET_SITE:#x}\n'
        rows = self.run_cases([setup(kept=True, retry=1, lowered=1) + go, setup() + go], {'chain': self.chain})
        self.assertEqual([row['exit'] for row in rows], ['chain', 'chain'])
        self.assertNotEqual(rows[0]['values'][0], 0)
        self.assertEqual((rows[0]['values'][1], rows[0]['values'][4:6]), (0, [0, 0]))
        self.assertEqual(rows[1]['values'][1], 1)


if __name__ == '__main__':
    unittest.main()
