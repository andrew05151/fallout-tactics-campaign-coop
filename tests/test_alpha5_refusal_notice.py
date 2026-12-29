"""Alpha 5 Checkpoint 3 package RN: the refusal notice layer (``campaign_refusal_notice``).

The layer runs on the composed image under qemu-i386 (the expansion investigation's whole-image harness): the notice routine, the
chained banner kind and text, and each of the eleven displaced refusal sites with the registers, stack and words the accepted code
hands it.  The accepted pages it extends are proved by content, a second application is refused, and only the eleven sites, the two
chained calls, the new page and the tail size fields change.  A missing toolchain or fixture fails the test (never skipped).
"""
import struct
import unittest
from pathlib import Path

from tests.layer_base import before, imgemu, index, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_alpha5_state as alpha5
from tools import campaign_field_barter as field
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_recruits_dismiss_precheck as dismiss_precheck
from tools import campaign_refusal_notice as R
from tools import campaign_seamless_load as seamless
from tools.campaign_session_lifecycle import offset

LAYER = 'campaign_refusal_notice'
N = R.NOTICE
COOP, J, TICK, WORLD = R.COOP, R.J, R.TICK, R.WORLD
F, D = R.FIELD, R.D
ACTOR_SLOT, PREV_KIND, PREV_TEXT = alpha5.BLOCK + 0x3c0, alpha5.BLOCK + 0x3c4, alpha5.BLOCK + 0x3c8     # test words in the spare sub-block
HOST, GUEST = 1, 2
DATA = '''
now: .long 1000
result: .long 0
flagsout: .long 0
world_obj: .zero 0x800
other_world: .zero 0x800
records: .zero 0x4000
actor_host: .zero 0x400
actor_guest: .zero 0x400
other_actor: .zero 0x400
'''
HELPERS = '''
tick_stub:
 mov eax,[now]
 ret
'''


def asm_setup(role=HOST, coop=1, now=1000):
    return (f' mov dword ptr [{COOP:#x}],{coop}\n mov dword ptr [{J + 4:#x}],{role}\n mov dword ptr [{TICK:#x}],offset tick_stub\n'
            f' mov dword ptr [now],{now}\n' + ''.join(f' mov dword ptr [{N + 4 * i:#x}],0\n' for i in range(8))
            + ' mov dword ptr [actor_host+0x163],1\n mov dword ptr [actor_guest+0x163],38\n mov dword ptr [other_actor+0x163],2\n'
            f' mov dword ptr [{WORLD:#x}],offset world_obj\n mov dword ptr [world_obj+0x733],offset records\n')


NOTICE_WORDS = [f' mov eax,[{N + 4 * i:#x}]' for i in range(6)]
REGISTERS = [' mov eax,ebx', ' mov eax,ecx', ' mov eax,edx', ' mov eax,esi', ' mov eax,edi', ' mov eax,ebp']


class Composition(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = before(LAYER)
        cls.image = through(LAYER)

    def test_it_follows_the_checkpoint_2_tail_and_adds_one_page(self):
        self.assertEqual(product.LAYERS[index(LAYER) - 1].__name__.rsplit('.', 1)[-1], 'campaign_mission_return_autosave')
        self.assertEqual(len(self.image), len(self.base) + hotfix.PAGE)

    def test_the_accepted_pages_it_extends_are_exact_and_a_second_application_is_refused(self):
        R.verify(self.base)
        previous = R.previous_calls(self.base)
        labels = seamless.build(0x16d0000)[1]
        self.assertEqual(previous, (labels['banner_kind'], labels['banner_text']))     # the seamless Load's chained kind and text routines
        with self.assertRaises(ValueError):
            R.verify(self.image)
        with self.assertRaises(ValueError):
            R._append(self.image)

    def test_each_site_is_checked_byte_for_byte(self):
        for name, (site, old, after) in R.SITES.items():
            damaged = bytearray(self.base)
            at = offset(damaged, site, 1)
            damaged[at] ^= 0x55
            with self.assertRaises(ValueError, msg=name):
                R.verify(bytes(damaged))
            damaged = bytearray(self.base)
            if after:
                at = offset(damaged, site + len(bytes.fromhex(old)), 1)
                damaged[at] ^= 0x55
                with self.assertRaises(ValueError, msg=name):
                    R.verify(bytes(damaged))

    def test_a_broken_banner_chain_is_refused(self):
        for site in (R.KIND_SITE, R.TEXT_SITE):
            damaged = bytearray(self.base)
            damaged[offset(damaged, site, 1)] = 0xe9
            with self.assertRaises(ValueError):
                R.verify(bytes(damaged))

    def test_the_literal_sites_are_the_accepted_layers(self):
        labels = field.build(0x16a6000)[1]
        self.assertEqual((labels['refuse'], labels['safe_actor']), (R.SITES['refuse'][0], R.SAFE_ACTOR))
        self.assertEqual(R.SITES['bound'][0], labels['first_call'] - 0x17)             # mov [F+36],0x83 inside the "session bound" branch
        self.assertEqual(seamless.build(0x16d0000)[1]['hs_fail1'], R.SITES['load'][0])
        self.assertEqual(dismiss_precheck.build(0x16c9000)[1]['refuse'], R.SITES['dismiss'][0])
        self.assertEqual((seamless.BANNER_EVAL, seamless.PREV_TEXT), (R.KIND_STOCK, R.TEXT_STOCK))
        self.assertEqual((seamless.BANNER_SITE, seamless.TEXT_SITE), (R.KIND_SITE, R.TEXT_SITE))
        self.assertEqual(R.NOTICE, alpha5.BLOCK + 0x340)
        alpha5.verify_free(self.base, R.NOTICE, R.NOTICE_BYTES)

    def test_hook_spans_cover_exactly_the_patched_bytes(self):
        spans = dict.fromkeys(R.HOOK_SPANS)
        self.assertEqual(len(spans), 2 + len(R.SITES))
        spans = product.hook_spans()
        at = spans.index(R.HOOK_SPANS[2]) - 2                                         # the two chain spans repeat earlier layers' spans
        self.assertEqual(spans[at:at + len(R.HOOK_SPANS)], R.HOOK_SPANS)
        machine, patches = R.plan(self.base)
        self.assertEqual({(site, len(data)) for site, data in patches}, set(R.HOOK_SPANS))

    def test_only_the_sites_the_new_page_and_the_tail_size_fields_change(self):
        base, image = self.base, self.image
        changed = [i for i in range(len(base)) if base[i] != image[i]]
        sites = [(offset(base, site, size), size) for site, size in R.HOOK_SPANS]
        inside = lambda i: any(at <= i < at + size for at, size in sites)
        others = [i for i in changed if not inside(i)]
        self.assertTrue(all(i < 0x1000 for i in others), [hex(i) for i in others])
        self.assertLessEqual(len(others), 16)

    def test_every_site_is_one_jump_into_the_new_page_followed_by_nops(self):
        page = hotfix.next_page_address(self.base)
        for name, (site, old, _) in R.SITES.items():
            size = len(bytes.fromhex(old))
            at = offset(self.image, site, size)
            self.assertEqual(self.image[at], 0xe9, name)
            self.assertTrue(page <= hotfix.jump_target(self.image, site) < page + hotfix.PAGE, name)
            self.assertEqual(self.image[at + 5:at + size], b'\x90' * (size - 5), name)

    def test_the_launcher_reads_no_assembler(self):
        header = Path(R.__file__).read_text().split('\ndef build', 1)[0]
        self.assertNotIn('import assemble', header)
        self.assertNotIn('campaign_freeport_debrief_patch', header)

    def test_the_texts_fit_the_banner_and_leave_the_other_kinds_alone(self):
        self.assertEqual(sorted(R.TEXT), [9, 10, 11, 12, 13])
        self.assertTrue(all(len(text) <= 54 and text == ' ' + text.strip(' ') + ' ' for text in R.TEXT.values()))
        self.assertEqual(set(R.TEXT) & (set(seamless.TEXT) | {1, 2, 3}), set())


class Emulated(unittest.TestCase):
    """The layer's own bytes on the composed image."""

    @classmethod
    def setUpClass(cls):
        cls.base = before(LAYER)
        cls.image = through(LAYER)
        cls.page = hotfix.next_page_address(cls.base)
        cls.labels = R.build(cls.base, cls.page)[1]
        cls.patches = [(R.SAFE_ACTOR, b'\xa1' + struct.pack('<I', ACTOR_SLOT) + b'\xc3'),          # safe_actor: EAX = the test actor
                       (0x15e45af, b'\xc3'), (R.KIND_STOCK, b'\xa1' + struct.pack('<I', PREV_KIND) + b'\xc3'),
                       (R.TEXT_STOCK, b'\xa1' + struct.pack('<I', PREV_TEXT) + b'\xc3')]

    def run_cases(self, cases, exits=(), record=()):
        return imgemu.run(self.image, cases, dict(exits), list(record), data=DATA, helpers=HELPERS, patches=self.patches)

    def posted(self, row):
        kind, tick, posts, last, refused, expiries = row['values'][:6]
        return dict(kind=kind, tick=tick, posts=posts, last=last, refused=refused, expiries=expiries)

    # ---------------------------------------------------------------- the notice
    def test_each_notice_posts_its_kind_in_a_coop_session_and_keeps_every_register_and_flag(self):
        entries = {'busy': {HOST: R.GUEST_BUSY, GUEST: R.HOST_BUSY}, 'wait': {HOST: R.WAIT, GUEST: R.WAIT},
                   'host': {HOST: R.HOST_CONTROLS, GUEST: R.HOST_CONTROLS}, 'vehicle': {HOST: R.VEHICLE, GUEST: R.VEHICLE}}
        cases, expected = [], []
        for entry, roles in entries.items():
            for role, kind in roles.items():
                cases.append(asm_setup(role, now=1234) + ' mov ebx,0x11\n mov ecx,0x22\n mov edx,0x33\n mov esi,0x44\n mov edi,0x55\n mov ebp,0x66\n'
                             f' stc\n call {self.labels["notice_" + entry]:#x}\n pushfd\n pop dword ptr [flagsout]\n jmp {{back}}\n')
                expected.append(kind)
        rows = self.run_cases(cases, record=NOTICE_WORDS + REGISTERS + [' mov eax,[flagsout]\n and eax,1'])
        for row, kind in zip(rows, expected):
            self.assertEqual(self.posted(row), dict(kind=kind, tick=1234, posts=1, last=kind, refused=0, expiries=0))
            self.assertEqual(row['values'][6:12], [0x11, 0x22, 0x33, 0x44, 0x55, 0x66])
            self.assertEqual(row['values'][12], 1)                                      # the carry flag survived
            self.assertEqual(row['stack'], 0)

    def test_a_notice_is_refused_outside_a_coop_session_and_without_a_role(self):
        cases = [asm_setup(HOST, coop=0), asm_setup(0), asm_setup(3)]
        cases = [case + f' call {self.labels["notice_wait"]:#x}\n jmp {{back}}\n' for case in cases]
        for row in self.run_cases(cases, record=NOTICE_WORDS):
            self.assertEqual(self.posted(row), dict(kind=0, tick=0, posts=0, last=0, refused=1, expiries=0))

    # ---------------------------------------------------------------- the banner chain
    def kind_case(self, previous=0, kind=0, posted_at=1000, now=1000, coop=1):
        return (asm_setup(HOST, coop=coop, now=now) + f' mov dword ptr [{PREV_KIND:#x}],{previous}\n mov dword ptr [{N:#x}],{kind}\n'
                f' mov dword ptr [{N + 4:#x}],{posted_at}\n call {self.labels["banner_kind"]:#x}\n mov [result],eax\n jmp {{back}}\n')

    def test_the_banner_kind_chain_asks_what_was_there_first_and_shows_a_fresh_notice_for_four_and_a_half_seconds(self):
        cases = [self.kind_case(), self.kind_case(kind=11, now=1000, posted_at=1000), self.kind_case(kind=11, now=5499, posted_at=1000),
                 self.kind_case(kind=11, now=5500, posted_at=1000), self.kind_case(previous=2, kind=11), self.kind_case(previous=1, kind=12),
                 self.kind_case(kind=11, coop=0), self.kind_case(kind=13, now=0x10, posted_at=0xfffffff0)]
        rows = self.run_cases(cases, record=[' mov eax,[result]'] + NOTICE_WORDS)
        results = [row['values'][0] for row in rows]
        self.assertEqual(results, [0, 11, 11, 0, 2, 1, 0, 13])                         # a status kind always wins, a notice never outlives its time
        self.assertEqual(rows[3]['values'][1], 0)                                      # expiry clears the kind and is counted
        self.assertEqual(rows[3]['values'][6], 1)
        self.assertEqual(rows[4]['values'][1], 11)                                     # a status kind leaves the notice posted (untouched)
        self.assertEqual(rows[6]['values'][1], 0)                                      # leaving co-op clears it
        self.assertEqual(rows[0]['values'][1], 0)

    def text_case(self, kind):
        return (asm_setup() + f' mov dword ptr [{PREV_TEXT:#x}],0x1234\n sub esp,0x40\n mov ebp,esp\n mov dword ptr [ebp+16],{kind}\n'
                f' call {self.labels["banner_text"]:#x}\n mov [result],eax\n jmp {{back}}\n')

    def test_the_banner_text_chain_returns_its_five_strings_and_the_rest_unchanged(self):
        kinds = [*R.TEXT, 3, 4, 8, 14, 2]
        rows = self.run_cases([self.text_case(kind) for kind in kinds], record=[' mov eax,[result]'])
        results = dict(zip(kinds, (row['values'][0] for row in rows)))
        for kind, text in R.TEXT.items():
            self.assertEqual(results[kind], self.labels[f's{kind}'])
            at = offset(self.image, results[kind], len(text) + 1)
            self.assertEqual(self.image[at:at + len(text) + 1], text.encode() + b'\0')
        self.assertEqual(results[14], 0x1234)                                          # an unknown kind is what the previous text routine said
        self.assertEqual(results[2], 0x1234)
        for kind in (4, 8):                                                           # the seamless Load's strings are still reached through it
            at = offset(self.image, results[kind], 8)
            self.assertEqual(self.image[at:at + 7], b' Load c' if kind == 4 else b' World-')

    # ---------------------------------------------------------------- the sites
    def site_case(self, name, body='', role=HOST):
        site, old, _ = R.SITES[name]
        return asm_setup(role) + f' mov dword ptr [{F + 44:#x}],0\n' + body + f' jmp {site:#x}\n'

    def frame(self, handle=0x77, at=0x38):
        return f' sub esp,0x100\n mov dword ptr [esp+{at:#x}],{handle:#x}\n'

    def exits(self):
        after = {name: site + len(bytes.fromhex(old)) for name, (site, old, _) in R.SITES.items()}
        exits = {f'after_{name}': address for name, address in after.items() if name not in ('done', 'dismiss', 'recruit_refused', 'load')}
        exits['done'] = 0x15569dd
        exits['dismiss'] = 0x15f41ad
        exits['recruit_refused'] = after['recruit_refused']
        exits['load'] = after['load']
        return exits

    def run_sites(self, cases):
        return self.run_cases(cases, exits=self.exits(), record=NOTICE_WORDS + [f' mov eax,[{F + 36:#x}]', f' mov eax,[{F + 44:#x}]'])

    def check(self, row, exit, kind, **extra):
        self.assertEqual(row['exit'], exit)
        words = self.posted(row)
        self.assertEqual((words['kind'], words['posts']), (kind, 1 if kind else 0), words)

    def local_initiator(self, role):
        return ' mov edi,offset world_obj\n mov esi,offset records+' + ('0x15d' if role == HOST else '0x33ce') + '\n'

    def test_field_barter_session_bound_notifies_the_clicking_player_only(self):
        d12 = f' mov dword ptr [{D + 12:#x}],0x66\n'
        rows = self.run_sites([
            self.site_case('bound', d12 + self.frame(0x77) + self.local_initiator(HOST), HOST),          # another soldier of the local Host clicked
            self.site_case('bound', d12 + self.frame(0x77) + self.local_initiator(GUEST), GUEST),
            self.site_case('bound', d12 + self.frame(0x66) + self.local_initiator(HOST), HOST),          # the same soldier's repeat click: silence
            self.site_case('bound', d12 + self.frame(0x77) + ' mov edi,offset world_obj\n mov esi,offset records+0x33ce\n', HOST),     # the partner's click on this game
            self.site_case('bound', d12 + self.frame(0x77) + ' mov edi,offset world_obj\n mov esi,offset records+0x15d\n', GUEST),
            self.site_case('bound', d12 + self.frame(0x77) + ' mov edi,offset world_obj\n xor esi,esi\n', HOST),                                       # no player record
            self.site_case('bound', d12 + self.frame(0x77) + ' mov edi,0x1234\n mov esi,offset records+0x15d\n', HOST),                               # not the live World
            self.site_case('bound', d12 + self.frame(0x77) + self.local_initiator(HOST), HOST).replace(f'mov dword ptr [{COOP:#x}],1', f'mov dword ptr [{COOP:#x}],0')])
        for row, kind in zip(rows, (R.WAIT, R.WAIT, 0, 0, 0, 0, 0, 0)):
            self.check(row, 'after_bound', kind)
            self.assertEqual(row['values'][6], 0x83)                                      # the displaced instruction ran
        self.assertEqual(rows[0]['values'][3], R.WAIT)

    def test_field_barter_refusals_one_to_three_notify_the_clicking_player_only(self):
        rows = self.run_sites([self.site_case('refuse', f' mov dword ptr [{F + 36:#x}],{code}\n' + self.local_initiator(HOST)) for code in range(0, 11)]
                              + [self.site_case('refuse', f' mov dword ptr [{F + 36:#x}],2\n' + self.local_initiator(GUEST), GUEST),
                                 self.site_case('refuse', f' mov dword ptr [{F + 36:#x}],2\n mov edi,offset world_obj\n mov esi,offset records+0x33ce\n', HOST)])
        for code, row in enumerate(rows[:11]):
            self.check(row, 'after_refuse', R.WAIT if code in (1, 2, 3) else 0)
        self.check(rows[11], 'after_refuse', R.WAIT)
        self.check(rows[12], 'after_refuse', 0)
        self.assertEqual({row['values'][7] for row in rows}, {1})                         # the displaced inc [F+44] ran in every case

    def test_a_code_3_refusal_for_a_world_that_is_not_live_stays_silent_and_still_refuses(self):
        # Sol High cp3a finding 4: code 3 is the admission's EDI != [WORLD].  The initiator's player record belongs to a World
        # that is not the live one, so it cannot be attributed to a player of this game without reading a World that may be
        # gone; the notice stays silent (as it does for a missing record) and the stock refusal continues unchanged.
        rows = self.run_sites([self.site_case('refuse', f' mov dword ptr [{F + 36:#x}],3\n mov edi,{world}\n mov esi,offset records+0x15d\n', HOST)
                               for world in ('0x1234', 'offset other_world', '0')])
        for row in rows:
            self.check(row, 'after_refuse', 0)
            self.assertEqual((row['values'][6], row['values'][7]), (3, 1))                # the refusal code kept, the displaced inc ran

    def test_the_abort_gate_the_bunker_direct_gate_and_the_encounter_presenter_use_the_initiator(self):
        host, guest = self.local_initiator(HOST), self.local_initiator(GUEST)
        direct = lambda handle, actor, role=HOST: self.site_case('direct', f' mov dword ptr [{F + 56:#x}],{handle}\n mov dword ptr [{ACTOR_SLOT:#x}],offset {actor}\n', role)
        encounter = lambda last, actor, role=HOST: self.site_case(
            'encounter', f' mov dword ptr [{struct.unpack_from("<I", bytes.fromhex(R.SITES["encounter"][1]), 2)[0] - 8:#x}],{last}\n'
            + self.frame(0x99, 0x30) + f' mov dword ptr [{ACTOR_SLOT:#x}],offset {actor}\n', role)
        rows = self.run_sites([
            self.site_case('abort', host, HOST), self.site_case('abort', guest, GUEST), self.site_case('abort', guest, HOST), self.site_case('abort', ' xor esi,esi\n', HOST),
            direct(5, 'actor_host'), direct(5, 'actor_guest', GUEST), direct(5, 'actor_guest'), direct(5, 'actor_host', GUEST), direct(5, 'other_actor'),
            self.site_case('direct', f' mov dword ptr [{F + 56:#x}],5\n mov dword ptr [{ACTOR_SLOT:#x}],0\n'),
            encounter(3, 'actor_host'), encounter(4, 'actor_guest', GUEST), encounter(5, 'actor_host'), encounter(7, 'actor_host'), encounter(3, 'actor_guest'),
            encounter(4, 'actor_host', GUEST)])
        kinds = [R.WAIT, R.WAIT, 0, 0,                                    # abort gate
                 R.GUEST_BUSY, R.HOST_BUSY, 0, 0, 0, 0,                   # direct: the Host is told the Guest is busy and the Guest that the Host is
                 R.GUEST_BUSY, R.HOST_BUSY, 0, 0, 0, 0]                   # encounter presenter, codes 3 and 4 only
        for name, row, kind in zip(['abort'] * 4 + ['direct'] * 6 + ['encounter'] * 6, rows, kinds):
            self.check(row, f'after_{name}', kind)

    def test_the_interface_refusals_notify_the_local_player(self):
        rows = self.run_sites([
            self.site_case('order'), self.site_case('order', role=GUEST), self.site_case('done'), self.site_case('request'), self.site_case('request', role=GUEST),
            self.site_case('recruit_refused'), self.site_case('recruit_refused', role=GUEST), self.site_case('dismiss'), self.site_case('dismiss', role=GUEST),
            self.site_case('load'), self.site_case('order', role=0)])
        expected = [('after_order', R.WAIT), ('after_order', R.WAIT), ('done', R.WAIT), ('after_request', R.WAIT), ('after_request', R.HOST_CONTROLS),
                    ('recruit_refused', R.GUEST_BUSY), ('recruit_refused', R.HOST_BUSY), ('dismiss', R.VEHICLE), ('dismiss', R.VEHICLE),
                    ('load', R.WAIT), ('after_order', 0)]
        for row, (exit, kind) in zip(rows, expected):
            self.check(row, exit, kind)

    def test_the_displaced_instructions_still_run(self):
        counters = {name: struct.unpack_from('<I', bytes.fromhex(R.SITES[name][1]), 2)[0] for name in ('abort', 'direct', 'encounter', 'order', 'request')}
        cases = [self.site_case(name, f' mov dword ptr [{address:#x}],41\n' + self.local_initiator(HOST) + self.frame(5, 0x30) + f' mov dword ptr [{ACTOR_SLOT:#x}],offset actor_host\n')
                 for name, address in counters.items()]
        cases.append(self.site_case('load', f' mov dword ptr [{alpha5.BLOCK + 0x30:#x}],0\n'))
        rows = self.run_cases(cases, exits=self.exits(), record=[f' mov eax,[{address:#x}]' for address in (*counters.values(), alpha5.BLOCK + 0x30)])
        for i, name in enumerate(counters):
            self.assertEqual(rows[i]['values'][i], 42, name)
        self.assertEqual(rows[5]['values'][5], 1)                                         # hs_fail1's error word


if __name__ == '__main__':
    unittest.main()
