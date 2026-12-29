"""Z08's ally on the player's team: the launcher admits only the game's observed moves of that controller and keeps the map's authored team in the co-op World."""
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tests')]
from test_authored_controller_gate import ARCHIVE, saved_rows, with_team
from tools import campaign_authored_aliases as aliases
from tools import mission_random_encounter_continuation as encounter

NATIVE = encounter.native


def base(code, archive):
    for spelling in ('mission', 'Mission'):
        try:
            return encounter._original_base(archive, f'campaigns/missions/special/{spelling}{code}.mis')
        except KeyError:
            continue
    raise KeyError(code)


class AllySeat(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not ARCHIVE.is_file():
            raise AssertionError('the original campaign archive is required (not skipped)')
        cls.archive = ARCHIVE.read_bytes()

    def check(self, code, rows):
        return encounter._check_authored_controllers(base(code, self.archive), rows)

    def test_z08_is_the_only_original_with_a_non_player_controller_on_the_players_team(self):
        found = {}
        for code in aliases.CODES + ('Z18',):
            moved = [(row['name'], index) for index, row in enumerate(saved_rows(code, self.archive))
                     if index >= 2 and struct.unpack_from('<H', row['pinfo'], 13)[0] == 1]
            if moved:
                found[code] = moved
        self.assertEqual(found, {'Z08': [('Riddock', 2)]})

    def test_unchanged_originals_pass_and_nothing_is_reseated(self):
        for code in aliases.CODES:
            with self.subTest(code=code):
                self.assertEqual(self.check(code, saved_rows(code, self.archive)), ())

    def test_the_two_observed_engine_results_are_admitted(self):
        rows = saved_rows('Z08', self.archive)
        for team in (2, 3):
            with self.subTest(team=team):
                self.assertEqual(self.check('Z08', with_team(rows, 2, team)), (2,))

    def test_any_other_team_kind_or_controller_is_refused(self):
        rows = saved_rows('Z08', self.archive)
        for team in (0, 4, 5, 6, 7, 8):
            with self.subTest(team=team), self.assertRaisesRegex(ValueError, 'differ from the original base'):
                self.check('Z08', with_team(rows, 2, team))
        with self.assertRaises(ValueError):
            self.check('Z08', with_team(rows, 2, 3, kind=2))                       # the ally became a human controller
        renamed = with_team(rows, 2, 3)
        renamed[2]['name'] = 'Stranger'
        with self.assertRaises(ValueError):
            self.check('Z08', renamed)
        for other in (3, 4, 5):                                                    # a controller the map places elsewhere may not move
            with self.subTest(controller=other), self.assertRaises(ValueError):
                self.check('Z08', with_team(rows, other, 2))
        with self.assertRaises(ValueError):
            self.check('Z08', with_team(with_team(rows, 2, 3), 3, 2))              # an admitted move does not excuse another
        with self.assertRaises(ValueError):
            self.check('Z26', with_team(saved_rows('Z26', self.archive), 2, 2 if struct.unpack_from('<H', saved_rows('Z26', self.archive)[2]['pinfo'], 13)[0] != 2 else 3))

    def test_a_revisit_admits_only_the_teams_the_maps_own_triggers_assign(self):
        # Native Z08 revisit: the first visit's triggers had moved Deathclaws 1 and 3 to team two.
        rows = saved_rows('Z08', self.archive)
        after = with_team(with_team(rows, 3, 2), 5, 2)
        with self.assertRaises(ValueError):
            self.check('Z08', after)                                               # a first visit has fired no trigger yet
        check = lambda saved, code='Z08': encounter._check_authored_controllers(base(code, self.archive), saved, revisit=True)
        self.assertEqual(check(after), ())
        self.assertEqual(check(with_team(after, 2, 3)), (2,))                      # together with the moved ally
        for controller, team in ((3, 4), (3, 6), (4, 3), (2, 4), (0, 2), (1, 2)):
            with self.subTest(controller=controller, team=team), self.assertRaises(ValueError):
                check(with_team(rows, controller, team))
        renamed = [dict(row) for row in after]
        renamed[3]['name'] = 'Stranger'
        with self.assertRaises(ValueError):
            check(renamed)
        with self.assertRaises(ValueError):
            check(with_team(saved_rows('Z26', self.archive), 2, 6), 'Z26')         # a map without such an action admits nothing new

    def test_the_originals_team_changing_maps_are_the_surveyed_ones(self):
        found = {}
        for code in aliases.CODES + ('Z18',):
            changes = encounter.authored_team_changes(NATIVE.m.parse(base(code, self.archive)))
            if changes:
                found[code] = {index: sorted(teams) for index, teams in changes.items()}
        self.assertEqual(sorted(found), ['Z03', 'Z04', 'Z08', 'Z18'])
        # Z25 also has a "Change Team" action, but its target name ("Team 2") is no team of that map; what the game then stores is not observed, so nothing is admitted for it.
        self.assertEqual(encounter.authored_team_changes(NATIVE.m.parse(base('Z25', self.archive))), {})
        self.assertEqual(found['Z08'], {3: [2], 4: [2], 5: [2]})
        for code, changes in found.items():
            rows = saved_rows(code, self.archive)
            for index, teams in changes.items():
                for team in teams:
                    with self.subTest(code=code, controller=index, team=team):
                        self.assertEqual(encounter._check_authored_controllers(base(code, self.archive), with_team(rows, index, team), revisit=True), ())

    def test_reseating_writes_the_authored_team_and_nothing_else(self):
        raw = base('Z08', self.archive)
        world = NATIVE.m.parse(raw)
        starts = NATIVE.coop.team._positions(world.payload, NATIVE.PLAYER)
        rows, _ = NATIVE.players(world.payload, starts[0] - 4, len(starts))
        at = rows[2]['end'] - 12 - 47 + 13
        self.assertEqual(struct.unpack_from('<H', world.payload, at)[0], 1)
        moved = NATIVE.replace(world.payload, [(at, at + 2, struct.pack('<H', 3))])
        save = b'<saveh>\x002\0' + NATIVE.pack(world, moved)
        seated = encounter._seat_moved_allies(save, (2,))
        self.assertTrue(seated.startswith(b'<saveh>\x002\0<world>\0'))
        after = NATIVE.native.saved_world(seated).payload
        self.assertEqual([i for i in range(len(moved)) if moved[i] != after[i]], [at])
        self.assertEqual((len(after), struct.unpack_from('<H', after, at)[0]), (len(moved), 1))
        self.assertEqual(after, world.payload)                                     # exactly the original map's bytes again
        after_rows, _ = NATIVE.players(after, starts[0] - 4, len(starts))
        self.assertEqual([r['name'] for r in after_rows], [r['name'] for r in rows])
        untouched = b'<saveh>\x002\0' + NATIVE.pack(world, world.payload)          # a controller still on team one is not one the check hands over
        with self.assertRaises(ValueError):
            encounter._seat_moved_allies(untouched, (2,))


if __name__ == '__main__':
    unittest.main()
