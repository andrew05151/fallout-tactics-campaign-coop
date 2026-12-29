"""Retain an original pending mission after the loaded Bunker terminal map.

Reuse the accepted native Provider/Server retirement and Client campaign loop.
The new SP World is parked before simulation until paired admission is ready;
this is an integration stage, not paired Freeport/Rock Falls gameplay. Preserve
the actual retiring fullIDs/owners for subsequent native import binding.
"""
from functools import lru_cache
import struct
from tools import campaign_native_intermission as prior
from tools import campaign_bunker_handoff as terminal
from tools import campaign_unified_sources as pe
from tools.campaign_freeport_debrief_patch import assemble

SOURCE_SHA='63e830d3c844b0aee9f3a60a31072c55bbc3c6a4b830043d7937134f626be981'
ADDRESS=0x15b4000
# Existing intermission RW page; the prior layout ends at offset204.
DATA=prior.DATA+256
PATHS=('campaigns/missions/core/mission02.mis','campaigns/missions/core/mission03.mis',
       'user/$$current$$/mission02.sav','user/$$current$$/mission03.sav')


@lru_cache(maxsize=4)
def code(old_return,old_tick):
    readable=terminal.cache_code()[1]['readable']
    # Retain exact native ABI, post-detach/constructor checks and lifetimes from
    # the accepted intermission. Its fresh-New qualification is not borrowed.
    original=prior.assembly(0x180000)
    begin=original.index(' # The old MP loop has returned,')
    end=original.index('\n# Only currently owned native map',begin)
    resume=original[begin:end].replace('[C','[R').replace(' C+',' R+')
    resume=resume.replace(' call readable',f' call {readable:#x}')
    path_code=''
    for i,path in enumerate(PATHS):
        path_code+=f'''
 cmp dword ptr [esi-4],{len(path)}
 jne path_next_{i}
 push esi
 mov edi,offset path_{i}
 mov ecx,{len(path)+1}
 repe cmpsw
 pop esi
 jne path_next_{i}
 mov eax,{i+1}
 ret
path_next_{i}:
'''
    path_data=''.join(f'path_{i}:\n .byte '+','.join(map(str,(s+'\0').encode('utf-16-le')))+'\n'for i,s in enumerate(PATHS))
    text=f'''.intel_syntax noprefix
.section .text,"ax"
.global returned,admit,tick,parked,path_kind
.equ R,{DATA:#x}
.equ B,{terminal.DATA:#x}
.equ A,{prior.maps.DATA:#x}
.equ F,0xd0e000
returned:
 pushfd
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 push ebp
 call admit
 pop ebp
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 jmp {old_return:#x}

admit:
 pushad
 cmp dword ptr [R],0
 jne admit_done
 cmp dword ptr [0x948000],1
 jne admit_done
 cmp dword ptr [0xd02000],1
 jne admit_done
 cmp dword ptr [B],6
 jne admit_done
 cmp dword ptr [B+16],1
 jne admit_done
 cmp dword ptr [B+48],1
 jne admit_done
 cmp byte ptr [B+52],0
 je admit_done
 cmp dword ptr [B+60],0
 jne admit_done
 cmp dword ptr [B+24],1
 jb admit_done
 cmp dword ptr [B+24],6
 ja admit_done
 cmp dword ptr [A],3
 jne admit_done
 cmp dword ptr [A+4],1
 jne admit_done
 cmp dword ptr [A+20],4
 jne admit_done
 mov eax,[0x8bc564]
 cmp eax,[B+4]
 jne admit_done
 cmp eax,[A+28]
 jne admit_done
 mov [R+12],eax
 mov eax,[A+8]
 cmp eax,[B+12]
 jne admit_done
 cmp eax,[F+16]
 jne admit_done
 mov eax,[0x8bdd2c]
 cmp eax,[B+64]
 jne admit_done
 mov edx,0x251
 call {readable:#x}
 test eax,eax
 jz admit_done
 mov eax,[0x8bdd2c]
 cmp dword ptr [eax+0x14],1
 jne admit_done
 cmp byte ptr [eax+0x47],1
 jne admit_done
 mov [R+8],eax
 mov dword ptr [R+20],1
 call path_kind
 test eax,eax
 jz admit_done
 mov [R+24],eax
 mov eax,[0x8bddb8]
 mov edx,0x100
 call {readable:#x}
 test eax,eax
 jz admit_done
 inc dword ptr [R+4]
 mov dword ptr [R],10
 # Retain native pre-export ownership records, not captions or guessed newIDs.
 mov eax,[B+24]
 mov [R+256],eax
 mov ecx,eax
 imul ecx,{terminal.ROW_SIZE}
 mov esi,B+128
 mov edi,R+272
 rep movsb
{resume}

tick:
 pushfd
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 push ebp
 call parked
 pop ebp
 test eax,eax
 jz ordinary_tick
 inc dword ptr [R+52]
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 mov al,0
 jmp 0x4fc178
ordinary_tick:
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 jmp {old_tick:#x}

parked:
 cmp dword ptr [R],2
 jne no
 cmp dword ptr [0x948000],1
 jne no
 mov eax,[0x8bc564]
 cmp eax,esi
 jne no
 mov edx,0x800
 call {readable:#x}
 test eax,eax
 jz no
 cmp byte ptr [esi+0x7c9],0
 jne no
 mov eax,[0x8bdd2c]
 cmp eax,[R+8]
 jne no
 mov edx,0x251
 call {readable:#x}
 test eax,eax
 jz no
 mov eax,[0x8bc384]
 mov edx,0x140
 call {readable:#x}
 test eax,eax
 jz no
 mov eax,[0x8bc384]
 cmp dword ptr [eax],0x801ac8
 jne no
 mov eax,[eax+0xfe]
 cmp eax,[R+16]
 jne no
 call path_kind
 test eax,eax
 jz no
 # Original Save may replace an active .mis path with its cached .sav path.
 # Preserve the same mission lease across that native change, not across M2/M3.
 mov edx,[R+24]
 cmp edx,1
 jb no
 cmp edx,4
 ja no
 dec edx
 and edx,1
 dec eax
 and eax,1
 cmp eax,edx
 jne no
 mov eax,1
 ret
no:
 xor eax,eax
 ret

path_kind:
 mov eax,[0x8bdd2c]
 mov esi,[eax+0x10]
 mov eax,esi
 sub eax,4
 mov edx,84
 call {readable:#x}
 test eax,eax
 jz no
{path_code}
 jmp no
{path_data}
'''
    machine,symbols=assemble(text,ADDRESS,'returned')
    if len(machine)>4096:raise ValueError('Finite loaded mission resume RX page exceeded')
    return machine,symbols,text


def transform(raw):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact accepted General/map image required')
    hooks=[]
    for at in (prior.RETURN,prior.WORLD_TICK):
        k=prior.seams.offset(raw,at,6);before=raw[k:k+6]
        if before[0]!=0xe9 or before[5]!=0x90:raise ValueError('Exact six-byte native intermission route required')
        target=at+5+struct.unpack_from('<i',before,1)[0]
        if not prior.ADDRESS<=target<prior.ADDRESS+4096:raise ValueError('Existing intermission route required')
        hooks.append((at,k,before,target))
    machine,symbols,text=code(hooks[0][3],hooks[1][3])
    h,opt,table=pe.pe._headers(raw);count=struct.unpack_from('<H',raw,h+6)[0]
    header=table+count*40
    if (header+40>struct.unpack_from('<I',raw,opt+60)[0]
            or raw[header:header+40]!=bytes(40) or len(raw)%4096
            or struct.unpack_from('<I',raw,opt+56)[0]>ADDRESS-pe.BASE):
        raise ValueError('Unused bounded mission resume RX header required')
    # Explicitly prove the scratch region is unused in this exact parent.
    data=prior.seams.offset(raw,DATA,1024)
    if raw[data:data+1024]!=bytes(1024):raise ValueError('Unused existing intermission RW storage required')
    out=bytearray(raw);ledger=[]
    for (at,k,before,target),label in zip(hooks,('returned','tick')):
        out[k:k+6]=b'\xe9'+struct.pack('<i',symbols[label]-at-5)+b'\x90'
        ledger.append(dict(address=at,bytes=6,previous_bytes=before.hex(),previous_router=target,
                           router=symbols[label],label='loaded_mission_resume_'+label))
    start=len(out);out+=machine+bytes(4096-len(machine))
    struct.pack_into('<8sIIIIIIHHI',out,header,b'.misresume',len(machine),ADDRESS-pe.BASE,
                     4096,start,0,0,0,0,0x60000020)
    struct.pack_into('<H',out,h+6,count+1)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+4096)
    struct.pack_into('<I',out,opt+56,ADDRESS-pe.BASE+4096)
    return bytes(out),dict(parent_sha256=SOURCE_SHA,executable_sha256=pe.sha(out),
        address=ADDRESS,data=DATA,bytes=len(machine),symbols=symbols,helper_sha256=pe.sha(machine),hooks=ledger,
        limits='Native pending mission resume with parked host-SP World. Shared admission, '
               'imported ownership, gameplay and Windows remain unverified.')


def snapshot(memory):
    values=struct.unpack('<16I',memory.read(DATA,64))
    result=dict(zip(('state','attempts','manager','old_world','client','mode','path_kind',
        'reserved28','reserved32','reserved36','reserved40','reserved44','reserved48',
        'parked_returns','server_detach_calls','server_detach_status'),values))
    result.update(zip(('provider_detach_calls','provider_detach_status'),
        struct.unpack('<2I',memory.read(DATA+196,8))))
    result['retiring_roster_count']=memory.u32(DATA+256)
    return result
