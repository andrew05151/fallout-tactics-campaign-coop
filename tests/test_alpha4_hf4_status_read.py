"""Alpha 04 Hotfix 4: a status read that keeps failing shows up in the log.

Human playtest 2026-12-10: the Guest launcher logged "Snapshot byte/time budget" once and then nothing for twenty
minutes, across the departure that failed, because identical records are dropped.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'packaging/alpha02'))
import alpha02_launch as launch                    # noqa: E402

BUDGET = 'Snapshot byte/time budget'


class Clock:
    now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class Records:
    enabled, began, seconds, debug, watch = True, 0, 10 ** 9, False, None

    def __init__(self):
        self.events = []

    def transfer_timing(self, value):
        pass

    def emit(self, topic, value, force=False):
        self.events.append((topic, value, force))

    def snapshot(self, value):
        pass


class Workers:
    role = 'guest'

    def __init__(self):
        self.serviced = self.observed = 0

    def service(self, process, report):
        self.serviced += 1

    def observe(self, value, report):
        self.observed += 1


def run(seconds, succeeds=lambda now: False):
    """Supervise a game for ``seconds`` of fake time; the status read succeeds when ``succeeds(now)``."""
    clock, records, workers = Clock(), Records(), Workers()

    def snapshot(process, role):
        if succeeds(clock.now):
            return {}
        raise ValueError(BUDGET)

    process = mock.Mock()
    process.alive = lambda: clock.now < seconds
    with mock.patch.object(launch, 'time', clock), mock.patch.object(launch.observer, 'snapshot', snapshot), \
            mock.patch.object(launch.observer.delivery, 'snapshot', lambda memory: {}), \
            mock.patch.object(launch, 'exit_code', lambda child: 0):
        launch.supervise(mock.Mock(), process, workers, records)
    return records.events, workers


class SustainedFailure(unittest.TestCase):
    def still_failing(self, events):
        return [value for topic, value, force in events if topic == 'state_observation_still_failing' and force]

    def test_it_is_reported_once_a_minute_with_a_count(self):
        events, workers = run(200)
        rows = self.still_failing(events)
        self.assertEqual([row['detail'] for row in rows], [BUDGET] * 3)
        counts = [row['failed_in_a_row'] for row in rows]
        self.assertTrue(0 < counts[0] < counts[1] < counts[2], counts)
        self.assertGreater(workers.serviced, 100)            # the delivery service keeps running through it

    def test_a_brief_failure_is_not(self):
        events, _ = run(45)
        self.assertEqual(self.still_failing(events), [])

    def test_one_good_read_starts_the_count_again(self):
        events, workers = run(110, succeeds=lambda now: 50 <= now < 52)
        self.assertEqual(self.still_failing(events), [])
        self.assertGreaterEqual(workers.observed, 1)


if __name__ == '__main__':
    unittest.main()
