"""Alpha 5 Neon remediation M6: a transient Windows file error must not lose a Host Load delivery or the mission-return recovery save.

Three places treated one OSError (a sharing violation from a scanner, indexer or sync client: WinError 5 / 32) as final: the Host
delivery worker (marked the request handled with no detail), the recovery save request (marked the departure's monitor returned before
the request was written, so nothing could retry it) and the replace of a published file.  Each now retries a bounded number of times, for
transient errors only, and logs the error numbers.  Integrity failures (a ValueError, a missing file) are raised or refused at once.
"""
import contextlib
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'packaging/alpha02'))
sys.path.insert(0, str(ROOT))
import alpha02_profile as profile
import alpha02_workers as services
from tools import campaign_load_delivery_worker as delivery
from tools import campaign_load_host as host
from tools import campaign_transient_io as transient


def winerror(number, text='The process cannot access the file because it is being used by another process'):
    error = PermissionError(13, text, 'C:\\Users\\Someone\\Games\\Tactics\\core\\user\\save\\My Save.sav')
    error.winerror = number
    return error


class Predicate(unittest.TestCase):
    def test_which_errors_are_transient(self):
        for number in (5, 32, 33):
            self.assertTrue(transient.transient(winerror(number)), number)
        for number in (2, 3, 80, 123, 183, 1224):
            error = OSError(2, 'x'); error.winerror = number
            self.assertFalse(transient.transient(error), number)
        with patch.object(transient, 'WINDOWS', False):
            for error in (FileNotFoundError(2, 'gone'), NotADirectoryError(20, 'x'), IsADirectoryError(21, 'x'), FileExistsError(17, 'x'),
                          PermissionError(13, 'POSIX permission denied'), ValueError('integrity'), KeyError('x'), OSError(28, 'no space')):
                self.assertFalse(transient.transient(error), repr(error))
        for number in (11, 16, 4):                       # EAGAIN, EBUSY, EINTR
            self.assertTrue(transient.transient(OSError(number, 'busy')), number)

    def test_on_windows_the_errno_only_access_error_of_os_open_is_transient(self):
        """CPython's os.open (_wopen) reports a sharing violation as PermissionError(errno=EACCES) without a winerror (Sol, rc1 finding 2)."""
        exact = PermissionError(13, 'Permission denied', 'C:\\Games\\save\\My Save.sav')
        self.assertIsNone(getattr(exact, 'winerror', None))
        with patch.object(transient, 'WINDOWS', True):
            self.assertTrue(transient.transient(exact))
            self.assertTrue(transient.transient(OSError(13, 'Permission denied')))          # the constructor maps it to PermissionError
            # everything else stays immediate on Windows too
            for error in (FileNotFoundError(2, 'gone'), NotADirectoryError(20, 'x'), IsADirectoryError(21, 'x'), FileExistsError(17, 'x'),
                          ValueError('Regular saved input required'), OSError(28, 'no space'), OSError(22, 'invalid argument'),
                          PermissionError(1, 'Operation not permitted')):
                self.assertFalse(transient.transient(error), repr(error))
            error = PermissionError(13, 'Access is denied'); error.winerror = 1314           # a privilege error: the winerror form decides
            self.assertFalse(transient.transient(error))
        with patch.object(transient, 'WINDOWS', False):
            self.assertFalse(transient.transient(exact))                                      # a POSIX permission problem is final

    def test_the_description_has_numbers_and_the_system_message_but_not_the_file_name(self):
        text = transient.describe(winerror(32))
        self.assertIn('PermissionError', text)
        self.assertIn('winerror=32', text)
        self.assertIn('being used by another process', text)
        self.assertNotIn('Someone', text)
        self.assertNotIn('My Save', text)
        self.assertEqual(transient.describe(ValueError('Saved ownership changed')), 'ValueError: Saved ownership changed')


class Retry(unittest.TestCase):
    def setUp(self):
        transient.drain()

    def test_a_transient_error_is_retried_and_the_recovery_is_logged(self):
        outcomes = [winerror(32), winerror(5), 'done']
        slept = []

        def action():
            outcome = outcomes.pop(0)
            if isinstance(outcome, Exception): raise outcome
            return outcome
        self.assertEqual(transient.retry('replace', action, sleep=slept.append), 'done')
        events = transient.drain()
        self.assertEqual([e['status'] for e in events], ['retrying-transient-io', 'retrying-transient-io', 'recovered-transient-io'])
        self.assertEqual([e['attempt'] for e in events], [1, 2, 3])
        self.assertIn('winerror=32', events[0]['detail'])
        self.assertEqual(slept, [transient.PAUSE, transient.PAUSE * 2])
        self.assertEqual(transient.drain(), [])

    def test_an_error_that_never_clears_is_raised_unchanged_after_the_bound(self):
        failure = winerror(32)
        calls = []

        def action():
            calls.append(1)
            raise failure
        with self.assertRaises(PermissionError) as raised:
            transient.retry('replace', action, attempts=4, sleep=lambda seconds: None)
        self.assertIs(raised.exception, failure)
        self.assertEqual(len(calls), 4)
        self.assertEqual([e['status'] for e in transient.drain()], ['retrying-transient-io'] * 3 + ['gave-up-transient-io'])

    def test_other_failures_are_never_retried_or_masked(self):
        for failure in (FileNotFoundError(2, 'gone'), ValueError('integrity failure'), PermissionError(13, 'POSIX'), OSError(28, 'full')):
            calls = []

            def action():
                calls.append(1)
                raise failure
            with self.subTest(failure=repr(failure)), self.assertRaises(type(failure)) as raised:
                transient.retry('replace', action, sleep=lambda seconds: self.fail('slept'))
            self.assertIs(raised.exception, failure)
            self.assertEqual(len(calls), 1)
            self.assertEqual(transient.drain(), [])


class Replace(unittest.TestCase):
    """campaign_load_host._replace, the publisher of every worker-written file."""

    def setUp(self):
        transient.drain()

    def test_a_sharing_violation_on_the_rename_is_retried(self):
        real = os.replace
        failures = [winerror(32), winerror(5)]

        def replace(source, target):
            if failures: raise failures.pop(0)
            return real(source, target)
        with tempfile.TemporaryDirectory() as temporary, patch.object(os, 'replace', replace), patch.object(transient.time, 'sleep'):
            app = Path(temporary).resolve()
            host._replace(app, 'core/user/alpha02-load/x.bin', b'payload')
            self.assertEqual((app / 'core/user/alpha02-load/x.bin').read_bytes(), b'payload')
            self.assertEqual([p.name for p in (app / 'core/user/alpha02-load').iterdir()], ['x.bin'], 'no temporary file is left')
        self.assertEqual([e['status'] for e in transient.drain()], ['retrying-transient-io', 'retrying-transient-io', 'recovered-transient-io'])

    def test_a_lasting_violation_fails_and_leaves_no_temporary_file_and_the_old_bytes(self):
        def replace(source, target): raise winerror(32)
        with tempfile.TemporaryDirectory() as temporary, patch.object(os, 'replace', replace), patch.object(transient.time, 'sleep'):
            app = Path(temporary).resolve()
            (app / 'core/user/alpha02-load').mkdir(parents=True)
            (app / 'core/user/alpha02-load/x.bin').write_bytes(b'old')
            with self.assertRaises(PermissionError):
                host._replace(app, 'core/user/alpha02-load/x.bin', b'new')
            self.assertEqual((app / 'core/user/alpha02-load/x.bin').read_bytes(), b'old')
            self.assertEqual([p.name for p in (app / 'core/user/alpha02-load').iterdir()], ['x.bin'])

    def test_a_refused_target_is_not_retried(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(os, 'replace') as replace:
            app = Path(temporary).resolve()
            (app / 'core/user').mkdir(parents=True)
            (app / 'core/user/x.bin').mkdir()                      # a directory where a regular file is required
            with self.assertRaisesRegex(ValueError, 'Regular output required'):
                host._replace(app, 'core/user/x.bin', b'new')
            replace.assert_not_called()


class Request:
    """A comparable stand-in for a native request: the worker only reads .role and .sequence and compares requests."""
    def __init__(self, role, sequence): self.role, self.sequence = role, sequence
    def __eq__(self, other): return isinstance(other, Request) and (self.role, self.sequence) == (other.role, other.sequence)
    def __hash__(self): return hash((self.role, self.sequence))


class HostDelivery(unittest.TestCase):
    def worker(self, outcomes):
        worker = delivery.Worker.__new__(delivery.Worker)
        worker.handled = None; worker.interrupted_envelope = None
        pending = list(outcomes)

        def host_(request, current):
            outcome = pending.pop(0)
            if isinstance(outcome, BaseException): raise outcome
            return outcome
        worker.host = host_
        return worker

    def clock(self):
        now = [0.0]
        return now, patch.object(delivery.time, 'monotonic', lambda: now[0])

    def test_a_transient_error_retries_the_same_request_after_a_pause(self):
        request = Request(1, 7)
        queued = dict(status='queued', role=1, sequence=7)
        worker = self.worker([winerror(32), winerror(5), queued])
        now, clock = self.clock()
        with clock:
            first = worker.service(lambda: request, None)
            self.assertEqual(first['status'], 'retrying-transient-io')
            self.assertIn('winerror=32', first['detail'])
            self.assertIn('try 1 of 10', first['detail'])
            self.assertNotIn('Someone', first['detail'])
            self.assertIsNone(worker.handled)                       # not abandoned
            self.assertIsNone(worker.service(lambda: request, None))    # within the pause: nothing runs
            now[0] = 1.0
            second = worker.service(lambda: request, None)
            self.assertEqual((second['status'], 'try 2 of 10' in second['detail']), ('retrying-transient-io', True))
            now[0] = 2.0
            self.assertEqual(worker.service(lambda: request, None), queued)
        self.assertEqual(worker.handled, request)
        self.assertIsNone(worker.retrying)
        self.assertIsNone(worker.service(lambda: request, None))

    def test_the_bound_gives_the_delivery_up_with_the_reason(self):
        request = Request(1, 7)
        worker = self.worker([winerror(32)] * 10)
        now, clock = self.clock()
        results = []
        with clock:
            for _ in range(10):
                results.append(worker.service(lambda: request, None))
                now[0] += 1.0
        self.assertEqual([r['status'] for r in results], ['retrying-transient-io'] * 9 + ['refused'])
        self.assertIn('given up after 10 tries', results[-1]['detail'])
        self.assertIn('winerror=32', results[-1]['detail'])
        self.assertEqual(worker.handled, request)

    def test_a_new_request_does_not_inherit_the_old_requests_failures(self):
        old, new = Request(1, 7), Request(1, 8)
        worker = self.worker([winerror(32), winerror(32)])
        now, clock = self.clock()
        with clock:
            worker.service(lambda: old, None)
            result = worker.service(lambda: new, None)               # no wait, and the count starts again
        self.assertIn('try 1 of 10', result['detail'])

    def test_failures_that_are_not_transient_are_refused_at_once_with_their_detail(self):
        for failure in (ValueError('Host source no longer matches prepared native Load'), FileNotFoundError(2, 'No such file'),
                        OSError(28, 'No space left on device'), PermissionError(13, 'POSIX permission')):
            request = Request(1, 7)
            worker = self.worker([failure])
            with self.subTest(failure=repr(failure)):
                result = worker.service(lambda: request, None)
                self.assertEqual(result['status'], 'refused')
                self.assertIn(type(failure).__name__, result['detail'])
                self.assertEqual(worker.handled, request)             # one failed delivery is not retried (a new request is)

    def test_the_guest_memory_path_is_unchanged(self):
        request = Request(2, 9)
        worker = delivery.Worker.__new__(delivery.Worker)
        worker.handled = None
        worker.guest = Mock(side_effect=winerror(32))
        result = worker.service(lambda: request, None)
        self.assertEqual(result['status'], 'refused')
        self.assertEqual(worker.handled, request)


class SelectedSaveOpen(unittest.TestCase):
    """The Host delivery reads the selected save with os.open: the errno-only form is retried, integrity and path failures are not."""

    def worker(self, path):
        worker = delivery.Worker.__new__(delivery.Worker)
        worker.handled = None; worker.interrupted_envelope = None
        worker.host = lambda request, current: dict(status='read', raw=host._read(path, 1 << 20)[0])
        return worker

    def opener(self, target, failures):
        real = os.open

        def open_(name, *args, **kwargs):
            if Path(name) == target and failures:
                raise failures.pop(0)
            return real(name, *args, **kwargs)
        return open_

    def test_a_sharing_violation_in_the_exact_windows_form_is_retried_until_the_save_opens(self):
        with tempfile.TemporaryDirectory() as temporary:
            save = Path(temporary) / 'My Save.sav'
            save.write_bytes(b'save bytes')
            failures = [PermissionError(13, 'Permission denied', str(save)), PermissionError(13, 'Permission denied', str(save))]
            request, now = Request(1, 7), [0.0]
            worker = self.worker(save)
            with patch.object(transient, 'WINDOWS', True), patch.object(host.os, 'open', self.opener(save, failures)), \
                    patch.object(delivery.time, 'monotonic', lambda: now[0]):
                first = worker.service(lambda: request, None)
                self.assertEqual((first['status'], 'errno=13' in first['detail'], 'try 1 of 10' in first['detail']),
                                 ('retrying-transient-io', True, True))
                self.assertNotIn('My Save', first['detail'])
                self.assertIsNone(worker.handled)
                now[0] = 1.0
                self.assertEqual(worker.service(lambda: request, None)['status'], 'retrying-transient-io')
                now[0] = 2.0
                self.assertEqual(worker.service(lambda: request, None), dict(status='read', raw=b'save bytes'))
            self.assertEqual(worker.handled, request)

    def test_the_same_error_on_posix_and_the_integrity_and_path_failures_are_refused_at_once(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            save, folder, missing = base / 'a.sav', base / 'folder', base / 'missing.sav'
            save.write_bytes(b'save bytes'); folder.mkdir()
            cases = (('POSIX EACCES', save, False, [PermissionError(13, 'Permission denied', str(save))], 'PermissionError'),
                     ('a folder', folder, True, [], 'ValueError'),
                     ('a missing file', missing, True, [], 'FileNotFoundError'),
                     ('an empty save', save, True, [], 'ValueError'))
            for name, path, windows, failures, kind in cases:
                if name == 'an empty save': save.write_bytes(b'')
                request = Request(1, 7)
                worker = self.worker(path)
                with self.subTest(name), patch.object(transient, 'WINDOWS', windows), patch.object(host.os, 'open', self.opener(path, failures)):
                    result = worker.service(lambda: request, None)
                    self.assertEqual(result['status'], 'refused')
                    self.assertIn(kind, result['detail'])
                    self.assertEqual(worker.handled, request)                              # no retry: the next request is a new one

    def test_a_save_that_never_opens_is_given_up_after_the_bound(self):
        with tempfile.TemporaryDirectory() as temporary:
            save = Path(temporary) / 'a.sav'
            save.write_bytes(b'save bytes')
            failures = [PermissionError(13, 'Permission denied', str(save)) for _ in range(20)]
            request, now, results = Request(1, 7), [0.0], []
            worker = self.worker(save)
            with patch.object(transient, 'WINDOWS', True), patch.object(host.os, 'open', self.opener(save, failures)), \
                    patch.object(delivery.time, 'monotonic', lambda: now[0]):
                for _ in range(10):
                    results.append(worker.service(lambda: request, None)); now[0] += 1.0
            self.assertEqual([r['status'] for r in results], ['retrying-transient-io'] * 9 + ['refused'])
            self.assertIn('given up after 10 tries', results[-1]['detail'])


class GuestFile(unittest.TestCase):
    def test_a_file_error_is_reported_with_numbers_and_retried_by_the_next_poll(self):
        guest = delivery.FileGuest.__new__(delivery.FileGuest)
        guest.app = Path('/nowhere'); guest.handled = None
        with patch.object(delivery.files, '_read', side_effect=winerror(32)):
            first = guest.service_file(lambda: None)
            second = guest.service_file(lambda: None)
        self.assertEqual(first, second)                              # identical, so the launcher prints it once
        self.assertEqual(first['status'], 'refused')
        self.assertIn('winerror=32', first['detail'])
        self.assertIsNone(guest.handled)                             # the next poll tries again
        with patch.object(delivery.files, '_read', side_effect=FileNotFoundError(2, 'none')):
            self.assertIsNone(guest.service_file(lambda: None))      # no inbox yet: silence, as before
        with patch.object(delivery.files, '_read', side_effect=ValueError('Complete native inbox required')):
            self.assertNotIn('detail', guest.service_file(lambda: None))    # an incomplete inbox stays silent


class ReturnSave(unittest.TestCase):
    """The mission-return recovery save: its request is retried, never lost by the early `returned` mark."""

    def make(self, start):
        workers = services.Workers.__new__(services.Workers)
        workers.next_files = float('inf'); workers.role = 'host'; workers.host = Mock(); workers.cold_departure = None
        workers.map_save = None; workers.departure = None; workers.initial = Mock(); workers.initial.observe.return_value = None
        workers.latest = {}; workers.episode = None; workers.app = Path('/app'); workers.root = Path('/root'); workers.run = 'run'
        workers.warrior_identity = False; workers.encounters = False; workers.current = Path('/current')
        workers.file_signatures = {}; workers.preserved_export = None; workers.inputs = {}
        monitor = SimpleNamespace(mission='M2', result=dict(status='published', checkpoint_id='c1'), observe=Mock(return_value=None))
        workers.loaded = monitor
        workers.departure = Mock(); workers.departure.observe.return_value = None
        capture = SimpleNamespace(pending=None)
        capture.start = Mock(side_effect=start)
        return workers, monitor, capture

    def observe(self, workers, capture, emit, *, value=None):
        value = value or dict(unified_context=2, campaign={})
        published = dict(status='published-mission-return-departure', departure_id='d1')
        with patch('tools.campaign_mission_return_departure.publish', return_value=published) as publish, \
                patch('tools.campaign_mission_return_checkpoint.Capture', return_value=capture), \
                patch.object(services, 'IMAGE_SHA', services.host.layout.ALPHA31_HOTFIX1_IMAGE_SHA):
            workers.observe(value, emit)
        return publish

    def test_a_transient_error_in_start_is_retried_until_the_request_is_written(self):
        def request(census, checkpoint_id, departure_id):
            result = dict(status='requested-mission-return-autosave', checkpoint_id=checkpoint_id, departure_id=departure_id)
            capture.pending = object()
            return result
        outcomes = [winerror(32), winerror(5), None]

        def start(census, checkpoint_id, departure_id):
            outcome = outcomes.pop(0)
            if outcome is not None: raise outcome
            return request(census, checkpoint_id, departure_id)
        workers, monitor, capture = self.make(start)
        emit = Mock()
        publish = self.observe(workers, capture, emit)
        self.assertEqual(publish.call_count, 1)
        self.assertIs(workers.returned, monitor)                       # the departure record is published exactly once
        self.assertEqual(workers.return_start, ['c1', 'd1', 1])
        self.assertEqual(emit.call_args.args[0], 'mission_return_autosave')
        self.assertEqual(emit.call_args.args[1]['status'], 'retrying-transient-io')
        self.assertIn('try 1 of 8', emit.call_args.args[1]['detail'])
        self.assertNotIn('Someone', emit.call_args.args[1]['detail'])
        self.observe(workers, capture, emit)                          # the next observation: second failure
        self.assertEqual(workers.return_start, ['c1', 'd1', 2])
        self.observe(workers, capture, emit)                          # third: the request is written
        self.assertIsNone(workers.return_start)
        self.assertIsNotNone(capture.pending)
        self.assertEqual(capture.start.call_count, 3)
        self.assertEqual(emit.call_args.args[1]['status'], 'requested-mission-return-autosave')

    def test_the_retry_is_bounded(self):
        workers, monitor, capture = self.make(lambda *args: (_ for _ in ()).throw(winerror(32)))
        emit = Mock()
        for _ in range(services.Workers.RETURN_START_TRIES + 3):
            self.observe(workers, capture, emit)
        self.assertEqual(capture.start.call_count, services.Workers.RETURN_START_TRIES)
        self.assertIsNone(workers.return_start)
        self.assertEqual(emit.call_args.args[1]['status'], 'observation_gap')
        self.assertIn('winerror=32', emit.call_args.args[1]['detail'])

    def test_a_failure_that_is_not_transient_is_logged_once_and_not_retried(self):
        for failure in (ValueError('Departure record differs'), FileNotFoundError(2, 'gone'), OSError(28, 'full')):
            workers, monitor, capture = self.make(lambda *args, failure=failure: (_ for _ in ()).throw(failure))
            emit = Mock()
            with self.subTest(failure=repr(failure)):
                for _ in range(4):
                    self.observe(workers, capture, emit)
                self.assertEqual(capture.start.call_count, 1)
                self.assertIsNone(workers.return_start)
                self.assertEqual(emit.call_args.args[1]['status'], 'observation_gap')

    def test_a_pending_request_is_finished_not_restarted(self):
        workers, monitor, capture = self.make(lambda *args: None)
        capture.pending = object()
        capture.finish = Mock(return_value=None)
        workers.return_save = capture; workers.returned = monitor
        workers.return_start = ['c1', 'd1', 0]          # a stale marker must not restart a request that is pending
        workers.observe(dict(unified_context=2, campaign={}), Mock())
        capture.start.assert_not_called()
        capture.finish.assert_called_once()


class WorkerLog(unittest.TestCase):
    def test_retried_errors_reach_the_session_record_without_a_path(self):
        transient.drain()
        transient.retry('replace', Mock(side_effect=[winerror(32), 'ok']), sleep=lambda seconds: None)
        workers = services.Workers.__new__(services.Workers)
        workers.host = None; workers.role = 'guest'
        workers.delivery = Mock(); workers.delivery.pending = None
        workers.delivery.service_file.return_value = None
        emit = Mock()
        workers.service(Mock(), emit)
        topics = [call.args for call in emit.call_args_list if call.args[0] == 'transient_io']
        self.assertEqual([t[1]['status'] for t in topics], ['retrying-transient-io', 'recovered-transient-io'])
        self.assertNotIn('Someone', repr(topics))


if __name__ == '__main__':
    unittest.main()
