"""Native cache survival before launcher startup, without fabricated completion."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import campaign_export_recovery as p


class Recovery(unittest.TestCase):
    def test_large_valid_member_keeps_the_existing_total_read_budget(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);source=root/'current';source.mkdir()
            member=source/'mission03.sav'
            raw=b'w'*(2*1024*1024+1)
            member.write_bytes(raw)
            result=p.preserve(source,root/'recovery',reason='prelaunch')
            self.assertEqual((Path(result['path'])/member.name).read_bytes(),raw)
            with (source/'save.cam').open('wb') as stream:
                stream.truncate(p.MAX_PACKAGE)
            with self.assertRaises(ValueError):
                p.preserve(source,root/'overflow',reason='prelaunch')
            self.assertFalse((root/'overflow').exists())
    def test_create_only_unchanged_backup_survives_native_cache_deletion(self):
        with tempfile.TemporaryDirectory()as d:
            d=Path(d);source=d/'current';source.mkdir();root=d/'recovery'
            for name in p.NAMES:(source/name).write_bytes(('native-'+name).encode())
            first=p.preserve(source,root,reason='prelaunch')
            second=p.preserve(source,root,reason='completed-export')
            self.assertEqual(first['identity'],second['identity'])
            self.assertEqual(len(list(root.iterdir())),1)
            for name in p.NAMES:
                raw=(source/name).read_bytes();(source/name).unlink()
                self.assertEqual((Path(first['path'])/name).read_bytes(),raw)

    def test_corrupt_existing_backup_refuses_instead_of_replacing(self):
        with tempfile.TemporaryDirectory()as d:
            d=Path(d);source=d/'current';source.mkdir();(source/'save.cam').write_bytes(b'native')
            result=p.preserve(source,d/'recovery',reason='prelaunch')
            (Path(result['path'])/'save.cam').write_bytes(b'corrupt')
            with self.assertRaises(ValueError):p.preserve(source,d/'recovery',reason='prelaunch')
            self.assertEqual((Path(result['path'])/'save.cam').read_bytes(),b'corrupt')

    def test_symlink_input_and_unstable_cache_fail_closed(self):
        with tempfile.TemporaryDirectory()as d:
            d=Path(d);source=d/'current';source.mkdir();outside=d/'outside';outside.write_bytes(b'keep')
            (source/'save.cam').symlink_to(outside)
            with self.assertRaises((ValueError,OSError)):p.preserve(source,d/'recovery',reason='prelaunch')
            self.assertEqual(outside.read_bytes(),b'keep')
            (source/'save.cam').unlink();(source/'save.cam').write_bytes(b'native')
            original=p.c.read;calls=[]
            def read(path,*args):
                result=original(path,*args);calls.append(path)
                return (result[0]+b'changed',result[1])if len(calls)==2 else result
            with patch.object(p.c,'read',side_effect=read),self.assertRaises(ValueError):
                p.preserve(source,d/'recovery',reason='prelaunch')
            self.assertFalse((d/'recovery').exists())

    def test_local_ack_is_exact_episode_pid_world_and_atomic(self):
        import struct
        with tempfile.TemporaryDirectory()as d:
            app=Path(d);episode=dict(native_pid=1234,episode=2)
            p.acknowledge(app,episode,0x12345678)
            target=app/'core/user/alpha02-load/session-export-preserved.bin'
            self.assertEqual(target.read_bytes(),struct.pack('<5I',0x50584541,1,1234,2,0x12345678))
            with self.assertRaises(ValueError):p.acknowledge(app,dict(native_pid=0,episode=2),1)

    def test_guest_completed_export_is_preserved_and_acknowledged_without_checkpoint_publication(self):
        import struct
        import sys
        import time
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'packaging/alpha02'))
        from alpha02_workers import Workers
        with tempfile.TemporaryDirectory()as d:
            app=Path(d)/'app';current=app/'core/user/$$current$$';current.mkdir(parents=True)
            root=Path(d)/'checkpoints'
            for name in('save.cam','mission01.sav'):(current/name).write_bytes(('guest-native-'+name).encode())
            worker=Workers.__new__(Workers)
            worker.app=app;worker.current=current;worker.root=root;worker.host=None
            worker.next_files=time.monotonic()+60;worker.episode=None;worker.preserved_export=None
            terminal=[0]*26;terminal[0]=3;terminal[1]=0x12345678;terminal[21]=1;terminal[22]=1
            episode=dict(episode=2,native_pid=1234,new_episode=0,join_episode=1,load_episode=0)
            events=[]
            worker.observe(dict(session_lifecycle=episode,m1_handoff=list(struct.pack('<26I',*terminal))),
                           lambda topic,value:events.append((topic,value)))
            receipt=app/'core/user/alpha02-load/session-export-preserved.bin'
            self.assertEqual(receipt.read_bytes(),struct.pack('<5I',0x50584541,1,1234,2,0x12345678))
            self.assertEqual(len(list((root/'recoveries').glob('native-cache-*'))),1)
            self.assertFalse((root/'latest-automatic.json').exists())
            self.assertEqual(worker.preserved_export,(2,0x12345678))
            self.assertEqual(events[0][0],'completed_export_recovery')
