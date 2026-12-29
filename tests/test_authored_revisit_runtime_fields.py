"""The revisit validator tolerates only the animation and scheduler fields the native Load is known to rearm; every gameplay property of a retained entity stays exact."""
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import campaign_authored_cache as cache


def graph(kind, properties, *, generation=1):
    table = SimpleNamespace(properties=lambda: [(name, 3, value) for name, value in properties.items()])
    return SimpleNamespace(slots={82: SimpleNamespace(table=table, generation=generation, kind=0)}, classes={0: kind})


class Reopened(unittest.TestCase):
    # Real native door properties: the open or closed state is the animation SEQUENCE (original maps carry sequenceIndex 2 or 3 and no frame), the lock is "Is Locked".
    DOOR = {'EntPath': b'entities/doors/Robot Doors/Robot Door Huge East.ent', 'sequenceIndex': b'\2\0\0\0', 'Is Locked': b'\1', 'Trap': b'\0\0\0\0',
            'sequenceFrame': b'\1\0\0\0'}

    def test_a_door_that_lost_its_animation_frame_is_the_same_door(self):
        # Native Z26 revisit, 2026-11-27: the only difference among 141 retained entities.
        after = {name: value for name, value in self.DOOR.items() if name != 'sequenceFrame'}
        cache.verify_reopened(graph('Door', self.DOOR), graph('Door', after))
        cache.verify_reopened(graph('Door', self.DOOR), graph('Door', {**self.DOOR, 'sequenceFrame': b'\0\0\0\0'}))

    def test_a_door_whose_state_changed_is_refused(self):
        for name, value in (('sequenceIndex', b'\3\0\0\0'), ('Is Locked', b'\0'), ('Trap', b'\1\0\0\0'), ('EntPath', b'entities/doors/other.ent')):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, 'retained native entity state'):
                cache.verify_reopened(graph('Door', self.DOOR), graph('Door', {**self.DOOR, name: value}))
        with self.assertRaisesRegex(ValueError, 'retained native entity state'):
            cache.verify_reopened(graph('Door', self.DOOR), graph('Door', {name: value for name, value in self.DOOR.items() if name != 'sequenceIndex'}))

    def test_the_frame_is_not_tolerated_on_a_class_never_observed_to_lose_it(self):
        container = {'EntPath': b'entities/containers/locker.ent', 'sequenceFrame': b'\1\0\0\0'}
        with self.assertRaisesRegex(ValueError, r'retained native entity state \(Container\.sequenceFrame\)'):       # the refusal names the property
            cache.verify_reopened(graph('Container', container), graph('Container', {'EntPath': container['EntPath']}))

    def test_a_controller_whose_scheduler_was_rearmed_is_the_same_controller(self):
        # Native Z08 revisit, 2026-11-27: the only difference outside the allow-list among 153 retained entities.
        before = {'Player Index': b'\2\0\0\0', 'nextEngineThink': b'\1\0\0\0'}
        cache.verify_reopened(graph('Controller', before), graph('Controller', {**before, 'nextEngineThink': b'\2\0\0\0'}))
        with self.assertRaisesRegex(ValueError, r'retained native entity state \(Controller\.Player Index\)'):
            cache.verify_reopened(graph('Controller', before), graph('Controller', {**before, 'Player Index': b'\3\0\0\0'}))
        with self.assertRaisesRegex(ValueError, r'\(Door\.nextEngineThink\)'):
            cache.verify_reopened(graph('Door', before), graph('Door', {**before, 'nextEngineThink': b'\2\0\0\0'}))

    def test_a_replaced_entity_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'retained native entity identity'):
            cache.verify_reopened(graph('Door', self.DOOR), graph('Door', self.DOOR, generation=2))
        with self.assertRaisesRegex(ValueError, 'retained native entity identity'):
            cache.verify_reopened(graph('Door', self.DOOR), graph('Container', self.DOOR))

    def test_the_accepted_classes_keep_their_fields(self):
        self.assertEqual(cache.REOPEN_RUNTIME_FIELDS['Door'], frozenset({'sequenceFrame'}))
        self.assertIn('sequenceFrame', cache.REOPEN_RUNTIME_FIELDS['Actor'])
        self.assertEqual(cache.UNIVERSAL_RUNTIME_FIELDS, frozenset({'Next Engine Think', 'NextGameThinkLo', 'frame'}))


if __name__ == '__main__':
    unittest.main()
