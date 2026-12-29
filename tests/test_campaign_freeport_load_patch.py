"""Run actual saved-admission code; only native engine/Win32 calls are stubs."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools import campaign_freeport_load_patch as p


def execute_filter():
    """Exercise native stdcall installation, first-fault capture and tail chain."""
    with tempfile.TemporaryDirectory(prefix='freeport-exception-execution-') as directory:
        folder=Path(directory);(folder/'hook.bin').write_bytes(p.code())
        symbols=p.build_code()[1]
        asm=r'''.intel_syntax noprefix
.equ S,0x91fd80
.section .start,"ax"
.global _start
_start:
 mov [initial_sp],esp
 push offset crt_filter
 call INSTALL
 cmp eax,0x12345678
 jne failed
 cmp esp,[initial_sp]
 jne failed
 cmp dword ptr [installed],FILTER
 jne failed
 cmp dword ptr [S+32],offset crt_filter
 jne failed
 mov ebx,0x11223344
 mov ebp,0x22334455
 push offset pointers
 call [installed]
 cmp eax,0xabcdef01
 jne failed
 cmp ebx,0x11223344
 jne failed
 cmp ebp,0x22334455
 jne failed
 cmp esp,[initial_sp]
 jne failed
 mov esi,offset expected
 mov edi,S+36
 mov ecx,16
 cld
 repe cmpsd
 jne failed
 # A later fault must chain without replacing the first fault's evidence.
 mov dword ptr [record],0x99
 mov dword ptr [context+0xb8],0x98
 push offset pointers
 call [installed]
 cmp eax,0xabcdef01
 jne failed
 cmp dword ptr [S+36],0xc0000005
 jne failed
 cmp dword ptr [S+56],0x76543210
 jne failed
 cmp dword ptr [chained],2
 jne failed
 cmp dword ptr [context+0xb8],0x98
 jne failed
 xor ebx,ebx
 jmp quit
failed:
 mov ebx,1
quit:
 mov eax,1
 int 0x80
set_filter:
 mov eax,[esp+4]
 mov [installed],eax
 mov eax,0x12345678
 ret 4
crt_filter:
 cmp dword ptr [esp+4],offset pointers
 jne failed
 inc dword ptr [chained]
 mov eax,0xabcdef01
 ret 4
.section .iat,"aw"
 .long set_filter
.section .status,"aw"
 .space 128
.section .hook,"ax"
 .incbin "hook.bin"
.section .fixture,"aw"
initial_sp: .long 0
installed: .long 0
chained: .long 0
pointers: .long record,context
record: .long 0xc0000005,0,0,0x76543210,2,1,0x456789ab
 .space 64
context:
 .space 0x9c
 .long 14,13,10,12,11,9,8,0x76543210,0,15,7
expected: .long 0xc0000005,0x76543210,2,1,0x456789ab
 .long 0x76543210,7,8,9,10,11,12,13,14,15,1
'''.replace('INSTALL',str(symbols['install_filter'])).replace('FILTER',str(symbols['exception_filter']))
        (folder/'test.s').write_text(asm)
        sections=[(0x400000,'start'),(0x7fc0d0,'iat'),(p.STATUS,'status'),
                  (p.ADDRESS,'hook'),(0xa00000,'fixture')]
        (folder/'link.ld').write_text('SECTIONS {\n'+''.join(
            f'. = {at:#x}; .{name} : {{ *(.{name}) }}\n' for at,name in sections)+'}\n')
        for command in (['as','--32','-o','test.o','test.s'],
                        ['ld','-m','elf_i386','-T','link.ld','-e','_start','-o','test','test.o']):
            subprocess.run(command,cwd=folder,check=True,capture_output=True)
        return subprocess.run(['qemu-i386',str(folder/'test')],capture_output=True,timeout=5)


def execute(case='success'):
    mutations={'foreign':'mov dword ptr [file_object],offset foreign_name',
               'single_player':'mov byte ptr [client+0x24e],1',
               'existing_campaign':'mov dword ptr [manager+0x1d1],48'}
    wanted=0 if case=='foreign' else 10 if case in mutations else 12 if case in ('cam_failure','wrong_campaign') else 11 if case=='load_failure' else 13 if case=='inner_failure' else 3
    native_calls=1 if case in ('success','foreign','load_failure','inner_failure') else 0
    cam_calls=0 if case in mutations else 1
    constructors=0 if case in mutations else 1 if case in ('cam_failure','wrong_campaign') else 2
    with tempfile.TemporaryDirectory(prefix='freeport-admission-execution-') as directory:
        folder=Path(directory);(folder/'hook.bin').write_bytes(p.code())
        asm=r'''.intel_syntax noprefix
.equ S,0x91fd80
.section .start,"ax"
.global _start
_start:
 mov dword ptr [0x8bc564],offset world
 mov dword ptr [0x8bdd2c],offset manager
 mov dword ptr [client],0x824ec0
 mov dword ptr [client+9],0x824d34
 mov dword ptr [file_object],offset base_name
 mov dword ptr [manager+0x90],0x12345678
 MUTATION
 mov ebx,0x11223344
 mov esi,0x22334455
 mov edi,0x33445566
 mov ebp,0x44556677
 mov [initial_sp],esp
 push offset client
 push offset progress
 push 1
 push offset file_object
 mov ecx,offset world
 jmp 0x636e63
after_call:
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
 cmp dword ptr [S],WANTED
 jne failed
 cmp dword ptr [native_calls],NATIVE_CALLS
 jne failed
 cmp dword ptr [cam_calls],CAM_CALLS
 jne failed
 cmp dword ptr [ctors],CTORS
 jne failed
 cmp dword ptr [manager+0x90],0x12345678
 jne failed
 cmp dword ptr [cam_refs],0
 jne failed
 cmp dword ptr [saved_refs],0
 jne failed
 xor ebx,ebx
 jmp quit
failed:
 mov ebx,1
quit:
 mov eax,1
 int 0x80
.section .caller,"ax"
 call 0x930000
 jmp after_call
.section .native_load,"ax"
 cmp ecx,offset world
 jne failed
 inc dword ptr [native_calls]
 cmp dword ptr [esp+8],1
 jne failed
 cmp dword ptr [esp+12],offset progress
 jne failed
 cmp dword ptr [esp+16],offset client
 jne failed
 mov eax,[esp+4]
 cmp eax,offset file_object
 je foreign_load
 cmp eax,0x91fd84
 jne failed
 cmp dword ptr [eax],offset saved_text
 jne failed
 cmp dword ptr [saved_refs],1
 jne failed
 push offset client
 push offset stream_object
 mov ecx,offset world
 call SGD_WRAPPER
 mov eax,LOAD_RESULT
 stc
 ret 16
foreign_load:
 cmp dword ptr [eax],offset foreign_name
 jne failed
 mov eax,1
 ret 16
.section .campaign_load,"ax"
 cmp ecx,offset manager
 jne failed
 inc dword ptr [cam_calls]
 mov eax,[esp+4]
 cmp dword ptr [eax],offset cam_text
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
 cmp dword ptr [esp+20],0
 jne failed
 mov dword ptr [manager+0x1cd],1
 mov dword ptr [manager+0x1d1],1+27*47
 mov dword ptr [manager+0x14],1
 mov dword ptr [manager+0x10],offset map_name
 CAM_MUTATION
 mov eax,CAM_RESULT
 xor ecx,ecx
 xor edx,edx
 ret 20
.section .native_sgd,"ax"
 cmp ecx,offset world
 jne failed
 cmp dword ptr [esp+4],offset stream_object
 jne failed
 cmp dword ptr [esp+8],offset client
 jne failed
 mov eax,SGD_RESULT
 ret 8
.section .ctor,"ax"
 inc dword ptr [ctors]
 cmp ecx,0x91fd88
 jne saved_ctor
 mov dword ptr [ecx],offset cam_text
 mov dword ptr [cam_refs],1
 mov eax,[esp+4]
 cmp dword ptr [eax],0x72657375
 jne failed
 mov eax,ecx
 ret 8
saved_ctor:
 cmp ecx,0x91fd84
 jne failed
 mov dword ptr [ecx],offset saved_text
 mov dword ptr [saved_refs],1
 mov eax,ecx
 ret 8
.section .free,"ax"
 mov eax,[esp+4]
 cmp eax,offset cam_refs
 je free_ok
 cmp eax,offset saved_refs
 jne failed
free_ok:
 ret
.section .bad_read,"ax"
 mov eax,[esp+4]
 cmp eax,offset fixture
 jb unreadable
 add eax,[esp+8]
 jc unreadable
 cmp eax,offset fixture_end
 ja unreadable
 xor eax,eax
 ret 8
unreadable:
 mov eax,1
 ret 8
.section .iat,"aw"
 .long 0x700000
.section .allocator,"aw"
 .long 0xffffffff
.section .world_global,"aw"
 .long 0
.section .manager_global,"aw"
 .long 0
.section .status,"aw"
 .space 128
.section .hook,"ax"
 .incbin "hook.bin"
.section .fixture,"aw"
fixture:
initial_sp: .long 0
native_calls: .long 0
cam_calls: .long 0
ctors: .long 0
cam_refs: .long 0,0,0
cam_text: .short 99,97,109,0
saved_refs: .long 0,0,0
saved_text: .short 115,97,118,0
file_object: .long 0
foreign_name: .short 120,0
base_name: BASE_NAME
map_name: MAP_NAME
world: .space 0x800
client: .space 0x260
manager: .space 0x260
progress: .space 16
stream_object: .space 16
fixture_end:
'''
        replacements={'MUTATION':mutations.get(case,''),'CAM_MUTATION':
            'mov word ptr [map_name],88' if case=='wrong_campaign' else '',
            'WANTED':wanted,'NATIVE_CALLS':native_calls,'CAM_CALLS':cam_calls,'CTORS':constructors,
            'CAM_RESULT':0 if case=='cam_failure' else 1,'LOAD_RESULT':0 if case=='load_failure' else 1,
            'SGD_RESULT':0 if case=='inner_failure' else 1,
            'SGD_WRAPPER':p.build_code()[1]['observe_sgd'],
            'BASE_NAME':'.byte '+','.join(str(b) for b in (p.mission.BASE_NAME+'\0').encode('utf-16-le')),
            'MAP_NAME':'.byte '+','.join(str(b) for b in ('user/$$current$$/mission02.sav\0').encode('utf-16-le'))}
        for key in sorted(replacements,key=len,reverse=True):asm=asm.replace(key,str(replacements[key]))
        sections=[(0x400000,'start'),(0x4e8280,'native_load'),(0x636e63,'caller'),
                  (0x69d3d0,'campaign_load'),(0x6c4e50,'free'),(0x6c8bf0,'ctor'),
                  (0x700000,'bad_read'),(0x7fc13c,'iat'),(0x82ea44,'allocator'),
                  (0x8bc564,'world_global'),(0x8bdd2c,'manager_global'),
                  (p.observer.code()[1]['sgd'],'native_sgd'),
                  (p.STATUS,'status'),(p.ADDRESS,'hook'),(0xa00000,'fixture')]
        sections.sort()
        (folder/'test.s').write_text(asm)
        (folder/'link.ld').write_text('SECTIONS {\n'+''.join(
            f'. = {at:#x}; .{name} : {{ *(.{name}) }}\n' for at,name in sections)+'}\n')
        for command in (['as','--32','-o','test.o','test.s'],
                        ['ld','-m','elf_i386','-T','link.ld','-e','_start','-o','test','test.o']):
            subprocess.run(command,cwd=folder,check=True,capture_output=True)
        return subprocess.run(['qemu-i386',str(folder/'test')],capture_output=True,timeout=5)


@unittest.skipUnless(all(shutil.which(n) for n in ('as','ld','objcopy','qemu-i386')),
                     'Existing i386 toolchain required')
class FreeportLoadPatchTests(unittest.TestCase):
    def test_exception_filter_keeps_native_chain_and_records_first_integer_context(self):
        self.assertEqual(execute_filter().returncode,0)

    def test_actual_saved_campaign_and_native_file_argument_ABI(self):
        self.assertEqual(execute().returncode,0)

    def test_other_filename_remains_original_native_loading(self):
        self.assertEqual(execute('foreign').returncode,0)

    def test_ineligible_context_cannot_become_fresh_mission_fallback(self):
        for case in ('single_player','existing_campaign','cam_failure','wrong_campaign'):
            with self.subTest(case=case):self.assertEqual(execute(case).returncode,0)

    def test_original_saved_loader_failure_is_not_overridden(self):
        self.assertEqual(execute('load_failure').returncode,0)

    def test_inner_sgd_failure_cannot_be_hidden_by_outer_loader_success(self):
        self.assertEqual(execute('inner_failure').returncode,0)


if __name__=='__main__':unittest.main()
