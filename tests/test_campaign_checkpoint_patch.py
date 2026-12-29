"""Execute the native export-result observer's actual i386 wrapper."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools import campaign_checkpoint_patch as p


def execute(case,observer=None):
    observer=p if observer is None else observer
    observed=case in ('success','failure')
    result=0x12345600 if case=='failure' else 0x12345601
    mutation={'ordinary':'mov dword ptr [T],0',
              'finished':'mov dword ptr [T+8],2',
              'foreign':'mov dword ptr [T+4],0x12340000'}.get(case,'')
    with tempfile.TemporaryDirectory(prefix='checkpoint-result-execution-') as directory:
        folder=Path(directory);(folder/'hook.bin').write_bytes(observer.code())
        asm=r'''.intel_syntax noprefix
.equ T,0x91f0a0
.equ S,0x91f0f4
.section .start,"ax"
.global _start
_start:
 mov dword ptr [T],3
 mov dword ptr [T+4],offset world
 mov dword ptr [T+8],1
 mov dword ptr [world_slot],offset world
 MUTATION
 mov [initial_sp],esp
 mov ebx,0x11223344
 mov esi,0x22334455
 mov edi,0x33445566
 mov ebp,0x44556677
 mov ecx,offset manager
 push offset client
 push offset progress
 call 0x940000
 jnc failed
 cmp eax,RESULT
 jne failed
 cmp ecx,0x55667788
 jne failed
 cmp edx,0x66778899
 jne failed
 cmp esp,[initial_sp]
 jne failed
 cmp ebx,0x11223344
 jne failed
 cmp esi,0x22334455
 jne failed
 cmp edi,0x33445566
 jne failed
 cmp ebp,0x44556677
 jne failed
 cmp dword ptr [S+4],COUNT
 jne failed
 cmp dword ptr [S],RECORDED
 jne failed
 cmp dword ptr [native_calls],1
 jne failed
 xor ebx,ebx
 jmp quit
failed:
 mov ebx,1
quit:
 mov eax,1
 int 0x80
.section .native,"ax"
 cmp ecx,offset manager
 jne failed
 cmp dword ptr [esp+4],offset progress
 jne failed
 cmp dword ptr [esp+8],offset client
 jne failed
 inc dword ptr [native_calls]
 mov eax,RESULT
 mov ecx,0x55667788
 mov edx,0x66778899
 stc
 ret 8
.section .world_slot,"aw"
world_slot: .long 0
.section .owned,"aw"
 .space 96
.section .hook,"ax"
 .incbin "hook.bin"
.section .fixture,"aw"
initial_sp: .long 0
native_calls: .long 0
world: .space 0x800
manager: .space 0x260
client: .space 0x260
progress: .space 32
'''
        for key,value in {'MUTATION':mutation,'RESULT':result,'COUNT':int(observed),
                          'RECORDED':result if observed else 0}.items():
            asm=asm.replace(key,str(value))
        asm=asm.replace('call 0x940000',f'call {observer.ADDRESS:#x}')
        sections=[(0x400000,'start'),(0x6a0020,'native'),(0x8bc564,'world_slot'),
                  (0x91f0a0,'owned'),(observer.ADDRESS,'hook'),(0xa00000,'fixture')]
        (folder/'test.s').write_text(asm)
        (folder/'link.ld').write_text('SECTIONS {\n'+''.join(
            f'. = {at:#x}; .{name} : {{ *(.{name}) }}\n' for at,name in sections)+'}\n')
        for command in (['as','--32','-o','test.o','test.s'],
                        ['ld','-m','elf_i386','-T','link.ld','-e','_start','-o','test','test.o']):
            subprocess.run(command,cwd=folder,check=True,capture_output=True)
        return subprocess.run(['qemu-i386',str(folder/'test')],capture_output=True,timeout=5)


@unittest.skipUnless(all(shutil.which(n) for n in ('as','ld','objcopy','qemu-i386')),
                     'Existing i386 toolchain required')
class CheckpointPatchTests(unittest.TestCase):
    def test_native_success_and_failure_result_flags_registers_and_ret8_are_preserved(self):
        for case in ('success','failure'):
            with self.subTest(case=case):self.assertEqual(execute(case).returncode,0)

    def test_other_phases_and_contexts_do_not_create_a_save_witness(self):
        for case in ('ordinary','finished','foreign'):
            with self.subTest(case=case):self.assertEqual(execute(case).returncode,0)


if __name__=='__main__':unittest.main()
