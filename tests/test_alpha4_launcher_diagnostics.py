"""The launcher's two diagnostic corrections (comprehensive review of ``pf12``): an abnormal native game exit and an archive that
cannot be completed are reported, and a gap in the graphical launcher's own log is reported without losing the session's identity.
Every native process is a mock; nothing is started.

run (from the repository root):  python3 -m unittest tests.test_alpha4_launcher_diagnostics
"""
import contextlib
import io
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'packaging/alpha02'))
sys.path.insert(0, str(ROOT))
import alpha02_gui_session as wrapper
import alpha02_launch as launch

NAME = 'guest-20261204T120000Z-0123456789ab'
LAUNCHER = (ROOT / 'packaging/windows/src/Launcher.cs').read_text()


def run(codes, *, windows=True, finish=None, role='guest'):
    """``launch.run`` around a mocked game: ``codes`` are the successive answers of ``child.poll`` after the game is gone, and what
    ``child.wait`` returns when asked.  Returns (return code, session mock, printed text, child mock)."""
    process = Mock()
    process.alive.return_value = False
    child = Mock()
    child.poll.return_value = codes[0]
    if len(codes) > 1:
        child.wait.side_effect = [codes[1]] if codes[1] != 'timeout' else subprocess.TimeoutExpired('BOS.exe', 5)
    session = Mock()
    session.manifest = {}
    session.folder = Path('/tmp-not-used') / NAME
    if finish is not None: session.finish.side_effect = finish
    workers = Mock()
    workers.role = role
    console = Mock()
    console.finish.return_value = {}
    said = io.StringIO()
    published = Mock()
    with contextlib.ExitStack() as stack:
        def use(obj, key, value): stack.enter_context(patch.object(obj, key, value))
        use(launch.sys, 'platform', 'win32')
        use(launch, 'native_windows', lambda: windows)
        use(launch.r, 'safe_path', lambda path: Path(path))
        use(launch.r, 'publish_result', published)
        use(launch.profile, 'verify_inputs', lambda *_: {'image': b'', 'input_hashes': {}})
        use(launch.profile, 'loaded_checks', lambda _: ())
        use(launch, 'create_session', lambda *_: session)
        use(launch.Records, 'emit', lambda self, topic, value, force=False: self.session.emitted.append((topic, value)))
        use(launch, 'ConsolePump', lambda *_: console)
        use(launch, 'Workers', lambda *_: workers)
        use(launch, 'launch_owned', lambda *a, **k: (child, process))
        use(launch, 'verify_game', lambda *_: process)
        use(launch.recovery, 'preserve', lambda *a, **k: None)
        session.emitted = []
        session.published = published
        stack.enter_context(contextlib.redirect_stderr(said))
        launch.LAST.clear()
        code = launch.run(Path('/x/app'), role, Path('/x/logs'), Path('/x/orig'), Path('/x/checkpoints'))
    return code, session, said.getvalue(), child


def exited(session):
    return [value for topic, value in session.emitted if topic == 'game_exited']


class ObservationAfterLogging(unittest.TestCase):
    """The campaign services' observation pass outlives the recorder for both roles.  A Guest's pass preserves a completed Mission 1
    export; without it the game refuses the Guest's next menu New, Join or Load (reproduced natively with a shortened recorder bound)."""

    def supervised(self, role, ended):
        process = Mock()
        process.alive.side_effect = [True, True, True, False]
        child = Mock()
        child.poll.return_value = 0
        workers = Mock()
        workers.role = role
        session = Mock()
        session.manifest = {}
        records = launch.Records(session, 0.0, 21600, debug=True)
        if ended == 'time': records.seconds = 1
        clock = iter(range(100, 200, 2))
        value = {'unified_context': 0, 'world': 1}
        with patch.object(launch.time, 'monotonic', lambda: next(clock)), patch.object(launch.time, 'sleep', lambda _: None), \
             patch.object(launch.observer, 'snapshot', lambda *_: value), patch.object(launch.observer.delivery, 'snapshot', lambda *_: {}), \
             patch.object(launch.r, 'Memory', lambda *_a, **_k: None), patch.object(launch.Records, 'transfer_timing', lambda *_: None), \
             patch.object(launch.Records, 'snapshot', lambda *_: None), contextlib.redirect_stderr(io.StringIO()):
            if ended == 'error': records.failed(OSError('disk full'))
            if ended == 'bytes': records.end('event_byte_bound')
            launch.supervise(child, process, workers, records)
        return records, workers

    def test_both_roles_are_observed_while_recording_and_after_every_way_it_ends(self):
        for role in ('host', 'guest'):
            for ended in (None, 'time', 'bytes', 'error'):
                with self.subTest(role=role, ended=ended):
                    records, workers = self.supervised(role, ended)
                    if ended: self.assertFalse(records.enabled)
                    self.assertEqual(workers.observe.call_count, 3)
                    self.assertEqual(workers.service.call_count, 3)


class NoticesAfterLogging(unittest.TestCase):
    """A player notice on the console is said once per change, also after the recorder has ended (Sol, dc1 review: with logging over,
    the same recovery notice was printed on every observation pass of a Guest)."""

    def said(self, ended, values):
        session = Mock()
        session.manifest = {}
        records = launch.Records(session, launch.time.monotonic(), 21600, debug=True)
        out = io.StringIO()
        with contextlib.redirect_stderr(out), patch.object(launch, 'terminal_diagnostic', lambda value: value.get('diagnostic')), \
             patch.object(launch.observer, 'compact', lambda value: {}):
            if ended: records.end('recorder_time_bound')
            for value in values: records.snapshot(value)
        return [line for line in out.getvalue().splitlines() if line.startswith(('Co-op: campaign:', 'Co-op: terminal handoff:'))]

    def test_a_standing_notice_is_said_once_and_a_changed_one_again(self):
        def value(result, status='observed'):
            return {'unified_context': 0, 'world': 1, 'goal04_runtime': {'story': {'recovery_result': result}},
                    'diagnostic': {'status': status, 'detail': 'held', 'state': 1}}
        steps = [value(2, 'refused')] * 6 + [value(3, 'refused')] * 6 + [value(0)] * 3 + [value(3, 'parked')] * 3
        for ended in (False, True):
            with self.subTest(ended=ended):
                lines = self.said(ended, steps)
                self.assertEqual(sum(line.startswith('Co-op: campaign:') for line in lines), 2, lines)
                self.assertEqual(sum(line.startswith('Co-op: terminal handoff:') for line in lines), 2, lines)


class GameExit(unittest.TestCase):
    def test_a_normal_close_stays_a_success(self):
        code, session, said, _ = run([0])
        self.assertEqual((code, exited(session)), (0, [{'launcher_returncode': 0}]))
        self.assertNotIn('abnormally', said)
        self.assertNotIn('game_exit_abnormal', session.manifest)
        self.assertEqual(session.finish.call_args.args, ('game_exited', None))
        self.assertEqual(launch.LAST, {'session_folder': NAME})

    def test_an_abnormal_native_exit_is_reported_with_its_code_and_the_session_is_still_archived(self):
        for status, text in ((0xc0000005, '3221225477 (0xC0000005)'), (1, '1 (0x00000001)')):
            with self.subTest(status=hex(status)):
                code, session, said, _ = run([status])
                self.assertEqual((code, exited(session)), (1, [{'launcher_returncode': status}]))
                self.assertEqual((session.manifest['game_exit_code'], session.manifest['game_exit_abnormal']), (status, True))
                self.assertEqual(session.finish.call_args.args, ('game_exited', 'game exited abnormally with code ' + text))
                last = said.rstrip().splitlines()[-1]
                self.assertTrue(last.startswith('Co-op: the game ended abnormally (exit code ' + text), last)
                self.assertIn('Session folder: ' + NAME, said)

    def test_the_code_that_follows_the_reader_by_a_moment_is_waited_for(self):
        code, session, said, child = run([None, 0])
        self.assertEqual((code, exited(session)), (0, [{'launcher_returncode': 0}]))
        child.wait.assert_called_once_with(timeout=5)
        code, session, _, _ = run([None, 0xc0000409])
        self.assertEqual((code, session.manifest['game_exit_code']), (1, 0xc0000409))

    def test_a_code_that_cannot_be_read_is_recorded_as_unknown_and_not_invented(self):
        code, session, said, _ = run([None, 'timeout'])
        self.assertEqual((code, exited(session)), (0, [{'launcher_returncode': None}]))
        self.assertNotIn('abnormally', said)

    def test_a_wine_wrapper_status_is_not_judged_and_nothing_waits_for_it(self):
        for status in (None, 5):
            code, session, said, child = run([status], windows=False)
            self.assertEqual((code, exited(session)), (0, [{'launcher_returncode': status}]))
            child.wait.assert_not_called()
            self.assertNotIn('abnormally', said)

    def test_an_archive_that_cannot_be_completed_is_reported_and_the_originals_are_named(self):
        code, session, said, _ = run([0], finish=OSError(28, 'No space left on device'))
        self.assertEqual(code, 1)
        last = said.rstrip().splitlines()[-1]
        self.assertTrue(last.startswith('Co-op: the session logs could not be completed (OSError: [Errno 28]'), last)
        self.assertIn(NAME, last)
        self.assertEqual(session.published.call_args.args[2], 'archive_failed')
        code, session, said, _ = run([0xc0000005], finish=ValueError('Archive input budget exceeded'))
        self.assertEqual(code, 1)
        self.assertIn('ended abnormally', said)
        self.assertIn('could not be completed', said)


class Flaky:
    """A launcher log file that refuses the writes whose text contains ``refuse`` (once each time)."""
    def __init__(self, file, refuse): self.file, self.refuse = file, refuse
    def write(self, text):
        if self.refuse and self.refuse in text:
            self.refuse = None
            raise OSError(28, 'No space left on device')
        return self.file.write(text)
    def flush(self): self.file.flush()


class LauncherLog(unittest.TestCase):
    def session(self, refuse=None, result=0, folder=NAME):
        def main(argv):
            launch.LAST.clear()
            if folder:
                launch.LAST['session_folder'] = folder
                print('Session folder: ' + folder, file=sys.stderr, flush=True)
            print('Co-op logs: somewhere', file=sys.stderr, flush=True)
            return result
        opened = wrapper.ConsoleCopy.__init__
        def start(copy, path):
            opened(copy, path)
            copy.file = Flaky(copy.file, refuse)
        with tempfile.TemporaryDirectory() as temp:
            log = Path(temp) / 'launcher.log'
            saved = sys.stdout, sys.stderr
            try:
                with patch.object(wrapper.ConsoleCopy, '__init__', start), patch.object(launch, 'main', main):
                    code = wrapper.main([str(log), '--app', 'x', '--role', 'guest'])
            finally:
                sys.stdout, sys.stderr = saved
                launch.LAST.clear()
            return code, log.read_text().splitlines()

    def closing(self, lines):
        """What the graphical launcher's closing-line test finds."""
        self.assertIn('line.StartsWith("Launcher session exit code")', LAUNCHER)
        return [line for line in lines if line.startswith('Launcher session exit code')]

    def folders(self, lines):
        pattern = re.search(r'Regex\.Match\(line, @"([^"]+)"\)', LAUNCHER).group(1)
        return [m.group(1) for m in (re.match(pattern, line) for line in lines) if m]

    def test_a_whole_log_ends_with_the_session_named_again_and_the_closing_line(self):
        code, lines = self.session()
        self.assertEqual((code, self.closing(lines)), (0, ['Launcher session exit code 0']))
        self.assertEqual(self.folders(lines), [NAME, NAME])

    def test_a_lost_session_folder_line_is_restated_and_the_log_is_reported_incomplete(self):
        for result in (0, 1):
            code, lines = self.session(refuse='Session folder:', result=result)
            with self.subTest(result=result):
                self.assertEqual((code, self.closing(lines)), (result, []))
                self.assertEqual(self.folders(lines), [NAME], 'the graphical launcher still finds this session')
                self.assertTrue(lines[-1].startswith('Launcher log incomplete: 1 writes were lost.  Session result %d' % result), lines[-1])

    def test_any_other_lost_line_marks_the_log_incomplete_too(self):
        code, lines = self.session(refuse='Co-op logs')
        self.assertEqual(self.closing(lines), [])
        self.assertTrue(lines[-1].startswith('Launcher log incomplete'))

    def test_a_refused_restatement_is_a_gap_as_well_and_a_lost_closing_line_leaves_none(self):
        code, lines = self.session(refuse='Launcher session exit code')
        self.assertEqual(self.closing(lines), [])

    def test_a_start_that_made_no_session_names_none(self):
        code, lines = self.session(folder=None, result=1)
        self.assertEqual((code, self.folders(lines), self.closing(lines)), (1, [], ['Launcher session exit code 1']))


if __name__ == '__main__':
    unittest.main()
