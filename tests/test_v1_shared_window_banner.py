"""Release V1 ``campaign_shared_window_banner``: what the Guest's banner says while a shared window holds the World (whole image, qemu)."""
import struct
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_refusal_notice as notice
from tools import campaign_shared_window_banner as layer
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_shared_window_banner')
EVAL = 0xd2c3f8                                          # the faked earlier answer of the banner chain
DATA = 'world: .zero 0x800\nworld2: .zero 0x800\ngame: .zero 0x400\nsaid: .long 0\n'
RECORD = (' mov eax,[said]', f' mov eax,[{layer.WATCH_KIND:#x}]')
NONE, MAP, STALLED, NO_WORD, WAIT = 0, 1, 2, 3, notice.WAIT


def state(*, kind=STALLED, coop=1, party=2, j=1, mode=0, load=0, film=0, film_world='world', armed=0, own=0, acked=0,
          hold_world='world', start=0, start_world='world'):
    """A Guest in a mission: the earlier answer ``kind`` and the words of the three holds."""
    return (f' mov dword ptr [{layer.COOP:#x}],{coop}\n mov dword ptr [{layer.J:#x}],{j}\n mov dword ptr [{layer.J + 4:#x}],{party}\n'
            f' mov dword ptr [{layer.LOAD_ARMED:#x}],{load}\n mov dword ptr [{layer.WORLD:#x}],offset world\n'
            f' mov dword ptr [{layer.GAME:#x}],offset game\n mov dword ptr [game],{layer.GAME_VTABLE:#x}\n'
            f' mov dword ptr [game+{layer.MODE:#x}],{mode}\n'
            f' mov dword ptr [{layer.FILM:#x}],{film}\n mov dword ptr [{layer.FILM + 4:#x}],offset {film_world}\n'
            f' mov dword ptr [{layer.W:#x}],offset {hold_world}\n mov dword ptr [{layer.ARMED:#x}],{armed}\n'
            f' mov dword ptr [{layer.OWN:#x}],{own}\n mov dword ptr [{layer.ACKED:#x}],{acked}\n'
            f' mov dword ptr [{layer.BRIEFING:#x}],{start}\n mov dword ptr [{layer.BRIEFING_WORLD:#x}],offset {start_world}\n'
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
        for name in ('W', 'ARMED', 'OWN', 'ACKED', 'FILM', 'BRIEFING', 'BRIEFING_WORLD'):
            with self.subTest(word=name):
                saved = getattr(layer, name)
                setattr(layer, name, saved + 0x40000)
                try:
                    with self.assertRaises(ValueError):
                        layer.verify(BEFORE)
                finally:
                    setattr(layer, name, saved)


class Banner(unittest.TestCase):
    def check(self, cases):
        for (given, shown), values in zip(cases, run([given for given, _ in cases])):
            with self.subTest(**given):
                self.assertEqual(values[0], shown)

    def test_without_a_hold_the_earlier_answer_stands(self):
        self.check([({'kind': kind}, kind) for kind in (NONE, MAP, STALLED, NO_WORD, 9, WAIT, 41)]
                   + [({'armed': 3, 'own': 3, 'acked': 3}, STALLED), ({'film': 0}, STALLED), ({'start': 5}, STALLED),
                      ({'start': 1}, STALLED)])

    def test_the_own_window_or_film_takes_the_stalled_banner_away(self):
        for values in run([{'armed': 1}, {'armed': 4, 'own': 3, 'acked': 4}, {'film': 1}, {'start': 3},
                           {'armed': 1, 'kind': NONE}]):
            self.assertEqual(values, [NONE, 0])                 # and the stall measurement starts again

    def test_a_closed_window_with_the_partner_still_reading_says_wait(self):
        for values in run([{'armed': 1, 'own': 1}, {'armed': 4, 'own': 4, 'acked': 3}, {'film': 2}, {'film': 3},
                           {'armed': 1, 'own': 1, 'kind': NONE}]):
            self.assertEqual(values, [WAIT, 0])

    def test_other_banners_are_not_replaced(self):
        self.check([({'armed': 1, 'own': 1, 'kind': kind}, kind) for kind in (MAP, NO_WORD, 9, 10, 41, 43)])

    def test_words_of_another_world_say_nothing(self):
        self.check([({'armed': 1, 'hold_world': 'world2'}, STALLED), ({'film': 1, 'film_world': 'world2'}, STALLED),
                    ({'film': 2, 'film_world': 'world2'}, STALLED), ({'start': 3, 'start_world': 'world2'}, STALLED)])

    def test_a_film_that_waits_for_the_partner_says_so_to_either_player_and_without_a_join_record(self):
        for given in ({'party': 1}, {'party': 1, 'j': 0, 'kind': NONE}, {'party': 0, 'j': 0, 'kind': NONE}, {'j': 0}, {'j': 2}):
            for film in (2, 3):
                with self.subTest(film=film, **given):
                    self.assertEqual(run([dict(given, film=film)])[0], [WAIT, 0])
        # a film still playing, a finished hold or another World's film say nothing new to the Host or without a join record
        for given in ({'party': 1, 'film': 1}, {'j': 0, 'party': 0, 'film': 1}, {'party': 1, 'film': 0},
                      {'party': 1, 'film': 2, 'film_world': 'world2'}, {'party': 1, 'film': 2, 'mode': 12},
                      {'party': 1, 'film': 2, 'coop': 0}):
            with self.subTest(**given):
                self.assertEqual(run([given])[0], [STALLED, 2])

    def test_only_a_guest_in_a_mission_in_play_mode_and_not_armed_by_a_load(self):
        hold = {'armed': 1, 'own': 1}
        for given in ({'coop': 0}, {'party': 1}, {'j': 2}, {'j': 0}, {'mode': 12}, {'mode': 11}, {'mode': 6}, {'load': 1}):
            with self.subTest(**given):
                self.assertEqual(run([dict(hold, **given)])[0], [STALLED, 2])
        self.assertEqual(run([dict(hold, mode=14)])[0], [WAIT, 0])


if __name__ == '__main__':
    unittest.main()
