"""Windows CreateProcess arguments and real failure archives, without a game."""
import contextlib
import gzip
import io
import json
from pathlib import Path, PureWindowsPath
import sys
import tempfile
import unittest
from unittest.mock import Mock,patch
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'packaging/alpha02'))
import alpha02_launch as launch


class WindowsLaunchFailureTests(unittest.TestCase):
    def test_windows_command_is_one_unquoted_unicode_executable_without_shell_or_python(self):
        app=PureWindowsPath('C:/GOG Games/Fallout Tactics café Alpha02')
        session=Mock(manifest={});records=launch.Records(session,launch.time.monotonic(),60)
        child=Mock(pid=123);reader=Mock();console=Mock()
        with patch.object(launch.os,'name','nt'),patch.object(launch.subprocess,'Popen',return_value=child)as popen, \
                patch.object(launch.r,'WindowsProcess',return_value=reader):
            result=launch.launch_owned(app,None,None,console,records)
        self.assertEqual(result,(child,reader))
        self.assertEqual(popen.call_args.args[0],[str(app/'BOS.exe')])
        self.assertEqual(popen.call_args.kwargs['cwd'],app)
        self.assertIs(popen.call_args.kwargs['shell'],False)
        self.assertEqual(records.game_start_state,'started')

    def archive_case(self,*,reject):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);base=Path(temp.name)
        secret='password=SHOULD_NEVER_APPEAR_IN_ARCHIVE'
        child=Mock(pid=123);child.poll.return_value=None
        process=Mock(pid=123,identity=None,creation=None)
        original=launch.launch_owned
        def rejected(*args):
            error=OSError(8,secret);error.winerror=193
            with patch.object(launch.os,'name','nt'),patch.object(launch.subprocess,'Popen',side_effect=error):
                return original(*args)
        with patch.object(launch.profile,'verify_inputs',return_value=dict(image=b'image',input_hashes={})), \
                patch.object(launch.profile,'loaded_checks',return_value=()), \
                patch.object(launch.profile,'verify_loaded'),patch.object(launch.profile,'verify_startup'), \
                patch.object(launch,'Workers',return_value=Mock(role='guest')), \
                patch.object(launch.r,'Subreaper'),patch.object(launch.r,'publish_result'), \
                patch.object(launch,'launch_owned',side_effect=rejected if reject else lambda *a:(child,process)), \
                patch.object(launch,'supervise',side_effect=ValueError(secret)), \
                contextlib.redirect_stderr(io.StringIO())as console:
            result=launch.run(base/'game café','guest',base/'logs',base/'originals',base/'checkpoints',debug=True)
        self.assertEqual(result,1)
        archives=list((base/'logs').glob('*.zip'));self.assertEqual(len(archives),1)
        with zipfile.ZipFile(archives[0])as z:
            self.assertIsNone(z.testzip());rows=[]
            for name in z.namelist():
                raw=z.read(name);self.assertNotIn(secret.encode(),raw)
                if name.endswith('manifest.json'):manifest=json.loads(raw)
                elif name.endswith('.jsonl.gz'):
                    decoded=gzip.decompress(raw);self.assertNotIn(secret.encode(),decoded)
                    rows.extend(json.loads(line)for line in decoded.splitlines())
        child.terminate.assert_not_called();child.kill.assert_not_called()
        return manifest,rows,console.getvalue()

    def test_winerror193_archive_has_attempt_code_stack_and_no_running_game_claim(self):
        manifest,rows,console=self.archive_case(reject=True)
        detail=manifest['failure_details'];self.assertEqual(detail['winerror'],193)
        self.assertEqual(detail['phase'],'game_launch');self.assertIs(detail['game_left_running'],False)
        self.assertEqual(detail['attempt']['argv'],[detail['attempt']['cwd']+'/BOS.exe'])
        self.assertTrue(detail['traceback']);self.assertIn('no game left running',console)
        self.assertEqual(manifest['status'],'launcher_failed')
        self.assertIn('subprocess_attempt',[r['kind']for r in rows])
        self.assertIn('subprocess_failure',[r['kind']for r in rows])
        self.assertNotIn('subprocess_started',[r['kind']for r in rows])
        self.assertTrue(all(set(f)=={'file','line','function'}for f in detail['traceback']))

    def test_worker_exception_archive_keeps_stack_and_actual_live_child_status(self):
        manifest,rows,console=self.archive_case(reject=False)
        detail=manifest['failure_details'];self.assertEqual(detail['exception_type'],'ValueError')
        self.assertEqual(detail['phase'],'worker_supervision');self.assertIs(detail['game_left_running'],True)
        self.assertTrue(detail['traceback']);self.assertIn('game left running',console)
        self.assertIn('launcher_failure',[r['kind']for r in rows])


if __name__=='__main__':unittest.main()
