"""The emitted native special-encounter recognizer refuses exactly the deferred specials, in both spellings.

Z18 (names the co-op team), Z19/Z23/Z24 (original actors without 'Player Index') and Z22 (silent worker stall) cannot
be admitted by the Host worker; accepting them natively only produces a 90 s "Mission entry timed out". The recognizer
must treat them like any unsupported destination so the existing refusal path (dialog, decline state) applies.

This runs the real emitted code under qemu-i386 for every original special, for the ``.mis`` mission path and the
``user/$$current$$/...sav`` cache path. A missing toolchain fails the test (never skipped).
"""
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import campaign_checkpoint as checkpoint
from tools import campaign_encounter_capture as capture

CODE = 0x1700000
DEFERRED = {'Z18', 'Z19', 'Z22', 'Z23', 'Z24'}
MISSION = 'campaigns/missions/special/'
CACHE = 'user/$$current$$/'


def wide(text):
    return text.encode('utf-16-le') + b'\0\0'


def run(entry, path):
    for tool in ('as', 'ld', 'qemu-i386'):
        if shutil.which(tool) is None:
            raise AssertionError(f'{tool} is required to run the emitted recognizer (not skipped)')
    machine, symbols = capture.code(authored=True, authored_revisits=True, warm_bunker=True, address=CODE)
    data = struct.pack('<I', len(path)) + wide(path)
    source = f'''.intel_syntax noprefix
.global _start
.section .text,"ax"
_start:
 mov esi,0x2000004
 call {symbols[entry]:#x}
 movzx ebx,al
 mov eax,1
 int 0x80
.section .readable,"ax"
 mov eax,1
 ret
.section .code,"ax"
 .incbin "capture.bin"
.section .data,"aw"
 .incbin "path.bin"
'''
    link = f'''SECTIONS {{
 . = 0x1000000; .text : {{ *(.text) }}
 . = {capture.READABLE:#x}; .readable : {{ *(.readable) }}
 . = {CODE:#x}; .code : {{ *(.code) }}
 . = 0x2000000; .data : {{ *(.data) }}
}}
'''
    with tempfile.TemporaryDirectory(prefix='recognizer-') as directory:
        folder = Path(directory)
        (folder / 'capture.bin').write_bytes(machine)
        (folder / 'path.bin').write_bytes(data)
        (folder / 'h.s').write_text(source)
        (folder / 'link.ld').write_text(link)
        subprocess.run(['as', '--32', '-o', 'h.o', 'h.s'], cwd=folder, check=True, capture_output=True)
        subprocess.run(['ld', '-m', 'elf_i386', '-T', 'link.ld', '-e', '_start', '-o', 'h.elf', 'h.o'],
                       cwd=folder, check=True, capture_output=True)
        done = subprocess.run(['qemu-i386', './h.elf'], cwd=folder, capture_output=True, timeout=60)
    if done.returncode < 0:
        raise AssertionError(f'recognizer harness crashed on {path}: {done.stderr!r}')
    return done.returncode


class NativeRecognizer(unittest.TestCase):
    def test_every_original_special_in_both_spellings(self):
        codes = sorted(checkpoint.SPECIAL_LOCATION_NAMES)
        self.assertEqual(len(codes), 30)
        for code in codes:
            expected = 0 if code in DEFERRED else int(code[1:])
            with self.subTest(code=code, form='mission'):
                self.assertEqual(run('authored_mission', f'{MISSION}{checkpoint.special_cache_name(code)[:-4]}.mis'),
                                 expected)
            with self.subTest(code=code, form='cache'):
                self.assertEqual(run('authored_cache', f'{CACHE}{checkpoint.special_cache_name(code)}'), expected)

    def test_unknown_or_malformed_specials_are_not_recognized(self):
        for path in (f'{MISSION}MissionT05.mis', f'{MISSION}missionZ13.mis', f'{MISSION}missionZ28.mis',
                     f'{MISSION}missionZ00.mis', f'{MISSION}MissionQ01.mis', f'{MISSION}missionZ01.mix',
                     f'{CACHE}missionZ01.sav'.replace('missionZ01', 'missionZ1')):
            with self.subTest(path=path):
                self.assertEqual(run('authored_mission', path), 0)


if __name__ == '__main__':
    unittest.main()
