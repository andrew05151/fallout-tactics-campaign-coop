"""Alpha 5: the Linux launcher's process check reuses the 0.1 s parsed memory map that readable() already keeps.

Identity, ancestry and the exact BOS.exe mapping are still verified on every call; only the /proc/<pid>/maps parse is
shared, with the same 0.1 s bound readable() has always used.  Windows launchers do not use this class.
"""
import importlib.util
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


record = load('alpha_record_maps_cache', ROOT / 'packaging/coop-alpha/alpha_record.py')


@unittest.skipUnless(sys.platform.startswith('linux'), 'Linux launcher only')
class ProcessCheck(unittest.TestCase):
    def process(self, tmp_inode, rows):
        process = record.LinuxProcess.__new__(record.LinuxProcess)
        process.pid, process.app = 1234, Path('/nowhere/app')
        process.identity = dict(starttime=7, uid=1000, state='S', ppid=99)
        process._map_cache, process._map_starts, process._map_deadline = None, None, 0
        process.maps = mock.Mock(side_effect=lambda: [dict(r) for r in rows])
        return process

    def run_check(self, process, inode, now):
        identity = dict(starttime=7, uid=1000, state='S', ppid=4321)
        stat = mock.Mock(st_ino=inode)
        with mock.patch.object(record, 'linux_identity', return_value=identity), \
                mock.patch.object(record.os, 'getuid', return_value=1000), \
                mock.patch.object(record.os, 'getpid', return_value=4321), \
                mock.patch.object(record.Path, 'stat', return_value=stat), \
                mock.patch.object(record.time, 'monotonic', return_value=now):
            return process.check()

    def test_one_map_parse_per_tenth_of_a_second(self):
        rows = [dict(start=0x400000, end=0x500000, read=True, write=False, execute=True, offset=0, inode=55,
                     path='/nowhere/app/BOS.exe', device='00:01')]
        process = self.process(55, rows)
        for now in (10.0, 10.02, 10.05, 10.099):
            self.run_check(process, 55, now)
        self.assertEqual(process.maps.call_count, 1)
        with mock.patch.object(record.time, 'monotonic', return_value=10.05):
            process.readable(0x400000, 16)                 # readable() shares the same copy
        self.assertEqual(process.maps.call_count, 1)
        self.run_check(process, 55, 10.1)
        self.assertEqual(process.maps.call_count, 2)

    def test_identity_and_mapping_still_checked_every_call(self):
        rows = [dict(start=0x400000, end=0x500000, read=True, write=False, execute=True, offset=0, inode=55,
                     path='/nowhere/app/BOS.exe', device='00:01')]
        process = self.process(55, rows)
        self.run_check(process, 55, 20.0)
        with self.assertRaisesRegex(ValueError, 'Exact child BOS mapping missing'):
            self.run_check(process, 56, 20.01)            # the installed file changed: refused from the cached map
        identity = dict(starttime=8, uid=1000, state='S', ppid=4321)
        with mock.patch.object(record, 'linux_identity', return_value=identity), \
                mock.patch.object(record.os, 'getuid', return_value=1000), \
                mock.patch.object(record.time, 'monotonic', return_value=20.02):
            with self.assertRaisesRegex(ValueError, 'Owned game identity changed'):
                process.check()

    def test_a_control_write_checks_the_current_maps(self):
        # Sol review of c4, finding 7: the write path never relies on the 0.1 s snapshot.
        rows = [dict(start=0x400000, end=0x500000, read=True, write=True, execute=True, offset=0, inode=55,
                     path='/nowhere/app/BOS.exe', device='00:01')]
        process = self.process(55, rows)
        process.fd = 3
        self.run_check(process, 55, 30.0)
        self.assertEqual(process.maps.call_count, 1)
        identity = dict(starttime=7, uid=1000, state='S', ppid=4321)
        with mock.patch.object(record, 'linux_identity', return_value=identity), \
                mock.patch.object(record.os, 'getuid', return_value=1000), \
                mock.patch.object(record.os, 'getpid', return_value=4321), \
                mock.patch.object(record.Path, 'stat', return_value=mock.Mock(st_ino=55)), \
                mock.patch.object(record.time, 'monotonic', return_value=30.01), \
                mock.patch.object(record.os, 'pwrite', return_value=4) as pwrite:
            process._write_control(0x400010, b'\0\0\0\0')
            self.assertEqual(process.maps.call_count, 2)       # re-read inside the 0.1 s window
            self.assertEqual(pwrite.call_count, 1)
            rows[0]['inode'] = 56                              # BOS.exe mapping changed since the last snapshot
            with self.assertRaisesRegex(ValueError, 'Exact child BOS mapping missing'):
                process._write_control(0x400010, b'\0\0\0\0')
            self.assertEqual(pwrite.call_count, 1)


if __name__ == '__main__':
    unittest.main()
