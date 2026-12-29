"""The Guest stall banner is optional: when it cannot draw, ordinary presentation must proceed, frame after frame.

Sol (a37aa0ae, then c60753cf): with the banner assets unavailable, DirectDraw ``GetDC`` failing or ``TextOutA``
returning zero, the frame hook kept the engine from updating the screen (FRAME_SKIP) or left its "banner is up" flag
set across a failed repaint, so a stalled Guest could alternate stale and fresh frames. This runs the emitted x86 frame
hook for real (qemu-i386, a tiny ELF with the engine addresses it reads, stub DirectDraw/GDI, one recorder per engine
continuation) over a SEQUENCE of frames with per-frame time, ``GetDC`` and ``TextOutA`` results, and checks which
continuation each frame took and whether the banner flag was set afterwards. A missing toolchain fails the test.
"""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import campaign_loading_curtain as curtain

CODE = 0x1632000
NORMAL, SKIP, FULL = 10, 11, 12            # engine continuation codes (the hook's FRAME_NORMAL / FRAME_SKIP / FRAME_FULL)
NAMES = {NORMAL: 'NORMAL', SKIP: 'SKIP', FULL: 'FULL'}
COUNTER = 777
GOOD, FAILED = 0, 0x88760000               # GetDC results
T0 = 100000


def harness(frames, *, assets, surface_dc, symbols):
    """Assembly for one scenario: ``frames`` is [(tick, GetDC result, TextOutA result)]."""
    table = ''.join(f' .long {tick},{getdc},{textout}\n' for tick, getdc, textout in frames)
    gdi = ('ret8', 'ret8', 'ret8', 'ret8', 'textout', 'ret8', 'ret8')      # D+0 ... D+24 (stdcall)
    d_words = ''.join(f' .long {name}\n' for name in gdi)
    return f'''.intel_syntax noprefix
.global _start
.section .text,"ax"
_start:
 mov dword ptr [frame_idx],0
next:
 mov ecx,[frame_idx]
 cmp ecx,[nframes]
 jae done
 lea edx,[ecx+ecx*2]
 lea edx,[table+edx*4]
 mov eax,[edx]
 mov [cur_tick],eax
 mov eax,[edx+4]
 mov [cur_getdc],eax
 mov eax,[edx+8]
 mov [cur_textout],eax
 mov esi,0x2002000
 mov eax,5
 mov ecx,7
 jmp {symbols['frame']:#x}
record:                                   # EDX = continuation code
 mov ecx,[frame_idx]
 mov eax,[0x1540000+0xa0]
 shl eax,4
 or edx,eax
 mov [logbuf+ecx],dl
 inc ecx
 mov [frame_idx],ecx
 jmp next
done:
 mov eax,4
 mov ebx,1
 mov ecx,offset logbuf
 mov edx,[nframes]
 int 0x80
 mov eax,1
 xor ebx,ebx
 int 0x80
tick: mov eax,[cur_tick]
 ret
ret8: xor eax,eax
 ret 8
textout: mov eax,[cur_textout]
 ret 20
get_dc: mov ecx,[esp+8]
 mov dword ptr [ecx],0x1234
 mov eax,[cur_getdc]
 ret 8
release_dc: xor eax,eax
 ret 8
.section .code,"ax"
 .incbin "curtain.bin"
.section .fn,"ax"
 mov edx,{NORMAL}
 jmp record
.section .ff,"ax"
 mov edx,{FULL}
 jmp record
.section .fs,"ax"
 mov edx,{SKIP}
 jmp record
.section .dpage,"aw"
{d_words}.org 0x28
 .long {1 if assets else 2}
.org 0x90
 .long {COUNTER}
 .long 0
 .long 2
.org 0x1000
.section .iat,"aw"
.org 0x64
 .long 0
.org 0x14c
 .long tick
.org 0x1000
.section .coop,"aw"
 .long 1
.org 0x1000
.section .jpage,"aw"
.org 0xdc0
 .long 1                      # reconnect state: persistent mission
 .long 2                      # role 2 = Guest
.org 0x1000
.section .ptrs,"aw"
.org 0x384
 .long 0x2000000              # Game
.org 0x564
 .long 0x2001000              # World
.org 0x1000
.section .qpage,"aw"
.org 0x1000
.section .refpage,"aw"
.org 0x1000
.section .mapseq,"aw"
.org 0x1000
.section .objs,"aw"
 .long 0x801ac8               # Game vtable
.org 0x156
 .long 14                     # normal tactical play
.org 0x1000+0x2eb
 .long {COUNTER}              # World+0x2eb: the Host simulation counter, which has not moved
.org 0x2000+0x199
 .long {'0x2003000' if surface_dc else '0'}   # surface+0x199: the DirectDraw surface COM object
.org 0x3000
 .long 0x2004000              # COM object -> vtable
.org 0x4000+0x44
 .long get_dc
.org 0x4000+0x68
 .long release_dc
.org 0x5000
nframes: .long {len(frames)}
frame_idx: .long 0
cur_tick: .long 0
cur_getdc: .long 0
cur_textout: .long 0
.org 0x5100
table:
{table}.org 0x5800
logbuf: .zero 64
.org 0x6000
'''


LINK = '''SECTIONS {{
 . = 0x1000000; .text : {{ *(.text) }}
 . = 0x778a76; .fn : {{ *(.fn) }}
 . = 0x778bef; .ff : {{ *(.ff) }}
 . = 0x778c0a; .fs : {{ *(.fs) }}
 . = 0x7fc000; .iat : {{ *(.iat) }}
 . = 0x8bc000; .ptrs : {{ *(.ptrs) }}
 . = 0x948000; .coop : {{ *(.coop) }}
 . = 0xd20000; .qpage : {{ *(.qpage) }}
 . = 0x1561000; .refpage : {{ *(.refpage) }}
 . = 0x15b2000; .mapseq : {{ *(.mapseq) }}
 . = 0x1540000; .dpage : {{ *(.dpage) }}
 . = 0x1581000; .jpage : {{ *(.jpage) }}
 . = {code:#x}; .code : {{ *(.code) }}
 . = 0x2000000; .objs : {{ *(.objs) }}
}}
'''


def run(frames, *, assets=True, surface_dc=True):
    """Return [(continuation name, banner flag after the frame)] for each frame."""
    for tool in ('as', 'ld', 'qemu-i386'):
        if shutil.which(tool) is None:
            raise AssertionError(f'{tool} is required to run the emitted frame hook (not skipped)')
    machine, symbols = curtain.code(CODE)
    with tempfile.TemporaryDirectory(prefix='curtain-harness-') as directory:
        folder = Path(directory)
        (folder / 'curtain.bin').write_bytes(machine)
        (folder / 'h.s').write_text(harness(frames, assets=assets, surface_dc=surface_dc, symbols=symbols))
        (folder / 'link.ld').write_text(LINK.format(code=CODE))
        subprocess.run(['as', '--32', '-o', 'h.o', 'h.s'], cwd=folder, check=True, capture_output=True)
        subprocess.run(['ld', '-m', 'elf_i386', '-T', 'link.ld', '-e', '_start', '-o', 'h.elf', 'h.o'],
                       cwd=folder, check=True, capture_output=True)
        done = subprocess.run(['qemu-i386', './h.elf'], cwd=folder, capture_output=True, timeout=60)
    if done.returncode != 0 or len(done.stdout) != len(frames):
        raise AssertionError(f'harness failed ({done.returncode}): {done.stderr!r} {done.stdout!r}')
    return [(NAMES[byte & 15], byte >> 4) for byte in done.stdout]


class BannerFallback(unittest.TestCase):
    def test_painted_banner_owns_the_frame(self):
        self.assertEqual(run([(T0, GOOD, 1)]), [('SKIP', 1)])

    def test_failed_getdc_repaints_the_screen_and_never_claims_the_frame(self):
        self.assertEqual(run([(T0, FAILED, 1)]), [('FULL', 0)])

    def test_missing_surface_dc_repaints_the_screen(self):
        self.assertEqual(run([(T0, GOOD, 1)], surface_dc=False), [('FULL', 0)])

    def test_textout_failure_is_a_failed_paint(self):
        # TextOutA returning 0 drew nothing: the hook must not mark the banner painted or skip the frame
        self.assertEqual(run([(T0, GOOD, 0)]), [('FULL', 0)])

    def test_unavailable_assets_present_normally(self):
        self.assertEqual(run([(T0, GOOD, 1)], assets=False), [('NORMAL', 0)])

    def test_a_failed_repaint_does_not_leave_stale_and_fresh_frames_alternating(self):
        # Sol's sequence: paint, a repaint 267 ms later whose GetDC fails, the next frame 17 ms after that.
        stale = run([(T0, GOOD, 1), (T0 + 267, FAILED, 1), (T0 + 284, FAILED, 1)])
        self.assertEqual(stale, [('SKIP', 1), ('FULL', 0), ('FULL', 0)])        # never SKIP -> NORMAL/FULL -> SKIP
        recovered = run([(T0, GOOD, 1), (T0 + 267, FAILED, 1), (T0 + 284, GOOD, 1)])
        self.assertEqual(recovered, [('SKIP', 1), ('FULL', 0), ('SKIP', 1)])    # retried at once and painted

    def test_a_successful_banner_is_left_alone_between_repaints(self):
        self.assertEqual(run([(T0, GOOD, 1), (T0 + 17, FAILED, 1), (T0 + 34, FAILED, 1)]),
                         [('SKIP', 1), ('SKIP', 1), ('SKIP', 1)])               # within 250 ms nothing is redrawn


if __name__ == '__main__':
    unittest.main()
