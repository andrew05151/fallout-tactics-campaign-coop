"""V1.1 ``campaign_window_wait_notice``: what either player's banner says while the partner's message window holds the World (whole image, qemu)."""
import struct
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_refusal_notice as notice
from tools import campaign_window_wait_notice as layer
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_window_wait_notice')
EVAL = 0xd2c3f8                                          # the faked earlier answer of the banner chain
DATA = 'world: .zero 0x800\nworld2: .zero 0x800\ngame: .zero 0x400\nsaid: .long 0\n'
RECORD = (' mov eax,[said]', f' mov eax,[{layer.WATCH_KIND:#x}]')
NONE, MAP, STALLED, NO_WORD, WAIT = 0, 1, 2, 3, notice.WAIT


def state(*, kind=NONE, coop=1, j=1, mode=0, load=0, popup=0, armed=0, own=0, acked=0, hold_world='world', guest=0,
          guest_world='world', reported=0):
    """A game in a mission: the earlier answer ``kind`` and the words of the two holds."""
    return (f' mov dword ptr [{layer.COOP:#x}],{coop}\n mov dword ptr [{layer.J:#x}],{j}\n'
            f' mov dword ptr [{layer.LOAD_ARMED:#x}],{load}\n mov dword ptr [{layer.WORLD:#x}],offset world\n'
            f' mov dword ptr [{layer.GAME:#x}],offset game\n mov dword ptr [game],{layer.GAME_VTABLE:#x}\n'
            f' mov dword ptr [game+{layer.MODE:#x}],{mode}\n mov dword ptr [{layer.POPUP:#x}],{popup}\n'
            f' mov dword ptr [{layer.W:#x}],offset {hold_world}\n mov dword ptr [{layer.ARMED:#x}],{armed}\n'
            f' mov dword ptr [{layer.OWN:#x}],{own}\n mov dword ptr [{layer.ACKED:#x}],{acked}\n'
            f' mov dword ptr [{layer.GUEST_OPEN:#x}],{guest}\n mov dword ptr [{layer.GUEST_WORLD:#x}],offset {guest_world}\n'
            f' mov dword ptr [{layer.REPORTED:#x}],{reported}\n'
            f' mov dword ptr [{layer.WATCH_KIND:#x}],2\n mov dword ptr [{EVAL:#x}],{kind}\n')


def run(states):
    previous = hotfix.jump_target(BEFORE, layer.KIND_SITE)
    wrapper = hotfix.jump_target(AFTER, layer.KIND_SITE)
    cases = [state(**s) + f' mov eax,{wrapper:#x}\n call eax\n mov [said],eax\n' for s in states]
    rows = imgemu.run(AFTER, cases, {}, RECORD, data=DATA, patches=((previous, b'\xa1' + struct.pack('<I', EVAL) + b'\xc3'),))
    assert all(row['stack'] == 0 for row in rows)
    return [row['values'] for row in rows]


class Structure(unittest.TestCase):
    def test_one_call_and_one_page(self):
        at = offset(BEFORE, layer.KIND_SITE, 5)
        changed = {i for i in range(0x1000, len(BEFORE)) if AFTER[i] != BEFORE[i]}
        self.assertTrue(changed <= set(range(at, at + 5)), sorted(changed)[:8])
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)
        with self.assertRaises(ValueError):
            layer._append(AFTER)

    def test_every_hold_word_is_proved_by_the_code_that_owns_it(self):
        layer.verify(BEFORE)
        for name in ('W', 'ARMED', 'OWN', 'ACKED', 'GUEST_OPEN', 'GUEST_WORLD', 'REPORTED'):
            with self.subTest(word=name):
                saved = getattr(layer, name)
                setattr(layer, name, saved + 0x40000)
                try:
                    with self.assertRaises(ValueError):
                        layer.verify(BEFORE)
                finally:
                    setattr(layer, name, saved)


class Banner(unittest.TestCase):
    def check(self, given, shown):
        for case, values in zip(given, run(given)):
            with self.subTest(**case):
                self.assertEqual(values, shown(case))

    def test_the_partner_has_not_closed_the_shared_window(self):
        self.check([{'armed': 1, 'own': 1}, {'armed': 4, 'own': 4, 'acked': 3}, {'armed': 1, 'own': 1, 'j': 0},
                    {'armed': 1, 'own': 1, 'j': 11}, {'armed': 1, 'own': 1, 'mode': 14}, {'armed': 1, 'own': 1, 'kind': STALLED}],
                   lambda case: [WAIT, 0])

    def test_the_guest_has_a_window_that_the_host_does_not(self):
        self.check([{'guest': 1}, {'guest': 1, 'j': 0}, {'guest': 1, 'armed': 2, 'own': 2, 'acked': 2}, {'guest': 1, 'kind': STALLED}],
                   lambda case: [WAIT, 0])

    def test_nothing_new_without_a_hold_or_with_an_own_window(self):
        self.check([{}, {'kind': STALLED}, {'armed': 3, 'own': 3, 'acked': 3}, {'guest': 0}, {'guest': 1, 'guest_world': 'world2'},
                    {'armed': 1, 'own': 1, 'hold_world': 'world2'}, {'armed': 1}, {'armed': 2, 'own': 1, 'acked': 1, 'guest': 1},
                    {'armed': 1, 'own': 1, 'popup': 5}, {'guest': 1, 'popup': 5}],
                   lambda case: [case.get('kind', NONE), 2])

    def test_only_in_a_mission_in_play_outside_a_transition_and_a_load(self):
        self.check([dict({'armed': 1, 'own': 1, 'guest': 1}, **change) for change in
                    ({'coop': 0}, {'load': 1}, {'j': 2}, {'j': 3}, {'j': 10}, {'mode': 1}, {'mode': 2}, {'mode': 6}, {'mode': 11},
                     {'mode': 12})], lambda case: [NONE, 2])

    def test_a_guest_reading_its_own_window_is_not_told_that_the_host_is_saving(self):
        self.check([{'popup': 5, 'reported': 1, 'kind': STALLED}, {'popup': 5, 'reported': 1, 'kind': STALLED, 'mode': 14}],
                   lambda case: [NONE, 0])
        self.check([{'popup': 5, 'reported': 0, 'kind': STALLED}, {'popup': 0, 'reported': 1, 'kind': STALLED},
                    {'popup': 5, 'reported': 1, 'kind': NONE}, {'popup': 5, 'reported': 1, 'kind': MAP},
                    {'popup': 5, 'reported': 1, 'kind': STALLED, 'mode': 2}], lambda case: [case['kind'], 2])

    def test_other_banners_are_not_replaced(self):
        self.check([{'armed': 1, 'own': 1, 'guest': 1, 'kind': kind} for kind in (MAP, NO_WORD, 9, 10, WAIT, 41)],
                   lambda case: [case['kind'], 2])


if __name__ == '__main__':
    unittest.main()
