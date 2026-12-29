"""Run the actual post-activation saved-party seam with a native-sized registry."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from tools import campaign_freeport_load_patch as p


def execute(case,profile='casualty'):
    spec=p.mission.checkpoint(profile)
    guest=case=='guest';owner=38 if guest else 1
    slot=spec.guest_slot if guest else spec.host_slot
    table_count=max(a[2] for a in spec.actors)+1
    mutations={'foreign':'mov dword ptr [S],0',
        'bad_owner':'mov dword ptr [actor+0x163],7',
        'bad_generation':'mov word ptr [table+SLOT*8+6],1',
        'dead':'mov dword ptr [actor+0x281],0',
        'inactive':'mov byte ptr [players+OWNER*349+4],0',
        'observer':'mov byte ptr [players+OWNER*349+8],1'}
    wanted=0 if case=='foreign' else 14 if case in mutations else 3
    with tempfile.TemporaryDirectory(prefix='freeport-carried-') as directory:
        folder=Path(directory);(folder/'hook.bin').write_bytes(p.code(profile))
        asm=r'''.intel_syntax noprefix
.equ S,0x91fd80
.section .start,"ax"
.global _start
_start:
 mov [initial_sp],esp
 mov dword ptr [S],3
 mov dword ptr [S+16],offset world
 mov ebp,offset world
 mov ebx,offset players+OWNER*349
 mov dword ptr [world+0x733],offset players
 mov dword ptr [world+0x737],offset players+39*349
 mov dword ptr [world+0x743],offset table
 mov dword ptr [world+0x747],offset table+TABLE_COUNT*8
 mov dword ptr [world+0x7ca],0x12345678
 mov dword ptr [ebx+0x159],2
 mov byte ptr [ebx+4],1
 mov byte ptr [ebx+0x12c],1
 mov word ptr [ebx+0x39],TEAM
 mov dword ptr [ebx+0x3b],OWNER
 mov dword ptr [table+SLOT*8],offset actor
 mov dword ptr [actor],0x80c1d0
 mov dword ptr [actor+0x146],SLOT*65536
 mov dword ptr [actor+0x163],OWNER
 mov dword ptr [actor+0x27d],0x824c24
 mov dword ptr [actor+0x281],37
 mov dword ptr [actor+0x9a],0x43838000
 mov dword ptr [actor+0x9e],0x41f20000
 mov dword ptr [actor+0xa2],0x43bb6000
 MUTATION
 mov esi,0x11223344
 mov edi,0x22334455
 jmp CARRIED
accepted:
 cmp dword ptr [ebx+0x135],0x43838000
 jne failed
 cmp dword ptr [ebx+0x139],0x41f20000
 jne failed
 cmp dword ptr [ebx+0x13d],0x43bb6000
 jne failed
 cmp dword ptr [S+164],MASK
 jne failed
 cmp byte ptr [ebx+8],0
 jne failed
 jmp check
rejected:
 test eax,eax
 jnz failed
 cmp dword ptr [S+168],1
 jne failed
 cmp dword ptr [ebx+0x135],0
 jne failed
 jmp check
original:
 cmp eax,0x12345678
 jne failed
 cmp dword ptr [S+164],0
 jne failed
check:
 cmp dword ptr [S],WANTED
 jne failed
 cmp esi,0x11223344
 jne failed
 cmp edi,0x22334455
 jne failed
 cmp ebp,offset world
 jne failed
 cmp ebx,offset players+OWNER*349
 jne failed
 cmp esp,[initial_sp]
 jne failed
 cmp dword ptr [actor+0x9a],0x43838000
 jne failed
 cmp dword ptr [actor+0x9e],0x41f20000
 jne failed
 cmp dword ptr [actor+0xa2],0x43bb6000
 jne failed
 # Exercise the faction seam only after qualified native participants exist.
 mov ebx,offset world
 mov dword ptr [world+0x6aa],0x11223344
 mov dword ptr [S],3
 mov dword ptr [S+164],3
 jmp FACTIONS
factions_kept:
 cmp dword ptr [S+188],1
 jne failed
 cmp dword ptr [world+0x6aa],0x11223344
 jne failed
 mov dword ptr [S],0
 jmp FACTIONS
factions_original:
 cmp eax,0x11223344
 jne failed
 cmp dword ptr [S+188],1
 jne failed
 xor ebx,ebx
 jmp quit
failed:
 mov ebx,1
quit:
 mov eax,1
 int 0x80
bad_read:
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
.section .original,"ax"
 jmp original
.section .accept,"ax"
 .byte 0xeb,0x10
.section .reject,"ax"
 jmp rejected
.section .accept_jump,"ax"
 jmp accepted
.section .factions_original,"ax"
 jmp factions_original
.section .factions_kept,"ax"
 jmp factions_kept
.section .iat,"aw"
 .long bad_read
.section .saved,"aw"
 .byte 1
.section .status,"aw"
 .space 192
.section .hook,"ax"
 .incbin "hook.bin"
.section .fixture,"aw"
fixture:
initial_sp: .long 0
world: .space 0x800
players: .space 39*349
table: .space TABLE_COUNT*8
actor: .space 0x300
fixture_end:
'''
        replacements={'OWNER':owner,'SLOT':slot,'TEAM':8 if guest else 1,
            'MASK':2 if guest else 1,'WANTED':wanted,
            'MUTATION':mutations.get(case,''),'CARRIED':p.build_code(profile)[1]['carried_party'],
            'FACTIONS':p.build_code(profile)[1]['saved_factions'],'TABLE_COUNT':table_count}
        # Apply mutations before token replacements in their assembly text.
        for key in ('MUTATION','OWNER','SLOT','TEAM','MASK','WANTED','CARRIED','FACTIONS','TABLE_COUNT'):
            asm=asm.replace(key,str(replacements[key]))
        sections=[(0x400000,'start'),(0x4f51d7,'original'),(0x4f53ae,'accept'),
            (0x4f53b0,'reject'),(0x4f53c0,'accept_jump'),(0x7fc13c,'iat'),
            (0x4f54c7,'factions_original'),(0x4f54fc,'factions_kept'),
            (0x8bd851,'saved'),(p.STATUS,'status'),(p.ADDRESS,'hook'),(0xa00000,'fixture')]
        sections.sort();(folder/'test.s').write_text(asm)
        (folder/'link.ld').write_text('SECTIONS {\n'+''.join(
            f'. = {at:#x}; .{name} : {{ *(.{name}) }}\n' for at,name in sections)+'}\n')
        for command in (['as','--32','-o','test.o','test.s'],
                        ['ld','-m','elf_i386','-T','link.ld','-e','_start','-o','test','test.o']):
            subprocess.run(command,cwd=folder,check=True,capture_output=True)
        return subprocess.run(['qemu-i386',str(folder/'test')],capture_output=True,timeout=5)


@unittest.skipUnless(all(shutil.which(n) for n in ('as','ld','objcopy','qemu-i386')),
                     'Existing i386 toolchain required')
class CarriedPartyTests(unittest.TestCase):
    def test_both_participants_reuse_existing_actor_without_observer_or_actor_position_writes(self):
        for profile in ('casualty','squad'):
            for case in ('host','guest'):
                with self.subTest(profile=profile,case=case):self.assertEqual(execute(case,profile).returncode,0)

    def test_invalid_loaded_party_cannot_be_accepted_as_carried(self):
        for case in ('bad_owner','bad_generation','dead','inactive','observer'):
            with self.subTest(case=case):self.assertEqual(execute(case).returncode,0)

    def test_unqualified_session_keeps_native_spawn_path(self):
        self.assertEqual(execute('foreign').returncode,0)


if __name__=='__main__':unittest.main()
