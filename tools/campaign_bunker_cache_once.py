"""Prevent native first-tick append after completed early Bunker initialization.

The saved-Bunker initializer may finish at counter0. Original World::Update
independently appends Player caches at counter1. Skip only that append call when
the same admitted Bunker already satisfies the existing complete postcondition.
No cache record, Actor, roster, queue or original initialization body is edited.
"""
from functools import lru_cache
import hashlib
import struct

from tools import campaign_m1_survivor_handoff as parent
from tools import campaign_roster_load as roster
from tools import campaign_native_intermission as intermission
from tools.campaign_freeport_debrief_patch import assemble

SOURCE_SHA='e3993bfa3835eda6ea1e578b70fde4ac903e8c0f3459922576645121ed5d7149'
ADDRESS,DATA,DATA_BYTES=0x155e700,0x15a4a80,128
HOOK,ORIGINAL=0x4fca86,bytes.fromhex('e84558feff')
INITIALIZER,INIT,ADMISSION=0x155e000,0xd08000,0xa1fd80


@lru_cache(maxsize=1)
def initializer():
    source=intermission.initial_cache_source(roster.cache_source(roster.sources()['cache'].text))
    return assemble(source,INITIALIZER,'dispatch')


@lru_cache(maxsize=1)
def code():
    validate=initializer()[1]['validate']
    text=f'''.intel_syntax noprefix
.section .text,"ax"
.global entry
.equ D,{DATA:#x}
.equ I,{INIT:#x}
.equ S,{ADMISSION:#x}
entry:
 pushfd
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 mov [esp+512],ebp
 fninit
 fldcw [esp]
 cld
 inc dword ptr [D]
 mov dword ptr [D+24],0
 call qualified
 test eax,eax
 jnz skip
 inc dword ptr [D+8]
 fxrstor [esp]
 mov esp,[esp+512]
 popad
 popfd
 # Tail call retains the original native return address and thiscall frame.
 jmp 0x4e22d0
skip:
 inc dword ptr [D+4]
 fxrstor [esp]
 mov esp,[esp+512]
 popad
 popfd
 ret
qualified:
 cmp dword ptr [0x948000],1
 jne no
 cmp dword ptr [0xd02000],1
 jne no
 cmp dword ptr [S],3
 jne no
 cmp dword ptr [S+164],3
 jne no
 cmp dword ptr [I],3
 jne no
 cmp dword ptr [I+16],1
 jne no
 mov eax,[I+48]
 cmp eax,1
 ja no
 mov [D+20],eax
 mov eax,[0x8bc564]
 cmp eax,[I+4]
 jne no
 cmp eax,[S+16]
 jne no
 cmp eax,[ebp+4]
 jne no
 # Original CALL is reached only inside World4fca10's counter1 loop.
 cmp dword ptr [eax+0x2eb],1
 jne no
 cmp byte ptr [eax+0x7c9],1
 jne no
 mov [D+12],eax
 mov dword ptr [D+24],1
 mov ecx,[ebp]
 cmp ecx,39
 jae no
 mov [D+16],ecx
 imul edx,ecx,349
 cmp edx,[ebp+16]
 jne no
 add edx,[eax+0x733]
 cmp edx,[ebp+24]
 jne no
 # Reuse the exact existing bounded ALL-Player postcondition, including
 # native full IDs, indices, cache extents and empty delta queues. This
 # validates only; its scratch receipts are the initializer's own data.
 call {validate:#x}
 test eax,eax
 jz no
 mov dword ptr [D+24],2
 mov eax,1
 ret
no:
 xor eax,eax
 ret
'''
    machine,symbols=assemble(text,ADDRESS,'entry')
    if len(machine)>0x900:raise ValueError('Existing cache-page padding bound exceeded')
    return machine,symbols,text


def transform(raw):
    if hashlib.sha256(raw).hexdigest()!=SOURCE_SHA:
        raise ValueError('Exact focus-corrected WinPE2 parent required')
    meta=parent.layout.inspect(raw)
    initial=initializer()[0]
    at=parent.position(raw,INITIALIZER,len(initial))
    if raw[at:at+len(initial)]!=initial or INITIALIZER+len(initial)>ADDRESS:
        raise ValueError('Exact existing early Bunker initializer required')
    code_at=parent.position(raw,ADDRESS,0x900)
    section=next(s for s in meta['sections']if s['raw']<=code_at<s['raw']+s['raw_size'])
    if section['flags']!=0x60000020 or raw[code_at:code_at+0x900]!=bytes(0x900):
        raise ValueError('Unused existing RX cache-page padding required')
    hook=parent.position(raw,HOOK,len(ORIGINAL))
    scratch=parent.position(raw,DATA,DATA_BYTES)
    state=next(s for s in meta['sections']if s['raw']<=scratch<s['raw']+s['raw_size'])
    if (raw[hook:hook+len(ORIGINAL)]!=ORIGINAL or state['name']!='.btermst'
            or state['flags']!=0xc0000040 or raw[scratch:scratch+DATA_BYTES]!=bytes(DATA_BYTES)):
        raise ValueError('Exact native append seam and unused RW receipts required')
    machine,symbols,_=code();out=bytearray(raw)
    out[code_at:code_at+len(machine)]=machine
    out[hook:hook+5]=b'\xe8'+struct.pack('<i',ADDRESS-HOOK-5)
    result=bytes(out);parent.layout.inspect(result)
    return result,dict(parent_sha256=SOURCE_SHA,image_sha256=hashlib.sha256(result).hexdigest(),
        address=ADDRESS,data=DATA,helper_bytes=len(machine),hook=dict(address=HOOK,bytes=5),
        limits='Only repeated first-tick append after successful early saved-Bunker initialization is skipped. '
               'Existing records and all remaining native first-tick behavior are preserved. Native acceptance pending.')


def snapshot(mem):
    result=dict(zip(('calls','skipped','forwarded','world','player','initial_counter','stage'),
                    struct.unpack('<7I',mem.read(DATA,28))))
    result['initializer']=dict(zip(('state','world','host_builds','guest_builds','phase'),
                                  struct.unpack('<5I',mem.read(INIT,20))))
    result['initializer']['counter']=mem.u32(INIT+48)
    return result
