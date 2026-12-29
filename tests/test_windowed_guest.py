"""Focused offline launcher tests; no game, Windows API or VM activity."""
import contextlib
import importlib.util
import io
import hashlib
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest import mock

HERE=Path(__file__).resolve().parent
REPO=HERE.parent
sys.path[:0]=[str(REPO/'packaging/alpha02'),str(REPO)]
spec=importlib.util.spec_from_file_location('windowed_guest_draft',REPO/'packaging/alpha02/alpha02_launch.py')
p=importlib.util.module_from_spec(spec);spec.loader.exec_module(p)

class WindowedGuest(unittest.TestCase):
    def test_windows_default_and_opt_in_keep_actual_argv_logs_and_owned_reader(self):
        for flag in (False,True):
            app=Path('/owned-app');child=SimpleNamespace(pid=1234,stdout=io.BytesIO())
            process=SimpleNamespace(app=None,check=mock.Mock());console=mock.Mock();records=mock.Mock()
            with (self.subTest(windowed=flag),mock.patch.object(p,'os',SimpleNamespace(name='nt',environ={})),
                    mock.patch.object(p.subprocess,'Popen',return_value=child)as spawn,
                    mock.patch.object(p.r,'WindowsProcess',return_value=process)as reader):
                result=p.launch_owned(app,None,None,console,records,windowed=flag)
            expected=[str(app/'BOS.exe')]+(['-w']if flag else[])
            self.assertEqual(spawn.call_args.args[0],expected)
            self.assertFalse(spawn.call_args.kwargs['shell'])
            self.assertEqual(records.launch_attempt['argv'],expected)
            self.assertEqual(records.launch_attempt['image_sha256'],p.profile.IMAGE_SHA)
            reader.assert_called_once_with(1234) # no write-access app constructor
            self.assertEqual(process.app,app);process.check.assert_called_once()
            console.start.assert_called_once_with(child.stdout)
            self.assertEqual(result,(child,process))

    def test_windowed_wine_and_nonboolean_refused_without_spawn(self):
        for name,flag in [('posix',True),('nt','-w')]:
            with (self.subTest(os=name,flag=flag),mock.patch.object(p,'os',SimpleNamespace(name=name,environ={})),
                    mock.patch.object(p.subprocess,'Popen')as spawn):
                with self.assertRaises(ValueError):p.launch_owned(Path('/owned-app'),None,None,mock.Mock(),mock.Mock(),windowed=flag)
                spawn.assert_not_called()

    def test_host_windowed_rejected_before_verification_or_spawn(self):
        with (mock.patch.object(p,'os',SimpleNamespace(name='nt',environ={})),mock.patch.object(p.profile,'verify_inputs')as verify,
                mock.patch.object(p,'launch_owned')as spawn):
            with self.assertRaises(ValueError):p.run(Path('/app'),'host',Path('/logs'),Path('/originals'),Path('/checkpoints'),windowed=True)
            verify.assert_not_called();spawn.assert_not_called()

    def test_input_verification_failure_prevents_spawn_even_when_opted_in(self):
        with (mock.patch.object(p,'os',SimpleNamespace(name='nt',environ={})),mock.patch.object(p.r,'safe_path',side_effect=lambda x:x),
                mock.patch.object(p.profile,'verify_inputs',side_effect=ValueError('actual input gate refused')),
                mock.patch.object(p,'launch_owned')as spawn):
            with self.assertRaises(ValueError):p.run(Path('/app'),'guest',Path('/logs'),Path('/originals'),Path('/checkpoints'),windowed=True)
            spawn.assert_not_called()

    def test_run_propagates_only_opt_in_and_keeps_workers_loaded_checks_and_cleanup(self):
        for flag,environment,expected in [(False,{},False),(False,{'FOT_GUEST_WINDOWED':'0'},False),(False,{'FOT_GUEST_WINDOWED':''},False),(False,{'FOT_GUEST_WINDOWED':'1'},True),(True,{},True)]:
            order=[];app=Path('/app');inputs={'image':b'pinned-image','input_hashes':{}}
            child=SimpleNamespace(pid=1234,poll=lambda:0)
            process=SimpleNamespace(pid=1234,creation=99,close=mock.Mock())
            session=SimpleNamespace(folder=Path('/session'),manifest={},save=mock.Mock(),finish=mock.Mock())
            records=mock.Mock();records.failure=None;workers=SimpleNamespace(service=mock.Mock())
            console=mock.Mock();console.finish.return_value={}
            with self.subTest(windowed=flag,environment=environment),contextlib.ExitStack()as stack:
                def patch(obj,name,**kw):return stack.enter_context(mock.patch.object(obj,name,**kw))
                patch(p,'os',new=SimpleNamespace(name='nt',strerror=os.strerror,environ=environment))
                patch(p,'sys',new=SimpleNamespace(platform='win32',stderr=io.StringIO()))
                patch(p.r,'safe_path',side_effect=lambda x:x)
                patch(p.profile,'verify_inputs',side_effect=lambda *_:(order.append('verify')or inputs))
                checks=patch(p.profile,'loaded_checks',return_value=('existing-checks',))
                loaded=patch(p.profile,'verify_loaded',side_effect=lambda *_:order.append('loaded'))
                startup=patch(p.profile,'verify_startup',side_effect=lambda *_:order.append('startup'))
                worker_factory=patch(p,'Workers',return_value=workers)
                patch(p,'create_session',return_value=session);patch(p,'Records',return_value=records)
                patch(p,'ConsolePump',return_value=console);patch(p.recovery,'preserve',return_value={})
                spawn=patch(p,'launch_owned',side_effect=lambda *a,**k:(order.append('spawn')or(child,process)))
                supervisor=patch(p,'supervise',side_effect=lambda *_:(order.append('supervise')or'game_exited'))
                self.assertEqual(p.run(app,'guest',Path('/logs'),Path('/originals'),Path('/checkpoints'),windowed=flag),0)
                self.assertEqual(order,['verify','spawn','loaded','startup','supervise'])
                self.assertEqual(spawn.call_args.kwargs,{'windowed':True}if expected else{})
                self.assertEqual(worker_factory.call_count,1);checks.assert_called_once_with(inputs['image'])
                loaded.assert_called_once_with(process,('existing-checks',));startup.assert_called_once_with(process)
                supervisor.assert_called_once_with(child,process,workers,records)
                process.close.assert_called_once();session.finish.assert_called_once_with('game_exited',None)

    def test_cli_passes_explicit_boolean_with_default_fullscreen(self):
        for options,expected in [([],False),(['--windowed'],True)]:
            with self.subTest(options=options),mock.patch.object(p,'run',return_value=0)as run:
                self.assertEqual(p.main(['--app','/app','--role','guest']+options),0)
                self.assertEqual(run.call_args.kwargs,{'windowed':expected,'debug':False})
                self.assertEqual(run.call_args.args[1],'guest')

    def test_unknown_cli_argument_rejected_and_cmd_is_unchanged_without_argument_expansion(self):
        with contextlib.redirect_stderr(io.StringIO()),mock.patch.object(p,'run')as run:
            with self.assertRaises(SystemExit)as failure:p.main(['--app','/app','--role','guest','--arbitrary-native-argument'])
            self.assertEqual(failure.exception.code,2);run.assert_not_called()
        cmd=(REPO/'packaging/alpha02/StartGuest.cmd').read_bytes()
        self.assertEqual(hashlib.sha256(cmd).hexdigest(),
            '28ccacc3d9bc61c676e1e15ca6bee1ced8d57a23a54cdd0b2fdafadd2193298e')   # Alpha 5 (Neon L6): the bundled runtime started with -B -X utf8; still passes no batch arguments on
        # There is no batch argument expansion, including quoted --windowed,
        # quoted unknown metacharacters or embedded quotes: all are ignored.
        for token in (b'%*',b'%1',b'%~1',b'FOT_GUEST_WINDOWED'):
            self.assertNotIn(token,cmd)

    def test_invalid_guest_environment_refuses_before_verification_and_spawn(self):
        for value in ('yes',' 1','1 ','--windowed','x&echo MARKER','"1"'):
            with (self.subTest(value=value),mock.patch.object(p,'os',SimpleNamespace(name='nt',environ={'FOT_GUEST_WINDOWED':value})),
                    mock.patch.object(p.profile,'verify_inputs')as verify,mock.patch.object(p,'launch_owned')as spawn):
                with self.assertRaises(ValueError):p.run(Path('/app'),'guest',Path('/logs'),Path('/originals'),Path('/checkpoints'))
                verify.assert_not_called();spawn.assert_not_called()

    def test_environment_only_applies_to_native_windows_guest(self):
        for role,name in [('host','nt'),('guest','posix'),('host','posix')]:
            with (self.subTest(role=role,os=name),mock.patch.object(p,'os',SimpleNamespace(name=name,environ={'FOT_GUEST_WINDOWED':'invalid'})),
                    mock.patch.object(p.r,'safe_path',side_effect=lambda x:x),
                    mock.patch.object(p.profile,'verify_inputs',side_effect=ValueError('reached original verification'))as verify,
                    mock.patch.object(p,'launch_owned')as spawn):
                with self.assertRaisesRegex(ValueError,'reached original verification'):
                    p.run(Path('/app'),role,Path('/logs'),Path('/originals'),Path('/checkpoints'))
                verify.assert_called_once();spawn.assert_not_called()

if __name__=='__main__':unittest.main()
