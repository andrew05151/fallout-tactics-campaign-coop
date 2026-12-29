"""Alpha 5 Neon remediation M2: the 30-second proof of the loaded image must not take the launcher down.

The proof runs inside the worker service, outside the observer's error handling.  Before the correction a game that exited at that moment,
or one transient ReadProcessMemory failure, raised out of supervise(): launcher_failed, exit code 1, every Host worker abandoned.  Now a
finished game is a normal exit, a failed read is retried a bounded number of times and logged, and different bytes still stop the launcher.
"""
import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'packaging/alpha02'))
sys.path.insert(0, str(ROOT))
import alpha02_profile as profile
import alpha02_observe as observe
import alpha02_launch as launch
r = profile.r


class Clock:
    def __init__(self): self.now = 0.0
    def read(self): return self.now
    def sleep(self, seconds): self.now += seconds


def winerror(number, text='denied'):
    error = PermissionError(13, text)
    error.winerror = number
    return error


class Proof(unittest.TestCase):
    """The proof object in isolation."""

    def make(self, outcomes, *, alive=True, poll=None, confirmed=None):
        clock = Clock()
        child = Mock(); child.poll.return_value = poll
        process = Mock(); process.alive.return_value = alive
        # The process objects say separately whether the end of the game is confirmed; by default a dead process is a confirmed one.
        process.exit_confirmed.return_value = (not alive) if confirmed is None else confirmed
        records = Mock()
        proof = launch.PeriodicProof(child, (), records, clock=clock.read)
        calls = []
        pending = list(outcomes)

        def verify(process_, checks):
            calls.append(clock.now)
            outcome = pending.pop(0) if pending else None
            if outcome is not None: raise outcome
        return proof, process, records, clock, calls, patch.object(profile, 'verify_loaded', verify)

    def test_nothing_runs_before_the_interval(self):
        proof, process, records, clock, calls, mock = self.make([])
        with mock:
            proof.service(process); clock.now = 29.9; proof.service(process)
            self.assertEqual(calls, [])
            clock.now = 30; proof.service(process); proof.service(process)
            self.assertEqual(calls, [30])                 # one proof, then 30 seconds to the next
            clock.now = 59.9; proof.service(process)
            clock.now = 60; proof.service(process)
        self.assertEqual(calls, [30, 60])
        records.emit.assert_not_called()

    def test_a_game_that_exited_is_a_normal_exit_not_a_failure(self):
        for name, kwargs, error in (('child exited', dict(poll=0), winerror(5)), ('process gone', dict(alive=False), OSError(22, 'bad handle')),
                                    ('read refused after exit', dict(alive=False), ValueError('Uncommitted/guard/unreadable Windows span'))):
            with self.subTest(name):
                proof, process, records, clock, calls, mock = self.make([error], **kwargs)
                clock.now = 30
                with mock:
                    proof.service(process)                # no exception
                self.assertEqual(calls, [30])
                self.assertEqual(records.emit.call_args.args[0], 'image_proof_game_exited')
                self.assertEqual(proof.failed, 0)

    def test_a_failed_liveness_query_is_not_an_exit(self):
        """Sol rc1 finding 5: WindowsProcess.alive() is False when GetExitCodeProcess itself fails; that is no report of an exit."""
        failure = winerror(5, 'Access is denied')
        proof, process, records, clock, calls, mock = self.make([failure] * 10, alive=False, confirmed=False)
        with mock:
            clock.now = 30
            proof.service(process)                                   # not a normal exit: a failed read, counted
            self.assertEqual(proof.failed, 1)
            self.assertEqual(records.emit.call_args.args[0], 'image_proof_read_failed')
            for _ in range(3):
                clock.now += 2; proof.service(process)
            clock.now += 2
            with self.assertRaises(PermissionError) as raised:
                proof.service(process)                               # the fifth in a row stops the launcher, as for any read that fails
        self.assertIs(raised.exception, failure)
        self.assertNotIn('image_proof_game_exited', [call.args[0] for call in records.emit.call_args_list])

    def test_an_exit_is_confirmed_by_the_child_or_by_the_process_object(self):
        for name, kwargs in (('child status', dict(poll=3, alive=True, confirmed=False)),
                             ('process object', dict(poll=None, alive=False, confirmed=True))):
            with self.subTest(name):
                proof, process, records, clock, calls, mock = self.make([winerror(5)], **kwargs)
                clock.now = 30
                with mock:
                    proof.service(process)
                self.assertEqual(records.emit.call_args.args[0], 'image_proof_game_exited')
                self.assertEqual(proof.failed, 0)

    def test_a_process_object_without_a_confirmation_is_judged_by_alive(self):
        child = Mock(); child.poll.return_value = None
        proof = launch.PeriodicProof(child, (), Mock())
        for alive, expected in ((True, False), (False, True)):
            process = Mock(spec=['alive']); process.alive.return_value = alive
            self.assertEqual(proof.exited(process), expected)

    def test_a_transient_read_failure_is_retried_and_logged_then_forgotten(self):
        proof, process, records, clock, calls, mock = self.make([winerror(5, 'Access is denied'), OSError(299, 'partial copy'), None])
        with mock:
            clock.now = 30; proof.service(process)
            self.assertEqual(proof.failed, 1)
            topic, row = records.emit.call_args.args
            self.assertEqual((topic, row['winerror'], row['failed_in_a_row'], row['limit']), ('image_proof_read_failed', 5, 1, 5))
            self.assertTrue(records.emit.call_args.kwargs['force'])
            clock.now = 31; proof.service(process)           # not yet: the retry waits two seconds
            self.assertEqual(calls, [30])
            clock.now = 32; proof.service(process)           # second failure
            self.assertEqual(proof.failed, 2)
            clock.now = 34; proof.service(process)           # success
            self.assertEqual((calls, proof.failed), ([30, 32, 34], 0))
            clock.now = 63.9; proof.service(process)
            self.assertEqual(len(calls), 3)                  # back to the 30-second rhythm
            clock.now = 64; proof.service(process)
            self.assertEqual(len(calls), 4)

    def test_a_short_read_or_an_unreadable_span_is_a_failed_read_not_a_difference(self):
        proof, process, records, clock, calls, mock = self.make([ValueError('Short Windows process read'), None])
        with mock:
            clock.now = 30; proof.service(process); clock.now = 32; proof.service(process)
        self.assertEqual((calls, proof.failed), ([30, 32], 0))

    def test_reads_that_keep_failing_still_stop_the_launcher(self):
        failure = winerror(32, 'sharing')
        proof, process, records, clock, calls, mock = self.make([failure] * 10)
        with mock:
            clock.now = 30
            for _ in range(4):
                proof.service(process); clock.now += 2
            with self.assertRaises(PermissionError) as raised:
                proof.service(process)
        self.assertIs(raised.exception, failure)
        self.assertEqual(len(calls), 5)

    def test_a_difference_in_the_image_is_never_retried_or_tolerated(self):
        for kwargs in (dict(), dict(alive=False), dict(poll=0)):
            with self.subTest(kwargs):
                mismatch = profile.ImageMismatch('Owned co-op executable span differs at 0x401000')
                proof, process, records, clock, calls, mock = self.make([mismatch], **kwargs)
                clock.now = 30
                with mock, self.assertRaisesRegex(ValueError, 'executable span differs'):
                    proof.service(process)
                self.assertEqual(calls, [30])
                records.emit.assert_not_called()

    def test_the_real_check_raises_the_mismatch_type_and_keeps_the_read_errors_apart(self):
        checks = ((0x401000, b'abcd'), (0x402000, b'efgh'))
        process = Mock()
        process.read.side_effect = lambda address, size: dict(checks)[address]
        profile.verify_loaded(process, checks)
        process.read.side_effect = lambda address, size: b'zzzz'
        with self.assertRaises(profile.ImageMismatch) as raised:
            profile.verify_loaded(process, checks)
        self.assertIsInstance(raised.exception, ValueError)
        self.assertIn('Owned co-op executable span differs at 0x401000', str(raised.exception))
        process.read.side_effect = winerror(5)
        with self.assertRaises(OSError) as raised:
            profile.verify_loaded(process, checks)
        self.assertNotIsInstance(raised.exception, profile.ImageMismatch)


class ProcessObjects(unittest.TestCase):
    """exit_confirmed() of the two process classes: True only for a reported exit, never for a query that failed."""

    def windows(self, query):
        import ctypes
        process = r.WindowsProcess.__new__(r.WindowsProcess)
        process.handle = 1234

        def exit_code(handle, pointer):
            result = query()
            if result is None: return False                          # GetExitCodeProcess failed
            ctypes.cast(pointer, ctypes.POINTER(ctypes.c_uint32))[0] = result
            return True
        process.k = Mock(GetExitCodeProcess=exit_code)
        return process

    def test_windows_confirms_only_a_reported_exit_code(self):
        if not hasattr(__import__('ctypes'), 'wintypes'):
            self.skipTest('ctypes.wintypes unavailable')
        for name, code, alive, confirmed in (('running', 259, True, False), ('exited 0', 0, False, True), ('crashed', 0xC0000005, False, True),
                                             ('query failed', None, False, False)):
            with self.subTest(name):
                process = self.windows(lambda code=code: code)
                self.assertEqual((process.alive(), process.exit_confirmed()), (alive, confirmed))

    def test_linux_confirms_a_gone_process_a_zombie_or_a_reused_pid_but_not_a_failed_read(self):
        process = r.LinuxProcess.__new__(r.LinuxProcess)
        process.pid, process.identity = 4242, dict(starttime=100)
        cases = ((dict(starttime=100, state='S'), False), (dict(starttime=100, state='Z'), True), (dict(starttime=999, state='S'), True),
                 (FileNotFoundError(2, 'gone'), True), (ProcessLookupError(3, 'gone'), True), (OSError(5, 'input/output error'), False),
                 (PermissionError(13, 'denied'), False))
        for outcome, expected in cases:
            def identity(pid, outcome=outcome):
                if isinstance(outcome, Exception): raise outcome
                return outcome
            with self.subTest(repr(outcome)), patch.object(r, 'linux_identity', identity):
                self.assertEqual(process.exit_confirmed(), expected)


class Session(unittest.TestCase):
    """The whole launcher run, with the proof's interval reached while the game runs."""

    def run_session(self, verify, *, game_alive_until=100, child_poll=None):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary); clock = Clock()
            session = Mock(manifest={}, folder=base / 'session')
            process = Mock(pid=123); process.alive.side_effect = lambda: clock.now < game_alive_until
            process.exit_confirmed.side_effect = lambda: clock.now >= game_alive_until
            child = Mock(); child.poll.side_effect = lambda: child_poll(clock) if child_poll else (None if clock.now < game_alive_until else 0)
            workers = Mock(role='host')
            service = workers.service
            with patch.object(profile, 'verify_inputs', return_value=dict(image=b'exact', input_hashes={})), \
                    patch.object(profile, 'loaded_checks', return_value=()), \
                    patch.object(profile, 'verify_loaded', verify), patch.object(profile, 'verify_startup'), \
                    patch.object(launch, 'Workers', return_value=workers), \
                    patch.object(launch, 'create_session', return_value=session), \
                    patch.object(launch, 'ConsolePump', return_value=Mock(finish=Mock(return_value={}))), \
                    patch.object(r, 'Subreaper'), \
                    patch.object(launch, 'launch_owned', return_value=(child, process)), \
                    patch.object(observe, 'snapshot', return_value=dict(unified_context=1, world=0, gaps={})), \
                    patch.object(launch.time, 'monotonic', clock.read), patch.object(launch.time, 'sleep', clock.sleep), \
                    contextlib.redirect_stderr(io.StringIO()) as said:
                result = launch.run(base / 'app', 'host', base / 'logs', base / 'originals', base / 'checkpoints')
            return result, session, service, said.getvalue()

    def test_a_game_that_exits_as_the_proof_runs_ends_the_session_normally(self):
        calls = []

        def verify(process, checks):
            calls.append(1)
            if len(calls) > 1:
                raise winerror(5, 'Access is denied')       # the process handle is closing
        result, session, service, said = self.run_session(verify, game_alive_until=30.5)
        self.assertEqual(result, 0)
        session.finish.assert_called_once_with('game_exited', None)
        self.assertGreater(service.call_count, 5)
        self.assertNotIn('launcher/worker failure', said)

    def test_one_transient_failure_does_not_abandon_the_workers(self):
        calls = []

        def verify(process, checks):
            calls.append(1)
            if len(calls) == 2:
                raise winerror(32, 'sharing violation')
        result, session, service, said = self.run_session(verify, game_alive_until=100)
        self.assertEqual(result, 0)
        self.assertGreaterEqual(len(calls), 4)                 # startup proof, the failed proof, its retry, the next ones
        session.finish.assert_called_once_with('game_exited', None)
        self.assertGreater(service.call_count, 300)            # the workers ran for the whole 100 seconds

    def test_different_bytes_still_fail_the_session_closed(self):
        calls = []

        def verify(process, checks):
            calls.append(1)
            if len(calls) == 2:
                raise profile.ImageMismatch('Owned co-op executable span differs at 0x401000')
        result, session, service, said = self.run_session(verify, game_alive_until=100)
        self.assertEqual(result, 1)
        self.assertIn('launcher/worker failure', said)
        status, error = session.finish.call_args.args
        self.assertEqual(status, 'launcher_failed')
        self.assertEqual(error, 'ImageMismatch')


class OuterLoop(unittest.TestCase):
    """Alpha 5 rc3 (Sol round 2, finding 7): the supervision loop's own exit test.

    PeriodicProof already told a failed liveness query from a confirmed exit, but the loop around it stopped on ``alive() == False``:
    with the Windows reader's GetExitCodeProcess failing and the game still running, supervise() returned game_exited with
    launcher_returncode=None after servicing no worker.  The loop now ends only for a confirmed exit: the reader reports the end of the
    process, or (when the reader cannot say) the launched child has an exit status."""

    def supervise(self, *, alive, confirmed, child_exit_at=None, process=True, seconds=20, role='host', exit_code=0):
        clock = Clock()
        session = Mock(manifest={})
        records = launch.Records(session, 0, 3600, debug=True)
        child = Mock()
        child.poll.side_effect = lambda: (exit_code if child_exit_at is not None and clock.now >= child_exit_at else None)
        child.wait.side_effect = lambda timeout=None: exit_code
        proc = None
        if process:
            proc = Mock()
            proc.alive.side_effect = lambda: alive(clock)
            proc.exit_confirmed.side_effect = lambda: confirmed(clock)
        workers = Mock(role=role)
        value = dict(unified_context=1, world=0, gaps={})
        with patch.object(launch.time, 'monotonic', clock.read), patch.object(launch.time, 'sleep', clock.sleep), \
                patch.object(observe, 'snapshot', return_value=value), \
                patch.object(observe.delivery, 'snapshot', return_value=dict(state=0)), \
                contextlib.redirect_stderr(io.StringIO()):
            status = launch.supervise(child, proc, workers, records, poll_seconds=.2)
        rows = [call.args[0] for call in session.event.call_args_list]
        return status, records, workers, clock, rows

    def test_a_failed_liveness_query_with_the_game_still_running_keeps_supervising(self):
        """Sol's case: alive() is False because the query failed (never confirmed), the child has no exit status."""
        status, records, workers, clock, rows = self.supervise(alive=lambda clock: False, confirmed=lambda clock: False,
                                                               child_exit_at=10, exit_code=7)
        self.assertEqual(status, 'game_exited')
        self.assertGreaterEqual(clock.now, 10)                          # not at the first look
        self.assertGreaterEqual(workers.service.call_count, 45)         # the workers ran for the ten seconds the game lived
        exited = [row['value'] for row in rows if row.get('kind') == 'game_exited']
        self.assertEqual(exited, [dict(launcher_returncode=7)])         # the child's own status, not None
        self.assertEqual(records.game_exit_code, 7)

    def test_the_unconfirmed_episode_is_logged_once_with_the_reason(self):
        status, records, workers, clock, rows = self.supervise(alive=lambda clock: False, confirmed=lambda clock: False, child_exit_at=10)
        notes = [row['value'] for row in rows if row.get('kind') == 'game_liveness_unconfirmed']
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0]['child_running'], True)

    def test_a_query_that_fails_for_a_while_then_reports_the_exit_ends_normally(self):
        status, records, workers, clock, rows = self.supervise(alive=lambda clock: False,
                                                               confirmed=lambda clock: clock.now >= 6)
        self.assertEqual(status, 'game_exited')
        self.assertGreaterEqual(clock.now, 6)
        self.assertLess(clock.now, 7)
        self.assertGreaterEqual(workers.service.call_count, 28)

    def test_a_query_that_recovers_returns_to_the_ordinary_loop(self):
        """alive() False for two seconds (a failed query), then True while the game runs on, then a confirmed exit."""
        status, records, workers, clock, rows = self.supervise(alive=lambda clock: not (2 <= clock.now < 4) and clock.now < 9,
                                                               confirmed=lambda clock: clock.now >= 9)
        self.assertEqual(status, 'game_exited')
        self.assertGreaterEqual(clock.now, 9)
        self.assertEqual(len([row for row in rows if row.get('kind') == 'game_liveness_unconfirmed']), 1)

    def test_the_child_ending_ends_supervision_even_when_the_reader_cannot_say(self):
        """The reader's query keeps failing but the launched game (the child on Windows) has an exit status: no endless loop."""
        status, records, workers, clock, rows = self.supervise(alive=lambda clock: False, confirmed=lambda clock: False, child_exit_at=1)
        self.assertEqual(status, 'game_exited')
        self.assertLess(clock.now, 2)

    def test_a_confirmed_exit_is_the_ordinary_exit(self):
        status, records, workers, clock, rows = self.supervise(alive=lambda clock: clock.now < 3, confirmed=lambda clock: clock.now >= 3)
        self.assertEqual(status, 'game_exited')
        self.assertEqual([row for row in rows if row.get('kind') == 'game_liveness_unconfirmed'], [])

    def test_a_process_object_without_a_confirmation_ends_on_alive_as_before(self):
        child = Mock(); child.poll.return_value = None; child.wait.return_value = 0
        process = Mock(spec=['alive', 'read', 'close'])
        process.alive.side_effect = [True, True, False]
        records = launch.Records(Mock(manifest={}), 0, 3600)
        workers = Mock(role='host')
        clock = Clock()
        with patch.object(launch.time, 'monotonic', clock.read), patch.object(launch.time, 'sleep', clock.sleep), \
                patch.object(observe, 'snapshot', return_value=dict(unified_context=1, world=0, gaps={})), \
                patch.object(observe.delivery, 'snapshot', return_value=dict(state=0)):
            self.assertEqual(launch.supervise(child, process, workers, records, poll_seconds=.2), 'game_exited')
        self.assertEqual(process.alive.call_count, 3)

    def test_a_blind_session_without_a_reader_still_follows_the_child(self):
        status, records, workers, clock, rows = self.supervise(alive=None, confirmed=None, process=False, child_exit_at=2, role='guest')
        self.assertEqual(status, 'game_exited')
        self.assertGreaterEqual(clock.now, 2)

    def test_the_whole_run_reports_a_running_game_as_running(self):
        """launch.run(): the session ends 'game_exited' (exit code 0) only after the game's own exit, with the workers serviced throughout."""
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary); clock = Clock()
            session = Mock(manifest={}, folder=base / 'session')
            process = Mock(pid=123)
            process.alive.side_effect = lambda: False
            process.exit_confirmed.side_effect = lambda: False
            child = Mock(); child.pid = 123
            child.poll.side_effect = lambda: 0 if clock.now >= 12 else None
            child.wait.side_effect = lambda timeout=None: 0
            workers = Mock(role='host')
            with patch.object(profile, 'verify_inputs', return_value=dict(image=b'exact', input_hashes={})), \
                    patch.object(profile, 'loaded_checks', return_value=()), \
                    patch.object(profile, 'verify_loaded'), patch.object(profile, 'verify_startup'), \
                    patch.object(launch, 'Workers', return_value=workers), \
                    patch.object(launch, 'create_session', return_value=session), \
                    patch.object(launch, 'ConsolePump', return_value=Mock(finish=Mock(return_value={}))), \
                    patch.object(r, 'Subreaper'), \
                    patch.object(launch, 'launch_owned', return_value=(child, process)), \
                    patch.object(observe, 'snapshot', return_value=dict(unified_context=1, world=0, gaps={})), \
                    patch.object(observe.delivery, 'snapshot', return_value=dict(state=0)), \
                    patch.object(launch.time, 'monotonic', clock.read), patch.object(launch.time, 'sleep', clock.sleep), \
                    contextlib.redirect_stderr(io.StringIO()) as said:
                result = launch.run(base / 'app', 'host', base / 'logs', base / 'originals', base / 'checkpoints')
            self.assertEqual(result, 0)
            self.assertGreaterEqual(clock.now, 12)
            session.finish.assert_called_once_with('game_exited', None)
            self.assertNotIn('launcher/worker failure', said.getvalue())


if __name__ == '__main__':
    unittest.main()
