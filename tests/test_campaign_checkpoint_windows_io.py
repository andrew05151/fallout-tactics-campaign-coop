"""Offline Windows-platform checkpoint I/O checks; no native Windows claim."""
from contextlib import contextmanager
from copy import deepcopy
import os
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from tools import campaign_checkpoint as checkpoint
from tools import campaign_load_host as host

ROOT=Path(__file__).resolve().parents[1]
FIXTURE=ROOT/'poc/alpha02-persistence-20261109/work/handoff01'


class WindowsOS:
    """Windows branch on local test paths, with POSIX-only APIs truly absent.

    Replace module references, not global os.name: pathlib keeps usable local
    paths, while checkpoint and the established host reader see Windows APIs.
    """
    name='nt'
    missing={'getuid','O_NOFOLLOW','O_NONBLOCK','O_DIRECTORY'}
    def __init__(self):self.overrides={};self.lookups=[]
    def __getattr__(self,name):
        self.lookups.append(name)
        if name in self.missing:raise AttributeError(name)
        if name=='O_BINARY':return 0  # Linux fixture descriptor is already binary.
        if name in self.overrides:return self.overrides[name]
        return getattr(os,name)


@contextmanager
def windows_io():
    platform=WindowsOS()
    with patch.object(checkpoint,'os',platform),patch.object(host,'os',platform):
        yield platform


def stat_copy(info,**changes):
    names=('st_dev','st_ino','st_mode','st_size','st_mtime_ns','st_ctime_ns')
    return SimpleNamespace(**dict({name:getattr(info,name)for name in names},**changes))


class WindowsCheckpointIOTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory();self.addCleanup(self.temporary.cleanup)
        self.root=Path(self.temporary.name)

    def test_windows_creation_read_and_sync_work_without_posix_apis_or_uid_fields(self):
        target=self.root/'native';source=target/'save.cam'
        with windows_io()as platform:
            self.assertEqual(checkpoint.directory(target,create=True),target)
            checkpoint.write(source,b'\x00native\r\n\x1a\xff')
            platform.overrides['fstat']=lambda fd:stat_copy(os.fstat(fd))  # No st_uid.
            raw,stamp=checkpoint.read(source)
            self.assertEqual(raw,b'\x00native\r\n\x1a\xff')
            self.assertEqual(stamp,checkpoint.signature(source.stat()))
            platform.overrides['open']=lambda *args,**kwargs:self.fail('CRT directory open attempted')
            checkpoint.sync_directory(target)
        self.assertNotIn('getuid',platform.lookups)
        self.assertNotIn('O_DIRECTORY',platform.lookups)
        self.assertNotIn('O_NONBLOCK',platform.lookups)

    def test_windows_reader_accepts_only_creation_time_stat_fstat_difference(self):
        source=self.root/'save.cam';source.write_bytes(b'checkpoint')
        with windows_io()as platform:
            platform.overrides['fstat']=lambda fd:stat_copy(os.fstat(fd),st_ctime_ns=os.fstat(fd).st_ctime_ns+123)
            raw,stamp=checkpoint.read(source)
        self.assertEqual(raw,b'checkpoint')
        self.assertEqual(stamp[-1],source.stat().st_ctime_ns+123)
        for field in ('st_dev','st_ino','st_mode','st_size','st_mtime_ns'):
            with self.subTest(changed=field),windows_io()as platform:
                platform.overrides['fstat']=lambda fd:stat_copy(os.fstat(fd),**{field:getattr(os.fstat(fd),field)+1})
                with self.assertRaises(ValueError):checkpoint.read(source)

    def test_changed_handle_and_replaced_path_are_refused(self):
        source=self.root/'save.cam';source.write_bytes(b'checkpoint')
        with windows_io()as platform:
            calls=[0]
            def changing(fd):
                calls[0]+=1;info=os.fstat(fd)
                return stat_copy(info,st_mtime_ns=info.st_mtime_ns+(calls[0]>1))
            platform.overrides['fstat']=changing
            with self.assertRaisesRegex(ValueError,'changed while reading'):checkpoint.read(source)
        with windows_io(),patch.object(host,'_same',return_value=False):
            with self.assertRaisesRegex(ValueError,'changed while reading'):checkpoint.read(source)

    def test_bounds_regular_file_symlink_and_reparse_paths_are_refused(self):
        source=self.root/'save.cam';source.write_bytes(b'checkpoint')
        linked=self.root/'linked';linked.symlink_to(self.root,target_is_directory=True)
        file_link=self.root/'linked.cam';file_link.symlink_to(source)
        with windows_io():
            with self.assertRaises(ValueError):checkpoint.read(source,maximum=3)
            with self.assertRaises(ValueError):checkpoint.read(self.root)
            with self.assertRaises(ValueError):checkpoint.directory(linked)
            with self.assertRaises(ValueError):checkpoint.read(file_link)
            with self.assertRaises(ValueError):checkpoint.read(linked/'save.cam')
        original=Path.lstat
        for reparse in (self.root,source):
            with self.subTest(reparse=str(reparse)):
                def lstat(path,*args,**kwargs):
                    info=original(path,*args,**kwargs)
                    return stat_copy(info,st_file_attributes=0x400)if path==reparse else info
                with windows_io(),patch.object(Path,'lstat',lstat):
                    with self.assertRaisesRegex(ValueError,'reparse|Regular saved input'):
                        checkpoint.read(source)

    def test_parent_reparse_after_read_is_refused(self):
        source=self.root/'save.cam';source.write_bytes(b'checkpoint')
        original=host._read;changed=[False];original_stat=Path.lstat
        def read_then_change(path,maximum):
            result=original(path,maximum);changed[0]=True;return result
        def lstat(path,*args,**kwargs):
            info=original_stat(path,*args,**kwargs)
            return stat_copy(info,st_file_attributes=0x400)if changed[0]and path==self.root else info
        with windows_io(),patch.object(host,'_read',read_then_change),patch.object(Path,'lstat',lstat):
            with self.assertRaisesRegex(ValueError,'reparse'):checkpoint.read(source)

    def test_posix_branch_retains_uid_check_and_directory_fsync(self):
        if os.name=='nt':self.skipTest('POSIX host check')
        source=self.root/'save.cam';source.write_bytes(b'checkpoint')
        with patch.object(checkpoint.os,'getuid',return_value=os.getuid()+1):
            with self.assertRaisesRegex(ValueError,'Owned checkpoint'):checkpoint.directory(self.root)
            with self.assertRaisesRegex(ValueError,'Owned bounded'):checkpoint.read(source)
        with patch.object(checkpoint.os,'fsync',wraps=os.fsync)as flush:
            checkpoint.sync_directory(self.root)
        flush.assert_called_once()


@unittest.skipUnless(all((FIXTURE/'checkpoint-host'/name).is_file()for name in checkpoint.FILES)
                     and (FIXTURE/'host-before-done.json').is_file(),
                     'Real native completed M1 export fixtures required')
class WindowsCheckpointPublicationTests(unittest.TestCase):
    def setUp(self):
        import json
        self.temporary=tempfile.TemporaryDirectory();self.addCleanup(self.temporary.cleanup)
        self.root=Path(self.temporary.name);self.native=self.root/'native';self.native.mkdir()
        self.store=self.root/'checkpoints'
        self.files={name:(FIXTURE/'checkpoint-host'/name).read_bytes()for name in checkpoint.FILES}
        for name,raw in self.files.items():(self.native/name).write_bytes(raw)
        self.pre=json.loads((FIXTURE/'host-before-done.json').read_text())
        self.post=json.loads((FIXTURE/'host-latest.json').read_text());self.post['native_save_result']=[1,1]

    def capture(self):
        monitor=checkpoint.Monitor(self.native,self.store,'windows-io-fixture',checkpoint.IMAGE_SHA,
            checkpoint.signatures(self.native))
        monitor.observe(self.pre)
        for name,raw in self.files.items():
            path=self.native/name;path.unlink();path.write_bytes(raw)
        self.assertEqual(monitor.observe(self.post)['status'],'waiting-for-stable-pair')
        result=monitor.observe(self.post)
        self.assertEqual(result['status'],'published')
        return checkpoint.load(self.store)

    def test_windows_native_fixture_publication_readback_and_pointer_failure_preserve_previous(self):
        import json
        with windows_io()as platform:
            first=self.capture();pointer=(self.store/'latest-automatic.json').read_bytes()
            for name in checkpoint.FILES:self.assertEqual(first['files'][name],self.files[name])
            # Existing immutable publication is idempotent, never overwritten.
            original_receipt=(self.store/first['checkpoint_id']/'receipt.json').read_bytes()
            checkpoint.publish(self.store,first['files'],{'later_receipt':True})
            self.assertEqual((self.store/first['checkpoint_id']/'receipt.json').read_bytes(),
                original_receipt)
            second=deepcopy(first['files']);ownership=json.loads(second['ownership.json'])
            ownership['source_run']='different-native-receipt';second['ownership.json']=checkpoint.encoded(ownership)
            platform.overrides['replace']=lambda *args,**kwargs:(_ for _ in()).throw(OSError('pointer publication refused'))
            with self.assertRaisesRegex(OSError,'pointer publication refused'):
                checkpoint.publish(self.store,second,{})
            self.assertEqual((self.store/'latest-automatic.json').read_bytes(),pointer)
            self.assertEqual(checkpoint.load(self.store)['checkpoint_id'],first['checkpoint_id'])
            self.assertFalse(any(path.name.startswith(('.pending-','.pointer-'))for path in self.store.iterdir()))

    def test_windows_readback_corruption_and_failed_writer_never_advance_pointer(self):
        import json
        with windows_io():
            first=self.capture();pointer=(self.store/'latest-automatic.json').read_bytes()
            second=deepcopy(first['files']);ownership=json.loads(second['ownership.json'])
            ownership['source_run']='readback-refusal';second['ownership.json']=checkpoint.encoded(ownership)
            original=checkpoint.load
            def fail_readback(root,checkpoint_id=None):
                if checkpoint_id is not None:raise ValueError('new bundle readback refused')
                return original(root,checkpoint_id)
            with patch.object(checkpoint,'load',side_effect=fail_readback):
                with self.assertRaisesRegex(ValueError,'readback refused'):
                    checkpoint.publish(self.store,second,{})
            self.assertEqual((self.store/'latest-automatic.json').read_bytes(),pointer)
            with patch.object(checkpoint,'write',side_effect=OSError('file flush refused')):
                with self.assertRaisesRegex(OSError,'flush refused'):
                    checkpoint.publish(self.store,first['files'],{})
            self.assertEqual((self.store/'latest-automatic.json').read_bytes(),pointer)
            self.assertEqual(checkpoint.load(self.store)['checkpoint_id'],first['checkpoint_id'])
            member=self.store/first['checkpoint_id']/'mission01.sav'
            member.write_bytes(first['files']['mission01.sav']+b'corruption')
            with self.assertRaisesRegex(ValueError,'file identity differs'):checkpoint.load(self.store)
            self.assertEqual((self.store/'latest-automatic.json').read_bytes(),pointer)


if __name__=='__main__':unittest.main()
