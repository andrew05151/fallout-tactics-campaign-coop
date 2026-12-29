"""Execute real terminal guards/counters and native-call ABI under qemu-i386.

The accepted debrief helpers and new handoff machine code both execute. Native
String/tag/action/allocation dependencies are stubs; real Wine proves gameplay.
"""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools import campaign_handoff_patch as p


def execute(case='success',transfer=True,adapter=None):
    machine,symbols=p.code(transfer);base,_=p.previous.code()
    if adapter:machine,symbols=adapter.code()
    with tempfile.TemporaryDirectory(prefix='campaign-handoff-execution-') as directory:
        folder=Path(directory);(folder/'hook.bin').write_bytes(machine)
        (folder/'baseline.bin').write_bytes(base)
        mutations={
            'not_done':'mov dword ptr [D+28],0',
            'not_ready':'mov byte ptr [peer+9],2',
            'wrong_map':'mov word ptr [map_name],88',
            'wrong_seed':'mov dword ptr [0x91f084],3',
            'dead':'mov dword ptr [farsight+0x281],0',
            'bad_roster':'mov dword ptr [fn+4],offset hn',
            'extra_actor':'''mov dword ptr [entities+1400*8],offset extra
                mov dword ptr [extra],0x80c1d0
                mov dword ptr [extra+0x163],38
                mov dword ptr [extra+0x146],0x05780000''',
            'already_host':'''mov dword ptr [farsight+0x163],1
                call move_rosters''',
        }
        expected=(1 if not transfer else 2 if case=='dead' else 4 if case=='already_host'
                  else 12 if case in ('duplicate_tag','missing_tag','wrong_tag')
                  else 11 if case=='bad_native_result' else 10 if case in mutations
                  else 3)
        calls=int(transfer and case in ('success','relocation','bad_native_result'))
        lookup_size=8 if case=='duplicate_tag' else 0 if case=='missing_tag' else 4
        assembly=r'''.intel_syntax noprefix
.equ D,0x91f000
.equ T,0x91f0a0
.section .start,"ax"
.global _start
_start:
 mov dword ptr [0x8bc564],offset world
 mov dword ptr [0x8bc384],offset game
 mov dword ptr [0x8bdd2c],offset manager
 mov byte ptr [0x8abd9d],1
 mov dword ptr [game],0x801ac8
 mov dword ptr [game+0xfa],0x801a58
 mov dword ptr [game+0xfe],offset client
 mov dword ptr [client],0x824ec0
 mov dword ptr [client+9],0x824d34
 mov dword ptr [client+0x130],0x11112222
 mov dword ptr [client+0x142],offset replicas
 mov dword ptr [client+0x146],2
 mov byte ptr [client+0x104],3
 mov dword ptr [replicas],offset own
 mov dword ptr [replicas+4],offset peer
 mov dword ptr [own],offset peer
 mov dword ptr [own+4],offset replicas
 mov dword ptr [peer],offset replicas
 mov dword ptr [peer+4],offset own
 mov byte ptr [own+8],1
 mov byte ptr [peer+8],1
 mov byte ptr [own+9],3
 mov byte ptr [peer+9],3
 mov byte ptr [own+0xf],1
 mov byte ptr [peer+0xf],1
 mov dword ptr [own+0x35],0x11112222
 mov dword ptr [peer+0x35],0x33334444
 mov dword ptr [own+0x39],0
 mov dword ptr [peer+0x39],1
 mov dword ptr [D],1
 mov dword ptr [D+4],offset world
 mov dword ptr [D+8],offset game
 mov dword ptr [D+12],offset client
 mov dword ptr [D+20],0x11112222
 mov dword ptr [D+24],0x33334444
 mov dword ptr [D+28],1
 mov dword ptr [0x91f080],offset world
 mov dword ptr [0x91f084],2
 mov dword ptr [manager+0x14],1
 mov dword ptr [manager+0x10],offset map_name
 mov dword ptr [manager+0x1cd],1
 mov dword ptr [manager+0x1d1],1+27*47
 mov byte ptr [world+0x7c9],1
 mov byte ptr [world+0x2da],1
 mov byte ptr [world+0x582],10
 mov byte ptr [world+0x5ba],10
 mov dword ptr [world+0x733],offset players
 mov dword ptr [world+0x737],offset players+39*349
 mov dword ptr [world+0x743],offset entities
 mov dword ptr [world+0x747],offset entities+1500*8
 mov dword ptr [players+349],0x80942c
 mov byte ptr [players+349+4],1
 mov dword ptr [players+349+0x159],2
 mov dword ptr [players+349+0x3b],1
 mov word ptr [players+349+0x39],1
 mov dword ptr [players+38*349],0x80942c
 mov byte ptr [players+38*349+4],1
 mov dword ptr [players+38*349+0x159],2
 mov dword ptr [players+38*349+0x3b],38
 mov word ptr [players+38*349+0x39],8
 mov dword ptr [entities+656*8],offset farsight
 mov word ptr [entities+656*8+6],22
 mov dword ptr [entities+659*8],offset stitch
 mov word ptr [entities+659*8+6],18
 mov dword ptr [entities+1307*8],offset mick
 mov dword ptr [farsight],0x80c1d0
 mov dword ptr [farsight+0x146],0x02900016
 mov dword ptr [farsight+0x163],38
 mov dword ptr [farsight+0x27d],0x824c24
 mov dword ptr [farsight+0x281],30
 mov dword ptr [farsight+0xc76],1400
 mov dword ptr [farsight+0x1006],17
 mov dword ptr [farsight+0x100e],18
 mov dword ptr [farsight+0x1016],19
 mov dword ptr [stitch],0x80c1d0
 mov dword ptr [stitch+0x146],0x02930012
 mov dword ptr [stitch+0x163],1
 mov dword ptr [mick],0x80c1d0
 mov dword ptr [mick+0x146],0x051b0000
 mov dword ptr [mick+0x163],1
 mov dword ptr [players+349+0x4b],offset hn
 mov dword ptr [players+38*349+0x4b],offset gn
 mov dword ptr [hn],offset sn
 mov dword ptr [hn+4],offset mn
 mov dword ptr [sn],offset mn
 mov dword ptr [sn+4],offset hn
 mov dword ptr [sn+8],0x02930012
 mov dword ptr [mn],offset hn
 mov dword ptr [mn+4],offset sn
 mov dword ptr [mn+8],0x051b0000
 mov dword ptr [gn],offset fn
 mov dword ptr [gn+4],offset fn
 mov dword ptr [fn],offset gn
 mov dword ptr [fn+4],offset gn
 mov dword ptr [fn+8],0x02900016
 MUTATION
 mov [initial_sp],esp
 mov ecx,0x12345678
 mov edx,0x22334455
 mov ebx,0x33445566
 mov esi,0x44556677
 mov edi,0x55667788
 mov ebp,0x66778899
 stc
 call 0x930000
 jnc failed
 cmp esp,[initial_sp]
 jne failed
 cmp eax,offset game
 jne failed
 cmp ecx,0x12345678
 jne failed
 cmp edx,0x22334455
 jne failed
 cmp ebx,0x33445566
 jne failed
 cmp esi,0x44556677
 jne failed
 cmp edi,0x55667788
 jne failed
 cmp ebp,0x66778899
 jne failed
 cmp dword ptr [T],EXPECTED
 jne failed
 cmp dword ptr [calls],CALLS
 jne failed
 cmp dword ptr [tag_refs],TAG_REFS
 jne failed
 cmp dword ptr [empty_refs],1
 jne failed
 call 0x930000
 cmp dword ptr [calls],CALLS
 jne failed
 cmp dword ptr [T+8],0
 je success
 # Real wrappers replay their original instructions and count only the
 # admitted World during export. Finish preserves flags and clears mode.
 mov esi,offset world
 stc
 call TICK
 jnc failed
 cmp al,1
 jne failed
 mov ecx,offset world
 call COMPETITIVE_WRAPPER
 cmp dword ptr [T+12],1
 jne failed
 cmp dword ptr [T+16],1
 jne failed
 mov esi,offset manager
 stc
 call FINISH
 jnc failed
 cmp dword ptr [T+8],2
 jne failed
 cmp dword ptr [manager+0x14],0
 jne failed
 mov esi,offset world
 call TICK
 cmp dword ptr [T+12],1
 jne failed
success:
 xor ebx,ebx
 jmp quit
failed:
 mov ebx,1
quit:
 mov eax,1
 int 0x80
move_rosters:
 mov dword ptr [mn],offset fn
 mov dword ptr [fn+4],offset mn
 mov dword ptr [fn],offset hn
 mov dword ptr [hn+4],offset fn
 mov dword ptr [gn],offset gn
 mov dword ptr [gn+4],offset gn
 ret
.section .copy_string,"ax"
 mov eax,[esp+4]
 mov eax,[eax]
 inc dword ptr [eax-12]
 mov [ecx],eax
 mov eax,ecx
 ret 4
.section .destroy_ids,"ax"
 ret 8
.section .lookup,"ax"
 cmp ecx,offset world+0x603
 jne failed
 cmp dword ptr [esp+4],offset tag_data
 jne failed
 dec dword ptr [tag_refs]
 mov eax,[esp+8]
 mov dword ptr [eax+4],offset lookup_ids
 mov dword ptr [eax+8],offset lookup_ids+LOOKUP_SIZE
 mov dword ptr [eax+12],offset lookup_ids+8
 ret 8
.section .action_ctor,"ax"
 mov dword ptr [ecx],0x82b7a0
 inc dword ptr [empty_refs]
 mov dword ptr [ecx+0xb],offset empty_data
 mov byte ptr [ecx+0xf],1
 mov byte ptr [ecx+0x10],0
 mov eax,ecx
 ret
.section .native_action,"ax"
 cmp dword ptr [ecx],0x82b7a0
 jne failed
 cmp dword ptr [ecx+0xb],offset tag_data
 jne failed
 cmp word ptr [ecx+0xf],0x0101
 jne failed
 cmp dword ptr [tag_refs],2
 jne failed
 inc dword ptr [calls]
 mov dword ptr [farsight+0x163],1
 call move_rosters
 NATIVE_MUTATION
 xor eax,eax
 xor ecx,ecx
 xor edx,edx
 ret
.section .resume_begin,"ax"
 ret
.section .resume_tick,"ax"
 ret
.section .resume_finish,"ax"
 ret
.section .resume_competitive,"ax"
 ret
.section .free,"ax"
 mov eax,[esp+4]
 cmp eax,offset tag_refs
 je free_ok
 cmp eax,offset lookup_ids
 jne failed
free_ok:
 ret
.section .string_ctor,"ax"
 mov eax,[esp+4]
 cmp dword ptr [eax],0x504f4f43
 jne failed
 mov dword ptr [tag_refs],1
 mov dword ptr [ecx],offset tag_data
 mov eax,ecx
 ret 8
.section .string_assign,"ax"
 mov edx,[ecx]
 dec dword ptr [edx-12]
 mov eax,[esp+4]
 mov eax,[eax]
 inc dword ptr [eax-12]
 mov [ecx],eax
 mov eax,ecx
 ret 4
.section .badread,"ax"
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
.section .debrief_flag,"aw"
 .byte 0
.section .global_game,"aw"
 .long 0
.section .global_world,"aw"
 .long 0
.section .global_manager,"aw"
 .long 0
.section .baseline,"ax"
 .incbin "baseline.bin"
.section .data,"aw"
 .space 0x120
.section .hook,"ax"
 .incbin "hook.bin"
.section .fixture,"aw"
fixture:
initial_sp: .long 0
calls: .long 0
tag_refs: .long 0,0,0
tag_data: .short 67,79,79,80,95,70,97,114,115,105,103,104,116,0
empty_refs: .long 1,0,0
empty_data: .short 0
lookup_ids: .long LOOKUP_ID,0x02900016
manager: .space 0x260
game: .space 0x120
client: .space 0x250
replicas: .space 8
own: .space 0x40
peer: .space 0x40
hn: .space 12
sn: .space 12
mn: .space 12
gn: .space 12
fn: .space 12
world: .space 0x800
players: .space 39*349
entities: .space 1500*8
relocated: .space 1500*8
farsight: .space 0x1200
stitch: .space 0x1200
mick: .space 0x1200
extra: .space 0x1200
map_name: MAP_STRING
fixture_end:
'''
        relocation='''pushad
 mov esi,offset entities
 mov edi,offset relocated
 mov ecx,1500*2
 rep movsd
 mov dword ptr [world+0x743],offset relocated
 mov dword ptr [world+0x747],offset relocated+1500*8
 popad'''
        replacements={'MUTATION':mutations.get(case,''),'EXPECTED':expected,'CALLS':calls,
            'TAG_REFS':0,'LOOKUP_SIZE':lookup_size,
            'LOOKUP_ID':'0x02930012' if case=='wrong_tag' else '0x02900016',
            'NATIVE_MUTATION':relocation if case=='relocation' else
                'inc dword ptr [farsight+0x281]' if case=='bad_native_result' else '',
            'TICK':symbols['tick'],'FINISH':symbols['finished'],
            'COMPETITIVE_WRAPPER':symbols['competitive'],
            'MAP_STRING':'.byte '+','.join(str(v) for v in p._map())}
        # Replace longer tokens first: MUTATION is also a suffix of NATIVE_MUTATION.
        for key in sorted(replacements,key=len,reverse=True):assembly=assembly.replace(key,str(replacements[key]))
        sections=[(0x400000,'start'),(0x406530,'copy_string'),(0x420920,'destroy_ids'),
            (0x4fbf7c,'resume_tick'),(0x4fcb04,'resume_competitive'),(0x501d50,'lookup'),
            (0x6856b0,'action_ctor'),(0x685800,'native_action'),(0x6a2443,'resume_begin'),
            (0x6a3040,'resume_finish'),(0x6c4e50,'free'),(0x6c8bf0,'string_ctor'),
            (0x6c8e80,'string_assign'),(0x700000,'badread'),(0x7fc13c,'iat'),
            (0x82ea44,'allocator'),(0x8abd9d,'debrief_flag'),(0x8bc384,'global_game'),
            (0x8bc564,'global_world'),(0x8bdd2c,'global_manager'),
            (p.previous.ADDRESS,'baseline'),(0x91f000,'data'),(p.ADDRESS,'hook'),
            (0xa00000,'fixture')]
        if adapter:assembly,sections=adapter.prepare(folder,assembly,sections,symbols,case)
        (folder/'test.s').write_text(assembly)
        (folder/'link.ld').write_text('SECTIONS {\n'+''.join(
            f'. = {address:#x}; .{name} : {{ *(.{name}) }}\n' for address,name in sections)+'}\n')
        for command in (['as','--32','-o','test.o','test.s'],
                        ['ld','-m','elf_i386','-T','link.ld','-e','_start','-o','test','test.o']):
            subprocess.run(command,cwd=folder,check=True,capture_output=True)
        return subprocess.run(['qemu-i386',str(folder/'test')],capture_output=True,timeout=5)


@unittest.skipUnless(all(shutil.which(n) for n in ('as','ld','objcopy','qemu-i386')),
                     'Existing i386 toolchain required')
class CampaignHandoffTests(unittest.TestCase):
    def test_actual_native_call_abi_state_preservation_and_terminal_counters(self):
        self.assertEqual(execute().returncode,0)

    def test_readonly_terminal_observation_profile(self):
        self.assertEqual(execute(transfer=False).returncode,0)

    def test_bad_context_campaign_purchases_or_rosters_cannot_transfer(self):
        for case in ('not_done','not_ready','wrong_map','wrong_seed','bad_roster','extra_actor'):
            with self.subTest(case=case):self.assertEqual(execute(case).returncode,0)

    def test_real_casualty_and_already_host_are_not_transferred(self):
        for case in ('dead','already_host'):
            with self.subTest(case=case):self.assertEqual(execute(case).returncode,0)

    def test_native_tag_lookup_requires_one_exact_original(self):
        for case in ('duplicate_tag','missing_tag','wrong_tag'):
            with self.subTest(case=case):self.assertEqual(execute(case).returncode,0)

    def test_native_allocation_may_relocate_entity_registry(self):
        self.assertEqual(execute('relocation').returncode,0)

    def test_changed_actor_state_is_reported_as_failed_handoff(self):
        self.assertEqual(execute('bad_native_result').returncode,0)

    def test_transform_rejects_unqualified_source(self):
        with self.assertRaises(ValueError):p.transform(b'not the qualified game')


if __name__=='__main__':unittest.main()
