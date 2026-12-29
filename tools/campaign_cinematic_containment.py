"""Explicit temporary containment of unsafe co-op Play Bink actions.

Native59 proves simulation/host production continue during the original opening
movie. This diagnostic completes only the qualified action without queuing its
real-time callback. It does NOT implement movies, mark them seen, or authorize
campaign publication. Original SP, unrelated MP and movie-replay UI stay native.
"""
from functools import lru_cache
import struct
from tools import campaign_alt_refresh as parent
from tools.campaign_freeport_debrief_patch import assemble

pe=parent.pe
SOURCE_SHA='a506ad961c532ef025af575a215f912c4b2b7924b9940d8024f3fb92b1f03d75'
ADDRESS,DATA,HOOK=0x15e8000,parent.alt.DATA+128,0x688d20
ORIGINAL=bytes.fromhex('6aff6805d07e00')
FINISHED=0x8abd9e


@lru_cache(maxsize=1)
def code():
    readable=parent.parent.cache.code()[1]['readable']
    source=f'''.intel_syntax noprefix
.section .text,"ax"
.global execute,scope,native_execute
.equ D,{DATA:#x}
execute:
 pushfd
 pushad
 inc dword ptr [D]
 mov esi,ecx
 mov [D+32],esi
 call scope
 test eax,eax
 jz original
 inc dword ptr [D+4]
 mov [D+32],esi
 mov eax,[0x8bc564]
 mov [D+8],eax
 mov edx,[eax+0x2eb]
 mov [D+20],edx
 movzx edx,byte ptr [eax+0x5d2]
 mov [D+40],edx
 mov eax,[0x8bc384]
 mov [D+12],eax
 mov eax,[eax+0xfe]
 mov [D+28],eax
 movzx eax,byte ptr [eax+0x10b]
 mov [D+24],eax
 mov eax,[0xd02000]
 mov [D+16],eax
 movzx eax,byte ptr [{FINISHED:#x}]
 mov [D+36],eax
 mov byte ptr [{FINISHED:#x}],1
 popad
 popfd
 ret
original:
 popad
 popfd
native_execute:
 .byte '''+','.join(str(x)for x in ORIGINAL)+f'''
 jmp {HOOK+len(ORIGINAL):#x}

# Legacy fresh M1 has no later dynamic S3 admission cache (Native59). Bind the
# original current World/Game/Client and its actual two-human39-controller header.
# No actor names, ordinals, later cached snapshots or peer-supplied text qualify.
scope_body:
 mov dword ptr [D+44],1
 cmp dword ptr [0x948000],1
 jne no
 mov dword ptr [D+44],2
 cmp dword ptr [0xd02000],3
 ja no
 mov dword ptr [D+44],3
 mov eax,esi
 mov edx,0x10
 call {readable:#x}
 test eax,eax
 jz no
 mov dword ptr [D+44],4
 mov eax,[esi]
 mov [D+48],eax
 cmp dword ptr [esi],0x82ba98
 jne no
 mov dword ptr [D+44],5
 mov ebp,[0x8bc564]
 mov eax,ebp
 mov edx,0x800
 call {readable:#x}
 test eax,eax
 jz no
 mov [D+8],ebp
 movzx eax,byte ptr [ebp+0x7c9]
 mov [D+52],eax
 movzx eax,byte ptr [ebp+0x60]
 mov [D+56],eax
 mov eax,[ebp+0x2eb]
 mov [D+20],eax
 movzx eax,byte ptr [ebp+0x5d2]
 mov [D+40],eax
 mov dword ptr [D+44],6
 cmp byte ptr [ebp+0x7c9],1
 jne no
 mov dword ptr [D+44],7
 cmp byte ptr [ebp+0x60],1
 jne no
 mov dword ptr [D+44],8
 mov ebx,[0x8bc384]
 mov eax,ebx
 mov edx,0x160
 call {readable:#x}
 test eax,eax
 jz no
 mov [D+12],ebx
 mov dword ptr [D+44],9
 cmp dword ptr [ebx],0x801ac8
 jne no
 mov dword ptr [D+44],10
 mov edi,[ebx+0xfe]
 mov eax,edi
 mov edx,0x250
 call {readable:#x}
 test eax,eax
 jz no
 mov [D+28],edi
 mov dword ptr [D+44],11
 cmp dword ptr [edi],0x824ec0
 jne no
 mov dword ptr [D+44],12
 movzx eax,byte ptr [edi+0x10b]
 mov [D+24],eax
 cmp eax,1
 je owner_ok
 cmp eax,38
 jne no
owner_ok:
 mov dword ptr [D+44],13
 mov esi,[ebp+0x733]
 mov edx,[ebp+0x737]
 sub edx,esi
 mov [D+60],edx
 cmp edx,39*349
 jne no
 mov dword ptr [D+44],14
 mov eax,esi
 call {readable:#x}
 test eax,eax
 jz no
 movzx eax,byte ptr [esi+349+4]
 mov [D+64],eax
 movzx eax,byte ptr [esi+349+8]
 mov [D+68],eax
 movzx eax,byte ptr [esi+349+0x12c]
 mov [D+72],eax
 movzx eax,byte ptr [esi+38*349+4]
 mov [D+76],eax
 movzx eax,byte ptr [esi+38*349+8]
 mov [D+80],eax
 movzx eax,byte ptr [esi+38*349+0x12c]
 mov [D+84],eax
 mov eax,[esi+349+0x31]
 mov [D+88],eax
 mov eax,[esi+38*349+0x31]
 mov [D+92],eax
 mov eax,[edi+0x130]
 mov [D+96],eax
 # Native63: original M1 before_first_tick runs after World ready but before
 # controller activation/DP-ID binding. Only this exact all-zero initial header
 # may use the current Client's two connected native member records instead.
 cmp dword ptr [0xd02000],0
 jne active_players
 cmp dword ptr [ebp+0x2eb],0
 jne active_players
 cmp byte ptr [ebp+0x5d2],0
 jne active_players
 mov eax,[D+64]
 or eax,[D+68]
 or eax,[D+72]
 or eax,[D+76]
 or eax,[D+80]
 or eax,[D+84]
 or eax,[D+88]
 or eax,[D+92]
 jnz active_players
 mov dword ptr [D+44],23
 cmp dword ptr [esi+349],0x80942c
 jne no
 cmp dword ptr [esi+38*349],0x80942c
 jne no
 cmp dword ptr [esi+349+0x159],2
 jne no
 cmp dword ptr [esi+38*349+0x159],2
 jne no
 call initial_members
 test eax,eax
 jz no
 mov ebp,[edi+0x130]
 cmp byte ptr [edi+0x10b],1
 je host
 cmp dword ptr [edi+0x248],0
 jne no
 jmp yes
active_players:
 mov ecx,1
player:
 mov dword ptr [D+44],15
 imul eax,ecx,349
 lea edx,[esi+eax]
 cmp dword ptr [edx],0x80942c
 jne no
 cmp dword ptr [edx+0x159],2
 jne no
 mov dword ptr [D+44],16
 cmp byte ptr [edx+4],1
 jne no
 cmp byte ptr [edx+8],0
 jne no
 cmp byte ptr [edx+0x12c],1
 jne no
 mov dword ptr [D+44],17
 mov eax,[edx+0x31]
 test eax,eax
 jz no
 cmp ecx,1
 jne guest
 mov ebp,eax
 mov ecx,38
 jmp player
guest:
 mov dword ptr [D+44],18
 cmp eax,ebp
 je no
 cmp byte ptr [edi+0x10b],1
 je host
 mov dword ptr [D+44],19
 cmp eax,[edi+0x130]
 jne no
 cmp dword ptr [edi+0x248],0
 jne no
 jmp yes
host:
 mov dword ptr [D+44],20
 cmp ebp,[edi+0x130]
 jne no
 mov dword ptr [D+44],21
 mov eax,[edi+0x248]
 mov edx,0xef
 call {readable:#x}
 test eax,eax
 jz no
 mov dword ptr [D+44],22
 mov eax,[edi+0x248]
 cmp dword ptr [eax],0x825260
 jne no
 mov eax,[eax+0xa1]
 cmp eax,ebp
 jne no
yes:
 mov dword ptr [D+44],0
 mov eax,1
 ret
no:
 xor eax,eax
 ret

# Exact current native two-record circular Client list; no roster names, assumed
# DP IDs, cached admission or packets qualify the pre-activation path. D+100..116
# are private observations. Slots are bounded/distinct and local ID appears once.
initial_members:
 mov dword ptr [D+44],24
 cmp dword ptr [edi+0x146],2
 jne no
 mov ebx,[edi+0x142]
 mov eax,ebx
 mov edx,8
 call {readable:#x}
 test eax,eax
 jz no
 mov ebp,ebx
 mov esi,[ebx]
 mov ecx,2
 mov dword ptr [D+100],0
 mov dword ptr [D+104],0
 mov dword ptr [D+108],0
initial_member:
 cmp esi,ebx
 je no
 mov eax,esi
 mov edx,0x40
 call {readable:#x}
 test eax,eax
 jz no
 cmp [esi+4],ebp
 jne no
 cmp byte ptr [esi+8],1
 jne no
 cmp byte ptr [esi+0xf],1
 jne no
 mov eax,[esi+0x35]
 test eax,eax
 jz no
 mov edx,[esi+0x39]
 cmp edx,16
 jae no
 bts dword ptr [D+100],edx
 jc no
 cmp eax,[edi+0x130]
 jne other_member
 inc dword ptr [D+108]
 jmp initial_next
other_member:
 cmp dword ptr [D+104],0
 jne no
 mov [D+104],eax
initial_next:
 mov ebp,esi
 mov esi,[esi]
 loop initial_member
 cmp esi,ebx
 jne no
 cmp [ebx+4],ebp
 jne no
 cmp dword ptr [D+108],1
 jne no
 cmp dword ptr [D+104],0
 je no
 mov eax,1
 ret
'''+parent.parent.runtime.fx_wrapper('scope','scope_body')
    machine,h=assemble(source,ADDRESS,'execute')
    if len(machine)>4096:raise ValueError('One bounded cinematic containment helper required')
    return machine,h


def transform(raw):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact native-qualified combined Alt image required')
    sections=pe.sections(raw);last=sections[-1];_,opt,table=pe.pe._headers(raw)
    if (last.name!='.rtfp' or last.flags!=0x60000020 or last.size!=last.raw_size
            or last.address+last.size!=ADDRESS or last.raw+last.raw_size!=len(raw)
            or struct.unpack_from('<I',raw,opt+56)[0]!=ADDRESS-pe.BASE):
        raise ValueError('Exact existing RX tail required')
    if raw[HOOK-pe.BASE:HOOK-pe.BASE+7]!=ORIGINAL:
        raise ValueError('Original complete Play Bink execute prologue required')
    if (raw[0x6890d0-pe.BASE:0x6890d6-pe.BASE]!=bytes.fromhex('a09ebd8a00c3')
            or struct.unpack_from('<I',raw,0x82ba98+0x3c-pe.BASE)[0]!=HOOK
            or raw[0x6890b0-pe.BASE]!=0xc3):
        raise ValueError('Original zero-argument execute and completion ABI required')
    state=next(s for s in sections if s.address==parent.alt.DATA)
    if state.flags!=0xc0000040 or state.raw_size!=4096 or raw[state.raw:state.raw+4096]!=bytes(4096):
        raise ValueError('Existing initially zero local visual data page required')
    machine,h=code();out=bytearray(raw);out+=machine+bytes(4096-len(machine))
    head=table+(len(sections)-1)*40
    for field in (8,16):struct.pack_into('<I',out,head+field,last.size+4096)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+4096)
    struct.pack_into('<I',out,opt+56,ADDRESS-pe.BASE+4096)
    out[HOOK-pe.BASE:HOOK-pe.BASE+7]=b'\xe9'+struct.pack('<i',h['execute']-HOOK-5)+b'\x90\x90'
    hook=dict(address=HOOK,bytes=7,previous_bytes=ORIGINAL.hex(),router=h['execute'],label='diagnostic_cinematic_containment')
    return bytes(out),dict(parent_sha256=pe.sha(raw),executable_sha256=pe.sha(out),
        helper=ADDRESS,data=DATA,native_execute=h['native_execute'],
        limits='TEMPORARY DIAGNOSTIC ONLY: qualified co-op Play Bink completes without movie or '
        'seen-list update. Not synchronized playback or campaign/release acceptance. Existing '
        'publisher restrictions retained; no producer identity added.'),[hook]
