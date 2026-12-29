"""Run the emitted map publication and verify its exact private PE placement."""
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest

from tools import campaign_encounter_map_retirement as retirement


ROOT = Path(__file__).resolve().parents[1]
PARENT = (ROOT / 'poc/alpha02-goal08/work/winpe7-encounter-return-grid-retry'
          / 'host-game/BOS.exe')


def branch():
    displacement = retirement.ADDRESS - retirement.SITE - 5
    return b'\xe9' + struct.pack('<i', displacement) + 5 * b'\x90'


class EncounterMapRetirement(unittest.TestCase):
    def test_unrecognized_image_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'Exact reviewed encounter cache parent'):
            retirement.overlay(b'invalid image')

    @unittest.skipUnless(PARENT.is_file(), 'local reviewed PE fixture required')
    def test_only_two_executable_spans_change(self):
        parent = retirement.parent
        original = PARENT.read_bytes()
        patched = retirement.overlay(original)
        helper, _ = retirement.code()
        hook_at = parent.offset(original, retirement.SITE, len(retirement.ORIGINAL))
        helper_at = parent.offset(original, retirement.ADDRESS, len(helper))
        self.assertEqual(patched[hook_at:hook_at+10], branch())
        self.assertEqual(patched[helper_at:helper_at+len(helper)], helper)
        self.assertEqual(parent.pe.sha(patched), retirement.IMAGE_SHA)
        self.assertEqual(parent.layout.inspect(original), parent.layout.inspect(patched))
        self.assertEqual(parent.layout.inspect(patched)['sections'][-1]['flags'], 0x60000020)
        restored = bytearray(patched)
        restored[hook_at:hook_at+10] = retirement.ORIGINAL
        restored[helper_at:helper_at+len(helper)] = bytes(len(helper))
        self.assertEqual(restored, original)

    @unittest.skipUnless(shutil.which('qemu-i386'), 'emitted i386 execution required')
    def test_native_publication_preserves_abi_and_rearms_only_new_guest(self):
        # The original map state lies on its own writable page. Deliberately
        # seed the retirement word as if the previous modal had already closed.
        source = rf'''.intel_syntax noprefix
.equ A,{retirement.native_map.DATA:#x}
.equ C,{retirement.RETIRE:#x}
.equ PUBLISH,{retirement.SITE:#x}
.section .start,"ax"
.global _start
.macro verify state,owner,latch,expected
 mov dword ptr [A],\state
 mov dword ptr [A+4],\owner
 mov dword ptr [C],\latch
 call PUBLISH
 cmp dword ptr [A],2
 jne fail
 cmp dword ptr [A+4],\owner
 jne fail
 cmp dword ptr [C],\expected
 jne fail
.endm
_start:
 mov dword ptr [C-4],909
 mov dword ptr [C+4],707
 verify 1,38,1,0
 verify 1,38,0,0
 verify 1,1,1,1
 verify 1,0,1,1
 verify 0,38,1,1
 verify 2,38,1,1
 verify 3,38,1,1
 cmp dword ptr [C-4],909
 jne fail
 cmp dword ptr [C+4],707
 jne fail
 cmp dword ptr [returns],7
 jne fail
 mov [stack],esp
 mov eax,1
 mov ecx,2
 mov edx,3
 mov ebx,4
 mov ebp,5
 mov esi,6
 mov edi,7
 mov dword ptr [A],1
 mov dword ptr [A+4],38
 mov dword ptr [C],1
 fninit
 fld1
 fxsave [fp_before]
 std
 stc
 pushfd
 pop dword ptr [flags]
 call PUBLISH
 pushfd
 pop dword ptr [after]
 cld
 cmp esp,[stack]
 jne fail
 cmp eax,1
 jne fail
 cmp ecx,2
 jne fail
 cmp edx,3
 jne fail
 cmp ebx,4
 jne fail
 cmp ebp,5
 jne fail
 cmp esi,6
 jne fail
 cmp edi,7
 jne fail
 mov eax,[flags]
 cmp eax,[after]
 jne fail
 cmp dword ptr [C],0
 jne fail
 fxsave [fp_after]
 mov esi,offset fp_before
 mov edi,offset fp_after
 mov ecx,128
 repe cmpsd
 jne fail
 xor ebx,ebx
 jmp finish
fail:
 mov ebx,1
finish:
 mov eax,1
 int 0x80
.section .hook,"ax"
.incbin "hook.bin"
 pushfd
 inc dword ptr [returns]
 popfd
 ret
.section .helper,"ax"
.incbin "helper.bin"
.section .mapdata,"aw"
.long 0,0
.section .retiredata,"aw"
.long 0,0,0
.section .data,"aw"
returns: .long 0
stack: .long 0
flags: .long 0
after: .long 0
.balign 16
fp_before: .space 512
fp_after: .space 512
'''
        layout = f'''ENTRY(_start)
SECTIONS {{
 .mapdata {retirement.native_map.DATA:#x} : {{ *(.mapdata) }}
 .retiredata {retirement.RETIRE-4:#x} : {{ *(.retiredata) }}
 .hook {retirement.SITE:#x} : {{ *(.hook) }}
 .helper {retirement.ADDRESS:#x} : {{ *(.helper) }}
 .start 0x8048000 : {{ *(.start) }}
 .data 0x8049000 : {{ *(.data) }}
}}
'''
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            (work/'program.s').write_text(source)
            (work/'program.ld').write_text(layout)
            (work/'hook.bin').write_bytes(branch())
            (work/'helper.bin').write_bytes(retirement.code()[0])
            for command in (['as', '--32', 'program.s', '-o', 'program.o'],
                            ['ld', '-m', 'elf_i386', '-T', 'program.ld',
                             '-o', 'program', 'program.o'],
                            ['qemu-i386', './program']):
                subprocess.run(command, cwd=work, check=True, capture_output=True)
