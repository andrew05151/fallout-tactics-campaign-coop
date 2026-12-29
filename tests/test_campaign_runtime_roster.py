"""Execute identity/roster admission with new generations, uneven and empty splits.

Native lists/Actors/readability API are fixtures; no game or gameplay claim.
"""
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
from tools import campaign_runtime_roster as p

FRESH=(0x051b0000,0x02930012,0x02900016)
LOADED=(63897602,65142786,63242242)


def execute(ids=LOADED,owners=(1,1,38),*,mutation='',resolve=None,good=True,
            entry=None,query_id=None,expected_pointer=None,call_address=None,extras=()):
    machine,h=p.code();initialize=[];data=[]
    for i,(ident,owner)in enumerate(zip(ids,owners)):
        initialize+= [f'mov dword ptr [registry+{ident>>16}*8],offset actor{i}',
            f'mov word ptr [registry+{ident>>16}*8+6],{ident&65535}',
            f'mov dword ptr [actor{i}],0x80c1d0',
            f'mov dword ptr [actor{i}+0x146],{ident}',
            f'mov dword ptr [actor{i}+0x163],{owner}']
        data.append(f'actor{i}:.space 0x1100')
    for owner in (1,38):
        indices=[i for i,o in enumerate(owners)if o==owner]
        head=f'head{owner}'
        data.append(f'{head}:.long '+(f'node{indices[0]},node{indices[-1]},0'if indices else f'{head},{head},0'))
        for pos,i in enumerate(indices):
            after=f'node{indices[pos+1]}'if pos+1<len(indices)else head
            before=f'node{indices[pos-1]}'if pos else head
            data.append(f'node{i}:.long {after},{before},{ids[i]}')
        initialize+= [f'mov dword ptr [players+{owner}*349],0x80942c',
            f'mov dword ptr [players+{owner}*349+0x159],2',
            f'mov byte ptr [players+{owner}*349+4],1',
            f'mov dword ptr [players+{owner}*349+0x3b],{owner}',
            f'mov word ptr [players+{owner}*349+0x39],{1 if owner==1 else 8}',
            f'mov dword ptr [players+{owner}*349+0x4b],offset {head}',
            f'mov dword ptr [players+{owner}*349+0x4f],{len(indices)}']
    expected='1'if good else'0'
    query=''
    if resolve is not None:
        ident=ids[resolve]if resolve>=0 else 0x12340005
        expected=f'offset actor{resolve}'if good and resolve>=0 else'0'
        query=f'mov eax,{ident}'
    if query_id is not None:
        query=f'mov eax,{query_id}'
        expected='offset '+expected_pointer if expected_pointer else '0'
    asm='''.intel_syntax noprefix
.section .start,"ax"
.global _start
_start:
 mov [initial_sp],esp
 mov dword ptr [world_slot],offset world
 mov dword ptr [iat],offset readable
 mov dword ptr [world+0x743],offset registry
 mov dword ptr [world+0x747],offset registry+8192*8
 mov dword ptr [world+0x733],offset players
 mov dword ptr [world+0x737],offset players+39*349
 mov byte ptr [world+0x7c9],1
'''+ '\n'.join(initialize)+'\n'+mutation+f'''
 mov ebp,offset world
 mov ebx,0x11223344
 mov ecx,0x22334455
 mov edx,0x33445566
 mov esi,0x44556677
 mov edi,0x55667788
 {query}
 stc
 call {call_address or h[entry or ('validate'if resolve is None else'resolve')]}
 jnc failed
 cmp esp,[initial_sp]
 jne failed
 cmp eax,{expected}
 jne failed
 cmp ebx,0x11223344
 jne failed
 cmp ecx,0x22334455
 jne failed
 cmp edx,0x33445566
 jne failed
 cmp esi,0x44556677
 jne failed
 cmp edi,0x55667788
 jne failed
 cmp ebp,offset world
 jne failed
 xor ebx,ebx
 jmp quit
failed:
 mov ebx,1
quit:
 mov eax,1
 int 0x80
readable:
 cmp dword ptr [esp+4],0x10000
 jb unreadable
 mov ecx,0xdeadbeef
 mov edx,0xcafebabe
 xor eax,eax
 ret 8
unreadable:
 mov eax,1
 ret 8
.section .iat,"aw"
iat:.long 0
.section .world_slot,"aw"
world_slot:.long 0
.section .code,"ax"
.incbin "roster.bin"
.section .fixture,"aw"
initial_sp:.long 0
world:.space 0x800
players:.space 39*349
registry:.space 8192*8
npc:.space 0x1100
'''+ '\n'.join(data)+'\n'+''.join(f'\n.section .{name},"{flags}"\n{text}\n'for at,name,flags,text in extras)
    with tempfile.TemporaryDirectory(prefix='runtime-roster-i386-')as tmp:
        folder=Path(tmp);(folder/'roster.bin').write_bytes(machine);(folder/'case.s').write_text(asm)
        sections=((0x400000,'start'),(0x7fc13c,'iat'),(0x8bc564,'world_slot'),(0x900000,'fixture'),(p.ADDRESS,'code'))+tuple((at,name)for at,name,flags,text in extras)
        (folder/'case.ld').write_text('SECTIONS {\n'+''.join(f'. = {at:#x}; .{name} : {{ *(.{name}) }}\n'for at,name in sections)+'}\n')
        for command in (['as','--32','-o','case.o','case.s'],['ld','-m','elf_i386','-T','case.ld','-e','_start','-o','case','case.o']):
            subprocess.run(command,cwd=folder,check=True,capture_output=True)
        return subprocess.run(['qemu-i386',str(folder/'case')],capture_output=True,timeout=5)


class RuntimeRoster(unittest.TestCase):
    def test_native_callback_npc_resolution_uses_current_registry_and_controller(self):
        ident=(90<<16)|7
        setup=f'''
 mov dword ptr [registry+90*8],offset npc
 mov word ptr [registry+90*8+6],7
 mov dword ptr [npc],0x80c1d0
 mov dword ptr [npc+0x146],{ident}
 mov dword ptr [npc+0x163],3
 mov dword ptr [players+3*349],0x80942c
 mov dword ptr [players+3*349+0x159],1
 mov dword ptr [players+3*349+0x3b],3
'''
        for entry in ('resolve_any','resolve_npc','resolve'):
            result=execute(mutation=setup,entry=entry,query_id=ident,
                           expected_pointer='npc'if entry!='resolve'else None)
            self.assertEqual(result.returncode,0,result.stderr.decode())
        faults=('mov word ptr [registry+90*8+6],8',
                'mov dword ptr [npc+0x146],123','mov dword ptr [npc],123',
                'mov dword ptr [npc+0x163],38','mov dword ptr [npc+0x163],39',
                'mov dword ptr [players+3*349+0x159],2',
                'mov dword ptr [players+3*349+0x3b],4')
        for fault in faults:
            with self.subTest(fault=fault):
                result=execute(mutation=setup+fault,entry='resolve_npc',query_id=ident)
                self.assertEqual(result.returncode,0,result.stderr.decode())

    def test_current_generation_and_reassignment_resolve_native_party_not_fixture_ids(self):
        for ids in (FRESH,LOADED,(0x00710005,0x000c0009,0x02880007)):
            for owners in ((1,1,38),(1,38,38),(1,1,1),(38,38,38)):
                for query in (None,0,1,2,-1):
                    with self.subTest(ids=ids,owners=owners,query=query):
                        result=execute(ids,owners,resolve=query)
                        self.assertEqual(result.returncode,0,result.stderr.decode())

    def test_six_soldiers_allow_uneven_and_empty_rosters_without_name_matching(self):
        ids=LOADED+(0x010a0002,0x011a0003,0x014a0004)
        for owners in ((1,1,1,1,38,38),(1,38,38,38,38,38),(1,)*6,(38,)*6):
            for query in (None,5):
                with self.subTest(owners=owners,query=query):
                    result=execute(ids,owners,resolve=query)
                    self.assertEqual(result.returncode,0,result.stderr.decode())
        result=execute((),(),good=False)
        self.assertEqual(result.returncode,0,result.stderr.decode())

    def test_torn_generation_identity_owner_links_and_unsupported_world_fail_closed(self):
        changes=[f'mov word ptr [registry+{LOADED[0]>>16}*8+6],99',
            'mov dword ptr [actor0+0x146],123','mov dword ptr [actor0+0x163],38',
            'mov dword ptr [actor0],123','mov dword ptr [head1+4],0',
            'mov dword ptr [node0+4],0','mov dword ptr [node1],offset node0',
            f'mov dword ptr [node1+8],{LOADED[0]}',
            'mov dword ptr [node0+8],0xffff0001','mov dword ptr [node0+8],0',
            'mov dword ptr [players+349+0x4f],7','mov dword ptr [players+349+0x4f],1',
            'mov dword ptr [players+38*349+0x159],1','mov byte ptr [world+0x7c9],0',
            'mov dword ptr [world+0x747],0','mov dword ptr [world_slot],0']
        for change in changes:
            with self.subTest(change=change):
                result=execute(mutation=change,good=False,resolve=0)
                self.assertEqual(result.returncode,0,result.stderr.decode())

    def test_emitted_helper_contains_no_saved_soldier_full_ids(self):
        raw,_=p.code()
        for ident in FRESH+LOADED:
            self.assertNotIn(struct.pack('<I',ident),raw)
