"""Alpha 04 Hotfix 4 tail layers, run as shipped bytes under qemu-i386 on the composed product image."""
import re
import unittest

from tests.layer_base import before, imgemu, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_conversation_pause_release as P
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_recruits_dismiss_precheck as D
from tools.campaign_session_lifecycle import offset

PAUSE = 'campaign_conversation_pause_release'
DISMISS = 'campaign_recruits_dismiss_precheck'

# name: (entry, saved counter word, saved byte word, close continues, close waits, pops one word)
RELEASES = {
    'bunker': (0xa4467c, 0xa4501c, 0xa45018, 0xa44699, 0xa446fb, False),
    'mission2': (0xb44575, 0xb4501c, 0xb45018, 0xb44592, 0xb445f5, False),
    'mission3': (0xc445c7, 0xc4501c, 0xc45018, 0xc445e4, 0xc4464f, False),
    'bunker second path': (0x15565f2, 0xa4501c, 0xa45018, 0x155660f, 0x1556641, False),
    'mission2 second path': (0x15bc508, 0xb4501c, 0xb45018, 0x15bc525, 0x15bc557, False),
    'mission3 second path': (0x15d9508, 0xc4501c, 0xc45018, 0x15d9525, 0x15d9557, False),
    'mission1 scripted': (0x157019e, 0x1571018, 0x945018, 0x944679, 0x9446e4, True),
    'mission1 ordinary': (0x15701b0, 0x94501c, 0x945018, 0x944679, 0x9446e4, True),
}
# name: (pause saved at admission, pause now, may close).  A pause is (counter World+0x2db, byte World+0x2da).
STATES = {
    'unchanged': ((-1, 0), (-1, 0), True),
    'screen closed since admission': ((0, 1), (-1, 0), True),
    'only the counter fell': ((0, 1), (-1, 1), True),
    'only the byte cleared': ((0, 1), (0, 0), True),
    'two screens closed': ((1, 1), (-1, 0), True),
    'own pause still held': ((-1, 0), (0, 1), False),
    'counter still held': ((-1, 0), (0, 0), False),
    'byte still held': ((-1, 0), (-1, 1), False),
}


def close_results(image, patches=()):
    """{(release, state): True when the close continues}."""
    exits, cases, keys = {}, [], []
    for release, (entry, counter_word, byte_word, go, wait, pops) in RELEASES.items():
        exits[f'{go:x}'], exits[f'{wait:x}'] = go, wait
        for state, (saved, now, _) in STATES.items():
            cases.append(f' mov dword ptr [world+0x2db],{now[0]}\n mov byte ptr [world+0x2da],{now[1]}\n'
                         f' mov dword ptr [{counter_word:#x}],{saved[0]}\n mov dword ptr [{byte_word:#x}],{saved[1]}\n'
                         ' mov ebp,offset world\n' + (' push 0x55555555\n' if pops else '') + f' jmp {entry:#x}\n')
            keys.append((release, state))
    rows = imgemu.run(image, cases, exits, data='world: .zero 0x800\n', patches=patches)
    out = {}
    for (release, state), row in zip(keys, rows):
        go, wait = RELEASES[release][3:5]
        assert row['stack'] == 0 and row['exit'] in (f'{go:x}', f'{wait:x}'), (release, state, row)
        out[release, state] = row['exit'] == f'{go:x}'
    return out


class PauseReleaseStructure(unittest.TestCase):
    def test_changes_fourteen_branch_bytes_only(self):
        old, new = before(PAUSE), through(PAUSE)
        self.assertEqual(len(new), len(old))
        changed = {i for i in range(len(old)) if new[i] != old[i]}
        self.assertEqual(changed, {offset(old, address, 1) for address, _ in P.HOOK_SPANS})
        self.assertEqual(len(changed), 14)
        self.assertEqual({old[i] for i in changed}, {0x75})
        self.assertEqual(sorted(new[i] for i in changed), [0x77] * 7 + [0x7f] * 7)

    def test_no_release_compare_is_left_exact_anywhere_in_the_image(self):
        compare = re.compile(rb'\x0f\xb6[\x80-\x87]\xda\x02\x00\x00\x3b\x05....(.)', re.S)
        self.assertEqual([m.group(1) for m in compare.finditer(before(PAUSE))], [b'\x75'] * 7)
        self.assertEqual([m.group(1) for m in compare.finditer(through(PAUSE))], [b'\x77'] * 7)

    def test_registered(self):
        self.assertIn(P, product.LAYERS)
        self.assertTrue(set(P.HOOK_SPANS) <= set(product.hook_spans()))

    def test_a_second_application_is_refused(self):
        with self.assertRaises(ValueError):
            P._append(through(PAUSE))


class PauseReleaseBehaviour(unittest.TestCase):
    def test_closes_unless_a_pause_above_the_saved_level_remains(self):
        for (release, state), closed in close_results(through(PAUSE)).items():
            with self.subTest(release=release, state=state):
                self.assertEqual(closed, STATES[state][2])

    def test_before_the_layer_only_the_exact_saved_state_closed(self):
        for (release, state), closed in close_results(before(PAUSE)).items():
            with self.subTest(release=release, state=state):
                self.assertEqual(closed, state == 'unchanged')

    def test_each_branch_matters(self):
        image = through(PAUSE)
        counter = [a for a, _ in P.HOOK_SPANS if image[offset(image, a, 1)] == 0x7f]
        byte = [a for a, _ in P.HOOK_SPANS if image[offset(image, a, 1)] == 0x77]
        mutants = {
            'counter left exact': ([(a, b'\x75') for a in counter], 'only the counter fell'),
            'byte left exact': ([(a, b'\x75') for a in byte], 'only the byte cleared'),
            'counter unsigned': ([(a, b'\x77') for a in counter], 'screen closed since admission'),
            'counter unchecked': ([(a, b'\x90\x90') for a in counter], 'counter still held'),
            'byte unchecked': ([(a, b'\x90\x90') for a in byte], 'byte still held'),
        }
        for label, (patches, state) in mutants.items():
            results = close_results(image, patches=patches)
            for release in RELEASES:
                with self.subTest(mutant=label, release=release):
                    self.assertNotEqual(results[release, state], STATES[state][2])


REFUSED, CHAIN, DIRECT = 0x15f41ad, 0x15f420d, 0x15f421c
REQUEST = 0x15f41ee                              # after the request's own validity checks
ROSTER_IDS, ACTORS, OWNERS = 0xd12080, 0xd120a0, 0xd120c0
# (owner, hit points, vehicle word, expected exit)
DISMISSALS = (
    (38, 40, 0, CHAIN),                          # Guest soldier on foot: reassign, then dismiss
    (38, 40, 370, REFUSED),                      # Guest soldier in a vehicle: nothing happens
    (38, 40, 0x100, REFUSED),                    # the whole word is the seat
    (38, 40, 1, REFUSED),
    (38, 0, 370, DIRECT),                        # dead: no reassignment step, the backend decides
    (1, 40, 370, DIRECT),                        # Host soldier: no reassignment step, the backend refuses the seat
    (1, 40, 0, DIRECT),
)


def dismiss_results(image, patches=()):
    cases = []
    for owner, health, seat, _ in DISMISSALS:
        cases.append(f' mov dword ptr [{OWNERS + 8:#x}],{owner}\n mov dword ptr [{ACTORS + 8:#x}],offset actor\n'
                     f' mov dword ptr [actor+0x281],{health}\n mov word ptr [actor+0x195],{seat}\n'
                     f' mov dword ptr [{D.CONTINUATION_TARGET:#x}],0\n mov edi,2\n mov eax,0x2110008\n jmp {REQUEST:#x}\n')
    rows = imgemu.run(image, cases, {'refused': REFUSED, 'chain': CHAIN, 'direct': DIRECT},
                      (f' mov eax,[{D.CONTINUATION_TARGET:#x}]',), data='actor: .zero 0x800\n', patches=patches)
    names = {'refused': REFUSED, 'chain': CHAIN, 'direct': DIRECT}
    return [(names[row['exit']], row['stack'], row['values'][0]) for row in rows]


class DismissPrecheck(unittest.TestCase):
    def test_changes_only_its_span_and_appends_one_page(self):
        old, new = before(DISMISS), through(DISMISS)
        self.assertEqual(len(new), len(old) + 4096)
        at = offset(old, D.SITE, len(D.OLD))
        self.assertTrue({i for i in range(0x1000, len(old)) if new[i] != old[i]} <= set(range(at, at + len(D.OLD))))
        _, patches = D.plan(old)
        self.assertEqual([(a, len(d)) for a, d in patches], list(D.HOOK_SPANS))

    def test_registered(self):
        self.assertIn(D, product.LAYERS)
        self.assertTrue(set(D.HOOK_SPANS) <= set(product.hook_spans()))

    def test_a_second_application_is_refused(self):
        with self.assertRaises(ValueError):
            D._append(through(DISMISS))

    def test_a_seated_guest_soldier_is_refused_before_any_change(self):
        for case, (reached, stack, requested) in zip(DISMISSALS, dismiss_results(through(DISMISS))):
            with self.subTest(case=case):
                self.assertEqual((reached, stack), (case[3], 0))
                self.assertEqual(requested, 0x2110008 if case[3] == CHAIN else 0)

    def test_before_the_layer_the_seated_guest_soldier_was_reassigned(self):
        reached = [r for r, _, _ in dismiss_results(before(DISMISS))]
        self.assertEqual(reached[1], CHAIN)

    def test_the_seat_check_is_needed(self):
        image = through(DISMISS)
        address = hotfix.jump_target(image, D.SITE)
        check = ' cmp word ptr [esi+0x195],0\n jne refuse\n'
        self.assertIn(check, D.source())
        for label, replacement in (('removed', ''), ('low byte only', ' cmp byte ptr [esi+0x195],0\n jne refuse\n')):
            machine, _ = emitter.assemble(D.source().replace(check, replacement), address, 'precheck')
            reached = [r for r, _, _ in dismiss_results(image, patches=((address, machine),))]
            with self.subTest(mutant=label):
                self.assertNotEqual(reached, [case[3] for case in DISMISSALS])


class EarlierCandidates(unittest.TestCase):
    """Moving the image pin must not orphan records written by an earlier Hotfix 4 candidate (Sol round 8)."""

    def test_every_image_this_branch_pinned_is_still_an_accepted_producer(self):
        from tools import campaign_roster_format as roster
        for pinned in ('cae97433', 'b85327d0', '3b8cbd26', '5b63ffca', '1c912dbe', 'd8f90bbc'):
            with self.subTest(image=pinned):
                self.assertEqual(sum(image.startswith(pinned) for image in roster.COLD_MAP_IMAGES), 1)


if __name__ == '__main__':
    unittest.main()
