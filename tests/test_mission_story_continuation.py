"""Offline tests of the M4-M9 co-op base adapters against the genuine original mission files."""
import unittest

from tools import mission_story_continuation as c
from tools import mission_story_audit as audit


class StoryBase(unittest.TestCase):
    def test_sequence_is_the_owner_sequence(self):
        self.assertEqual([s.stem for s in sorted(c.STORY.values(), key=lambda s: s.number)],
                         ['mission04', 'mission05', 'mission06', 'mission07', 'mission09', 'mission10', 'mission08',
                          'mission11', 'mission12', 'mission15', 'mission16', 'mission17', 'mission19',
                          'mission21', 'mission22', 'mission23', 'mission24', 'mission25', 'mission26'])
        self.assertEqual(c.STORY['mission08'].number, 10)  # Springfield is the optional bonus mission, outside the sequence
        self.assertEqual(dict(zip(audit.SEQUENCE, audit.STORY))['M8'], 'mission09')

    def test_pins_match_the_installed_originals(self):
        for story in c.STORY.values():
            info = audit.audit(story.stem)
            self.assertEqual(info['sha256'], story.sha256, story.stem)
            self.assertEqual(info['controller_count'], story.controllers, story.stem)
            self.assertEqual(info['trigger_count'], story.triggers, story.stem)
            self.assertEqual(info['mph']['offset'], story.mph_offset, story.stem)
            self.assertEqual(tuple(info['mph']['names']), story.names, story.stem)
            self.assertEqual(info['controllers'][1]['name'], story.host)
            self.assertEqual(info['controllers'][1]['kind'], 2)

    def test_co_op_team_missions_get_the_guest_seat(self):
        for story in (s for s in c.STORY.values() if not s.shared_team):
            raw = c.original(story)
            base, names = c.base_bytes(raw, story)
            self.assertEqual(len(names), 7)
            parsed = c.m.parse(base)
            vectors, at, mode, maximum = c.coop.team._mph(parsed.payload)
            values = [[v for _, v in row] for row in vectors]
            self.assertEqual(values[0], list(story.names) + ['Co-op BOS'])
            self.assertEqual(values[1], list(story.teams) + [8])
            self.assertEqual(values[2:], [[story.host, 'Guest'], [1, 38], [1, 8], [0, 0]])
            self.assertEqual((mode, maximum), (2, 2))  # derived base: co-op lobby mode, two humans
            # the body after the MPH header is byte-identical to the original
            original = c.m.parse(raw).payload
            o_at = c.coop.team._mph(original)[1]
            self.assertEqual(parsed.payload[at + 8:], original[o_at + 8:])
            self.assertEqual(c.team_names(parsed.payload), c.team_names(original))

    def test_shared_team_policy(self):
        # M5/M6/M8 occupy team 8 in their own scripts; M7 Mardin and M9 Jefferson are shared by policy (Astra review: their scripts
        # count / re-align the BOS team); M4 Macomb for its human-boarded Hummer (vehicle-capable identity)
        self.assertEqual({s.stem for s in c.STORY.values() if s.shared_team},
                         {'mission04', 'mission05', 'mission06', 'mission07', 'mission09', 'mission10', 'mission08',
                          'mission11', 'mission12', 'mission15', 'mission16', 'mission17', 'mission19',
                          'mission21', 'mission22', 'mission23', 'mission24', 'mission25', 'mission26'})
        self.assertEqual({s.stem for s in c.STORY.values() if s.shared_team and s.team8_free},
                         {'mission04', 'mission07', 'mission10', 'mission11', 'mission12', 'mission16', 'mission19',
                          'mission21', 'mission22', 'mission23', 'mission24', 'mission26'})      # M16-M20: not mission25 (team 8 is used)

    def test_shared_team_missions_use_the_shared_team_variant(self):
        for story in (s for s in c.STORY.values() if s.shared_team):
            raw = c.original(story)
            self.assertEqual(c.team_names(c.m.parse(raw).payload)[8] != 'Team 8', not story.team8_free, story.place)
            base, names = c.base_bytes(raw, story)
            parsed = c.m.parse(base)
            values = [[v for _, v in row] for row in c.coop.team._mph(parsed.payload)[0]]
            # no Co-op BOS team is added: the Guest is a second human on the Host's team 1
            self.assertEqual(values[0], list(story.names))
            self.assertEqual(values[1], list(story.teams))
            self.assertEqual(values[2:], [[c.lobby_host(story), 'Guest'], [1, 38], [1, 1], [0, 0]])
            self.assertEqual(c.team_names(parsed.payload), c.team_names(c.m.parse(raw).payload))
            self.assertEqual(c.saved_mission(story).guest_team, 1)

    def test_co_op_team_missions_keep_the_coop_team(self):
        for story in (s for s in c.STORY.values() if not s.shared_team):
            self.assertEqual(c.saved_mission(story).guest_team, 8)

    def test_team8_pin_must_match_the_file(self):
        import dataclasses
        wrong = dataclasses.replace(c.STORY['mission05'], team8_free=True)
        with self.assertRaisesRegex(ValueError, 'team 8 occupancy'):
            c.base_bytes(c.original(wrong), wrong)

    def test_wrong_file_is_refused(self):
        macomb, mardin = c.STORY['mission04'], c.STORY['mission07']
        with self.assertRaises(ValueError):
            c.base_bytes(c.original(mardin), macomb)
        with self.assertRaises(ValueError):
            c.base_bytes(audit.archive_bytes('mission04'), macomb)  # the unpatched archive copy is not pinned

    def test_descriptor_feeds_the_saved_world_overlay(self):
        for story in c.STORY.values():
            mission = c.saved_mission(story)
            self.assertEqual((mission.controller_count, mission.original_trigger_count, mission.host_name),
                             (story.controllers, story.triggers, story.host))
            self.assertEqual(mission.source_path, story.source_path)


if __name__ == '__main__':
    unittest.main()
