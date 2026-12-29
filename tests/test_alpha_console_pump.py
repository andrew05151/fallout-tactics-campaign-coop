"""Real subprocess pipes: retain a short crash message before writer exit."""
from pathlib import Path
import importlib.util
import subprocess
import sys
import tempfile
import time
import unittest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('console_record',ROOT/'packaging/coop-alpha/alpha_record.py')
record=importlib.util.module_from_spec(spec);spec.loader.exec_module(record)


class ConsolePump(unittest.TestCase):
    def test_short_message_is_written_while_child_and_pipe_remain_open(self):
        with tempfile.TemporaryDirectory()as directory:
            path=Path(directory)/'console.log';message=b'native crash: address 00401234\n'
            child=subprocess.Popen([sys.executable,'-c',
                'import os,sys;os.write(1,'+repr(message)+');sys.stdin.buffer.read(1)'],
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
            pump=record.ConsolePump(path);pump.start(child.stdout)
            try:
                deadline=time.monotonic()+5
                while path.read_bytes()!=message and time.monotonic()<deadline:
                    time.sleep(.01)
                self.assertEqual(path.read_bytes(),message)
                self.assertIsNone(child.poll())
                self.assertTrue(pump.thread.is_alive())
            finally:
                child.stdin.close()
                try:child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill();child.wait(timeout=5)
                result=pump.finish()
            self.assertEqual(result,dict(bytes=len(message),truncated=False,error=None,still_draining=False))

    def test_large_output_is_drained_after_retention_limit(self):
        with tempfile.TemporaryDirectory()as directory:
            path=Path(directory)/'console.log'
            child=subprocess.Popen([sys.executable,'-c',
                'import sys;sys.stdout.buffer.write(b"x"*(4*1024*1024+123))'],stdout=subprocess.PIPE)
            pump=record.ConsolePump(path);pump.start(child.stdout)
            try:child.wait(timeout=10)
            finally:
                if child.poll()is None:child.kill();child.wait(timeout=5)
                result=pump.finish()
            self.assertEqual(result,dict(bytes=4*1024*1024,truncated=True,error=None,still_draining=False))
            self.assertEqual(path.stat().st_size,4*1024*1024)


if __name__=='__main__':unittest.main()
