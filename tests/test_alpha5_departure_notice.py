"""Alpha 5 Checkpoint 3 PO-03 / PO-07: the Host's world-map departure notice and the Guest's armed follow (``campaign_departure_notice``).

The shipped bytes run under qemu-i386 (the whole-image harness).  Two stock routines are replaced by fakes: the readability check
answers 1, and the chat serializer counts its calls.  The sent op, serial and reason are read from the layer's own send buffer.
Exits:
* the stock continuation after the close (``RESUME``);
* the previous pump and receive heads;
* the seamless Load gates;
* the stock connection-lost handler ``0x632080``.
The native two-client evidence is in ``poc/alpha5/ALPHA5_ENGINEERING_REPORT.md``.
"""
import os
import struct
import unittest
from tests.layer_base import LATER_LAYERS, later_span_count          # the M16-M20 and final-content preparation layers follow the accepted ones
from pathlib import Path

from tests.layer_base import before, imgemu, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_alpha5_state as alpha5
from tools import campaign_departure_notice as D
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

LAYER = 'campaign_departure_notice'
S, P, J, A, B, F, M = D.S, D.P, D.J, D.A, D.B, D.F, D.COOP
TICK, WORLD, MANAGER = D.TICK, 0x8bc564, 0x8bdd2c
SENT = alpha5.BLOCK + 0x3f0
LOSS = 0x632080
NONCE, SEQUENCE = (0x1111, 0x2222), 7
UNREADABLE = alpha5.BLOCK + 0x3ec        # the harness's readability patch for the manager's span answers 0 while this word is set
FAKES = ((D.READABLE, b'\xb8\x01\x00\x00\x00\xc3'),
         (D.SERIALIZE, b'\xff\x05' + struct.pack('<I', SENT) + b'\xc2\x0c\x00'))      # inc dword ptr [SENT] ; ret 0xc
DATA = ('now: .long 0\nclient: .zero 0x300\nprovider: .zero 0x40\nworld: .zero 0x40\nmanager: .zero 0x60\nview: .zero 0x40\n'
        'wm: .zero 0x200\nwindow: .zero 0x300\nother: .zero 0x300\npacket: .zero 64\n'
        'window_vt: .zero 0x30\n .long window_can\n .long window_end\n .zero 16\n'
        'ended: .long 0\nended_arg: .long 0\nended_this: .long 0\nended_return: .long 0\nended_sent: .long 0\n'
        'prev_kind: .long 0\nroot: .long root_vt\nroot_vt: .zero 12\n .long root_invalidate\ninvalidated: .long 0\n')
HELPERS = ('tick:\n mov eax,[now]\n ret\n'
           'window_can:\n xor eax,eax\n cmp byte ptr [ecx+0x102],0\n sete al\n ret\n'
           'window_end:\n inc dword ptr [ended]\n mov eax,[esp+4]\n mov [ended_arg],eax\n mov [ended_this],ecx\n'
           ' mov eax,[esp]\n mov [ended_return],eax\n mov eax,[SENT_AT]\n mov [ended_sent],eax\n mov eax,1\n ret 4\n'
           'root_invalidate:\n inc dword ptr [invalidated]\n ret\n').replace('SENT_AT', f'{alpha5.BLOCK + 0x3f0:#x}')
WORDS = ['S+0', 'S+4', 'S+8', 'S+0x2c', 'S+0x30', 'S+0x34', 'S+0x38', 'S+0x48', 'S+0x4c', 'S+0x50', 'S+0x54', 'S+0x64',
         'S+0x68', 'S+0x6c', 'S+0x70', 'S+0x74', 'S+0x7c', 'S+0x8c', 'S+0x9c', 'S+0xa0', 'S+0xac', 'S+0xb0', 'S+0xb4',
         'P+364', 'P+432', 'P+436', 'P+180', 'SENT', 'ended', 'ended_arg', 'ended_this', 'ended_return', 'regs+0',
         'regs+4', 'regs+12', 'regs+20', 'regs+24', 'regs+28', 'window+0x102', 'S+0xbc', 'S+0x44',
         'S+0xc0', 'S+0xc4', 'S+0xc8', 'S+0xcc', 'S+0xd0', 'S+0x58', 'S+0x60', 'S+0xd4', 'S+0xd8', 'S+0xdc', 'S+0xe0',
         'S+0xe4', 'S+0xe8', 'S+0xec', 'S+0xf0', 'ended_sent', 'invalidated', 'S+0xf4', 'S+0xf8', 'S+0xfc', 'G+0xc', 'P+476']


def address_of(word):
    base, _, rest = word.partition('+')
    table = {'S': S, 'P': P, 'SENT': SENT, 'G': D.GATE}
    if base in table:
        return f'{table[base] + (int(rest, 16) if rest.startswith("0x") else int(rest or 0)):#x}'
    return word


RECORD = [(f' movzx eax,byte ptr [{address_of(w)}]' if w == 'window+0x102' else f' mov eax,[{address_of(w)}]') for w in WORDS]


def values(row):
    return dict(zip(WORDS, row['values']))


def common(role=1, now=1_000_000):
    """A latched co-op campaign on its shared world map, both records consistent with a live session."""
    return (f' mov dword ptr [{TICK:#x}],offset tick\n mov dword ptr [now],{now}\n'
            + ''.join(f' mov dword ptr [{S + k:#x}],0\n' for k in range(0, D.STATE_BYTES, 4))
            + ''.join(f' mov dword ptr [{P + k:#x}],0\n' for k in (0, 4, 180, 184, 188, 256, 364, 408, 428, 432, 436, 440, 476))
            + f' mov dword ptr [{P + 372:#x}],5\n mov dword ptr [{SENT:#x}],0\n mov dword ptr [{D.GATE + 0xc:#x}],0\n'
            f' mov dword ptr [{M:#x}],1\n mov dword ptr [{J:#x}],2\n mov dword ptr [{J + 4:#x}],{role}\n'
            f' mov dword ptr [{J + 8:#x}],offset client\n mov dword ptr [{J + 12:#x}],offset provider\n'
            f' mov dword ptr [{J + 16:#x}],{SEQUENCE}\n mov dword ptr [{J + 40:#x}],{NONCE[0]}\n mov dword ptr [{J + 44:#x}],{NONCE[1]}\n'
            f' mov dword ptr [{J + 140:#x}],offset world\n mov dword ptr [{J + 152:#x}],offset manager\n'
            f' mov dword ptr [{J + 504:#x}],1\n mov dword ptr [0x1581b00],0\n mov dword ptr [{F + 16:#x}],offset client\n'
            f' mov dword ptr [client],{D.CLIENT_VTABLE:#x}\n mov dword ptr [client+4],offset provider\n mov byte ptr [client+0x10b],38\n'
            f' mov dword ptr [provider+0x1c],0x5151\n'
            f' mov dword ptr [{B:#x}],3\n mov dword ptr [{A:#x}],2\n mov dword ptr [{A + 4:#x}],38\n mov dword ptr [{A + 8:#x}],offset client\n'
            f' mov dword ptr [{A + 12:#x}],offset window\n mov dword ptr [{A + 28:#x}],offset world\n'
            f' mov dword ptr [{WORLD:#x}],offset world\n mov dword ptr [{MANAGER:#x}],offset manager\n'
            ' mov dword ptr [manager+0x10],0x7777\n mov dword ptr [manager+0x14],3\n mov byte ptr [manager+0x47],1\n'
            ' mov dword ptr [window],offset window_vt\n mov dword ptr [window+0xb7],offset wm\n mov byte ptr [window+0x102],0\n'
            ' mov dword ptr [window+0x1f1],offset view\n'
            f' mov dword ptr [wm],{D.WINDOW_MANAGER:#x}\n mov dword ptr [wm+0x173],offset window\n'
            ' mov dword ptr [ended],0\n mov dword ptr [ended_arg],0\n mov dword ptr [ended_this],0\n mov dword ptr [ended_return],0\n'
            f' mov dword ptr [ended_sent],0\n mov dword ptr [invalidated],0\n mov dword ptr [{D.ROOT:#x}],offset root\n')


def at_close(setup=''):
    """Entered at the stock close with the pushed 4, EDI = ECX = the window, callee-saved registers marked."""
    return (setup + ' mov edi,offset window\n mov ecx,edi\n mov esi,0x22\n mov ebp,0x33\n mov ebx,0x44\n push 4\n'
            f' jmp {D.SITE:#x}')


def pending(now_at_send=1_000_000):
    """The Host's state just after a deferred close (as the gate leaves it)."""
    return (f' mov dword ptr [{S:#x}],1\n mov dword ptr [{S + 8:#x}],0x44500001\n mov dword ptr [{S + 0xc:#x}],{now_at_send}\n'
            f' mov dword ptr [{S + 0x10:#x}],offset window\n mov dword ptr [{S + 0x14:#x}],offset window_vt\n'
            f' mov dword ptr [{S + 0x18:#x}],offset world\n mov dword ptr [{S + 0x1c:#x}],5\n'
            f' mov dword ptr [{S + 0x20:#x}],offset manager\n mov dword ptr [{S + 0x24:#x}],3\n mov dword ptr [{S + 0x28:#x}],0x7777\n'
            f' mov byte ptr [window+0x102],1\n mov dword ptr [{P + 364:#x}],3\n mov dword ptr [{P + 432:#x}],offset window\n'
            f' mov dword ptr [{P + 436:#x}],offset view\n mov dword ptr [{P + 440:#x}],5\n')


def committed(sent=1_000_200, answered=1):
    """The Host's state after its COMMIT (on top of pending())."""
    return (f' mov dword ptr [{S:#x}],2\n mov dword ptr [{S + 0xf4:#x}],{sent}\n mov dword ptr [{S + 0xf8:#x}],{answered}\n'
            f' mov dword ptr [{S + 4:#x}],1\n')


def packet(op, serial, nonce=NONCE, sequence=SEQUENCE):
    return (' mov dword ptr [packet],0x12e\n mov dword ptr [packet+8],0x100000\n mov dword ptr [packet+12],0\n'
            f' mov dword ptr [packet+16],{D.MAGIC:#x}\n mov dword ptr [packet+20],{op}\n mov dword ptr [packet+24],{nonce[0]}\n'
            f' mov dword ptr [packet+28],{nonce[1]}\n mov dword ptr [packet+32],{sequence}\n mov dword ptr [packet+36],{serial:#x}\n'
            ' push 0\n push offset packet\n mov ecx,offset client\n'
            f' call {D.RECEIVE_SITE:#x}\n')


class Composition(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = before(LAYER)
        cls.image = through(LAYER)

    def test_one_page_after_its_predecessor_and_a_second_application_is_refused(self):
        self.assertEqual(len(self.image), len(self.base) + hotfix.PAGE)
        D.verify(self.base)
        with self.assertRaises(ValueError):
            D.verify(self.image)
        with self.assertRaises(ValueError):
            D._append(self.image)

    def test_only_its_sites_the_page_and_the_tail_change(self):
        machine, patches = D.plan(self.base)
        self.assertEqual(tuple((site, len(new)) for site, new in patches), D.HOOK_SPANS)
        ats = []
        for site, new in patches:
            at = offset(self.image, site, len(new))
            self.assertEqual(self.image[at:at + len(new)], new)
            ats.append((at, at + len(new)))
        changed = [i for i in range(len(self.base)) if self.base[i] != self.image[i]]
        outside = [i for i in changed if not any(lo <= i < hi for lo, hi in ats)]
        headers = min(raw_at for _, _, raw_at, raw_size in imgemu.sections(self.base) if raw_size)
        self.assertLess(len(outside), 64)
        self.assertTrue(all(i < headers for i in outside), [hex(i) for i in outside[:8]])

    def test_each_stock_byte_it_relies_on_is_checked(self):
        for site, expected in ((D.SITE, D.SITE_BYTES), *D.CONTEXT.items()):
            for k in range(len(expected)):
                damaged = bytearray(self.base)
                damaged[offset(damaged, site + k, 1)] ^= 0x55
                with self.assertRaises(ValueError, msg=hex(site + k)):
                    D.verify(bytes(damaged))

    def test_it_chains_the_heads_it_finds(self):
        prev = D.previous(self.base)
        after = D.previous(self.image)
        self.assertTrue(all(after[name] != prev[name] for name in prev))
        for name, site in {**D.JUMPS, **D.CALLS}.items():
            self.assertEqual(hotfix.jump_target(self.base, site), prev[name])
        self.assertEqual({name: address for name, (address, _) in D.PREVIOUS.items()}, prev)

    def test_a_different_chain_is_refused(self):
        for name, site in {**D.JUMPS, **D.CALLS}.items():
            address, _ = D.PREVIOUS[name]
            moved = bytearray(self.base)
            at = offset(moved, site, 5)
            moved[at + 1:at + 5] = hotfix.rel32(site, address + 1)
            changed = bytearray(self.base)
            changed[offset(changed, address + 7, 1)] ^= 0x55
            for raw in (moved, changed):
                with self.subTest(name), self.assertRaises(ValueError):
                    D.verify(bytes(raw))

    def test_the_repaint_is_the_banner_repaint_layers_own(self):
        from tools import campaign_banner_repaint as repaint
        self.assertEqual((D.ROOT, D.INVALIDATE), (repaint.ROOT, repaint.INVALIDATE))
        self.assertEqual(list(D.KINDS), list(range(D.KIND_HOST, D.KIND_HOST + len(D.KINDS))))

    def test_the_state_words_are_free_before_it(self):
        self.assertEqual(S, alpha5.BLOCK + 0x480)
        alpha5.verify_free(self.base, S, D.STATE_BYTES)

    def test_it_is_the_last_layer_and_its_spans_are_registered(self):
        self.assertEqual(product.LAYERS[-3 - len(LATER_LAYERS)], D)      # the Neon remediation's session_guards, Skill-Check Hotfix 1 and the M16-M20 preparation layers follow it
        later = (len(__import__('tools.campaign_alpha5_session_guards', fromlist=['x']).HOOK_SPANS) + len(__import__('tools.campaign_skill_check_crit', fromlist=['x']).HOOK_SPANS)
                 + later_span_count())
        self.assertEqual(product.hook_spans()[-len(D.HOOK_SPANS) - later:-later], D.HOOK_SPANS)

    def test_the_launcher_reads_no_assembler(self):
        header = Path(D.__file__).read_text().split('\ndef build', 1)[0]
        self.assertNotIn('import assemble', header)
        self.assertNotIn('campaign_freeport_debrief_patch', header)

    def test_every_text_fits_the_800_pixel_banner(self):
        self.assertEqual(set(D.TEXT), set(D.KINDS))
        for text in D.TEXT.values():
            self.assertLessEqual(len(text), 56)
            self.assertNotIn('"', text)

    def test_the_guest_waits_longer_than_the_host(self):
        self.assertGreater(D.FOLLOW_MS, D.WAIT_MS + 2 * D.SETTLE_MS)


class Behaviour(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = through(LAYER)
        cls.prev = D.previous(before(LAYER))

    def run_cases(self, cases, exits):
        return [dict(values(row), exit=row['exit'], stack=row['stack'])
                for row in imgemu.run(self.image, cases, exits, RECORD, data=DATA, helpers=HELPERS, patches=FAKES)]

    # ---------------------------------------------------------------- Host gate
    def test_an_eligible_host_defers_the_close_sends_depart_and_holds_the_map(self):
        row, = self.run_cases([at_close(common())], {'resume': D.RESUME})
        self.assertEqual((row['exit'], row['stack']), ('resume', 0))        # the pushed 4 dropped, as the close's ret 4 does
        self.assertEqual((row['ended'], row['regs+0']), (0, 0))              # no close yet; the callback's value 0
        self.assertEqual((row['S+0'], row['S+4'], row['S+8'], row['S+0x2c']), (1, 0, 0x44500001, 1))
        self.assertEqual((row['SENT'], row['S+0x8c'], row['S+0x9c'], row['S+0xa0']), (1, D.OP_DEPART, 0x44500001, 3))
        self.assertEqual(row['S+0xc4'], 0)                                  # no COMMIT before the close
        self.assertEqual((row['P+364'], row['window+0x102']), (D.HOLD_DEPART, 1))
        self.assertEqual(row['regs+12'], 0x44)
        self.assertEqual((row['regs+20'], row['regs+24']), (0x33, 0x22))

    def test_every_other_case_takes_the_stock_close_with_its_own_return_address(self):
        cases = {
            'guest': common(role=2), 'single player': common() + f' mov dword ptr [{M:#x}],0\n',
            'mission 1 pairing': common() + f' mov dword ptr [{J + 504:#x}],0\n',
            'auto pairing': common() + ' mov dword ptr [0x1581b00],4\n',
            'load running': common() + f' mov dword ptr [{P:#x}],3\n',
            'quit pending': common() + f' mov dword ptr [{P + 256:#x}],1\n',
            'held': common() + f' mov dword ptr [{P + 364:#x}],2\n',
            'busy window': common() + ' mov byte ptr [window+0x102],1\n',
            'not the presenter modal': common() + f' mov dword ptr [{A + 12:#x}],offset other\n',
            'presenter closed': common() + f' mov dword ptr [{A:#x}],3\n',
            'released client': common() + f' mov dword ptr [{F + 16:#x}],offset other\n',
            'already pending': common() + f' mov dword ptr [{S:#x}],1\n',
        }
        rows = self.run_cases([at_close(c) for c in cases.values()], {'resume': D.RESUME})
        for name, row in zip(cases, rows):
            with self.subTest(name):
                self.assertEqual((row['exit'], row['stack']), ('resume', 0))
                self.assertEqual((row['ended'], row['ended_arg'], row['ended_return']), (1, 4, D.RESUME))
                self.assertEqual((row['SENT'], row['S+0x2c']), (0, 0))
                self.assertEqual(row['regs+12'], 0x44)
                self.assertEqual((row['regs+20'], row['regs+24']), (0x33, 0x22))

    def test_a_load_or_quit_in_state_13_is_idle(self):
        row, = self.run_cases([at_close(common() + f' mov dword ptr [{P:#x}],13\n')], {'resume': D.RESUME})
        self.assertEqual((row['ended'], row['S+0']), (0, 1))

    # ---------------------------------------------------------------- Host pump step
    def pump(self, setup):
        return setup + f' jmp {D.PUMP_SITE:#x}'

    def test_the_answer_with_the_map_on_top_sends_commit_and_keeps_the_map_held(self):
        row, = self.run_cases([self.pump(common(now=1_000_200) + pending() + f' mov dword ptr [{S + 4:#x}],1\n')],
                              {'pump': self.prev['pump']})
        self.assertEqual((row['exit'], row['stack']), ('pump', 0))
        self.assertEqual((row['ended'], row['S+0'], row['S+0xf4'], row['S+0xf8'], row['S+0xc4']), (0, 2, 1_000_200, 0, 1))
        self.assertEqual((row['SENT'], row['S+0x8c'], row['S+0x9c'], row['S+0xa0']), (1, D.OP_COMMIT, 0x44500001, 3))
        self.assertEqual((row['P+364'], row['window+0x102'], row['S+0x30'], row['S+0x4c']), (3, 1, 0, 0))

    def test_the_commit_ack_or_its_bound_ends_the_map_with_the_stock_close(self):
        rows = self.run_cases([self.pump(common(now=1_000_300) + pending() + committed()),
                               self.pump(common(now=1_000_200 + D.COMMIT_WAIT_MS - 1) + pending() + committed(answered=0)),
                               self.pump(common(now=1_000_200 + D.COMMIT_WAIT_MS) + pending() + committed(answered=0))],
                              {'pump': self.prev['pump']})
        acked, waiting, bound = rows
        for row in (acked, bound):
            self.assertEqual((row['ended'], row['ended_arg'], row['S+0'], row['S+0x30'], row['S+0x4c'], row['SENT']), (1, 4, 0, 1, 1, 0))
            self.assertEqual((row['P+364'], row['window+0x102']), (0, 0))
        self.assertEqual((waiting['ended'], waiting['S+0'], waiting['P+364'], waiting['window+0x102'], waiting['SENT']), (0, 2, 3, 1, 0))

    def test_a_menu_after_the_commit_renews_it_and_never_withdraws_it(self):
        menu = ' mov dword ptr [wm+0x173],offset other\n'
        early, renew, bound, top = self.run_cases([
            self.pump(common(now=1_000_200 + D.COMMIT_WAIT_MS - 1) + pending() + committed() + menu),
            self.pump(common(now=1_000_200 + D.COMMIT_WAIT_MS) + pending() + committed() + menu),
            self.pump(common(now=1_000_200 + D.COMMIT_WAIT_MS) + pending() + committed(answered=0) + menu),
            self.pump(common(now=1_000_201) + pending() + committed())], {'pump': self.prev['pump']})
        self.assertEqual((early['ended'], early['S+0'], early['SENT'], early['S+0xfc'], early['S+0xf4']), (0, 2, 0, 0, 1_000_200))
        for row in (renew, bound):
            self.assertEqual((row['ended'], row['S+0'], row['S+0xfc'], row['S+0xf4']), (0, 2, 1, 1_000_200 + D.COMMIT_WAIT_MS))
            self.assertEqual((row['SENT'], row['S+0x8c'], row['S+0x9c'], row['S+0xa0']), (1, D.OP_COMMIT, 0x44500001, 3))
            self.assertEqual((row['P+364'], row['window+0x102']), (3, 1))       # still held; the one send is the COMMIT, no CANCEL
        self.assertEqual((top['ended'], top['ended_arg'], top['S+0'], top['SENT']), (1, 4, 0, 0))   # back on top: the close
        quiet, = self.run_cases([self.pump(common(now=1_000_200 + D.COMMIT_WAIT_MS) + pending() + committed() + menu
                                           + f' mov dword ptr [{J + 8:#x}],0\n')], {'pump': self.prev['pump']})
        self.assertEqual((quiet['ended'], quiet['S+0'], quiet['SENT'], quiet['S+0xfc']), (0, 2, 0, 1))  # no client: renewed silently

    def test_no_menu_over_a_committed_map(self):
        # Sol review of cp3h, finding 1: once the COMMIT is out the Host cannot open the world-map MENU over its map
        menu = lambda window: (f' mov eax,0x12345600\n push 0x77\n mov ecx,offset {window}\n call {D.MENU_SITE:#x}\n'
                               f' mov [regs],eax\n mov eax,[{D.GATE:#x}]\n mov [regs+12],eax\n mov eax,[{D.GATE + 4:#x}]\n'
                               ' mov [regs+20],eax\n')
        zero = f' mov dword ptr [{D.GATE:#x}],0\n mov dword ptr [{D.GATE + 4:#x}],0\n'
        committed_map = common(now=1_000_300) + pending() + committed() + zero
        cases = {'committed, map on top': (committed_map + menu('window'), 'returned'),
                 'pending (not committed)': (common(now=1_000_300) + pending() + zero + menu('window'), 'previous'),
                 'idle': (common(now=1_000_300) + zero + menu('window'), 'previous'),
                 'committed, another window': (committed_map + menu('other'), 'previous'),
                 'committed, something else on top': (committed_map + ' mov dword ptr [wm+0x173],offset view\n'
                                                      + menu('window'), 'previous'),
                 'committed, another World': (committed_map + f' mov dword ptr [{WORLD:#x}],offset other\n'
                                              + menu('window'), 'previous')}
        rows = self.run_cases([setup for setup, _ in cases.values()], {'previous': self.prev['menu_gate']})
        for (name, (_, exit_)), row in zip(cases.items(), rows):
            with self.subTest(name):
                self.assertEqual(row['exit'], exit_)
                if exit_ == 'returned':
                    self.assertEqual(row['stack'], 0)                                   # the pushed argument dropped (ret 4)
                    self.assertEqual(row['regs+0'], 0x12345601)                         # AL 1, as the Guest input gate answers
                    self.assertEqual(row['regs+12'], 1)
                    self.assertNotEqual(row['regs+20'], 0)                              # the refused map recorded
                    self.assertEqual((row['S+0'], row['ended'], row['P+364']), (2, 0, 3))   # still committed, still held
                else:
                    self.assertEqual(row['regs+12'], 0)

    def test_no_answer_waits_until_the_bound_then_commits(self):
        early, bound = self.run_cases([self.pump(common(now=1_000_000 + D.WAIT_MS - 1) + pending()),
                                       self.pump(common(now=1_000_000 + D.WAIT_MS) + pending())], {'pump': self.prev['pump']})
        self.assertEqual((early['ended'], early['S+0'], early['P+364'], early['window+0x102'], early['SENT']), (0, 1, 3, 1, 0))
        self.assertEqual((bound['ended'], bound['S+0'], bound['SENT'], bound['S+0x8c'], bound['P+364']), (0, 2, 1, D.OP_COMMIT, 3))
        closed, = self.run_cases([self.pump(common(now=1_000_000 + D.WAIT_MS + D.COMMIT_WAIT_MS) + pending()
                                            + committed(sent=1_000_000 + D.WAIT_MS, answered=0) + f' mov dword ptr [{S + 4:#x}],0\n')],
                                 {'pump': self.prev['pump']})
        self.assertEqual((closed['ended'], closed['S+0x34'], closed['S+0x30'], closed['S+0x4c']), (1, 1, 0, 1))

    def test_without_a_live_client_the_close_runs_at_once_and_nothing_is_sent(self):
        row, = self.run_cases([self.pump(common(now=1_000_200) + pending() + f' mov dword ptr [{S + 4:#x}],1\n'
                                         + f' mov dword ptr [{F + 16:#x}],offset other\n')], {'pump': self.prev['pump']})
        self.assertEqual((row['ended'], row['SENT'], row['S+0xc4'], row['S+0x4c'], row['S+0']), (1, 0, 0, 1, 0))

    def test_a_map_that_changed_or_refuses_is_not_closed_and_the_guest_is_told(self):
        changes = {'world': f' mov dword ptr [{WORLD:#x}],offset other\n',
                   'window gone': f' mov dword ptr [{A:#x}],3\n',
                   'generation': f' mov dword ptr [{P + 372:#x}],6\n',
                   'mode': ' mov dword ptr [manager+0x14],4\n',
                   'destination': ' mov dword ptr [manager+0x10],0x7778\n',
                   'arriving flag': ' mov byte ptr [manager+0x47],0\n'}
        rows = self.run_cases([self.pump(common(now=1_000_300) + pending() + committed() + c)
                               for c in changes.values()]
                              + [self.pump(common(now=1_000_300) + pending() + committed()
                                           + f' mov dword ptr [{P + 364:#x}],0\n')],        # the busy flag kept: the predicate refuses
                              {'pump': self.prev['pump']})
        *changed, refused = rows
        for name, row in zip(changes, changed):
            with self.subTest(name):
                self.assertEqual((row['ended'], row['S+0'], row['S+0x48']), (0, 0, 1))
                self.assertEqual((row['SENT'], row['S+0x8c'], row['S+0x9c'], row['S+0xc4']), (1, D.OP_CANCEL, 0x44500001, 0))
                self.assertEqual(row['P+364'], 0)
        self.assertEqual((refused['ended'], refused['S+0'], refused['S+0x38'], refused['S+0x48']), (0, 0, 1, 0))
        self.assertEqual((refused['SENT'], refused['S+0x8c'], refused['S+0xc4']), (1, D.OP_CANCEL, 0))

    def test_a_due_close_waits_silently_while_a_menu_or_dialog_is_over_the_map(self):
        nested = ' mov dword ptr [wm+0x173],offset other\n'
        answered = f' mov dword ptr [{S + 4:#x}],1\n'
        rows = self.run_cases([
            self.pump(common(now=1_000_200) + pending() + answered + nested),
            self.pump(common(now=1_000_000 + 6 * D.WAIT_MS) + pending() + answered + nested),
            self.pump(common(now=1_000_000 + D.WAIT_MS) + pending() + nested),
        ], {'pump': self.prev['pump']})
        for row in rows:
            self.assertEqual((row['ended'], row['S+0'], row['S+0xc0'], row['SENT']), (0, 1, 1, 0))
            self.assertEqual((row['P+364'], row['window+0x102'], row['S+0x30'], row['S+0x34']), (3, 1, 0, 0))

    def test_a_map_whose_window_manager_cannot_be_verified_is_never_closed(self):
        answered = f' mov dword ptr [{S + 4:#x}],1\n'
        # (an unreadable manager takes the same exit; the harness's readability fake answers 1, so it is not run here)
        odd, = self.run_cases([self.pump(common(now=1_000_200) + pending() + answered + ' mov dword ptr [wm],0\n')],
                              {'pump': self.prev['pump']})
        self.assertEqual((odd['ended'], odd['S+0'], odd['S+0xc8'], odd['S+0x48'], odd['S+0xc4']), (0, 0, 1, 0, 0))
        self.assertEqual((odd['SENT'], odd['S+0x8c'], odd['P+364'], odd['window+0x102']), (1, D.OP_CANCEL, 0, 0))

    def test_the_commit_waits_until_the_map_is_on_top_again_and_a_gone_map_is_still_cancelled(self):
        answered = f' mov dword ptr [{S + 4:#x}],1\n'
        back, gone = self.run_cases([
            self.pump(common(now=1_020_000) + pending() + answered + f' mov dword ptr [{S + 0xc0:#x}],50\n'),
            self.pump(common(now=1_020_000) + pending() + answered + ' mov dword ptr [wm+0x173],offset other\n'
                      + f' mov dword ptr [{WORLD:#x}],offset other\n'),
        ], {'pump': self.prev['pump']})
        self.assertEqual((back['ended'], back['S+0'], back['S+0x8c'], back['S+0xc0']), (0, 2, D.OP_COMMIT, 50))
        self.assertEqual((gone['ended'], gone['S+0'], gone['S+0x48'], gone['S+0x8c'], gone['S+0xc4']), (0, 0, 1, D.OP_CANCEL, 0))

    # ---------------------------------------------------------------- receive head
    def test_the_host_takes_only_its_pending_serials_answer(self):
        rows = self.run_cases([common(now=1_000_100) + pending() + packet(D.OP_ACK, 0x44500001),
                               common(now=1_000_100) + pending() + packet(D.OP_ACK, 0x44500002),
                               common(now=1_000_100) + packet(D.OP_ACK, 0x44500001),
                               common(now=1_000_100) + pending() + packet(D.OP_ACK, 0x44500001, nonce=(1, 2)),
                               common(now=1_000_100) + pending() + packet(D.OP_ACK, 3)],
                              {'prior': self.prev['receive']})
        taken, other, late, foreign, load = rows
        acks = self.run_cases([common(now=1_000_300) + pending() + committed(answered=0) + packet(D.OP_COMMIT_ACK, 0x44500001),
                               common(now=1_000_300) + pending() + committed(answered=0) + packet(D.OP_COMMIT_ACK, 0x44500002),
                               common(now=1_000_300) + pending() + packet(D.OP_COMMIT_ACK, 0x44500001)],
                              {'prior': self.prev['receive']})
        self.assertEqual([(r['S+0xf8'], r['S+0xac']) for r in acks], [(1, 0), (0, 1), (0, 1)])
        self.assertEqual((taken['exit'], taken['stack'], taken['S+4'], taken['S+0x44']), ('returned', 0, 1, 1))
        self.assertEqual((other['S+4'], other['S+0xac']), (0, 1))
        self.assertEqual((late['S+4'], late['S+0xac']), (0, 1))
        self.assertEqual((foreign['S+4'], foreign['S+0xb0']), (0, 1))
        self.assertEqual((load['exit'], load['stack'], load['S+4']), ('prior', 12, 0))     # a Load serial goes on to the seamless head

    def test_a_guest_on_the_map_answers_and_is_pending_bound_to_its_map_and_session(self):
        on_map, opening = self.run_cases([common(role=2) + packet(D.OP_DEPART, 0x44500007),
                                          common(role=2) + f' mov dword ptr [{J:#x}],1\n' + packet(D.OP_DEPART, 0x44500007)],
                                         {'prior': self.prev['receive']})
        self.assertEqual((on_map['exit'], on_map['stack']), ('returned', 0))
        self.assertEqual((on_map['S+0x50'], on_map['S+0x54'], on_map['S+0x74'], on_map['S+0x64']), (1, 0x44500007, 0, 1))
        self.assertEqual((on_map['SENT'], on_map['S+0x8c'], on_map['S+0x9c']), (1, D.OP_ACK, 0x44500007))
        self.assertEqual((on_map['S+0xd8'], on_map['S+0xe0']), (5, SEQUENCE))
        self.assertNotEqual(on_map['S+0xd4'], 0)
        self.assertNotEqual(on_map['S+0xdc'], 0)
        self.assertEqual((opening['S+0x50'], opening['S+0x74'], opening['SENT'], opening['S+0xe0']), (0, 1, 0, SEQUENCE))

    def test_only_a_commit_of_the_serial_on_the_same_map_and_session_commits_the_guest(self):
        base = common(role=2, now=1_000_500)
        pend = self.armed(state=1)
        unanswered = (f' mov dword ptr [{S + 0x74:#x}],1\n mov dword ptr [{S + 0x54:#x}],0x44500007\n'
                      f' mov dword ptr [{S + 0x58:#x}],1000000\n' + self.bound(map_too=False))
        cases = {
            'pending': (base + pend, 3), 'another serial': (base + pend, 1),
            'another generation': (base + pend + f' mov dword ptr [{P + 372:#x}],6\n', 1),
            'unanswered on the map': (base + unanswered, 3),
            'unanswered still opening': (base + unanswered + f' mov dword ptr [{J:#x}],1\n', 0),
            'unanswered from another session': (base + unanswered + f' mov dword ptr [{S + 0xe0:#x}],99\n', 0),
            'already committed': (base + self.armed(state=3, committed=1_000_100), 3),
            'due, settling': (base + self.armed(state=2, committed=1_000_100, due=1_000_400), 3),
            'disarmed after answering': (base + self.armed(state=0), 0),
            'disarmed, another generation': (base + self.armed(state=0) + f' mov dword ptr [{P + 372:#x}],6\n', 0),
            'already committed, another generation': (base + self.armed(state=3, committed=1_000_100)
                                                      + f' mov dword ptr [{P + 372:#x}],6\n', 3),
        }
        serial = {'another serial': 0x44500008}
        rows = self.run_cases([setup + packet(D.OP_COMMIT, serial.get(name, 0x44500007)) for name, (setup, _) in cases.items()],
                              {'prior': self.prev['receive']})
        for (name, (_, state)), row in zip(cases.items(), rows):
            with self.subTest(name):
                taken = name in ('pending', 'unanswered on the map', 'already committed', 'due, settling')
                self.assertEqual((row['exit'], row['stack'], row['S+0x50'], row['SENT']), ('returned', 0, state, int(taken)))
                self.assertEqual((row['S+0xd0'], row['S+0xe8']), (1, 0) if taken else (0, 1))
                if taken:
                    self.assertEqual((row['S+0xcc'], row['S+0x74'], row['S+0xd8']), (1_000_500, 0, 5))
                    self.assertEqual((row['S+0x8c'], row['S+0x9c']), (D.OP_COMMIT_ACK, 0x44500007))
        self.assertEqual(rows[-1]['S+0xcc'], 1_000_100)                               # another generation: not renewed

    def test_a_pending_guest_never_follows_and_a_committed_one_follows_from_the_commit(self):
        rows = self.run_cases([self.pump(common(role=2, now=1_000_000 + 10 * D.FOLLOW_MS) + self.armed(state=1)),
                               self.pump(common(role=2, now=1_008_000 + D.FOLLOW_MS - 1) + self.armed(state=3, committed=1_008_000)),
                               self.pump(common(role=2, now=1_008_000 + D.FOLLOW_MS) + self.armed(state=3, committed=1_008_000))],
                              {'pump': self.prev['pump'], 'loss': LOSS})
        pend, early, due = rows
        renewed, = self.run_cases([common(role=2, now=1_008_000 + D.FOLLOW_MS) + self.armed(state=3, committed=1_008_000)
                                   + packet(D.OP_COMMIT, 0x44500007) + self.pump('')], {'pump': self.prev['pump'], 'prior': self.prev['receive'], 'loss': LOSS})
        self.assertEqual((renewed['S+0x50'], renewed['S+0xcc'], renewed['S+0x68']), (3, 1_008_000 + D.FOLLOW_MS, 0))
        self.assertEqual((pend['exit'], pend['S+0x50'], pend['S+0x68']), ('pump', 1, 0))
        self.assertEqual((early['exit'], early['S+0x50']), ('pump', 3))
        self.assertEqual((due['exit'], due['S+0x50']), ('pump', 2))

    def test_a_change_of_session_world_or_generation_disarms_the_guest(self):
        changes = {'world': f' mov dword ptr [{WORLD:#x}],offset other\n', 'generation': f' mov dword ptr [{P + 372:#x}],6\n',
                   'client': f' mov dword ptr [{S + 0xdc:#x}],0x1234\n', 'session word': f' mov dword ptr [{J + 16:#x}],8\n'}
        late = 1_000_000 + D.FOLLOW_MS + D.SETTLE_MS
        cases = [(name, state) for name in changes for state in (1, 3, 2)]
        rows = self.run_cases([self.pump(common(role=2, now=late) + self.armed(state=state, due=1_000_000 + D.FOLLOW_MS) + changes[name])
                               for name, state in cases], {'pump': self.prev['pump'], 'loss': LOSS})
        for (name, state), row in zip(cases, rows):
            with self.subTest(name, state=state):
                self.assertEqual((row['exit'], row['S+0x50'], row['S+0xe4'], row['S+0x68']), ('pump', 0, 1, 0))

    def test_cancel_of_that_serial_disarms_the_guest(self):
        armed = (f' mov dword ptr [{S + 0x50:#x}],1\n mov dword ptr [{S + 0x54:#x}],0x44500007\n')
        same, other = self.run_cases([common(role=2) + armed + packet(D.OP_CANCEL, 0x44500007),
                                      common(role=2) + armed + packet(D.OP_CANCEL, 0x44500008)], {'prior': self.prev['receive']})
        self.assertEqual((same['S+0x50'], same['S+0x54']), (0, 0))
        self.assertEqual((other['S+0x50'], other['S+0x54']), (1, 0x44500007))
        # an unanswered serial (never bound) that was cancelled: a COMMIT of it arriving later is not taken
        unanswered = (f' mov dword ptr [{S + 0x74:#x}],1\n mov dword ptr [{S + 0x54:#x}],0x44500007\n'
                      f' mov dword ptr [{S + 0x58:#x}],1000000\n' + self.bound(map_too=False))
        late, = self.run_cases([common(role=2) + unanswered + packet(D.OP_CANCEL, 0x44500007) + packet(D.OP_COMMIT, 0x44500007)],
                               {'prior': self.prev['receive']})
        self.assertEqual((late['S+0x50'], late['SENT'], late['S+0xe8']), (0, 0, 1))

    # ---------------------------------------------------------------- Guest pump step
    def bound(self, map_too=True):
        """The session (and the map) the Guest recorded: the ones common() sets up."""
        return (f' mov dword ptr [{S + 0xdc:#x}],offset client\n mov dword ptr [{S + 0xe0:#x}],{SEQUENCE}\n'
                + (f' mov dword ptr [{S + 0xd4:#x}],offset world\n mov dword ptr [{S + 0xd8:#x}],5\n' if map_too else ''))

    def armed(self, received=1_000_000, state=3, due=0, committed=None):
        """A Guest that answered the DEPART received at RECEIVED: pending (1), committed at COMMITTED (3) or due (2)."""
        return (f' mov dword ptr [{S + 0x50:#x}],{state}\n mov dword ptr [{S + 0x54:#x}],0x44500007\n'
                f' mov dword ptr [{S + 0x58:#x}],{received}\n mov dword ptr [{S + 0x5c:#x}],{due}\n'
                f' mov dword ptr [{S + 0xcc:#x}],{received if committed is None else committed}\n' + self.bound())

    def test_an_unanswered_departure_is_answered_once_the_map_is_open(self):
        unanswered = (f' mov dword ptr [{S + 0x74:#x}],1\n mov dword ptr [{S + 0x54:#x}],0x44500007\n mov dword ptr [{S + 0x58:#x}],1000000\n'
                      + self.bound(map_too=False))      # receive records the session
        ready, late, moved = self.run_cases([self.pump(common(role=2, now=1_005_000) + unanswered),
                                             self.pump(common(role=2, now=1_000_000 + D.WAIT_MS) + unanswered),
                                             self.pump(common(role=2, now=1_005_000) + unanswered + f' mov dword ptr [{J + 16:#x}],8\n')],
                                            {'pump': self.prev['pump']})
        self.assertEqual((ready['S+0x50'], ready['S+0x74'], ready['SENT'], ready['S+0x8c'], ready['S+0xd8']), (1, 0, 1, D.OP_ACK, 5))
        self.assertEqual((late['S+0x50'], late['S+0x74'], late['SENT'], late['S+0xbc']), (0, 0, 0, 1))
        self.assertEqual((moved['S+0x50'], moved['S+0x74'], moved['SENT'], moved['S+0xe4']), (0, 0, 0, 1))

    def test_the_armed_guest_follows_after_the_bound_and_one_settle(self):
        rows = self.run_cases([
            self.pump(common(role=2, now=1_000_000 + D.FOLLOW_MS - 1) + self.armed()),
            self.pump(common(role=2, now=1_000_000 + D.FOLLOW_MS) + self.armed()),
            self.pump(common(role=2, now=1_000_000 + D.FOLLOW_MS + D.SETTLE_MS - 1) + self.armed(state=2, due=1_000_000 + D.FOLLOW_MS)),
            self.pump(common(role=2, now=1_000_000 + D.FOLLOW_MS + D.SETTLE_MS) + self.armed(state=2, due=1_000_000 + D.FOLLOW_MS)),
        ], {'pump': self.prev['pump'], 'loss': LOSS})
        waiting, due, settling, follow = rows
        self.assertEqual((waiting['exit'], waiting['S+0x50']), ('pump', 3))
        self.assertEqual((due['exit'], due['S+0x50']), ('pump', 2))
        self.assertEqual((settling['exit'], settling['S+0x50']), ('pump', 2))
        self.assertEqual(follow['exit'], 'loss')                             # Client slot 3, thiscall on the session's Client
        self.assertEqual((follow['S+0x50'], follow['S+0x68']), (0, 1))
        self.assertNotEqual(follow['regs+4'], 0)

    def test_the_real_loss_disarms_and_no_follow_runs_on_a_failed_gate(self):
        late = 1_000_000 + D.FOLLOW_MS + D.SETTLE_MS
        due = self.armed(state=2, due=1_000_000 + D.FOLLOW_MS)
        gates = {'quit latch': (f' mov dword ptr [{P + 188:#x}],1\n', 2), 'armed load': (f' mov dword ptr [{P + 4:#x}],1\n', 2),
                 'released client': (f' mov dword ptr [{F + 16:#x}],offset other\n', 3),
                 'detached provider': (' mov dword ptr [client+4],0\n', 3), 'departure record': (f' mov dword ptr [{B:#x}],2\n', 4),
                 'presenter': (f' mov dword ptr [{A + 4:#x}],37\n', 4), 'world': (f' mov dword ptr [{J + 140:#x}],offset other\n', 5),
                 'closed session': (' mov dword ptr [provider+0x1c],0\n', 6),
                 'answered load': (f' mov dword ptr [{P + 4:#x}],5\n', 2)}
        rows = self.run_cases([self.pump(common(role=2, now=late) + due + f' mov dword ptr [{J:#x}],3\n')]
                              + [self.pump(common(role=2, now=late) + due + c) for c, _ in gates.values()],
                              {'pump': self.prev['pump'], 'loss': LOSS})
        lost, *failed = rows
        self.assertEqual((lost['exit'], lost['S+0x50'], lost['S+0x7c'], lost['S+0x68']), ('pump', 0, 1, 0))
        for (name, (_, reason)), row in zip(gates.items(), failed):
            with self.subTest(name):
                self.assertEqual((row['exit'], row['S+0x50'], row['S+0x68'], row['S+0x6c'], row['S+0x70']), ('pump', 0, 0, 1, reason))

    DUE = 1_000_000 + D.FOLLOW_MS
    BEHIND_A_WINDOW = ' mov dword ptr [wm+0x173],offset other\n'

    def test_a_guest_behind_its_own_window_keeps_its_due_follow_and_follows_once_back_on_the_map(self):
        """Neon final review (gs_due): the 13.3 s follow found the Guest's menu or character screen on top of the map (group 7),
        disarmed, and the Guest waited 75-82 s for DirectPlay.  It now waits for the map to be on top again, for RETRY_MS."""
        due = self.armed(state=2, due=self.DUE)
        rows = self.run_cases([
            self.pump(common(role=2, now=self.DUE + D.SETTLE_MS) + due + self.BEHIND_A_WINDOW),
            self.pump(common(role=2, now=self.DUE + D.SETTLE_MS - 1) + due + self.BEHIND_A_WINDOW),
            self.pump(common(role=2, now=self.DUE + D.RETRY_MS - 1) + due + self.BEHIND_A_WINDOW),
            self.pump(common(role=2, now=self.DUE + D.RETRY_MS) + due + self.BEHIND_A_WINDOW),
            self.pump(common(role=2, now=self.DUE + 20_000) + due),
            self.pump(common(role=2, now=self.DUE + D.RETRY_MS - 1) + due),
        ], {'pump': self.prev['pump'], 'loss': LOSS})
        waiting, settling, late, over, back, back_late = rows
        for row in (waiting, late):
            self.assertEqual((row['exit'], row['S+0x50'], row['S+0x6c'], row['S+0x68'], row['S+0x70']), ('pump', 2, 0, 0, 7))
        self.assertEqual((waiting['G+0xc'], late['G+0xc'], settling['G+0xc'], settling['S+0x50']), (1, 1, 0, 2))
        # the bound comes before the readiness check (Sol rc1 finding 4): follow_ready is not asked, S+0x70 keeps its last word
        self.assertEqual((over['exit'], over['S+0x50'], over['S+0x6c'], over['S+0x68'], over['S+0x70'], over['G+0xc']), ('pump', 0, 1, 0, 0, 0))
        for row in (back, back_late):
            self.assertEqual((row['exit'], row['S+0x50'], row['S+0x68'], row['S+0x6c'], row['G+0xc']), ('loss', 0, 1, 0, 0))

    def test_the_bound_is_strict_no_follow_is_dispatched_at_or_after_it_even_with_the_map_on_top(self):
        """Sol rc1 finding 4: gs_due_retry dispatched the synthetic loss on success before looking at its deadline (QEMU: at
        RETRY_MS and RETRY_MS + 1 an eligible map still followed; an ineligible one disarmed at the same instants)."""
        due = self.armed(state=2, due=self.DUE)
        instants = (D.RETRY_MS - 1, D.RETRY_MS, D.RETRY_MS + 1, D.RETRY_MS + 20_000)
        rows = self.run_cases([self.pump(common(role=2, now=self.DUE + dt) + due) for dt in instants]
                              + [self.pump(common(role=2, now=self.DUE + dt) + due + self.BEHIND_A_WINDOW) for dt in instants],
                              {'pump': self.prev['pump'], 'loss': LOSS})
        on_top, behind = rows[:4], rows[4:]
        self.assertEqual((on_top[0]['exit'], on_top[0]['S+0x68'], on_top[0]['S+0x6c']), ('loss', 1, 0))      # the last instant before
        for dt, row in zip(instants[1:], on_top[1:]):
            self.assertEqual((row['exit'], row['S+0x50'], row['S+0x68'], row['S+0x6c']), ('pump', 0, 0, 1), dt)
        self.assertEqual((behind[0]['exit'], behind[0]['S+0x50'], behind[0]['S+0x6c']), ('pump', 2, 0))
        for dt, row in zip(instants[1:], behind[1:]):
            self.assertEqual((row['exit'], row['S+0x50'], row['S+0x68'], row['S+0x6c']), ('pump', 0, 0, 1), dt)

    def test_reproduce_rc1_followed_at_the_bound_and_waited_for_a_foreign_manager(self):
        """The two defects of Sol's rc1 finding 4 on the rc1 image (``A5_RC1_IMAGE``, ``5e299c52``; skipped without it)."""
        rc1 = os.environ.get('A5_RC1_IMAGE')
        if not rc1 or not os.path.isfile(rc1):
            self.skipTest('A5_RC1_IMAGE (the rc1 BOS.exe, 5e299c52) not given')
        image = Path(rc1).read_bytes()
        due = self.armed(state=2, due=self.DUE)
        cases = [self.pump(common(role=2, now=self.DUE + D.RETRY_MS + dt) + due) for dt in (0, 1)]
        cases.append(self.pump(common(role=2, now=self.DUE + D.SETTLE_MS) + due + ' mov dword ptr [wm],0x1234\n'))
        cases.append(self.pump(common(role=2, now=self.DUE + D.SETTLE_MS) + due + f' mov dword ptr [{A + 12:#x}],0\n'))
        rows = [dict(values(row), exit=row['exit']) for row in
                imgemu.run(image, cases, {'pump': self.prev['pump'], 'loss': LOSS}, RECORD, data=DATA, helpers=HELPERS, patches=FAKES)]
        self.assertEqual([row['exit'] for row in rows[:2]], ['loss', 'loss'])                    # followed at RETRY_MS and after it
        for row in rows[2:]:
            self.assertEqual((row['exit'], row['S+0x50'], row['S+0x6c'], row['G+0xc']), ('pump', 2, 0, 1))   # retried, not disarmed

    GROUP7 = {'missing map pointer': f' mov dword ptr [{A + 12:#x}],0\n', 'foreign manager': ' mov dword ptr [wm],0x1234\n',
              'manager with no modal': ' mov dword ptr [wm+0x173],0\n'}

    def test_only_a_verified_manager_with_another_modal_on_top_is_waited_for_the_other_group_7_failures_disarm_at_once(self):
        """Sol rc1 finding 4: group 7 also fails on a missing map pointer and on an unreadable or foreign window manager, which
        got the same retry as an ordinary overlay."""
        due = self.armed(state=2, due=self.DUE)
        now = self.DUE + D.SETTLE_MS
        # the harness's readability answer is a patch: 0 for the manager's span (EDX = 0x177) once [UNREADABLE] is set
        unreadable = (b'\x81\xfa\x77\x01\x00\x00\x75\x0e\xa1' + struct.pack('<I', UNREADABLE) + b'\x85\xc0\x0f\x94\xc0\x0f\xb6\xc0\xc3'
                      + b'\xb8\x01\x00\x00\x00\xc3')
        cases = {name: common(role=2, now=now) + due + f' mov dword ptr [{UNREADABLE:#x}],1\n' * (name == 'unreadable manager') + extra
                 for name, extra in {**self.GROUP7, 'unreadable manager': ''}.items()}
        rows = [dict(values(row), exit=row['exit']) for row in
                imgemu.run(self.image, [self.pump(c) for c in cases.values()], {'pump': self.prev['pump'], 'loss': LOSS}, RECORD,
                           data=DATA, helpers=HELPERS, patches=((D.READABLE, unreadable), FAKES[1]))]
        for name, row in zip(cases, rows):
            with self.subTest(name):
                self.assertEqual((row['exit'], row['S+0x50'], row['S+0x6c'], row['S+0x68'], row['S+0x70'], row['G+0xc']), ('pump', 0, 1, 0, 7, 0))
        # the same harness with the manager readable and a real window on top waits, as before
        waiting, = [dict(values(row)) for row in
                    imgemu.run(self.image, [self.pump(common(role=2, now=now) + due + self.BEHIND_A_WINDOW)], {'pump': self.prev['pump']}, RECORD,
                               data=DATA, helpers=HELPERS, patches=((D.READABLE, unreadable), FAKES[1]))]
        self.assertEqual((waiting['S+0x50'], waiting['S+0x6c'], waiting['G+0xc']), (2, 0, 1))

    def test_only_a_window_on_top_is_waited_for_every_other_failed_gate_still_disarms_at_once(self):
        due = self.armed(state=2, due=self.DUE)
        now = self.DUE + D.SETTLE_MS
        gates = {'quit latch': f' mov dword ptr [{P + 188:#x}],1\n', 'detached provider': ' mov dword ptr [client+4],0\n',
                 'world': f' mov dword ptr [{J + 140:#x}],offset other\n', 'closed session': ' mov dword ptr [provider+0x1c],0\n',
                 'presenter': f' mov dword ptr [{A + 4:#x}],37\n'}
        rows = self.run_cases([self.pump(common(role=2, now=now) + due + g) for g in gates.values()],
                              {'pump': self.prev['pump'], 'loss': LOSS})
        for (name, _), row in zip(gates.items(), rows):
            with self.subTest(name):
                self.assertEqual((row['exit'], row['S+0x50'], row['S+0x6c'], row['G+0xc']), ('pump', 0, 1, 0))

    def test_a_renewed_commit_ends_the_wait_and_a_real_loss_disarms_it(self):
        due = self.armed(state=2, due=self.DUE)
        now = self.DUE + 5_000
        rows = self.run_cases([self.pump(common(role=2, now=now) + due + self.BEHIND_A_WINDOW + f' mov dword ptr [{J:#x}],3\n'),
                               self.pump(common(role=2, now=now) + due + self.BEHIND_A_WINDOW + f' mov dword ptr [{J:#x}],13\n')],
                              {'pump': self.prev['pump'], 'loss': LOSS})
        for row in rows:
            self.assertEqual((row['exit'], row['S+0x50'], row['S+0x7c'], row['S+0x68'], row['G+0xc']), ('pump', 0, 1, 0, 0))

    def test_a_load_handshake_blocks_the_follow_and_a_stale_follow_state_is_cleared_for_it(self):
        """Neon final review (follow_ready): P+4 = 1 (armed) and 5 (answered) belong to a Load; 2 (following) with J = 2 is the
        leftover of an abandoned follow, which would turn this ordinary follow's delivery into a Load's (CANCELED4)."""
        due, now = self.armed(state=2, due=self.DUE), self.DUE + D.SETTLE_MS
        rows = self.run_cases([self.pump(common(role=2, now=now) + due + f' mov dword ptr [{P + 4:#x}],{g}\n') for g in (0, 1, 2, 3, 5, 13)],
                              {'pump': self.prev['pump'], 'loss': LOSS})
        by = dict(zip((0, 1, 2, 3, 5, 13), rows))
        for g in (1, 5):
            self.assertEqual((by[g]['exit'], by[g]['S+0x68'], by[g]['S+0x6c'], by[g]['S+0x70']), ('pump', 0, 1, 2), g)
        for g in (0, 3, 13):
            self.assertEqual((by[g]['exit'], by[g]['S+0x68'], by[g]['P+476']), ('loss', 1, 0), g)
        self.assertEqual((by[2]['exit'], by[2]['S+0x68'], by[2]['P+476']), ('loss', 1, 1))

    def test_the_labels_other_layers_pin_stay_where_they_were(self):
        """The gs_due, follow_ready and banner_kind edits are same-size: the page's earlier labels keep their offsets (the
        cp3j values), and the new routines are appended after the strings."""
        raw = before(LAYER)
        address = hotfix.next_page_address(raw)
        labels = D.build(raw, address)[1]
        expected = {'gs_due': 0x730, 'gs_disarm': 0x76f, 'follow_ready': 0x791, 'fr_no': 0x957, 'banner_kind': 0xc00,
                    'bk_repaint': 0xc31, 'bk_kept': 0xc36, 'repaint': 0xc38, 'banner_text': 0xd32, 's_no_answer': 0xe20}
        self.assertEqual({k: labels[k] - address for k in expected}, expected)
        self.assertGreater(min(labels[k] for k in ('gs_due_retry', 'p4_load_busy')) - address, 0xe20)

    # ---------------------------------------------------------------- one owner of the exit
    def test_a_world_map_load_is_refused_while_a_departure_is_pending(self):
        menu_refused, key_refused, menu_free, key_free = self.run_cases([
            common() + pending() + f' push 0x99\n mov eax,0x1234\n jmp {D.MAP_LOAD_SITE:#x}',
            common() + pending() + f' push 0x99\n push 0x10\n jmp {D.MAP_KEY_SITE:#x}',
            common() + f' push 0x99\n mov eax,0x1234\n jmp {D.MAP_LOAD_SITE:#x}',
            common() + f' push 0x99\n push 0x10\n jmp {D.MAP_KEY_SITE:#x}',
        ], {'refused': D.MAP_LOAD_REFUSED, 'key_resume': D.MAP_KEY_RESUME,
            'map_load': self.prev['map_load_gate'], 'map_key': self.prev['map_key_gate']})
        self.assertEqual((menu_refused['exit'], menu_refused['stack'], menu_refused['regs+0']), ('refused', 4, 0x1234))
        self.assertEqual((key_refused['exit'], key_refused['stack']), ('key_resume', 4))
        for row in (menu_refused, key_refused):
            self.assertEqual(row['P+180'], D.BANNER_MAP_BUSY)
        self.assertEqual((menu_refused['S+0xb4'], key_refused['S+0xb4']), (1, 1))
        self.assertEqual((menu_free['exit'], menu_free['stack'], menu_free['regs+0']), ('map_load', 4, 0x1234))
        self.assertEqual((key_free['exit'], key_free['stack']), ('map_key', 8))
        self.assertEqual(menu_free['P+180'], 0)

    # ---------------------------------------------------------------- banner
    def test_the_banner_shows_only_a_slow_departure(self):
        kind = f' call {hotfix.jump_target(self.image, D.KIND_SITE):#x}\n mov [regs],eax\n'
        rows = self.run_cases([common(now=1_000_000 + D.BANNER_MS - 1) + pending() + kind,
                               common(now=1_000_000 + D.BANNER_MS) + pending() + kind,
                               common(role=2, now=1_000_000 + D.GUEST_BANNER_MS) + self.armed() + kind,
                               common(role=2, now=1_000_000 + D.GUEST_BANNER_MS - 1) + self.armed() + kind,
                               common(now=1_000_000 + D.BANNER_MS)  + kind,
                               common(role=2, now=1_000_000 + D.GUEST_BANNER_MS) + self.armed(state=1) + kind,
                               common(role=2, now=1_000_000 + D.GUEST_BANNER_MS) + self.armed(state=2) + kind], {})
        # committed (the default state 3) is still "about to travel": the Host has not left yet (Sol review of cp3g, finding 2)
        self.assertEqual([row['regs+0'] for row in rows],
                         [0, D.KIND_HOST, D.KIND_GUEST_PENDING, 0, 0, D.KIND_GUEST_PENDING, D.KIND_GUEST])

    def test_the_host_is_asked_to_close_its_menu_once_only_the_menu_holds_the_departure(self):
        kind = f' call {hotfix.jump_target(self.image, D.KIND_SITE):#x}\n mov [regs],eax\n'
        nested, answered = ' mov dword ptr [wm+0x173],offset other\n', f' mov dword ptr [{S + 4:#x}],1\n'
        rows = self.run_cases([common(now=1_002_000) + pending() + answered + nested + kind,
                               common(now=1_002_000) + pending() + answered + kind,
                               common(now=1_002_000) + pending() + nested + kind,
                               common(now=1_000_000 + D.WAIT_MS) + pending() + nested + kind,
                               common(now=1_000_000 + D.BANNER_MS - 1) + pending() + answered + nested + kind], {})
        self.assertEqual([row['regs+0'] for row in rows], [D.KIND_HOST_MENU, D.KIND_HOST, D.KIND_HOST, D.KIND_HOST_NO_ANSWER, 0])

    def test_the_armed_guests_notice_comes_before_the_earlier_kinds_and_the_hosts_after_them(self):
        kind = f' call {hotfix.jump_target(self.image, D.KIND_SITE):#x}\n mov [regs],eax\n'
        earlier = ' mov dword ptr [prev_kind],1\n'
        # every earlier kind answers 3 (the faked chain head): the armed Guest still shows 41, the Host's waiting kind gives way
        fake = [(self.prev['banner_kind'], b'\xb8\x03\x00\x00\x00\xc3')]
        rows = [dict(values(r)) for r in imgemu.run(self.image, [
            common(role=2, now=1_000_000 + D.GUEST_BANNER_MS) + self.armed(state=2) + earlier + kind,
            common(now=1_000_000 + D.BANNER_MS) + pending() + earlier + kind,
            common(role=2, now=1_000_000 + D.GUEST_BANNER_MS - 1) + self.armed() + kind], {}, RECORD, data=DATA, helpers=HELPERS,
            patches=FAKES + tuple(fake))]
        self.assertEqual([row['regs+0'] for row in rows], [D.KIND_GUEST, 3, 3])

    def test_every_change_between_two_shown_kinds_repaints_the_screen_once(self):
        kind = f' call {hotfix.jump_target(self.image, D.KIND_SITE):#x}\n mov [regs],eax\n'
        last = lambda k: f' mov dword ptr [{S + 0xec:#x}],{k}\n'
        nested = ' mov dword ptr [wm+0x173],offset other\n'
        cases = {'40 to 44': (common(now=1_000_000 + D.WAIT_MS) + pending() + nested + last(40), D.KIND_HOST_NO_ANSWER, 1),
                 'none to 40': (common(now=1_002_000) + pending() + last(0), D.KIND_HOST, 0),
                 '40 again': (common(now=1_002_000) + pending() + last(40), D.KIND_HOST, 0),
                 '40 to none': (common(now=1_002_000) + last(40), 0, 0),
                 'earlier 2 to 43': (common(role=2, now=1_000_000 + D.GUEST_BANNER_MS) + self.armed(state=1) + last(2), D.KIND_GUEST_PENDING, 1),
                 '43 to 41': (common(role=2, now=1_000_000 + D.GUEST_BANNER_MS) + self.armed(state=2) + last(43), D.KIND_GUEST, 1),
                 '43 committed': (common(role=2, now=1_000_000 + D.GUEST_BANNER_MS) + self.armed(state=3) + last(43), D.KIND_GUEST_PENDING, 0)}
        rows = self.run_cases([setup + kind for setup, _, _ in cases.values()], {})
        for (name, (_, shown, repaints)), row in zip(cases.items(), rows):
            with self.subTest(name):
                self.assertEqual((row['regs+0'], row['S+0xec'], row['invalidated'], row['S+0xf0']), (shown, shown, repaints, repaints))
        fake = [(self.prev['banner_kind'], b'\xb8\x03\x00\x00\x00\xc3')]
        # Neon final review (M5): two earlier kinds repaint too (a refusal reason 14, a curtain kind 1, ...), once, on every change between
        # two shown kinds: the strip repaints only as wide as the new text, so the longer old text's tail stayed on screen
        grid = [(14, 1), (1, 14), (2, 3), (19, 9), (40, 14), (3, 3), (0, 3), (3, 0)]
        rows = []
        for before_kind, now_kind in grid:
            earlier = [(self.prev['banner_kind'], b'\xb8' + struct.pack('<I', now_kind) + b'\xc3')]
            rows += [dict(values(r)) for r in imgemu.run(self.image, [common(now=1_002_000) + last(before_kind) + kind], {}, RECORD,
                                                         data=DATA, helpers=HELPERS, patches=FAKES + tuple(earlier))]
        for (before_kind, now_kind), row in zip(grid, rows):
            changed = before_kind != now_kind and before_kind != 0 and now_kind != 0
            self.assertEqual((row['regs+0'], row['S+0xec'], row['invalidated']), (now_kind, now_kind, int(changed)), (before_kind, now_kind))


if __name__ == '__main__':
    unittest.main()
