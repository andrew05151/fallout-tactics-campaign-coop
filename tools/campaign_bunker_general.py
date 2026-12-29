"""Admit the original General event in the current native co-op Bunker.

The original World interaction supplies its soldier and General fullIDs. Keep
the native pending Open/Complete Mission queues, briefing UI and event lifetime;
adapt only its SP/MP guard. No quest flags, synthetic interaction or transport.
Source and emitted tests alone do not establish native briefing/progression.
"""
from functools import lru_cache
import struct
from tools import campaign_bunker_exit as bunker
from tools import campaign_runtime_roster as roster
from tools import campaign_unified_sources as pe
from tools.campaign_freeport_debrief_patch import assemble

SOURCE_SHA='46f221e6c8ae365269f9935baa17d215d25b4bb2cfb16cf8ce091ae97780377c'
ADDRESS=0x15b3000
HOOK=0x477524
DISPLACED=bytes.fromhex('0f8539010000')


@lru_cache(maxsize=1)
def code():
    h=roster.code()[1]
    text=f'''.intel_syntax noprefix
.section .text,"ax"
.global event,evaluate
event:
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
 call evaluate
 pop ebp
 cmp eax,2
 je ordinary
 test eax,eax
 jz refused
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 jmp 0x47752a
refused:
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 jmp 0x477663
ordinary:
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 jne 0x477663
 jmp 0x47752a

# Stack argument is the saved pushad frame at the native branch. The event
# prologue allocated12 bytes and saved its ORIGINAL receiver at [ESP+8].
# Its two original fullID arguments are [ESP+16] and [ESP+20].
evaluate:
 call {bunker.CONTEXT:#x}
 test eax,eax
 jz untouched
 mov edi,[esp+4]
 mov eax,[0x8bc384]
 test eax,eax
 jz no
 add eax,0xfa
 cmp [edi+44],eax
 jne no
 mov ebp,[0x8bc564]
 mov eax,[edi+52]
 call {h['resolve']:#x}
 test eax,eax
 jz no
 cmp dword ptr [eax+0x281],0
 jle no
 mov eax,[edi+56]
 call {h['resolve_npc']:#x}
 test eax,eax
 jz no
 cmp byte ptr [eax+0x1053],0
 je no
 # The original routine dereferences this native campaign manager immediately.
 mov eax,[0x8bdd2c]
 mov edx,0x119
 call {h['readable']:#x}
 test eax,eax
 jz no
 mov eax,1
 ret
no:
 xor eax,eax
 ret
untouched:
 mov eax,2
 ret
'''
    machine,symbols=assemble(text,ADDRESS,'event')
    if len(machine)>4096:raise ValueError('Finite General event page exceeded')
    return machine,symbols,text


def transform(raw):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact accepted map-updates image required')
    at=bunker.runtime._position(raw,HOOK)
    if raw[at:at+len(DISPLACED)]!=DISPLACED:
        raise ValueError('Original General event branch required')
    context=bunker.runtime._position(raw,bunker.CONTEXT)
    if raw[context:context+5]!=bytes.fromhex('a164c58b00'):
        raise ValueError('Exact current-ID Bunker context required')
    h,opt,table=pe.pe._headers(raw);count=struct.unpack_from('<H',raw,h+6)[0]
    header=table+count*40
    if (header+40>struct.unpack_from('<I',raw,opt+60)[0]
            or raw[header:header+40]!=bytes(40) or len(raw)%4096
            or struct.unpack_from('<I',raw,opt+56)[0]>ADDRESS-pe.BASE):
        raise ValueError('Unused bounded General event RX header required')
    machine,symbols,_=code();out=bytearray(raw)
    out[at:at+6]=b'\xe9'+struct.pack('<i',symbols['event']-HOOK-5)+b'\x90'
    start=len(out);out+=machine+bytes(4096-len(machine))
    struct.pack_into('<8sIIIIIIHHI',out,header,b'.general',len(machine),ADDRESS-pe.BASE,
                     4096,start,0,0,0,0,0x60000020)
    struct.pack_into('<H',out,h+6,count+1)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+4096)
    struct.pack_into('<I',out,opt+56,ADDRESS-pe.BASE+4096)
    return bytes(out),dict(parent_sha256=SOURCE_SHA,executable_sha256=pe.sha(out),
        address=ADDRESS,bytes=len(machine),symbols=symbols,helper_sha256=pe.sha(machine),
        hooks=[dict(address=HOOK,bytes=6,label='bunker_general_event',
                    previous_bytes=DISPLACED.hex(),router=symbols['event'])],
        limits='Current-ID original General event admission. Native briefing, queue consumption, '
               'paired mission availability and progression require native evidence.')
