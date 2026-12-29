"""Alpha 5 Checkpoint 3 PO-06: the Host's refused destination names its reason and the Guest's banner repeats it (``campaign_refusal_reasons``).

The composed product image runs under qemu-i386 (the whole-image harness): the layer's ``choose`` (the displaced text selection), ``host_stamp``
(the chained map-update stamp, over the REAL bolt and prompt routines), ``guest_kind`` and ``guest_text`` (chained over RN's banner chain with the
stock evaluator replaced by a stub, as RN's tests do).  The accepted pages it extends are proved by content, a second application is refused,
and only the five sites, the new page and the tail size fields change.  A missing toolchain or fixture fails the test (never skipped).
"""
import struct
import unittest
from pathlib import Path

from tests.layer_base import before, imgemu, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_alpha5_state as alpha5
from tools import campaign_guest_encounter_bolt as bolt
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_map_prompt as prompt
from tools import campaign_refusal_notice as notice
from tools import campaign_refusal_reasons as P
from tools.campaign_session_lifecycle import offset

LAYER = 'campaign_refusal_reasons'
R = P.R
COOP, J, TICK, W = P.COOP, P.J, P.TICK, P.W
FLAG_WORD, FLAG_TICK = prompt.FLAG_WORD, prompt.FLAG_TICK
HOST, GUEST = 1, 2
PREV_KIND, PREV_TEXT = alpha5.BLOCK + 0x3c4, alpha5.BLOCK + 0x3c8          # test words in the spare sub-block (as RN's tests)
GENERIC_TEXT = P.GENERIC
SPECIAL = P.SPECIAL

PATHS = {
    'z18': 'campaigns/missions/special/MissionZ18.mis',
    'z22': 'campaigns/missions/special/MissionZ22.mis',
    'z13': 'campaigns/missions/special/MissionZ13.mis',
    'z22_cache': 'user/$$current$$/MissionZ22.sav',
    'eps': 'campaigns/missions/core/bunker05.mis',
    'eps_upper': 'CAMPAIGNS/MISSIONS/CORE/BUNKER05.MIS',
    'eps_long': 'campaigns/missions/core/bunker05.mis2',
    'eps_other': 'campaigns/missions/core/bunker04.mis',
    'story': 'campaigns/missions/core/mission07.mis',
    'tspecial': 'campaigns/missions/special/MissionT03.mis',
    'short': 'a',
    'bunker': 'campaigns/missions/core/bunker01.mis',
}


def blobs():
    out = ''
    for name, text in PATHS.items():
        data = (text + '\0').encode('utf-16-le')
        out += f' .long {len(text)}\np_{name}: .byte ' + ','.join(map(str, data)) + f'\nptr_{name}: .long p_{name}\n .zero 16\n'
    # a path whose terminator is missing: the length word says 12 but the 13th character is not a zero
    out += ' .long 12\np_bad: .byte ' + ','.join(map(str, ('abcdefghijkl' + 'm').encode('utf-16-le'))) + '\nptr_bad: .long p_bad\n .zero 16\n'
    return out


DATA = f'''
now: .long 1000
result: .long 0
flagsout: .long 0
frame: .zero 0x80
null_ptr: .long 0
fake_win: .zero 0x400
{blobs()}
'''
HELPERS = '''
tick_stub:
 mov eax,[now]
 ret
good_read:
 xor eax,eax
 ret 8
bad_read:
 mov eax,1
 ret 8
'''
STATE = [f' mov eax,[{R + 4 * i:#x}]' for i in range(7)]
REGISTERS = [' mov eax,ebx', ' mov eax,ecx', ' mov eax,edx', ' mov eax,esi', ' mov eax,edi', ' mov eax,ebp']
READ_SLOT = 0x7fc13c                                          # kernel32!IsBadReadPtr's import slot


def setup(role=HOST, now=1000, readable=True):
    return (f' mov dword ptr [{COOP:#x}],1\n mov dword ptr [{J + 4:#x}],{role}\n mov dword ptr [{TICK:#x}],offset tick_stub\n mov dword ptr [now],{now}\n'
            f' mov dword ptr [{READ_SLOT:#x}],offset {"good_read" if readable else "bad_read"}\n'
            + ''.join(f' mov dword ptr [{R + 4 * i:#x}],0\n' for i in range(8)))


class Composition(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = before(LAYER)
        cls.image = through(LAYER)

    def test_one_page_after_its_predecessors_and_a_second_application_is_refused(self):
        self.assertEqual(len(self.image), len(self.base) + hotfix.PAGE)
        P.verify(self.base)
        with self.assertRaises(ValueError):
            P.verify(self.image)
        with self.assertRaises(ValueError):
            P._append(self.image)

    def test_only_the_five_sites_the_page_and_the_tail_change(self):
        machine, patches = P.plan(self.base)
        self.assertEqual([(site, len(new)) for site, new in patches],
                         [(P.TEXT_SITE_CALL, 5), (P.SEND_SITE + 1, 4), (P.VALIDATE_IMMEDIATE, 1), (P.KIND_SITE, 5), (P.TEXT_SITE, 5)])
        changed = {i for i in range(len(self.base)) if self.base[i] != self.image[i]}
        allowed = set()
        for site, new in patches:
            at = offset(self.image, site, len(new))
            self.assertEqual(self.image[at:at + len(new)], new)
            allowed |= set(range(at, at + len(new)))
        headers = min(raw_at for _, _, raw_at, raw_size in imgemu.sections(self.base) if raw_size)
        outside = [i for i in changed - allowed]
        self.assertLess(len(outside), 64)
        self.assertTrue(all(i < headers for i in outside), [hex(i) for i in outside[:8]])

    def test_each_accepted_byte_the_layer_relies_on_is_checked(self):
        spans = [(P.TEXT_SITE_CALL, 5), *((a, len(b)) for a, b in P.TEXT_CONTEXT.items()), (P.VALIDATE_IMMEDIATE - 3, 6), (P.SEND_SITE, 10)]
        for address, size in spans:
            for k in (0, size - 1):
                damaged = bytearray(self.base)
                damaged[offset(damaged, address + k, 1)] ^= 0x55
                with self.assertRaises(ValueError, msg=hex(address + k)):
                    P.verify(bytes(damaged))

    def test_the_state_words_are_free_before_it_and_named_in_the_state_module(self):
        self.assertEqual(R, alpha5.BLOCK + 0x420)
        self.assertGreaterEqual(alpha5.SIZE, 0x440)
        alpha5.verify_free(self.base, R, P.R_BYTES)

    def test_the_hook_spans_are_registered_in_order(self):
        spans = product.hook_spans()
        later = product.LAYERS[product.LAYERS.index(P) + 1:]
        tail = sum((layer.HOOK_SPANS for layer in later), ())
        self.assertEqual(spans[len(spans) - len(tail) - len(P.HOOK_SPANS):len(spans) - len(tail)], P.HOOK_SPANS)

    def test_the_launcher_reads_no_assembler(self):
        header = Path(P.__file__).read_text().split('\ndef build', 1)[0]
        self.assertNotIn('import assemble', header)
        self.assertNotIn('campaign_freeport_debrief_patch', header)

    def test_the_sites_call_and_jump_to_the_new_page(self):
        machine, labels = P.build(self.base, hotfix.next_page_address(self.base))
        for (site, new), name in zip(P.plan(self.base)[1], ('choose', 'host_stamp', None, 'guest_kind', 'guest_text')):
            if name:
                target = site + 5 + int.from_bytes(new[-4:], 'little', signed=True) if name != 'host_stamp' else site - 1 + 5 + int.from_bytes(new, 'little', signed=True)
                self.assertEqual(target, labels[name])
        self.assertLess(len(machine.rstrip(b'\0')), 0x800)

    def test_the_banner_kinds_are_free(self):
        used = set(notice.TEXT) | set(range(1, 9))                    # RN's 9-13, the Guest status kinds 1-3 and the seamless Load's 4-8
        self.assertTrue(used.isdisjoint(P.KINDS.values()))

    def test_the_texts_are_short_and_the_generic_text_is_the_accepted_one(self):
        for text in P.TEXTS.values():
            self.assertLess(len(text), 56)
        for text in P.BANNER.values():
            self.assertLess(len(text), 56)
        at = offset(self.base, P.GENERIC, 68)
        self.assertEqual(self.base[at:at + 66], b'This destination is unavailable for the current co-op transition.\0')


class Behaviour(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = before(LAYER)
        cls.image = through(LAYER)
        cls.labels = P.build(cls.base, hotfix.next_page_address(cls.base))[1]
        cls.chain = hotfix.jump_target(cls.base, P.SEND_SITE)               # the bolt's host_word ...
        cls.modal = hotfix.jump_target(cls.base, cls.chain)                 # ... which first calls layer 12's routine
        cls.patches = [(notice.KIND_STOCK, b'\xa1' + struct.pack('<I', PREV_KIND) + b'\xc3'), (notice.TEXT_STOCK, b'\xa1' + struct.pack('<I', PREV_TEXT) + b'\xc3'),
                       (cls.modal, b'\xc3')]

    def run_cases(self, cases, record=()):
        return imgemu.run(self.image, cases, {}, list(record), data=DATA, helpers=HELPERS, patches=self.patches)

    def text(self, address):
        at = offset(self.image, address, 80)
        return self.image[at:at + 80].split(b'\0')[0].decode()

    # ---------------------------------------------------------------- the Host's text
    def choose_case(self, ptr, mode=1, readable=True, role=HOST, now=1000):
        pointer = f'offset {ptr}' if ptr else '0'
        return (setup(role, now, readable) + f' mov ebp,offset frame\n mov dword ptr [ebp+0x28],{pointer}\n mov dword ptr [ebp+0x2c],{mode}\n'
                ' mov ebx,0x11\n mov ecx,0x22\n mov edx,0x33\n mov esi,0x44\n mov edi,0x55\n mov eax,0x99\n stc\n'
                f' call {self.labels["choose"]:#x}\n mov [result],eax\n pushfd\n pop dword ptr [flagsout]\n jmp {{back}}\n')

    def choose(self, cases):
        return self.run_cases(cases, record=[' mov eax,[result]', ' mov eax,[flagsout]\n and eax,1'] + STATE + REGISTERS)

    def test_each_destination_pattern_gets_its_text_and_the_rest_keeps_the_accepted_one(self):
        wanted = {'ptr_z18': SPECIAL, 'ptr_z22': SPECIAL, 'ptr_z13': SPECIAL, 'ptr_z22_cache': SPECIAL, 'ptr_eps': 0, 'ptr_eps_upper': 0,
                  'ptr_eps_long': 0, 'ptr_eps_other': 0, 'ptr_story': 0, 'ptr_tspecial': 0, 'ptr_short': 0, 'ptr_bunker': 0, 'ptr_bad': 0}
        rows = self.choose([self.choose_case(ptr) for ptr in wanted])
        for (ptr, reason), row in zip(wanted.items(), rows):
            with self.subTest(path=ptr):
                result = row['values'][0]
                if reason:
                    self.assertEqual(result, self.labels[f't{reason}'])
                    self.assertEqual(self.text(result), P.TEXTS[reason])
                    self.assertEqual(row['values'][3], reason)                       # R+4 the reason
                    self.assertEqual((row['values'][4], row['values'][8]), (1, 0))   # classified once, none left generic
                else:
                    self.assertEqual(result, P.GENERIC)
                    self.assertEqual(row['values'][3], 0)
                    self.assertEqual((row['values'][4], row['values'][8]), (0, 1))
                self.assertEqual(row['values'][5], 1)                                # the mode is recorded (R+12)
                self.assertEqual(row['stack'], 0)

    def test_registers_and_flags_are_kept_and_the_tick_is_stamped_only_for_a_known_reason(self):
        rows = self.choose([self.choose_case('ptr_z18', now=4321), self.choose_case('ptr_story', now=4321)])
        for row in rows:
            self.assertEqual(row['values'][1], 1)                                     # carry kept
            self.assertEqual(row['values'][9:14], [0x11, 0x22, 0x33, 0x44, 0x55])      # ebx ecx edx esi edi
        self.assertEqual(rows[0]['values'][2], 4321)                                   # R+0 tick
        self.assertEqual(rows[1]['values'][2], 0)

    def test_unreadable_missing_and_malformed_paths_are_generic_and_never_fault(self):
        cases = [self.choose_case('ptr_z18', readable=False), self.choose_case(None), self.choose_case('ptr_bad')]
        for row in self.choose(cases):
            self.assertEqual(row['values'][0], P.GENERIC)
            self.assertEqual(row['values'][3], 0)

    def test_the_mode_does_not_change_the_reason(self):
        rows = self.choose([self.choose_case('ptr_z18', mode=m) for m in (1, 2, 3)])
        for row in rows:
            self.assertEqual(row['values'][0], self.labels['t1'])

    # ---------------------------------------------------------------- the Host's stamp
    def stamp_case(self, reason=0, tick=0, now=1000, role=HOST, word=0):
        return (setup(role, now) + f' mov dword ptr [{R + 4:#x}],{reason}\n mov dword ptr [{R:#x}],{tick}\n mov dword ptr [{W + 20:#x}],offset fake_win\n'
                f' mov dword ptr [{W + 152:#x}],{word}\n mov ebx,0x77\n call {self.labels["host_stamp"]:#x}\n mov [result],ebx\n jmp {{back}}\n')

    def test_the_host_adds_the_reason_to_the_modal_word_for_four_seconds(self):
        cases = [self.stamp_case(1, 1000, 1000), self.stamp_case(1, 1000, 4999), self.stamp_case(1, 1000, 4999), self.stamp_case(1, 1000, 5000),
                 self.stamp_case(0, 1000, 1000), self.stamp_case(1, 1000, 1000, role=GUEST), self.stamp_case(1, 1000, 1500, word=2)]
        rows = self.run_cases(cases, record=[f' mov eax,[{W + 152:#x}]', ' mov eax,[result]'] + STATE)
        self.assertEqual([r['values'][0] for r in rows], [4, 4, 4, 0, 0, 0, 6])      # reason << 2, ORed with a menu bit
        self.assertEqual([r['values'][1] for r in rows], [0x77] * 7)                   # EBX kept
        self.assertEqual(rows[3]['values'][2 + 1], 0)                                  # expiry clears the reason (R+4)
        self.assertEqual(rows[0]['values'][2 + 4], 1)                                  # words stamped (R+16)
        self.assertEqual(rows[5]['values'][2 + 4], 0)

    def test_the_stamp_still_runs_the_accepted_chain_first_and_a_flash_word_is_kept(self):
        # the bolt's stamp: a positive world-window counter with the word 0 becomes 3, the reason is ORed on top
        case = (setup() + f' mov dword ptr [{R + 4:#x}],1\n mov dword ptr [{R:#x}],1000\n mov dword ptr [{W + 20:#x}],offset fake_win\n'
                f' mov dword ptr [fake_win+{bolt.COUNTER:#x}],3\n mov dword ptr [{W + 152:#x}],0\n call {self.labels["host_stamp"]:#x}\n jmp {{back}}\n')
        row = self.run_cases([case], record=[f' mov eax,[{W + 152:#x}]'])[0]
        self.assertEqual(row['values'][0], bolt.FLASH_WORD | 4)

    def test_the_validators_accept_every_word_the_host_can_send(self):
        at = offset(self.image, P.VALIDATE_IMMEDIATE, 1)
        self.assertEqual(self.image[at], 0x07)
        self.assertEqual(self.base[at], 0x03)
        self.assertTrue(all((reason << 2 | low) <= 7 for reason in P.KINDS for low in range(4)))

    # ---------------------------------------------------------------- the Guest's banner
    def kind_case(self, word, age=100, now=5000, previous=0, role=GUEST, applied=1, coop=1):
        return (setup(role, now) + f' mov dword ptr [{COOP:#x}],{coop}\n mov dword ptr [{PREV_KIND:#x}],{previous}\n mov dword ptr [{W + 52:#x}],{applied}\n'
                f' mov dword ptr [{FLAG_WORD:#x}],{word}\n mov dword ptr [{FLAG_TICK:#x}],{now - age}\n mov ebx,0x11\n mov ecx,0x22\n mov edx,0x33\n stc\n'
                f' call {self.labels["guest_kind"]:#x}\n mov [result],eax\n pushfd\n pop dword ptr [flagsout]\n jmp {{back}}\n')

    def test_the_guest_banner_kind_follows_a_fresh_reason_and_status_kinds_win(self):
        cases = [self.kind_case(4), self.kind_case(4), self.kind_case(4), self.kind_case(4 | 1), self.kind_case(4, age=2500), self.kind_case(4, age=2501),
                 self.kind_case(4, previous=2), self.kind_case(4, previous=11), self.kind_case(4, previous=1), self.kind_case(0, previous=1), self.kind_case(0), self.kind_case(3), self.kind_case(4, role=HOST),
                 self.kind_case(4, applied=0), self.kind_case(4, coop=0), self.kind_case(4, age=-100 & 0xffffffff)]
        rows = self.run_cases(cases, record=[' mov eax,[result]', ' mov eax,[flagsout]\n and eax,1'] + REGISTERS + STATE)
        self.assertEqual([r['values'][0] for r in rows], [14, 14, 14, 14, 14, 0, 2, 11, 14, 1, 0, 0, 0, 0, 0, 0])
        for row in rows:
            self.assertEqual(row['stack'], 0)                                           # (the flags are the chained evaluator's: the caller tests EAX)
        for row in rows[:3]:
            self.assertEqual(row['values'][2], 0x11)
            self.assertEqual(row['values'][3], 0x22)
            self.assertEqual(row['values'][4], 0x33)
        self.assertEqual(rows[0]['values'][8 + 5], 1)                                   # banners returned (R+20)

    def text_case(self, kind):
        return (setup() + f' mov dword ptr [{PREV_TEXT:#x}],0x1234\n sub esp,0x40\n mov ebp,esp\n mov dword ptr [ebp+16],{kind}\n'
                f' call {self.labels["guest_text"]:#x}\n mov [result],eax\n jmp {{back}}\n')

    def test_the_guest_banner_texts(self):
        kinds = [*P.KINDS.values(), 2, 9, 13, 17, 0]
        rows = self.run_cases([self.text_case(kind) for kind in kinds], record=[' mov eax,[result]'])
        results = dict(zip(kinds, (row['values'][0] for row in rows)))
        for reason, kind in P.KINDS.items():
            self.assertEqual(results[kind], self.labels[f'b{reason}'])
            self.assertEqual(self.text(results[kind]), P.BANNER[reason])
        for kind in (2, 9, 13, 17, 0):
            self.assertNotIn(results[kind], [self.labels[f'b{r}'] for r in P.KINDS])    # RN's own texts are reached through the chain (or its result is kept)


if __name__ == '__main__':
    unittest.main()
