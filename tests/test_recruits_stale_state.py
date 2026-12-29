"""The runtime-episode reset clears only the natural Recruits capture state, never its counters or other data.

Real emitted x86 under qemu-i386, run twice: BASELINE (the accepted image: the reset call goes straight to the original
callee, so a completed window's capture record survives a Co-op Load) and with the LAYER.  The old defect is that the
stale pair (M==4, M+24/M+28 == epoch 0 / admission 1) equals the pair of the first conversation after a Load, which
``capture_body`` refuses (``tools/campaign_recruits_natural.py`` lines for ``cmp [M],4`` / ``[D+256]`` / ``[D+260]``).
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
from tools import campaign_recruits_natural as natural
from tools import campaign_recruits_stale_state as stale

CODE = 0x1632000
CALLEE = 0x160da56
M = natural.DATA
WORDS = 24                                # M+0 .. M+92 (the reserve is 88 bytes; the next words must stay untouched too)
STALE = [4, 0xaaaa0001, 0xaaaa0002, 0xaaaa0003, 0xaaaa0004, 0xaaaa0005, 0, 1, 0xaaaa0006,   # M+0..M+32 (pair at +24/+28)
         0xbbbb0001, 0xbbbb0002, 0xbbbb0003, 0xbbbb0004, 0xbbbb0005, 0xbbbb0006, 0xbbbb0007,  # counters M+36..M+60
         0xbbbb0008, 0xbbbb0009, 0xbbbb000a, 0xbbbb000b, 0xbbbb000c, 0xbbbb000d, 0xbbbb000e, 0xbbbb000f]


def harness(entry, layer):
    words = ''.join(f' .long {w}\n' for w in STALE)
    call = f'call {entry:#x}' if layer else f'call {CALLEE:#x}'
    return f'''.intel_syntax noprefix
.global _start
.section .text,"ax"
_start:
 mov esi,offset init
 mov edi,{M:#x}
 mov ecx,{WORDS}
 cld
 rep movsd
 mov eax,0x11223344
 mov ebx,0x55667788
 mov edx,0x99aabbcc
 {call}
 cmp eax,0x11223344
 jne bad
 cmp ebx,0x55667788
 jne bad
 cmp edx,0x99aabbcc
 jne bad
 mov esi,{M:#x}
 mov edi,offset out
 mov ecx,{WORDS}
 rep movsd
 mov eax,4
 mov ebx,1
 mov ecx,offset out
 mov edx,{4 * WORDS}
 int 0x80
 mov eax,1
 xor ebx,ebx
 int 0x80
bad:
 mov eax,1
 mov ebx,9
 int 0x80
.section .callee,"ax"
 ret
.section .data,"aw"
init:
{words}out: .zero {4 * WORDS}
'''


LINK = f'''SECTIONS {{
 . = 0x1000000; .text : {{ *(.text) }}
 . = 0x1100000; .data : {{ *(.data) }}
 . = {CALLEE:#x}; .callee : {{ *(.callee) }}
 . = {M & ~0xfff:#x}; .view : {{ *(.view) }}
 . = {CODE:#x}; .code : {{ *(.code) }}
}}
'''


def run(layer):
    for tool in ('as', 'ld', 'qemu-i386'):
        if shutil.which(tool) is None:
            raise AssertionError(f'{tool} is required to run the emitted code (not skipped)')
    machine, entry = stale.build(CODE, CALLEE)
    with tempfile.TemporaryDirectory(prefix='stale-state-') as directory:
        folder = Path(directory)
        (folder / 'page.bin').write_bytes(machine)
        source = harness(entry, layer) + '.section .code,"ax"\n .incbin "page.bin"\n.section .view,"aw"\n .zero 0x1000\n'
        (folder / 'h.s').write_text(source)
        (folder / 'link.ld').write_text(LINK)
        subprocess.run(['as', '--32', '-o', 'h.o', 'h.s'], cwd=folder, check=True, capture_output=True)
        subprocess.run(['ld', '-m', 'elf_i386', '-T', 'link.ld', '-e', '_start', '-o', 'h.elf', 'h.o'],
                       cwd=folder, check=True, capture_output=True)
        done = subprocess.run(['qemu-i386', './h.elf'], cwd=folder, capture_output=True, timeout=60)
    if done.returncode != 0 or len(done.stdout) != 4 * WORDS:
        raise AssertionError(f'harness failed ({done.returncode}): {done.stderr!r}')
    return list(struct.unpack(f'<{WORDS}I', done.stdout))


class StaleState(unittest.TestCase):
    def test_old_defect_the_accepted_image_keeps_the_completed_windows_capture_record(self):
        words = run(layer=False)
        self.assertEqual(words, STALE)
        self.assertEqual((words[0], words[6], words[7]), (4, 0, 1))      # M==4 with the pair (epoch 0, admission 1)

    def test_with_the_layer_only_the_capture_state_is_cleared(self):
        words = run(layer=True)
        self.assertEqual(words[:9], [0] * 9)                              # state and captured identity
        self.assertEqual(words[9:], STALE[9:])                            # counters and everything after: untouched

    def test_cleared_words_are_exactly_the_capture_record(self):
        self.assertEqual((stale.CAPTURE_STATE, stale.CLEARED_WORDS), (0xd12400, 9))

    def test_page_is_bounded_and_preserves_registers(self):
        machine, entry = stale.build(CODE, CALLEE)
        self.assertEqual((len(machine), entry), (4096, CODE))


if __name__ == '__main__':
    unittest.main()
