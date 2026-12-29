"""Release V1 launcher: Solo Play starts only what its installer wrote, and a normal (not debug) session still reports a crash."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'packaging/alpha02'))
import alpha02_profile as profile
import alpha02_launch as launch
import alpha02_crash as crash
from tools import campaign_crash_note as layer

IMAGE = b'the exact game image of this test'


def note(eip):
    """A complete crash note with no module list and no stack."""
    words = dict.fromkeys(layer.HEADER_FIELDS, 0)
    words.update(magic=layer.MAGIC, version=1, code=0xC0000005, eip=eip, address=eip)
    return struct.pack('<%dI' % len(words), *words.values()) + layer.TRAILER


class LostConnection(unittest.TestCase):
    def test_a_dialogue_given_up_on_a_partner_that_never_answered_says_the_connection_was_lost(self):
        for peer_phase, error, lost in ((1, 0, True), (19, 0, False), (1, 3, False)):
            records = launch.Records(Mock(manifest={}), 0, 60)
            said = io.StringIO()
            with contextlib.redirect_stderr(said):
                records.snapshot(dict(unified_context=1, world=1, goal04_runtime=dict(
                    story=dict(recovery_result=2, peer_phase=peer_phase), trade=dict(error=error))))
            self.assertEqual('The connection to the other player was lost' in said.getvalue(), lost, (peer_phase, error))


class SharedCampaignFolderName(unittest.TestCase):
    """A game folder renamed after installation must not write its checkpoints into another installation's campaign folder."""
    def launch_from(self, name, role):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            app = base/name
            (app/'core/user').mkdir(parents=True)
            before = sorted(path.relative_to(base).as_posix() for path in base.rglob('*'))
            said = io.StringIO()
            with patch.object(launch, 'run', return_value=0) as run, patch.object(launch, 'run_solo', return_value=0) as solo, \
                    contextlib.redirect_stderr(said):
                code = launch.main(['--app', str(app), '--role', role, '--logs', str(base/'logs')])
            self.assertEqual(sorted(path.relative_to(base).as_posix() for path in base.rglob('*')), before)
            return code, said.getvalue(), run.called or solo.called

    def test_host_and_guest_refuse_to_start_from_a_reserved_name(self):
        for role in ('host', 'guest'):
            for name, owner, folder in (('Tactics-alpha02', 'Tactics', 'Tactics-alpha02-checkpoints'),
                                        ('Tactics-ALPHA02', 'Tactics', 'Tactics-ALPHA02-checkpoints'),
                                        ('Tactics-checkpoints', 'Tactics', 'Tactics-checkpoints')):
                with self.subTest(role=role, name=name):
                    code, said, started = self.launch_from(name, role)
                    self.assertEqual((code, started), (1, False), said)
                    self.assertIn('Co-op: launch refused: Give the game folder another name', said)
                    self.assertIn('and the folder of campaign files beside it (its name ends in "-checkpoints") the matching new name', said)
                    self.assertIn(folder + ', which belongs to a game installed in "%s"' % owner, said)

    def test_other_names_and_solo_play_start(self):
        for name, role in (('Fallout Tactics Co-op', 'host'), ('alpha02 tactics', 'guest'), ('Tactics-alpha02', 'solo')):
            with self.subTest(name=name, role=role):
                code, said, started = self.launch_from(name, role)
                self.assertEqual((code, started), (0, True), said)


class SoloPlay(unittest.TestCase):
    def setUp(self):
        # A launcher starts in a fresh process.  What other tests imported is not part of its source record, which refuses a module
        # over 2 MB (the installer's tests load the 4 MB curtain art).
        fresh = patch.dict(sys.modules); fresh.start(); self.addCleanup(fresh.stop)
        for name in [name for name in sys.modules if name.startswith('tools.')]: del sys.modules[name]
        temporary = tempfile.TemporaryDirectory(); self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.app = self.base/'Game Solo'; (self.app/'core/user').mkdir(parents=True)
        (self.app/'BOS.exe').write_bytes(IMAGE)
        (self.app/'core/map.mis').write_bytes(b'corrected map')
        digest = hashlib.sha256(IMAGE).hexdigest()
        (self.app/'coop-solo.json').write_text(json.dumps(dict(format='fot-coop-solo-1', image_sha256=digest,
            files={'core/map.mis': hashlib.sha256(b'corrected map').hexdigest()})))
        pinned = patch.object(profile, 'IMAGE_SHA', digest); pinned.start(); self.addCleanup(pinned.stop)

    def run_solo(self, during):
        polls = []
        def poll():
            polls.append(1)
            if len(polls) == 2: during()
            return None if len(polls) < 3 else 0
        child = Mock(pid=7); child.poll.side_effect = poll
        said = io.StringIO()
        with patch.object(launch, 'launch_owned', return_value=(child, None)), patch.object(launch.r, 'Subreaper'), \
                patch.object(launch, 'ConsolePump', return_value=Mock(finish=Mock(return_value={}))), \
                patch.object(launch.time, 'sleep'), patch.object(launch, 'Workers') as workers, \
                contextlib.redirect_stderr(said):
            code = launch.main(['--app', str(self.app), '--role', 'solo', '--logs', str(self.base/'logs')])
        workers.assert_not_called()
        return code, said.getvalue()

    def test_a_crash_is_reported_from_a_quiet_solo_session(self):
        def crashed(): (self.app/crash.NOTE).write_bytes(note(0x4df725))
        code, said = self.run_solo(crashed)
        self.assertEqual(code, 0, said)
        self.assertIn('Co-op: the game crashed. Crash report: ', said)
        reports = list((self.base/'logs/crashes').glob('crash-*.txt'))
        self.assertEqual(len(reports), 1)
        report = reports[0].read_text()
        self.assertIn('Role: solo', report)
        self.assertIn('Exception: 0xC0000005', report)
        self.assertFalse((self.app/crash.NOTE).exists())
        (session,) = (self.base/'logs/sessions').iterdir()
        self.assertTrue(session.name.startswith('solo-'))
        self.assertEqual(sorted(path.name for path in session.iterdir() if path.suffix == '.gz'), [], 'no event stream')
        manifest = json.loads((session/'manifest.json').read_text())
        self.assertEqual((manifest['status'], manifest['debug']), ('game_exited', False))
        self.assertIn('crash_report', [row['kind'] for row in manifest['recent_events']])
        self.assertEqual(list(self.base.glob('*checkpoints')), [])

    def test_a_changed_map_is_refused_before_the_game_starts(self):
        (self.app/'core/map.mis').write_bytes(b'something else')
        code, said = self.run_solo(lambda: None)
        self.assertEqual(code, 1)
        self.assertIn('Co-op: launch refused: Solo Play file differs from what was installed: core/map.mis', said)


class ColourDepth(unittest.TestCase):
    """core/bos.cfg with a depth of 0 makes the game close while starting: the launcher sets it to 32 just before the start."""
    OTHER = b'{display.cursorMode} = {hardware}\r\n{display.height} = {600}\r\n{misc.note} = {\xe9}\r\n'

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(); self.addCleanup(temporary.cleanup)
        self.app = Path(temporary.name); (self.app/'core').mkdir()
        self.config = self.app/'core/bos.cfg'
        self.records = Mock()

    def repair(self, before):
        if before is not None: self.config.write_bytes(before)
        said = io.StringIO()
        with contextlib.redirect_stderr(said): launch.repair_colour_depth(self.app, self.records)
        self.assertEqual([p.name for p in (self.app/'core').iterdir()], [] if before is None else ['bos.cfg'])
        return said.getvalue()

    def test_an_invalid_depth_becomes_32_and_nothing_else_changes(self):
        for bad in (b'0', b'8', b'', b'junk'):
            said = self.repair(b'{display.bpp} = {' + bad + b'}\r\n' + self.OTHER)
            self.assertEqual(self.config.read_bytes(), b'{display.bpp} = {32}\r\n' + self.OTHER, bad)
            self.assertEqual(said.count('\n'), 1); self.assertTrue(said.startswith('Co-op: '), said)
        self.repair(self.OTHER + b'{display.bpp}={0}')          # no final newline, not the first line
        self.assertEqual(self.config.read_bytes(), self.OTHER + b'{display.bpp}={32}')

    def test_a_valid_depth_a_missing_line_or_two_lines_are_left_alone(self):
        for before in (b'{display.bpp} = {16}\r\n', b'{display.bpp} = {32}\r\n', self.OTHER,
                       b'{display.bpp} = {0}\r\n{display.bpp} = {32}\r\n'):
            with patch.object(launch.os, 'replace') as replace:
                self.assertEqual(self.repair(before), '')
            replace.assert_not_called(); self.assertEqual(self.config.read_bytes(), before)
        self.records.emit.assert_not_called()

    def test_a_missing_unreadable_or_busy_file_does_not_stop_the_start(self):
        self.assertEqual(self.repair(None), '')
        before = b'{display.bpp} = {0}\r\n'
        with patch.object(launch.r, 'regular', side_effect=PermissionError(13, 'in use')):
            self.assertEqual(self.repair(before), '')
        with patch.object(launch.os, 'replace', side_effect=PermissionError(13, 'in use')):
            self.assertEqual(self.repair(before), '')
        self.assertEqual(self.config.read_bytes(), before)

    def test_a_write_protected_file_is_left_alone_and_no_temporary_is_made(self):
        before = b'{display.bpp} = {0}\r\n'
        self.config.write_bytes(before); self.config.chmod(0o444); self.addCleanup(self.config.chmod, 0o644)
        with patch.object(launch.tempfile, 'mkstemp') as temporary:
            launch.repair_colour_depth(self.app, self.records)
        temporary.assert_not_called(); self.assertEqual(self.config.read_bytes(), before)

    def test_no_temporary_stays_when_the_file_turns_read_only_under_the_repair(self):
        remove = os.remove

        def as_windows(path):                       # Windows does not remove a read-only file
            if not os.stat(path).st_mode & 0o200: raise PermissionError(13, 'read-only')
            remove(path)

        def refused(temporary, path):
            os.chmod(temporary, 0o444); raise PermissionError(13, 'access denied')
        with patch.object(launch.os, 'replace', refused), patch.object(launch.os, 'remove', as_windows):
            self.assertEqual(self.repair(b'{display.bpp} = {0}\r\n'), '')

    def test_it_is_done_before_the_game_of_any_role_starts(self):
        for role in ('host', 'guest', 'solo'):
            self.config.write_bytes(b'{display.bpp} = {0}\r\n')
            seen = []
            def start(*unused): seen.append(self.config.read_bytes()); return Mock(pid=7), None
            records = Mock(coop_role=role)
            with patch.object(launch.r, 'launch_game', side_effect=start), contextlib.redirect_stderr(io.StringIO()):
                launch.launch_owned(self.app, None, None, Mock(), records)
            self.assertEqual(seen, [b'{display.bpp} = {32}\r\n'], role)

if __name__ == '__main__':
    unittest.main()
