"""Execute emitted loader observer with native loaders/Win32 calls stubbed."""
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest

from tools import campaign_saved_load_observer as p


def execute(*,sgd_result=1,mp=0,repeats=1,path_kind='normal'):
    machine,symbols=p.code()
    with tempfile.TemporaryDirectory(prefix='saved-load-observer-execution-') as directory:
        folder=Path(directory);(folder/'hook.bin').write_bytes(machine)
        filename=('user/$$current$$/mission02.sav' if path_kind=='normal' else 'x'*80)
        asm=r'''.intel_syntax noprefix
.section .start,"ax"
.global _start
_start:
 mov dword ptr [0x8bc564],offset world
 mov dword ptr [world+0x7c9],0
 mov dword ptr [client+0x248],offset server
 mov dword ptr [path_object],PATH_POINTER
 mov ebp,REPEATS
loop_calls:
 mov [sp_before],esp
 mov ebx,0x11223344
 mov esi,0x22334455
 mov edi,0x33445566
 push offset client
 push offset progress
 push 1
 push offset path_object
 mov ecx,offset world
 stc
 call FILE
 cmp esp,[sp_before]
 jne failed
 cmp ebx,0x11223344
 jne failed
 cmp esi,0x22334455
 jne failed
 cmp edi,0x33445566
 jne failed
 push offset client
 push offset progress
 push 1
 push offset stream_object
 mov ecx,offset world
 stc
 call STREAM
 cmp esp,[sp_before]
 jne failed
 push offset client
 push offset stream_object
 mov ecx,offset world
 call SGD
 jnc failed
 cmp eax,0x12345600+SGD_RESULT
 jne failed
 cmp esp,[sp_before]
 jne failed
 push MP
 push offset options_object
 mov ecx,offset world
 call OPTIONS
 jnc failed
 cmp eax,0x22334401
 jne failed
 cmp esp,[sp_before]
 jne failed
 cmp ebx,0x11223344
 jne failed
 cmp esi,0x22334455
 jne failed
 cmp edi,0x33445566
 jne failed
 dec ebp
 jnz loop_calls
 cmp dword ptr [0x91f104],REPEATS*6
 jne failed
 mov eax,4
 mov ebx,1
 mov ecx,0x91f100
 mov edx,64+16*192
 int 0x80
 xor ebx,ebx
 jmp quit
failed:
 mov ebx,1
quit:
 mov eax,1
 int 0x80
.section .file_resume,"ax"
 jnc failed
 cmp ecx,offset world
 jne failed
 cmp dword ptr [esp],0x7cfa50
 jne failed
 cmp dword ptr [esp+4],-1
 jne failed
 cmp dword ptr [esp+12],offset path_object
 jne failed
 cmp dword ptr [esp+16],1
 jne failed
 cmp dword ptr [esp+20],offset progress
 jne failed
 cmp dword ptr [esp+24],offset client
 jne failed
 add esp,8
 mov eax,1
 ret 16
.section .stream_resume,"ax"
 jnc failed
 cmp ecx,offset world
 jne failed
 cmp dword ptr [esp],0x7cfdfd
 jne failed
 cmp dword ptr [esp+4],-1
 jne failed
 cmp dword ptr [esp+12],offset stream_object
 jne failed
 add esp,8
 mov eax,1
 ret 16
.section .native_sgd,"ax"
 cmp ecx,offset world
 jne failed
 cmp dword ptr [esp+4],offset stream_object
 jne failed
 cmp dword ptr [esp+8],offset client
 jne failed
 mov eax,0x12345600+SGD_RESULT
 mov ecx,0xdeadbeef
 mov edx,0x87654321
 stc
 ret 8
.section .native_options,"ax"
 cmp ecx,offset world
 jne failed
 cmp dword ptr [esp+4],offset options_object
 jne failed
 cmp dword ptr [esp+8],MP
 jne failed
 mov byte ptr [world+0x7c9],MP
 mov eax,0x22334401
 mov ecx,0x87654321
 mov edx,0xdeadbeef
 stc
 ret 8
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
.section .global_world,"aw"
 .long 0
.section .saved_flag,"aw"
 .byte 1
.section .ring,"aw"
 .long 0x31444c53,0,192,16
 .space 64+16*192-16
.section .hook,"ax"
 .incbin "hook.bin"
.section .fixture,"aw"
fixture:
sp_before: .long 0
path_object: .long 0
path_text: PATH_DATA
world: .space 0x800
client: .space 0x250
server: .space 0x100
progress: .space 16
stream_object: .space 16
options_object: .space 88
fixture_end:
'''
        replacements={'SGD_RESULT':sgd_result,'REPEATS':repeats,'MP':mp,
                      'FILE':symbols['file'],'STREAM':symbols['stream'],'SGD':symbols['sgd'],
                      'OPTIONS':symbols['options'],
                      'PATH_POINTER':'0x10' if path_kind=='invalid' else 'offset path_text',
                      'PATH_DATA':'.byte '+','.join(str(v) for v in (filename+'\0').encode('utf-16-le'))}
        for key in sorted(replacements,key=len,reverse=True):asm=asm.replace(key,str(replacements[key]))
        sections=[(0x400000,'start'),(0x4e8287,'file_resume'),(0x4e8907,'stream_resume'),
                  (0x4eaed0,'native_sgd'),(0x4f4d90,'native_options'),(0x700000,'bad_read'),
                  (0x7fc13c,'iat'),(0x8bc564,'global_world'),(0x8bd851,'saved_flag'),
                  (p.DATA,'ring'),(p.ADDRESS,'hook'),(0xa00000,'fixture')]
        (folder/'test.s').write_text(asm)
        (folder/'link.ld').write_text('SECTIONS {\n'+''.join(
            f'. = {at:#x}; .{name} : {{ *(.{name}) }}\n' for at,name in sections)+'}\n')
        for command in (['as','--32','-o','test.o','test.s'],
                        ['ld','-m','elf_i386','-T','link.ld','-e','_start','-o','test','test.o']):
            subprocess.run(command,cwd=folder,check=True,capture_output=True)
        result=subprocess.run(['qemu-i386',str(folder/'test')],capture_output=True,timeout=5)
    if result.returncode:raise AssertionError((result.returncode,result.stderr.decode()))
    class Memory:
        def read(self,at,n):return result.stdout[at-p.DATA:at-p.DATA+n]
        def u32(self,at):return struct.unpack('<I',self.read(at,4))[0]
    return p.snapshot(Memory())


@unittest.skipUnless(all(shutil.which(n) for n in ('as','ld','objcopy','qemu-i386')),
                     'Existing i386 toolchain required')
class SavedLoadObserverTests(unittest.TestCase):
    def test_real_hook_code_preserves_native_load_and_options_ABI(self):
        d=execute();self.assertEqual([r['stage'] for r in d['events']],[1,2,3,4,5,6])
        a,b,c,d,e,f=d['events'];self.assertEqual(a['path'],'user/$$current$$/mission02.sav')
        self.assertEqual(a['client'],b['client']);self.assertNotEqual(a['server'],0)
        self.assertEqual(c['client'],d['client']);self.assertEqual(d['al'],1)
        self.assertEqual(e['multiplayer'],0);self.assertEqual(f['multiplayer'],0)

    def test_native_sgd_failure_and_mp_initialization_are_observed_without_override(self):
        d=execute(sgd_result=0,mp=1);rows=d['events']
        self.assertEqual(rows[3]['al'],0);self.assertEqual(rows[4]['multiplayer'],0)
        self.assertEqual(rows[5]['multiplayer'],1)

    def test_ring_wrap_records_monotonic_committed_events(self):
        d=execute(repeats=4);self.assertEqual(d['total_started'],24)
        self.assertEqual([r['sequence'] for r in d['events']],list(range(9,25)))

    def test_bounded_path_copy_reports_truncation_or_bad_pointer(self):
        d=execute(path_kind='long')['events'][0]
        self.assertEqual(d['path'],'x'*63);self.assertEqual(d['path_status'],1)
        d=execute(path_kind='invalid')['events'][0]
        self.assertEqual(d['path'],'');self.assertEqual(d['path_status'],2)

    def test_rejects_unqualified_image(self):
        with self.assertRaises(ValueError):p.transform(b'other image')


if __name__=='__main__':unittest.main()
