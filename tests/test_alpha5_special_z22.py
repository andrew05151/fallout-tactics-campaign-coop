"""Alpha 5 Checkpoint 3 PO-22 tail layer ``campaign_special_z22``: the authored special Z22 starts in co-op.

The composed product image runs under qemu-i386 (the expansion investigation's whole-image harness).  The validator's per-controller site
``0x15d32f6`` is entered with a synthetic controller record (index in EBX, record in ESI) and the exit is caught where the accepted chain
would continue: ``next`` (the next controller, skipped), ``human`` and ``check`` (the validator keeps checking the record).  Every
combination of index, kind, unit count, authored flag, unified context and story word is run on the predecessor image and on the new one: only the disabled
controller 2 that holds units, with the authored selector Z22 AND the encounter context 4 (the Z22 start itself), changes.  The selector left at Z22 with the
context of a story start is not exempted (Sol cp3f verdict 5, finding 3).  The recognizer runs as shipped on the new image: Z22 is admitted in both
spellings, Z13 and Z18 stay refused.  A missing toolchain or fixture fails the test (never skipped).
"""
import unittest
from tests.layer_base import LATER_LAYERS          # the M16-M20 and final-content preparation layers follow the accepted ones

from tests import test_alpha5_special_admit as admit_tests
from tests.layer_base import before, imgemu, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_authored_click_line as click_line
from tools import campaign_encounter_admission as encounter_admission
from tools import campaign_checkpoint as checkpoint
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_special_admit as admit
from tools import campaign_special_z22 as P
from tools import campaign_story_lobby as lobby
from tools import campaign_story_m1015_disabled as coldwater
from tools import campaign_story_scenery as scenery
from tools.campaign_session_lifecycle import offset

LAYER = 'campaign_special_z22'


class Structure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = before(LAYER)
        cls.image = through(LAYER)

    def test_the_literals_match_the_accepted_layers(self):
        self.assertEqual((P.SITE, P.KIND, P.UNIT_COUNT, P.NEXT_CONTROLLER), (scenery.SITE, coldwater.KIND, scenery.UNIT_COUNT, scenery.NEXT_CONTROLLER))
        self.assertEqual(P.PAIR, admit.REFUSED_CHAIN[P.NUMBER])
        self.assertEqual(P.HOOK_SPANS, scenery.HOOK_SPANS + ((admit.REFUSED_CHAIN[22] + 2, 1),))
        self.assertEqual(P.AUTHORED, 0xd0a040)
        self.assertEqual((P.CONTEXT, P.ENCOUNTER), (click_line.CONTEXT, encounter_admission.CONTEXT))     # the unified context word and its encounter value, as the authored click hook tests them
        self.assertEqual(P.AUTHORED, click_line.AUTHORED)
        self.assertEqual(P.CONTEXT, encounter_admission.WORLD_CONTEXT)
        self.assertEqual(P.Z22, admit_tests.packed('Z22'))

    def test_one_page_after_the_predecessor_and_a_second_application_is_refused(self):
        self.assertEqual(len(self.image), len(self.base) + hotfix.PAGE)
        P.verify(self.base)
        with self.assertRaises(ValueError):
            P.verify(self.image)
        with self.assertRaises(ValueError):
            P._append(self.image)

    def test_only_the_site_the_one_immediate_the_page_and_the_tail_change(self):
        machine, patches = P.plan(self.base)
        self.assertEqual([(site, len(new)) for site, new in patches], [(P.SITE, 5), (P.PAIR + 2, 1)])
        self.assertEqual(patches[1][1], b'\xff')
        spans = [(offset(self.image, site, 1), offset(self.image, site, 1) + len(new)) for site, new in patches]
        changed = [i for i in range(len(self.base)) if self.base[i] != self.image[i]]
        outside = [i for i in changed if not any(a <= i < b for a, b in spans)]
        headers = min(raw_at for _, _, raw_at, raw_size in imgemu.sections(self.base) if raw_size)
        self.assertLess(len(outside), 64)                                  # PE header size fields only (section and image sizes, checksum)
        self.assertTrue(all(i < headers for i in outside), [hex(i) for i in outside[:8]])
        page = hotfix.next_page_address(self.base)
        self.assertEqual(hotfix.jump_target(self.image, P.SITE), page)
        self.assertEqual(self.base[offset(self.base, P.SITE, 1)], 0xe9)
        # the page forwards to the page the site entered before (Coldwater's), which forwards to the Scenery exemption
        self.assertEqual(hotfix.jump_target(self.image, page + len(machine.rstrip(b'\0')) - 5), hotfix.jump_target(self.base, P.SITE))

    def test_each_accepted_byte_it_relies_on_is_checked(self):
        emitter, _, _ = P._accepted()
        page = hotfix.jump_target(self.base, P.SITE)
        cold = len(emitter.assemble(coldwater.source(page + 0x100000), page, 'exempt')[0])
        scenery_page = P._coldwater_following(self.base, page)
        for address, length in ((P.SITE, 5), (P.PAIR, 5), (admit.RANGE_CHECK, 5), (admit.SUFFIX, 5), (admit.BAD, 2),
                                (page, cold), (scenery_page, 12)):
            for k in (0, length - 1):
                damaged = bytearray(self.base)
                damaged[offset(damaged, address + k, 1)] ^= 0x55
                with self.assertRaises(ValueError, msg=hex(address + k)):
                    P.verify(bytes(damaged))

    def test_the_hook_spans_are_registered_after_display_fit_and_only_the_peer_left_and_departure_layers_follow(self):
        spans = product.hook_spans()
        later = product.LAYERS[product.LAYERS.index(P) + 1:]
        tail = sum((layer.HOOK_SPANS for layer in later), ())
        self.assertEqual(spans[len(spans) - len(tail) - len(P.HOOK_SPANS):len(spans) - len(tail)], P.HOOK_SPANS)
        self.assertEqual(product.LAYERS[product.LAYERS.index(P) - 1].__name__.rsplit('.', 1)[-1], 'campaign_display_fit')
        self.assertEqual([layer.__name__.rsplit('.', 1)[-1] for layer in later], ['campaign_peer_left_screen', 'campaign_departure_notice', 'campaign_alpha5_session_guards', 'campaign_skill_check_crit'] + list(LATER_LAYERS))

    def test_the_launcher_reads_no_assembler(self):
        from pathlib import Path
        header = Path(P.__file__).read_text().split('\ndef _accepted', 1)[0]
        self.assertNotIn('import assemble', header)
        self.assertNotIn('campaign_freeport_debrief_patch', header)


class Validator(unittest.TestCase):
    """The roster validator's per-controller site, run on the predecessor and the new image."""

    @classmethod
    def setUpClass(cls):
        cls.old, cls.new = before(LAYER), through(LAYER)

    def run_cases(self, keys):
        """keys: (authored selector, story word, controller index, kind, units, unified context word)."""
        records = {(kind, units): f'r_{kind}_{units}' for kind in (0, 1, 2) for units in (0, 3, 14)}
        data = ''.join(f' .align 4\n{name}: .zero {P.UNIT_COUNT}\n .long {units}\n .zero {P.KIND - P.UNIT_COUNT - 4}\n .long {kind}\n'
                       for (kind, units), name in records.items())
        cases = [f' mov dword ptr [{P.AUTHORED:#x}],{authored}\n mov dword ptr [{lobby.STORY:#x}],{story}\n mov dword ptr [{P.CONTEXT:#x}],{context}\n mov ebx,{index}\n'
                 f' mov esi,offset {records[kind, units]}\n mov eax,0x1234\n jmp {P.SITE:#x}\n' for authored, story, index, kind, units, context in keys]
        exits = {'next': scenery.NEXT_CONTROLLER, 'human': scenery.HUMAN, 'check': scenery.CONTINUE}
        return [imgemu.run(image, cases, exits, ('mov eax,[regs]', 'mov eax,[regs+12]'), data=data) for image in (self.old, self.new)]

    def test_only_a_disabled_controller_2_with_units_of_the_z22_start_is_newly_skipped(self):
        keys = [(authored, story, index, kind, units, context) for authored in (0, P.Z22, admit_tests.packed('Z23'), 1) for story in (0, 17)
                for index in (0, 1, 2, 3, 17, 38) for kind in (0, 1, 2) for units in (0, 3, 14) for context in (0, 1, 2, 3, 4)]
        old_rows, new_rows = self.run_cases(keys)
        newly = 0
        for key, old, new in zip(keys, old_rows, new_rows):
            authored, story, index, kind, units, context = key
            with self.subTest(authored=authored, story=story, index=index, kind=kind, units=units, context=context):
                self.assertEqual(new['values'], [0x1234, index])                  # EAX and EBX reach the accepted chain as found
                if (authored, context, index, kind) == (P.Z22, P.ENCOUNTER, 2, 0) and units:
                    self.assertEqual((old['exit'], new['exit']), ('check', 'next'))
                    newly += 1
                else:
                    self.assertEqual(new['exit'], old['exit'])
        self.assertEqual(newly, 2 * 2)                                  # two story words, two non-empty unit counts

    def test_the_z22_selector_left_behind_with_the_context_of_a_story_start_is_not_exempted(self):
        """The Z22 word outlives Z22 (a story lobby match bypasses the encounter classifier that clears it): the next story World start reaches the validator
        with the selector still 0x5a16 and the context word of the story (3 for the story slots, 0..2 for the others, as measured natively)."""
        keys = [(P.Z22, story, 2, 0, units, context) for story in (0, 4, 7, 17) for units in (3, 14) for context in (0, 1, 2, 3)]
        old_rows, new_rows = self.run_cases(keys)
        for key, old, new in zip(keys, old_rows, new_rows):
            with self.subTest(key=key):
                self.assertEqual((old['exit'], new['exit']), ('check', 'check'))          # refused as before: the accepted path, not skipped
                self.assertEqual(new['values'], [0x1234, 2])

    def test_the_z22_start_itself_is_exempted(self):
        """Selector Z22 and context 4 (the state both games had at the validator of the native Z22 start): controller 2, kind 0, units: skipped."""
        keys = [(P.Z22, story, 2, 0, units, P.ENCOUNTER) for story in (0, 17) for units in (3, 14)]
        old_rows, new_rows = self.run_cases(keys)
        for key, old, new in zip(keys, old_rows, new_rows):
            with self.subTest(key=key):
                self.assertEqual((old['exit'], new['exit']), ('check', 'next'))
        # and only that controller: its empty record, the human and AI kinds and every other index are untouched
        rest = [(P.Z22, 0, index, kind, units, P.ENCOUNTER) for index, kind, units in ((2, 0, 0), (2, 1, 3), (2, 2, 3), (1, 0, 3), (3, 0, 3), (17, 0, 3), (38, 2, 3))]
        old_rows, new_rows = self.run_cases(rest)
        for key, old, new in zip(rest, old_rows, new_rows):
            with self.subTest(key=key):
                self.assertEqual(new['exit'], old['exit'])

    def test_the_earlier_exemptions_are_kept(self):
        keys = [(authored, story, index, 0, 3, context) for authored in (0, P.Z22) for context in (3, 4) for story, index in ((0, 0), (17, 17), (0, 17), (17, 0), (16, 17))]
        old_rows, new_rows = self.run_cases(keys)
        exits = {key[1:3]: new['exit'] for key, new in zip(keys, new_rows) if key[0] == 0 and key[5] == 3}
        self.assertEqual(exits, {(0, 0): 'next', (17, 17): 'next', (0, 17): 'check', (17, 0): 'next', (16, 17): 'check'})
        for old, new in zip(old_rows, new_rows):
            self.assertEqual(new['exit'], old['exit'])


class Recognizer(unittest.TestCase):
    """The recognizer as shipped on the new image: Z22 admitted in both spellings, Z13 and Z18 refused, everything else as before."""

    @classmethod
    def setUpClass(cls):
        cls.codes = sorted(checkpoint.SPECIAL_LOCATION_NAMES)
        cls.after, cls.old = through(LAYER), before(LAYER)
        cls.page = {'mission': 0x1633442, 'cache': 0x1633455}

    def results(self, image, entry, make):
        return dict(zip(self.codes, admit_tests.recognize(image, self.page[entry], [make(code) for code in self.codes])))

    def test_z22_is_admitted_in_both_spellings_and_only_it_changes(self):
        for entry, make in (('mission', admit_tests.mission_path), ('cache', admit_tests.cache_path)):
            old, new = self.results(self.old, entry, make), self.results(self.after, entry, make)
            for code in self.codes:
                with self.subTest(entry=entry, code=code):
                    if code == 'Z22':
                        self.assertEqual((old[code], new[code]), (0, admit_tests.packed('Z22')))
                    else:
                        self.assertEqual(new[code], old[code])
            self.assertEqual(new['Z18'], 0)

    def test_z13_z18_and_malformed_names_stay_refused(self):
        paths = [f'{admit_tests.MISSION}missionZ13.mis', f'{admit_tests.MISSION}missionZ18.mis', f'{admit_tests.MISSION}missionZ220.mis',
                 f'{admit_tests.MISSION}missionZ2.mis', f'{admit_tests.MISSION}missionZ22.mix', f'{admit_tests.MISSION}missionZ21x.mis']
        got = admit_tests.recognize(self.after, self.page['mission'], paths)
        self.assertEqual(got[0], 0)
        self.assertEqual(got[1], 0)
        for path, value in list(zip(paths, got))[2:]:
            self.assertEqual(value, admit_tests.recognize(self.old, self.page['mission'], [path])[0], path)


if __name__ == '__main__':
    unittest.main()
