"""Execute the diagnostic's real emitted seed thunk and native callback ABI."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools import campaign_seed_patch as patch


def execute(case):
    machine=patch.code()
    at=machine.index(bytes.fromhex('60a12cdd8b00'))+patch.ADDRESS
    with tempfile.TemporaryDirectory(prefix='campaign-seed-execution-') as directory:
        folder=Path(directory);(folder/'hook.bin').write_bytes(machine)
        initial=('mov dword ptr [manager+0x1cd],1\n mov dword ptr [manager+0x1d1],48'
                 if case=='existing' else '')
        expected=0 if case=='existing' else 3 if case=='failure' else 2
        calls=0 if case=='existing' else 1
        assembly=r'''.intel_syntax noprefix
.section .start,"ax"
.global _start
_start:
 mov dword ptr [0x8bdd2c],offset manager
 INITIAL
 mov ebp,0x12345000
 mov esi,0x11223344
 call TARGET
 cmp ebp,0x12345000
 jne failed
 cmp esi,0x11223344
 jne failed
 cmp dword ptr [0x91f084],EXPECTED
 jne failed
 cmp dword ptr [loads],CALLS
 jne failed
 cmp dword ptr [initializes],INITIALIZES
 jne failed
 call TARGET
 cmp dword ptr [loads],CALLS
 jne failed
 xor ebx,ebx
 jmp quit
failed:
 mov ebx,1
quit:
 mov eax,1
 int 0x80
.section .load,"ax"
 inc dword ptr [loads]
 cmp ecx,offset manager
 jne failed
 mov eax,[esp+4]
 cmp dword ptr [eax],offset text
 jne failed
 mov eax,[esp+8]
 cmp dword ptr [eax],0x809594
 jne failed
 cmp dword ptr [eax+4],0
 jne failed
 cmp dword ptr [eax+8],0
 jne failed
 cmp dword ptr [eax+12],0
 jne failed
 cmp dword ptr [esp+12],0
 jne failed
 cmp dword ptr [esp+16],0
 jne failed
 cmp dword ptr [esp+20],1
 jne failed
 # Native loader invokes virtual callback+8(float), callee removes 4 bytes.
 push 0x3f800000
 mov ecx,eax
 mov edx,[eax]
 call [edx+8]
 mov eax,LOAD_RESULT
 ret 20
.section .initialize,"ax"
 cmp ecx,offset manager
 jne failed
 inc dword ptr [initializes]
 mov dword ptr [manager+0x1cd],1
 mov dword ptr [manager+0x1d1],48
 ret
.section .construct,"ax"
 cmp dword ptr [esp+4],0x89d3c4
 jne failed
 mov eax,[esp+4]
 cmp dword ptr [eax],0x706d6163
 jne failed
 mov dword ptr [ecx],offset text
 mov eax,ecx
 ret 8
.section .free,"ax"
 # Two native references before release; the global retains one.
 jmp failed
.section .callback,"ax"
 ret 4
.section .badread,"ax"
 xor eax,eax
 ret 8
.section .vtable,"a"
 .long 0,0,0x710000
.section .allocator,"aw"
 .long 0xffffffff
.section .path,"a"
 .asciz "campaigns/bos.cam"
.section .iat,"aw"
 .long 0x700000
.section .global,"aw"
 .long 0
.section .status,"aw"
 .long 0,0
.section .hook,"ax"
 .incbin "hook.bin"
.section .fixture,"aw"
manager: .space 0x260
loads: .long 0
initializes: .long 0
 .long 2,17,17
text: .short 99,97,109,112,97,105,103,110,115,47,98,111,115,46,99,97,109,0
'''
        for key,value in [('INITIALIZES',1 if case=='success' else 0),('INITIAL',initial),
                          ('TARGET',hex(at)),('EXPECTED',expected),('CALLS',calls),
                          ('LOAD_RESULT',0 if case=='failure' else 1)]:
            assembly=assembly.replace(key,str(value))
        (folder/'test.s').write_text(assembly)
        sections=[(0x400000,'start'),(0x69d0f0,'initialize'),(0x69d3d0,'load'),
                  (0x6c4e50,'free'),(0x6c8bf0,'construct'),(0x700000,'badread'),
                  (0x710000,'callback'),(0x7fc13c,'iat'),(0x809594,'vtable'),
                  (0x82ea44,'allocator'),(0x89d3c4,'path'),(0x8bdd2c,'global'),
                  (0x91f080,'status'),(0x920000,'hook'),(0xa00000,'fixture')]
        (folder/'link.ld').write_text('SECTIONS {\n'+''.join(
            f'. = {address:#x}; .{name} : {{ *(.{name}) }}\n'
            for address,name in sections)+'}\n')
        for command in (['as','--32','-o','test.o','test.s'],
                        ['ld','-m','elf_i386','-T','link.ld','-e','_start','-o','test','test.o']):
            subprocess.run(command,cwd=folder,check=True,capture_output=True)
        return subprocess.run(['qemu-i386',str(folder/'test')],capture_output=True,timeout=5)


@unittest.skipUnless(all(shutil.which(n) for n in ('as','ld','objcopy','qemu-i386')),
                     'Existing i386 toolchain required')
class CampaignSeedTests(unittest.TestCase):
    def test_actual_emitted_native_constructor_callback_and_stack_abi(self):
        self.assertEqual(execute('success').returncode,0)

    def test_existing_campaign_is_not_replaced(self):
        self.assertEqual(execute('existing').returncode,0)

    def test_failed_load_does_not_initialize_or_repeat(self):
        self.assertEqual(execute('failure').returncode,0)


if __name__=='__main__':unittest.main()
