"""Execute qualified guest archive decoding and native failure routing on i386."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools import campaign_freeport_load_patch as p


def execute(case):
    header=b'<SSG>\0' + b'1\0'
    fields=bytes.fromhex('a4d22541295c8f3d48e126419500000099000000')
    available=28;mutation='';wanted=2;reads=28;value=153
    if case=='wrong_marker':header=b'<BAD>\x001\0';wanted=10;reads=8
    if case=='wrong_version':header=b'<SSG>\x002\0';wanted=10;reads=8
    if case=='short_header':available=4;wanted=10;reads=8
    if case=='short_fields':available=24;wanted=11
    if case=='archive_error':mutation='mov byte ptr [stream+8],4';wanted=11
    if case=='zero_value':fields=fields[:-4]+bytes(4);value=0
    if case in ('host','ordinary','foreign'):
        mutation={'host':'mov dword ptr [client+0x248],0x12345678',
                  'ordinary':'mov dword ptr [S],0',
                  'foreign':'mov dword ptr [S+16],0x12345678'}[case]
        wanted=0;reads=0
    with tempfile.TemporaryDirectory(prefix='freeport-guest-tail-') as directory:
        folder=Path(directory);(folder/'hook.bin').write_bytes(p.code())
        asm=r'''.intel_syntax noprefix
.equ S,0x91fd80
.section .start,"ax"
.global _start
_start:
 mov dword ptr [S],2
 mov dword ptr [S+16],offset world
 mov dword ptr [S+20],offset client
 mov esi,offset world
 mov ebx,offset client
 mov edi,offset stream
 mov dword ptr [cursor],offset source
 mov dword ptr [limit],offset source+AVAILABLE
 xor ebp,ebp
 mov [initial_sp],esp
 MUTATION
 jmp TAIL
accepted:
 cmp eax,VALUE
 jne failed
 cmp dword ptr [S+156],2
 jne failed
 jmp check
rejected:
 cmp dword ptr [S+156],WANTED
 jne failed
 jmp check
native_host:
 cmp ecx,0x12345678
 jne failed
 cmp dword ptr [S+156],0
 jne failed
check:
 cmp esp,[initial_sp]
 jne failed
 cmp esi,offset world
 jne failed
 cmp ebx,offset client
 jne failed
 cmp edi,offset stream
 jne failed
 cmp ebp,0
 jne failed
 cmp dword ptr [read_bytes],READS
 jne failed
 cmp dword ptr [S+156],WANTED
 jne failed
 cmp dword ptr [client+0x251],0x98765432
 jne failed
 # Rejected private states may never run native MP options/startup.
 mov dword ptr [S+16],offset world
 mov dword ptr [S],13
 push 1
 push offset options_fixture
 mov ecx,offset world
 call OPTIONS
 test eax,eax
 jnz failed
 cmp esp,[initial_sp]
 jne failed
 cmp dword ptr [options_calls],0
 jne failed
 mov dword ptr [S],3
 push 1
 push offset options_fixture
 mov ecx,offset world
 call OPTIONS
 cmp eax,0x12345601
 jne failed
 cmp dword ptr [options_calls],1
 jne failed
 cmp esp,[initial_sp]
 jne failed
 xor ebx,ebx
 jmp quit
failed:
 mov ebx,1
quit:
 mov eax,1
 int 0x80
read_one:
 cmp ecx,offset stream
 jne failed
 mov eax,[esp+4]
 push ebx
 mov ebx,[cursor]
 inc dword ptr [read_bytes]
 cmp ebx,[limit]
 jae byte_eof
 mov bl,[ebx]
 mov [eax],bl
 inc dword ptr [cursor]
 jmp byte_done
byte_eof:
 mov byte ptr [eax],0
 or byte ptr [stream+8],2
byte_done:
 pop ebx
 mov eax,offset stream
 ret 4
read_float:
 inc dword ptr [float_calls]
 cmp dword ptr [uint_calls],0
 jne failed
 cmp dword ptr [float_calls],3
 ja failed
 jmp read_four
read_uint:
 cmp dword ptr [float_calls],3
 jne failed
 inc dword ptr [uint_calls]
read_four:
 cmp ecx,offset stream
 jne failed
 push ebx
 push edx
 mov edx,[esp+12]
 mov ebx,4
four_loop:
 push edx
 call read_one
 inc edx
 dec ebx
 jnz four_loop
 pop edx
 pop ebx
 ret 4
native_options:
 inc dword ptr [options_calls]
 cmp ecx,offset world
 jne failed
 cmp dword ptr [esp+4],offset options_fixture
 jne failed
 cmp dword ptr [esp+8],1
 jne failed
 mov eax,0x12345601
 ret 8
.section .native_branch,"ax"
 .byte 0x75,0x24
.section .native_reject,"ax"
 jmp rejected
.section .native_server,"ax"
 jmp native_host
.section .native_accept,"ax"
 jmp accepted
.section .saved_flag,"aw"
 .byte 1
.section .status,"aw"
 .space 192
.section .hook,"ax"
 .incbin "hook.bin"
.section .fixture,"aw"
initial_sp: .long 0
cursor: .long 0
limit: .long 0
read_bytes: .long 0
float_calls: .long 0
uint_calls: .long 0
options_calls: .long 0
vtable: .long 0,0
stream: .long vtable,0,0
options_fixture: .space 88
world: .space 0x800
client: .space 0x251
 .long 0x98765432
source: SOURCE
'''
        symbols=p.build_code()[1]
        replacements={'AVAILABLE':available,'MUTATION':mutation,'WANTED':wanted,
                      'READS':reads,'VALUE':value,'TAIL':symbols['guest_tail'],
                      'OPTIONS':symbols['options'],
                      'SOURCE':'.byte '+','.join(str(b) for b in header+fields)}
        for key,val in replacements.items():asm=asm.replace(key,str(val))
        # Reader bodies are local, while native function addresses hold jumps.
        asm+='\n.section .byte_entry,"ax"\n jmp read_one\n'
        asm+='\n.section .float_entry,"ax"\n jmp read_float\n'
        asm+='\n.section .uint_entry,"ax"\n jmp read_uint\n'
        asm+='\n.section .options_entry,"ax"\n jmp native_options\n'
        sections=[(0x400000,'start'),(0x4eb3f0,'native_branch'),(0x4eb3f2,'native_reject'),
            (0x4eb416,'native_server'),(0x4eb41c,'native_accept'),(0x6f1a20,'byte_entry'),
            (0x6f1ab0,'float_entry'),(0x6f1af0,'uint_entry'),(0x8bd851,'saved_flag'),
            (p.observer.code()[1]['options'],'options_entry'),
            (p.STATUS,'status'),(p.ADDRESS,'hook'),(0xa00000,'fixture')]
        sections.sort();(folder/'test.s').write_text(asm)
        (folder/'link.ld').write_text('SECTIONS {\n'+''.join(
            f'. = {at:#x}; .{name} : {{ *(.{name}) }}\n' for at,name in sections)+'}\n')
        for command in (['as','--32','-o','test.o','test.s'],
                        ['ld','-m','elf_i386','-T','link.ld','-e','_start','-o','test','test.o']):
            subprocess.run(command,cwd=folder,check=True,capture_output=True)
        return subprocess.run(['qemu-i386',str(folder/'test')],capture_output=True,timeout=5)


@unittest.skipUnless(all(shutil.which(n) for n in ('as','ld','objcopy','qemu-i386')),
                     'Existing i386 toolchain required')
class GuestTailTests(unittest.TestCase):
    def test_exact_header_typed_fields_and_zero_final_value(self):
        for case in ('success','zero_value'):
            with self.subTest(case=case):self.assertEqual(execute(case).returncode,0)

    def test_bad_marker_version_truncation_and_error_do_not_commit_client_state(self):
        for case in ('wrong_marker','wrong_version','short_header','short_fields','archive_error'):
            with self.subTest(case=case):self.assertEqual(execute(case).returncode,0)

    def test_host_and_unqualified_paths_keep_original_server_branch(self):
        for case in ('host','ordinary','foreign'):
            with self.subTest(case=case):self.assertEqual(execute(case).returncode,0)


if __name__=='__main__':unittest.main()
