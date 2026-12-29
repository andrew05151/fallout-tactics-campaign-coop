"""Confirm original Host settings only inside the attested entry continuation.

The native dialog still constructs, validates and reads all settings, then creates
its original server/provider. Ordinary Host settings and cancellation retain their
existing route. This does not grant guest reconnect or lobby Ready/Start authority.
"""
from functools import lru_cache
import struct
from tools import campaign_entry_load as entry
from tools.campaign_freeport_debrief_patch import assemble

pe=entry.pe
SOURCE_SHA='94b76142782a36de0759fa794c2d02299a40ca3b7ac173e3fbb962cd0fc7deba'
ADDRESS=0x15c6000
DATA=entry.DATA+320
HOOKS=((0x727067,0xd0d444,'modal'),(0x736f90,0xd0d4b5,'loop'))


@lru_cache(maxsize=1)
def code():
    readable=entry.capture.departure.cache_code()[1]['readable']
    asm=f'''.intel_syntax noprefix
.section .text,"ax"
.global modal,loop,scope
.equ H,{DATA:#x}
.equ N,{entry.DATA:#x}
.equ C,{entry.capture.DATA:#x}
.equ L,{entry.capture.load.DATA:#x}
.equ D,{entry.capture.load.flow.DATA:#x}
.equ M,0x948000
modal:
 pushfd
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 # Saved original EAX is the actual window being made modal. Pin both
 # native caller frames (Run + original Host callback), not a UI mode.
 cmp dword ptr [ebp+40],0x6c61ba
 jne modal_restore
 cmp dword ptr [ebp+56],0x4a9a87
 jne modal_restore
 cmp dword ptr [ebp+48],1
 jne modal_restore
 mov esi,[ebp+28]
 cmp esi,[ebp+44]
 jne modal_restore
 cmp dword ptr [H],0
 jne modal_restore
 call scope
 test eax,eax
 jz modal_restore
 mov eax,esi
 mov edx,0x10c
 call {readable:#x}
 test eax,eax
 jz modal_restore
 cmp dword ptr [esi],0x8053bc
 jne modal_restore
 mov eax,[D+12]
 cmp [esi+0x14],eax
 jne modal_restore
 mov [H+8],esi
 mov [H+12],eax
 mov eax,[D+16]
 mov [H+16],eax
 mov eax,[L+8]
 mov [H+4],eax
 mov dword ptr [H],1
 inc dword ptr [H+20]
modal_restore:
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 jmp 0xd0d444

loop:
 pushfd
 cmp dword ptr [esp+12],0x727072
 jne loop_forward
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 cmp dword ptr [H],1
 jne loop_restore
 call scope
 test eax,eax
 jz canceled
 mov eax,[L+8]
 cmp eax,[H+4]
 jne canceled
 mov eax,[D+12]
 cmp eax,[H+12]
 jne canceled
 mov eax,[D+16]
 cmp eax,[H+16]
 jne canceled
 mov esi,[H+8]
 mov eax,esi
 mov edx,0x10c
 call {readable:#x}
 test eax,eax
 jz canceled
 lea eax,[esi+0xf8]
 cmp eax,[ebp]
 jne loop_restore
 cmp dword ptr [esi],0x8053bc
 jne canceled
 mov eax,[H+12]
 cmp [esi+0x14],eax
 jne canceled
 cmp byte ptr [esi+0xf8],1
 jne canceled
 mov al,[esi+0xf7]
 and al,0x30
 cmp al,0x30
 jne canceled
 mov eax,[esi+0xb7]
 mov edx,0x177
 call {readable:#x}
 test eax,eax
 jz canceled
 mov eax,[esi+0xb7]
 cmp [eax+0x173],esi
 jne loop_restore
 # Consume before the original validated Done path can reenter Pump/Loop.
 mov dword ptr [H],2
 inc dword ptr [H+24]
 mov ecx,esi
 push 4
 call 0x6c61f0
 jmp loop_restore
canceled:
 mov dword ptr [H],13
 inc dword ptr [H+28]
loop_restore:
 fxrstor [esp]
 mov esp,ebp
 popad
loop_forward:
 popfd
 jmp 0xd0d4b5

scope:
 cmp dword ptr [M],1
 jne no
 cmp dword ptr [N],3
 je scope_entry
 cmp dword ptr [N],4
 jne no
scope_entry:
 cmp dword ptr [N+116],0
 jne no
 cmp dword ptr [N+76],1
 jne no
 cmp dword ptr [C],4
 jne no
 cmp dword ptr [C+40],0
 jne no
 cmp dword ptr [C+36],0
 jne no
 mov eax,[C+8]
 cmp eax,[N+8]
 jne no
 inc eax
 cmp eax,[N+28]
 jne no
 cmp eax,[L+8]
 jne no
 mov eax,[C+24]
 cmp eax,[L+16]
 jne no
 cmp dword ptr [L],3
 jne no
 cmp dword ptr [D+4],1
 jne no
 cmp dword ptr [D],2
 jne no
 cmp dword ptr [D+24],1
 jne no
 cmp dword ptr [0x8bc384],0
 jne no
 mov eax,[D+12]
 mov edx,0x13e
 call {readable:#x}
 test eax,eax
 jz no
 mov ecx,[D+12]
 cmp dword ptr [ecx],0x805228
 jne no
 mov eax,[ecx+0x100]
 cmp eax,[D+16]
 jne no
 mov edx,0xd
 call {readable:#x}
 test eax,eax
 jz no
 mov eax,[D+16]
 cmp dword ptr [eax+9],0x824d34
 jne no
 mov eax,1
 ret
no:
 xor eax,eax
 ret
'''
    machine,symbols=assemble(asm,ADDRESS,'modal')
    if len(machine)>4096:raise ValueError('Bounded Host continuation required')
    return machine,symbols,asm


def transform(raw):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact native-verified entry Load parent required')
    position=entry.capture.terminal.runtime.reuse._position
    at=position(raw,DATA)
    if raw[at:at+128]!=bytes(128):raise ValueError('Unused entry scratch required')
    machine,symbols,asm=code();out=bytearray(raw);hooks=[]
    for address,old,label in HOOKS:
        at=position(raw,address);expected=b'\xe9'+struct.pack('<i',old-address-5)
        if raw[at:at+5]!=expected:raise ValueError('Exact native modal predecessor required')
        out[at:at+5]=b'\xe9'+struct.pack('<i',symbols[label]-address-5)
        hooks.append(dict(address=address,bytes=5,previous_router=old,router=symbols[label],
                          previous_bytes=expected.hex(),label='entry_host_'+label))
    h,opt,table=pe.pe._headers(raw);last=pe.sections(raw)[-1]
    if (last.name!='.rtfp' or last.flags!=0x60000020 or last.size!=45056
            or last.raw_size!=45056 or last.raw+last.raw_size!=len(raw)
            or struct.unpack_from('<I',raw,opt+56)[0]!=ADDRESS-pe.BASE):
        raise ValueError('Exact final entry Load RX allocation required')
    out+=machine+bytes(4096-len(machine));header=table+(len(pe.sections(raw))-1)*40
    for field in (8,16):struct.pack_into('<I',out,header+field,last.size+4096)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+4096)
    struct.pack_into('<I',out,opt+56,ADDRESS-pe.BASE+4096)
    return bytes(out),dict(parent_sha256=SOURCE_SHA,executable_sha256=pe.sha(out),hooks=hooks,
        address=ADDRESS,data=DATA,state_bytes=128,bytes=len(machine),symbols=symbols,
        helper_sha256=pe.sha(machine),limits='Original Host confirmation only; automatic guest reconnect/Ready/Start remain pending.'),asm


def snapshot(memory):
    names=('state','load_sequence','modal','configuration','client','armed','confirm_calls','canceled')
    return dict(zip(names,struct.unpack('<8I',memory.read(DATA,32))))
