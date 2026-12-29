"""The Host worker's controller-seat gate must admit every supported authored base and still protect the shared seats."""
import struct
import unittest
from pathlib import Path

from tools import campaign_authored_aliases as aliases
from tools import mission_random_encounter_continuation as encounter

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / 'game/app/core/Mis-Main_0.bos'
NATIVE = encounter.native


def saved_rows(code, archive):
    """Controller rows of an original base as the native Host saves them: its seat claimed on team one."""
    for spelling in ('mission', 'Mission'):
        try:
            base = encounter._original_base(archive, f'campaigns/missions/special/{spelling}{code}.mis')
            break
        except KeyError:
            continue
    world = NATIVE.m.parse(base)
    starts = NATIVE.coop.team._positions(world.payload, NATIVE.PLAYER)
    rows, _ = NATIVE.players(world.payload, starts[0] - 4, len(starts))
    rows = [dict(row, pinfo=bytearray(row['pinfo'])) for row in rows]
    rows[1]['claimed'] = 1
    struct.pack_into('<H', rows[1]['pinfo'], 13, 1)
    return rows


def with_team(rows, index, team, kind=None):
    rows = [dict(row, pinfo=bytearray(row['pinfo'])) for row in rows]
    struct.pack_into('<H', rows[index]['pinfo'], 13, team)
    if kind is not None:
        rows[index]['kind'] = kind
    return rows


class AuthoredControllerGate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not ARCHIVE.is_file():
            raise unittest.SkipTest('original campaign archive not present')
        cls.archive = ARCHIVE.read_bytes()

    def test_every_supported_original_base_passes_the_gate(self):
        # Z08 (kind-one scenery) and Z11, Z22, Z24 (scenery on team two) failed the earlier narrow whitelist.
        self.assertEqual(len(aliases.CODES), 29)
        for code in aliases.CODES:
            with self.subTest(code=code):
                encounter.check_controller_seats(saved_rows(code, self.archive), authored=True)

    def test_landscapes_keep_the_strict_stock_shape(self):
        rows = saved_rows('Z11', self.archive)
        with self.assertRaises(ValueError):
            encounter.check_controller_seats(rows, authored=False)
        rows = saved_rows('T04', self.archive)
        encounter.check_controller_seats(rows, authored=True)

    def test_shared_seats_stay_reserved(self):
        rows = saved_rows('Z02', self.archive)
        npc = len(rows) - 1
        for team in (1, 8):
            with self.subTest(npc_team=team), self.assertRaises(ValueError):
                encounter.check_controller_seats(with_team(rows, npc, team) if team == 8
                                                 else with_team(rows, 0, team), authored=True)
        with self.assertRaises(ValueError):
            encounter.check_controller_seats(with_team(rows, 1, 8), authored=True)

    def test_claimed_npc_controller_is_refused(self):
        rows = saved_rows('Z02', self.archive)
        rows[-1]['claimed'] = 1
        with self.assertRaises(ValueError):
            encounter.check_controller_seats(rows, authored=True)


if __name__ == '__main__':
    unittest.main()
