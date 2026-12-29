"""Private MP22 terminal handoff through the native Change Player action.

Runs only at native EndMission export, after the existing both-Done debrief.
The native host roster then owns a living Farsight before original serialization.
This is a finite initial-squad diagnostic, not general assignment or rejoin.
World-tick and competitive counters expose reentrancy during the export window.
"""
from functools import lru_cache
from pathlib import Path
import struct
import subprocess
import tempfile

from tools import campaign_seed_patch as seed

previous = seed.unarmed.previous
SOURCE_SHA = seed.unarmed.SOURCE_SHA
ADDRESS, RAW_OFFSET = 0x930000, 0x51d000
STATUS = 0x91f0a0
HOOK = 0x6a243e
DISPLACED = bytes.fromhex('a184c38b00')


def assembly(transfer=True):
    _, symbols = previous.code()
    return r'''.intel_syntax noprefix
.section .text,"ax"
.global handoff, tick, competitive, finished
.equ T, 0x91f0a0
.equ D, 0x91f000
handoff:
 pushfd
 pushad
 cmp dword ptr [T],0
 jne return_handoff
 mov dword ptr [T],10
 cmp dword ptr [D],1
 jne return_handoff
 cmp dword ptr [D+28],1
 jne return_handoff
 cmp byte ptr [0x8abd9d],0
 je return_handoff
 call CONTEXT
 test eax,eax
 jz return_handoff
 mov eax,[0x8bc564]
 cmp eax,[D+4]
 jne return_handoff
 call SAME_CONTEXT
 test eax,eax
 jz return_handoff
 call MEMBERS
 test eax,eax
 jz return_handoff
 call SAME_MEMBERS
 test eax,eax
 jz return_handoff
 cmp dword ptr [D+52],1
 jne return_handoff
 mov eax,[D+12]
 cmp byte ptr [eax+0x104],3
 jne return_handoff
 mov ebp,[0x8bc564]
 cmp [0x91f080],ebp
 jne return_handoff
 cmp dword ptr [0x91f084],2
 jne return_handoff
 mov eax,[0x8bdd2c]
 mov edx,0x260
 call READABLE
 test eax,eax
 jz return_handoff
 mov edi,[0x8bdd2c]
 cmp dword ptr [edi+0x14],1
 jne return_handoff
 mov eax,[edi+0x1d1]
 sub eax,[edi+0x1cd]
 cmp eax,27*47
 jne return_handoff
 mov esi,[edi+0x10]
 mov edx,MAP_BYTES
 mov eax,esi
 call READABLE
 test eax,eax
 jz return_handoff
 mov edi,offset original_map
 mov ecx,MAP_BYTES
 cld
 repe cmpsb
 jne return_handoff
 call census
 test eax,eax
 jz return_handoff
 mov ebp,[0x8bc564]
 mov esi,[ebp+0x743]
 mov esi,[esi+656*8]
 mov eax,[esi+0x163]
 mov [T+24],eax
 mov [T+28],eax
 mov dword ptr [T+32],0x02900016
 cmp eax,1
 je already_host
 mov ecx,[ebp+0x733]
 add ecx,349
 mov edx,6
 call roster
 test eax,eax
 jz return_handoff
 mov ecx,[ebp+0x733]
 add ecx,38*349
 mov edx,1
 call roster
 test eax,eax
 jz return_handoff
 cmp dword ptr [esi+0x27d],0x824c24
 jne return_handoff
 cmp dword ptr [esi+0x281],0
 jle dead_guest
 mov [T+4],ebp
 mov dword ptr [T+8],1
 mov dword ptr [T],1
 mov eax,[esi+0x281]
 mov [T+36],eax
 mov eax,[esi+0xc76]
 mov [T+44],eax
 mov eax,[esi+0x1006]
 mov [T+52],eax
 mov eax,[esi+0x100e]
 mov [T+60],eax
 mov eax,[esi+0x1012]
 mov [T+64],eax
 mov eax,[esi+0x1016]
 mov [T+68],eax
 # A separate observation image can exercise the identical terminal seam.
 mov eax,TRANSFER
 test eax,eax
 jz return_handoff
 # Native action and String objects; no vtable destructor call is invented.
 sub esp,64
 mov edi,esp
 mov ecx,edi
 call 0x6856b0
 push dword ptr [0x82ea44]
 push offset original_tag
 lea ecx,[edi+32]
 call 0x6c8bf0
 lea eax,[edi+32]
 push eax
 lea ecx,[edi+0xb]
 call 0x6c8e80
 mov byte ptr [edi+0x10],1
 call unique_target
 test eax,eax
 jz release_rejected
 mov ecx,edi
 call 0x685800
 mov dword ptr [T],11
 # Reload after native allocation; registry/object addresses are not cached.
 mov ebp,[0x8bc564]
 cmp ebp,[T+4]
 jne release_action
 mov eax,[ebp+0x743]
 mov esi,[eax+656*8]
 cmp word ptr [eax+656*8+6],0x16
 jne release_action
 mov eax,esi
 mov edx,0x1100
 call READABLE
 test eax,eax
 jz release_action
 cmp dword ptr [esi],0x80c1d0
 jne release_action
 cmp dword ptr [esi+0x146],0x02900016
 jne release_action
 mov eax,[esi+0x163]
 mov [T+28],eax
 cmp eax,1
 jne release_action
 mov eax,[esi+0x281]
 mov [T+40],eax
 cmp eax,[T+36]
 jne release_action
 mov eax,[esi+0xc76]
 mov [T+48],eax
 cmp eax,[T+44]
 jne release_action
 mov eax,[esi+0x1006]
 mov [T+56],eax
 cmp eax,[T+52]
 jne release_action
 mov eax,[esi+0x100e]
 mov [T+72],eax
 cmp eax,[T+60]
 jne release_action
 mov eax,[esi+0x1012]
 mov [T+76],eax
 cmp eax,[T+64]
 jne release_action
 mov eax,[esi+0x1016]
 mov [T+80],eax
 cmp eax,[T+68]
 jne release_action
 mov ecx,[ebp+0x733]
 add ecx,349
 mov edx,7
 call roster
 test eax,eax
 jz release_action
 mov ecx,[ebp+0x733]
 add ecx,38*349
 xor edx,edx
 call roster
 test eax,eax
 jz release_action
 mov dword ptr [T],3
 jmp release_action
release_rejected:
 mov dword ptr [T],12
release_action:
 mov eax,[edi+0xb]
 call release_string
 mov eax,[edi+32]
 call release_string
 add esp,64
 jmp return_handoff
dead_guest:
 mov [T+4],ebp
 mov dword ptr [T+8],1
 mov dword ptr [T],2
 jmp return_handoff
already_host:
 mov ecx,[ebp+0x733]
 add ecx,349
 mov edx,7
 call roster
 test eax,eax
 jz return_handoff
 mov ecx,[ebp+0x733]
 add ecx,38*349
 xor edx,edx
 call roster
 test eax,eax
 jz return_handoff
 mov [T+4],ebp
 mov dword ptr [T+8],1
 mov dword ptr [T],4
return_handoff:
 popad
 popfd
 mov eax,[0x8bc384]
 jmp 0x6a2443

# Require exactly the three registered human originals; reject purchases and
# duplicate/misregistered original IDs before any native ownership operation.
census:
 pushad
 mov ebp,[0x8bc564]
 mov ebx,[ebp+0x743]
 mov edi,[ebp+0x747]
 sub edi,ebx
 shr edi,3
 xor esi,esi
 xor ebp,ebp
census_loop:
 cmp esi,edi
 jae census_end
 mov eax,[ebx+esi*8]
 inc esi
 test eax,eax
 jz census_loop
 push eax
 mov edx,4
 call READABLE
 test eax,eax
 pop eax
 jz census_bad
 cmp dword ptr [eax],0x80c1d0
 jne census_loop
 push eax
 mov edx,0x1100
 call READABLE
 test eax,eax
 pop eax
 jz census_bad
 cmp dword ptr [eax+0x163],1
 je census_human
 cmp dword ptr [eax+0x163],38
 jne census_loop
census_human:
 mov eax,[eax+0x146]
 mov edx,eax
 shr edx,16
 dec esi
 cmp edx,esi
 jne census_bad
 cmp ax,word ptr [ebx+esi*8+6]
 jne census_bad
 inc esi
 cmp eax,0x02900016
 je census_farsight
 cmp eax,0x02930012
 je census_stitch
 cmp eax,0x051b0000
 jne census_bad
 mov edx,4
 jmp census_bit
census_farsight:
 mov edx,1
 jmp census_bit
census_stitch:
 mov edx,2
census_bit:
 test ebp,edx
 jnz census_bad
 or ebp,edx
 jmp census_loop
census_end:
 cmp ebp,7
 sete al
 movzx eax,al
 jmp census_return
census_bad:
 xor eax,eax
census_return:
 mov [esp+28],eax
 popad
 ret

# ECX=Player, EDX=expected original-ID bit mask. At most three distinct IDs
# are admitted; validate both links including the circular sentinel tail.
roster:
 pushad
 mov edi,[ecx+0x4b]
 mov eax,edi
 mov edx,8
 call READABLE
 test eax,eax
 jz roster_bad
 mov esi,[edi]
 mov ebx,edi
 xor ebp,ebp
roster_loop:
 cmp esi,edi
 je roster_end
 mov eax,esi
 mov edx,12
 call READABLE
 test eax,eax
 jz roster_bad
 cmp [esi+4],ebx
 jne roster_bad
 mov eax,[esi+8]
 cmp eax,0x02900016
 je roster_farsight
 cmp eax,0x02930012
 je roster_stitch
 cmp eax,0x051b0000
 jne roster_bad
 mov edx,4
 jmp roster_bit
roster_farsight:
 mov edx,1
 jmp roster_bit
roster_stitch:
 mov edx,2
roster_bit:
 test ebp,edx
 jnz roster_bad
 or ebp,edx
 mov ebx,esi
 mov esi,[esi]
 jmp roster_loop
roster_end:
 cmp [edi+4],ebx
 jne roster_bad
 cmp ebp,[esp+20]
 sete al
 movzx eax,al
 jmp roster_return
roster_bad:
 xor eax,eax
roster_return:
 mov [esp+28],eax
 popad
 ret

# Native lookup consumes a copied String by value and fills a 16-byte vector.
# The action itself selects the first result, so reject zero/duplicate tags.
unique_target:
 mov dword ptr [edi+40],0
 mov dword ptr [edi+44],0
 mov dword ptr [edi+48],0
 mov dword ptr [edi+52],0
 mov dword ptr [edi+56],0
 lea eax,[edi+40]
 push eax
 sub esp,4
 mov ecx,esp
 lea eax,[edi+0xb]
 push eax
 call 0x406530
 mov ecx,[0x8bc564]
 add ecx,0x603
 call 0x501d50
 mov eax,[edi+44]
 test eax,eax
 jz target_cleanup
 mov edx,[edi+48]
 sub edx,eax
 cmp edx,4
 jne target_cleanup
 mov edx,4
 call READABLE
 test eax,eax
 jz target_cleanup
 mov eax,[edi+44]
 cmp dword ptr [eax],0x02900016
 jne target_cleanup
 mov dword ptr [edi+56],1
target_cleanup:
 push dword ptr [edi+48]
 push dword ptr [edi+44]
 lea ecx,[edi+40]
 call 0x420920
 mov eax,[edi+44]
 test eax,eax
 jz target_done
 push eax
 call 0x6c4e50
 add esp,4
target_done:
 mov eax,[edi+56]
 ret

release_string:
 sub eax,12
 dec dword ptr [eax]
 jnz string_done
 push eax
 call 0x6c4e50
 add esp,4
string_done:
 ret

tick:
 pushfd
 pushad
 cmp dword ptr [T+8],1
 jne tick_return
 cmp esi,[T+4]
 jne tick_return
 inc dword ptr [T+12]
tick_return:
 popad
 popfd
 mov al,[esi+0x2da]
 jmp 0x4fbf7c

competitive:
 pushfd
 pushad
 cmp dword ptr [T+8],1
 jne competitive_return
 cmp ecx,[T+4]
 jne competitive_return
 inc dword ptr [T+16]
competitive_return:
 popad
 popfd
 jmp COMPETITIVE

finished:
 pushfd
 pushad
 cmp dword ptr [T+8],1
 jne finished_return
 mov eax,[0x8bc564]
 cmp eax,[T+4]
 jne finished_return
 mov dword ptr [T+8],2
finished_return:
 popad
 popfd
 mov dword ptr [esi+0x14],0
 jmp 0x6a3040
original_tag:
 .asciz "COOP_Farsight"
original_map:
 MAP_STRING
'''.replace('SAME_CONTEXT',hex(symbols['same_context'])).replace(
        'SAME_MEMBERS',hex(symbols['same_members'])).replace(
        'CONTEXT',hex(symbols['context'])).replace('MEMBERS',hex(symbols['members'])).replace(
        'READABLE',hex(symbols['readable'])).replace('COMPETITIVE',hex(symbols['competitive'])).replace(
        'TRANSFER',str(int(transfer))).replace('MAP_BYTES',str(len(_map()))).replace(
        'MAP_STRING','.byte '+','.join(str(v) for v in _map()))


def _map():
    return ('campaigns/missions/core/mission01.mis\0').encode('utf-16-le')


@lru_cache(maxsize=2)
def code(transfer=True):
    with tempfile.TemporaryDirectory(prefix='tactics-terminal-handoff-') as directory:
        folder=Path(directory);(folder/'handoff.s').write_text(assembly(transfer))
        for command in (['as','--32','-o','handoff.o','handoff.s'],
                        ['ld','-m','elf_i386','-Ttext',hex(ADDRESS),'-e','handoff',
                         '-o','handoff.elf','handoff.o'],
                        ['objcopy','-O','binary','-j','.text','handoff.elf','handoff.bin']):
            subprocess.run(command,cwd=folder,check=True,capture_output=True)
        symbols={}
        for line in subprocess.check_output(['nm','-n','handoff.elf'],cwd=folder,text=True).splitlines():
            at,kind,name=line.split()
            if kind.lower()=='t':symbols[name]=int(at,16)
        machine=(folder/'handoff.bin').read_bytes()
    if len(machine)>4096:raise ValueError('Terminal diagnostic exceeds RX page')
    return machine,symbols


def transform(raw,transfer=True):
    result=bytearray(seed.transform(raw))
    if len(result)!=RAW_OFFSET:raise ValueError('Pinned seed image length differs')
    pe,opt,table=previous._headers(result);header=table+8*40
    if result[header:header+40]!=bytes(40):raise ValueError('Unused PE header differs')
    machine,symbols=code(transfer);_,prior=previous.code()
    expected_competitive=b'\xe9'+struct.pack('<i',prior['competitive']-0x4fcaff-5)
    hooks=((HOOK,DISPLACED,'handoff',0xe9),
           (0x4fbf76,bytes.fromhex('8a86da020000'),'tick',0xe9),
           (0x4fcaff,expected_competitive,'competitive',0xe9),
           (0x6a3039,bytes.fromhex('c7461400000000'),'finished',0xe9))
    for address,expected,name,opcode in hooks:
        offset=address-0x400000
        if result[offset:offset+len(expected)]!=expected:
            raise ValueError('Exact native terminal hook differs: '+name)
        result[offset:offset+len(expected)]=bytes((opcode,))+struct.pack(
            '<i',symbols[name]-address-5)+b'\x90'*(len(expected)-5)
    result+=machine+bytes(4096-len(machine))
    struct.pack_into('<8sIIIIIIHHI',result,header,b'.handoff',len(machine),
                     ADDRESS-0x400000,4096,RAW_OFFSET,0,0,0,0,0x60000020)
    struct.pack_into('<H',result,pe+6,9)
    struct.pack_into('<I',result,opt+4,struct.unpack_from('<I',result,opt+4)[0]+4096)
    struct.pack_into('<I',result,opt+56,ADDRESS-0x400000+4096)
    struct.pack_into('<I',result,table+6*40+8,0x120)
    return bytes(result)
