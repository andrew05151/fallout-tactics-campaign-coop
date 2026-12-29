"""Execute emitted x86 with only native engine/Win32 dependencies stubbed."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools import campaign_unarmed_patch as patch


def execute(mutation='', expect_calls=2, *, relocate=False):
    with tempfile.TemporaryDirectory(prefix='unarmed-execution-') as directory:
        folder=Path(directory)
        (folder/'hook.bin').write_bytes(patch.code())
        assembly=r'''.intel_syntax noprefix
.section .start,"ax"
.global _start
_start:
 mov dword ptr [0x8bc564],offset world
 mov dword ptr [0x8bc384],offset game
 mov dword ptr [game],0x801ac8
 mov byte ptr [world+0x7c9],1
 mov dword ptr [world+0x743],offset entities
 mov dword ptr [world+0x747],offset entities+1400*8
 mov dword ptr [entities+656*8],offset farsight
 mov word ptr [entities+656*8+6],22
 mov dword ptr [entities+659*8],offset stitch
 mov word ptr [entities+659*8+6],18
 mov dword ptr [entities+1307*8],offset mick
 mov dword ptr [farsight],0x80c1d0
 mov dword ptr [farsight+0x146],0x02900016
 mov dword ptr [farsight+0x163],38
 mov dword ptr [stitch],0x80c1d0
 mov dword ptr [stitch+0x146],0x02930012
 mov dword ptr [stitch+0x163],1
 mov dword ptr [mick],0x80c1d0
 mov dword ptr [mick+0x146],0x051b0000
 mov dword ptr [mick+0x163],1
 mov dword ptr [mick+0xf9e],71
 mov dword ptr [mick+0xfa6],72
 mov byte ptr [action+0x13],1
 mov dword ptr [action+0xb],0x12345678
 MUTATION
 mov ecx,offset action
 mov ebx,0x11223344
 mov esi,0x22334455
 mov edi,0x33445566
 mov ebp,0x44556677
 stc
 call 0x920000
 jnc failed
 cmp edx,0x12345678
 jne failed
 cmp eax,offset action+0xb
 jne failed
 cmp ecx,offset action
 jne failed
 cmp ebx,0x11223344
 jne failed
 cmp esi,0x22334455
 jne failed
 cmp edi,0x33445566
 jne failed
 cmp ebp,0x44556677
 jne failed
 cmp dword ptr [calls],CALLS
 jne failed
 # A later campaign action must not allocate replacement unarmed weapons.
 call 0x920000
 cmp dword ptr [calls],CALLS
 jne failed
 xor ebx,ebx
 jmp quit
failed:
 mov ebx,1
quit:
 mov eax,1
 int 0x80
.section .native,"ax"
 inc dword ptr [calls]
 RELOCATE
 mov dword ptr [ecx+0xf9e],101
 mov dword ptr [ecx+0xfa6],102
 # Native functions may destroy volatile registers and flags.
 xor eax,eax
 xor ecx,ecx
 xor edx,edx
 ret
.section .resume,"ax"
 ret
.section .badread,"ax"
 xor eax,eax
 ret 8
.section .iat,"aw"
 .long 0x700000
.section .globalgame,"aw"
 .long 0
.section .globalworld,"aw"
 .long 0
.section .hook,"ax"
 .incbin "hook.bin"
.section .fixture,"aw"
calls: .long 0
action: .space 32
game: .space 0x200
world: .space 0x800
entities: .space 1400*8
new_entities: .space 1400*8
farsight: .space 0x1200
stitch: .space 0x1200
mick: .space 0x1200
'''.replace('MUTATION',mutation).replace('CALLS',str(expect_calls))
        relocation=r'''
 cmp dword ptr [calls],1
 jne table_ready
 pushad
 mov esi,offset entities
 mov edi,offset new_entities
 mov ecx,1400*2
 rep movsd
 # The former registry no longer contains live actor entries.
 mov edi,offset entities
 xor eax,eax
 mov ecx,1400*2
 rep stosd
 mov dword ptr [world+0x743],offset new_entities
 mov dword ptr [world+0x747],offset new_entities+1400*8
 popad
table_ready:
'''
        assembly=assembly.replace('RELOCATE',relocation if relocate else '')
        (folder/'test.s').write_text(assembly)
        (folder/'link.ld').write_text('''SECTIONS {
 . = 0x400000; .start : { *(.start) }
 . = 0x54f4e0; .native : { *(.native) }
 . = 0x67ee36; .resume : { *(.resume) }
 . = 0x700000; .badread : { *(.badread) }
 . = 0x7fc13c; .iat : { *(.iat) }
 . = 0x8bc384; .globalgame : { *(.globalgame) }
 . = 0x8bc564; .globalworld : { *(.globalworld) }
 . = 0x920000; .hook : { *(.hook) }
 . = 0xa00000; .fixture : { *(.fixture) }
}''')
        for command in (['as','--32','-o','test.o','test.s'],
                        ['ld','-m','elf_i386','-T','link.ld','-e','_start','-o','test','test.o']):
            subprocess.run(command,cwd=folder,check=True,capture_output=True)
        return subprocess.run(['qemu-i386',str(folder/'test')],capture_output=True,timeout=5)


@unittest.skipUnless(all(shutil.which(n) for n in ('as','ld','objcopy','qemu-i386')),
                     'Existing i386 toolchain required')
class UnarmedExecutionTests(unittest.TestCase):
    def test_both_companions_rebuild_once_preserving_native_dispatch(self):
        self.assertEqual(execute().returncode,0)

    def test_same_owner_initial_farsight_also_initializes(self):
        self.assertEqual(execute('mov dword ptr [farsight+0x163],1').returncode,0)

    def test_native_allocation_can_replace_the_entity_table(self):
        self.assertEqual(execute(relocate=True).returncode,0)

    def test_rejects_unqualified_contexts_without_partial_changes(self):
        for mutation in (
                'mov byte ptr [action+0x13],0',
                'mov byte ptr [world+0x7c9],0',
                'mov dword ptr [game],0',
                'mov dword ptr [world+0x747],offset entities+100*8',
                'mov dword ptr [farsight+0x146],0x02900017',
                'mov word ptr [entities+659*8+6],19',
                'mov dword ptr [mick+0x163],36',
                'mov dword ptr [stitch],0x8095e8'):
            with self.subTest(mutation=mutation):
                self.assertEqual(execute(mutation,0).returncode,0)

    def test_rejects_unknown_binary(self):
        with self.assertRaises(ValueError):patch.transform(bytes(1024))


if __name__=='__main__':unittest.main()
