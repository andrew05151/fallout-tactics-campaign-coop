"""Alpha 04 hotfix 3 tail layers, run as shipped bytes under qemu-i386 on the composed product image.

``campaign_recruits_vehicle_owner`` (F1), ``campaign_recruits_refusal_safety`` (F2a/b), ``campaign_recruits_park_sites`` (F2c) and
``campaign_coop_kill_tally`` (F3).  Native evidence: ``poc/alpha4/ALPHA4_HOTFIX3_REPORT.md``.
"""
import struct
import unittest

from tests.layer_base import accepted_layers
from tests.layer_base import before, imgemu, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_coop_kill_tally as K
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_recruits_park_sites as P
from tools import campaign_recruits_refusal_safety as S
from tools import campaign_recruits_vehicle_owner as O
from tools.campaign_session_lifecycle import offset

MODULES = (O, S, P, K)
NAMES = ('campaign_recruits_vehicle_owner', 'campaign_recruits_refusal_safety', 'campaign_recruits_park_sites', 'campaign_coop_kill_tally')


class Structure(unittest.TestCase):
    def test_each_layer_changes_only_its_spans_and_appends_one_page(self):
        for module, name in zip(MODULES, NAMES):
            with self.subTest(layer=name):
                old, new = before(name), through(name)
                self.assertEqual(len(new), len(old) + 4096)
                allowed = set()
                for address, size in module.HOOK_SPANS:
                    at = offset(old, address, size)
                    allowed.update(range(at, at + size))
                self.assertTrue({i for i in range(0x1000, len(old)) if new[i] != old[i]} <= allowed)
                _, patches = module.plan(old)
                self.assertEqual(sorted((a, len(d)) for a, d in patches), sorted(module.HOOK_SPANS))

    def test_the_four_layers_are_the_product_tail(self):
        self.assertEqual(accepted_layers()[-19:-15], MODULES)      # Track A appended one layer after them
        for module in MODULES:
            self.assertTrue(set(module.HOOK_SPANS) <= set(product.hook_spans()))

    def test_a_second_application_is_refused(self):
        for module, name in zip(MODULES, NAMES):
            with self.subTest(layer=name), self.assertRaises(ValueError):
                module._append(through(name))

    def test_nothing_before_the_park_layer_references_the_park_record(self):
        image = before('campaign_recruits_park_sites')
        end = P.PARK + 4 * (1 + len(P.FIELDS))
        hits = [i for i in range(len(image) - 3) if P.PARK <= struct.unpack_from('<I', image, i)[0] < end]
        self.assertEqual(hits, [])


class VehicleOwner(unittest.TestCase):
    CASES = ((1, 1, True), (1, 38, True), (38, 1, True), (38, 38, True), (1, 0, False), (1, 5, False), (38, 39, False),
             (5, 1, False), (5, 38, False), (5, 5, True))                  # (walked controller, owner word, accepted)

    def run_site(self, image, site, holder, walked, match, differ):
        data = 'vehicle: .zero 0x200\n'
        cases = [(f' mov dword ptr [vehicle+0x163],{owner}\n mov ecx,0x11111111\n mov ebx,0x22222222\n mov {holder},offset vehicle\n'
                  f' mov {walked},{controller}\n mov esi,0x6666\n mov edi,0x7777\n mov ebp,0x5555\n jmp {site:#x}\n')
                 for controller, owner, _ in self.CASES]
        kept = tuple(f' mov eax,[regs+{4 * i}]' for i in (1, 5, 6, 7))
        rows = imgemu.run(image, cases, {'match': match, 'differ': differ}, kept, data=data)
        for (controller, owner, accepted), row in zip(self.CASES, rows):
            yield controller, owner, accepted, row

    def test_both_helpers_accept_either_human_owner_in_either_human_list(self):
        image = through('campaign_recruits_vehicle_owner')
        for (name, site, _, holder, walked), differ in zip(O.SITES, (0x16870bd, 0x1687165)):
            for controller, owner, accepted, row in self.run_site(image, site, holder, walked, site + 8, differ):
                with self.subTest(helper=name, walked=controller, owner=owner):
                    self.assertEqual((row['exit'], row['stack']), ('match' if accepted else 'differ', 0))
                    self.assertEqual(row['values'], [0x11111111, 0x5555, 0x6666, 0x7777])

    def test_before_the_layer_the_partner_owner_was_refused(self):
        image = before('campaign_recruits_vehicle_owner')
        (name, site, _, holder, walked) = O.SITES[0]
        rows = {(c, o): r['exit'] for c, o, _, r in self.run_site(image, site, holder, walked, site + 8, 0x16870bd)}
        self.assertEqual((rows[(1, 38)], rows[(38, 1)], rows[(1, 1)]), ('differ', 'differ', 'match'))


class RefusalSafety(unittest.TestCase):
    def prepare(self, image, state, world_matches=False):
        """growth prepare_body with a context that refuses (the World argument is not the live World)."""
        case = (f' mov dword ptr [{S.G:#x}],{state}\n mov dword ptr [0x8bc564],0x1000\n mov dword ptr [regs_in+24],0x2000\n'
                ' mov ecx,offset regs_in\n mov eax,0x1234\n call 0x15ef0bf\n mov [result],eax\n')
        row, = imgemu.run(image, [case], record=(' mov eax,[result]', f' mov eax,[{S.G:#x}]'), data='regs_in: .zero 32\nresult: .long 9\n')
        self.assertEqual((row['exit'], row['stack']), ('returned', 0))
        return tuple(row['values'])

    def test_a_refused_prepare_leaves_the_growth_state_virgin(self):
        self.assertEqual(self.prepare(before('campaign_recruits_refusal_safety'), 0), (0, 14))      # the Hotfix 2 behaviour
        self.assertEqual(self.prepare(through('campaign_recruits_refusal_safety'), 0), (0, 0))

    def test_reentry_still_latches(self):
        image = through('campaign_recruits_refusal_safety')
        for state in (1, 2, 3, 14):
            self.assertEqual(self.prepare(image, state), (0, 14))

    def test_all_five_precondition_branches_and_only_those_are_moved(self):
        old, new = before('campaign_recruits_refusal_safety'), through('campaign_recruits_refusal_safety')
        target = {site + 6 + struct.unpack_from('<i', new, offset(new, site + 2, 4))[0] for site, _ in S.GROWTH}
        self.assertEqual(len(target), 1)
        self.assertNotIn(S.GROWTH_POISON, target)
        at = offset(old, 0x15ef0c9, 6)
        self.assertEqual(old[at:at + 6], new[at:at + 6])                    # the re-entry refusal is unchanged

    def close(self, image, *, cleanup=0, role=1, workflow=4, mode=8, window=0x4444, view=0x4444, game=True):
        case = (f' mov dword ptr [{S.L:#x}],{cleanup}\n mov dword ptr [{S.L + 124:#x}],1\n mov dword ptr [{S.Q + 116:#x}],{role}\n'
                f' mov dword ptr [{S.W:#x}],{workflow}\n mov dword ptr [{S.V + 8:#x}],{view}\n'
                f' mov dword ptr [game+0x156],{mode}\n mov dword ptr [game+0x122],{window}\n'
                f' mov dword ptr [{S.GAME:#x}],{"offset game" if game else 0}\n jmp 0x15f48eb\n')
        row, = imgemu.run(image, [case], {'applied': 0x15f4901, 'refused': S.REFUSED, 'park': S.CLOSE_POISON},
                          (f' mov eax,[{S.W:#x}]', f' mov eax,[{S.L + 124:#x}]'), data='game: .zero 0x200\n')
        self.assertEqual(row['stack'], 0)
        return (row['exit'], *row['values'])

    def test_an_untouched_host_close_is_refused_and_the_window_state_restored(self):
        image = through('campaign_recruits_refusal_safety')
        self.assertEqual(self.close(image), ('refused', 3, 0))
        self.assertEqual(self.close(before('campaign_recruits_refusal_safety'))[0], 'park')

    def test_a_completed_cleanup_still_applies(self):
        image = through('campaign_recruits_refusal_safety')
        for cleanup in (4, 6):
            self.assertEqual(self.close(image, cleanup=cleanup)[0], 'applied')

    def test_anything_partial_or_changed_still_parks(self):
        image = through('campaign_recruits_refusal_safety')
        for name, form in {'Guest applier': dict(role=2), 'captured': dict(cleanup=1), 'cleaning': dict(cleanup=2),
                           'closing': dict(cleanup=3), 'poisoned cleanup': dict(cleanup=14), 'not applying': dict(workflow=3),
                           'window closed': dict(mode=0), 'other window': dict(window=0x5555), 'no game': dict(game=False)}.items():
            with self.subTest(case=name):
                self.assertEqual(self.close(image, **form)[0], 'park')


class ParkSites(unittest.TestCase):
    def values(self):
        return ''.join(f' mov dword ptr [{address:#x}],{100 + n}\n' for n, (_, address) in enumerate(P.FIELDS))

    def record(self):
        return tuple(f' mov eax,[{P.PARK + 4 * n:#x}]' for n in range(1 + len(P.FIELDS)))

    def test_every_sleep_park_records_its_id_and_the_state_then_sleeps_as_before(self):
        image = through('campaign_recruits_park_sites')
        for site_id, head, owner in P.SLEEPS:
            with self.subTest(site=site_id, owner=owner):
                fresh = self.values() + f' mov dword ptr [{P.PARK:#x}],0\n mov eax,0xaaaa\n jmp {head:#x}\n'
                later = self.values() + f' mov dword ptr [{P.PARK:#x}],77\n mov eax,0xaaaa\n jmp {head:#x}\n'
                first, second = imgemu.run(image, [fresh, later], {'sleep': head + 5}, self.record() + (' mov eax,[regs]',))
                self.assertEqual((first['exit'], first['stack']), ('sleep', 4))        # push 1000 happened, nothing else
                self.assertEqual(first['values'], [site_id] + [100 + n for n in range(len(P.FIELDS))] + [0xaaaa])
                self.assertEqual(second['values'][0], 77)                              # only the first park is recorded

    def test_both_reserve_spins_record_and_keep_spinning(self):
        image = through('campaign_recruits_park_sites')
        page = hotfix.next_page_address(before('campaign_recruits_park_sites'))
        _, labels = P.build(page)
        self.assertEqual(sorted(P.SITES), list(range(1, 14)))
        for site_id, entry, _, owner in P.SPINS:
            with self.subTest(site=site_id, owner=owner):
                spin = labels[f'site{site_id}'] + len(self.spin_prefix(site_id))
                case = self.values() + f' mov dword ptr [{P.PARK:#x}],0\n pushfd\n jmp {entry:#x}\n'
                row, = imgemu.run(image, [case], {'spin': spin}, self.record())
                self.assertEqual((row['exit'], row['stack']), ('spin', 0))             # the saved flags were popped, as before
                self.assertEqual(row['values'][0], site_id)

    @staticmethod
    def spin_prefix(site_id):
        """The bytes of the stub before its final pause ; jmp loop."""
        machine, labels = P.build(0x2000000)
        start = labels[f'site{site_id}'] - 0x2000000
        return machine[start:machine.index(bytes.fromhex('f390ebfc'), start)]


class KillTally(unittest.TestCase):
    def run_site(self, image, coop):
        case = (f' mov dword ptr [{K.COOP:#x}],{coop}\n mov dword ptr [rec+0x123],5\n mov eax,offset rec\n mov esi,0\n'
                f' mov ebx,0x22222222\n mov ebp,3\n mov edi,0x7777\n jmp {K.SITE:#x}\n')
        row, = imgemu.run(image, [case], {'reset': K.RESUME, 'next': K.NEXT},
                          (' mov eax,[rec+0x123]', ' mov eax,[regs+12]', ' mov eax,[regs+20]', ' mov eax,[regs+28]'), data='rec: .zero 0x160\n')
        self.assertEqual(row['stack'], 0)
        return (row['exit'], *row['values'])

    def test_campaign_coop_skips_the_whole_record_reset(self):
        self.assertEqual(self.run_site(through('campaign_coop_kill_tally'), 1), ('next', 5, 0x22222222, 3, 0x7777))

    def test_stock_multiplayer_resets_as_before(self):
        image = through('campaign_coop_kill_tally')
        for coop in (0, 2, 0xffffffff):
            self.assertEqual(self.run_site(image, coop), ('reset', 0, 0x22222222, 3, 0x7777))


if __name__ == '__main__':
    unittest.main()
