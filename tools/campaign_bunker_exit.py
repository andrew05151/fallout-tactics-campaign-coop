"""Use both current native parties for the qualified co-op Bunker exit.

Keep the original All Alive at Exit Grid implementation for each nonempty
owner, including its living/vehicle/exit-grid checks. Empty individual parties
do not strand survivors; an entirely dead shared party never passes. Original
story predicates, End Mission action and ordinary SP/MP conditions are intact.
"""
import struct
from tools import campaign_unified_sources as pe
from tools import campaign_runtime_bunker as runtime
from tools import campaign_runtime_roster as roster
from tools.campaign_freeport_debrief_patch import assemble

SOURCE_SHA='07a0aaaabf63c678f5d6d31535e8242dac30369021926d5501355515cd9f98e9'
ADDRESS=0x1591000
CONDITION=0x6949b0
DISPLACED=bytes.fromhex('64a100000000')
# Exact accepted current-ID Bunker context entry; transform checks its prefix.
CONTEXT=runtime.PAGES['context']+0x27


def code(*, export_placement=False):
    h=roster.code()[1]
    # Only the landscape caller needs the interior entry point. Older
    # compositions compare the complete symbol table in their manifests.
    placement_symbol='party_placement:\n' if export_placement else ''
    text=f'''.intel_syntax noprefix
.section .text,"ax"
.global condition,evaluate,native_predicate
condition:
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
 mov [ebp+28],eax
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 ret
ordinary:
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
native_predicate:
 .byte {','.join(map(str,DISPLACED))}
 jmp {CONDITION+len(DISPLACED):#x}

evaluate:
 # Caller ECX is the original condition object; its selector starts at+4.
 mov eax,[esp+4]
 mov esi,[eax+24]
 add esi,4
 mov eax,esi
 mov edx,2
 call {h['readable']:#x}
 test eax,eax
 jz untouched
 cmp byte ptr [esi],1
 jne untouched
 cmp byte ptr [esi+1],1
 je selected
 cmp byte ptr [esi+1],38
 jne untouched
selected:
 call {CONTEXT:#x}
 test eax,eax
 jz untouched
# Requires the caller's current World, both rosters and session qualification.
{placement_symbol} mov ebp,[0x8bc564]
 cmp byte ptr [ebp+0x1f4],0
 je no_without_frame
 sub esp,12
 mov dword ptr [esp],0
 mov dword ptr [esp+4],0
 mov dword ptr [esp+8],0
 mov ebx,1
owner:
 imul esi,ebx,349
 add esi,[ebp+0x733]
 mov edi,[esi+0x4b]
 mov edi,[edi]
node:
 cmp edi,[esi+0x4b]
 je owner_ready
 mov eax,[edi+8]
 call {h['resolve']:#x}
 test eax,eax
 jz no
 # +480 has a native selected-identity special case before its HP check.
 # A dead selected Actor must not count as a surviving shared soldier.
 cmp dword ptr [eax+0x281],0
 jle next_node
 mov ecx,eax
 mov eax,[eax]
 # Native +dc only identifies Actor class; +480 is its living predicate.
 call dword ptr [eax+0x480]
 test al,al
 jz next_node
 inc dword ptr [esp]
next_node:
 mov edi,[edi]
 jmp node
owner_ready:
 cmp dword ptr [esi+0x4f],0
 je next_owner
 # Stack-local native selector object: literal Player1 or Player38.
 mov byte ptr [esp+8],1
 mov [esp+9],bl
 lea ecx,[esp+4]
 call native_predicate
 test al,al
 jz no
next_owner:
 cmp ebx,1
 jne complete
 mov ebx,38
 jmp owner
complete:
 cmp dword ptr [esp],0
 je no
 mov eax,1
 add esp,12
 ret
no:
 add esp,12
no_without_frame:
 xor eax,eax
 ret
untouched:
 mov eax,2
 ret
'''
    machine,symbols=assemble(text,ADDRESS,'condition')
    if len(machine)>4096:raise ValueError('Bounded Bunker exit RX helper required')
    return machine,symbols,text


def transform(raw):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact accepted Bunker resume image required')
    at=runtime._position(raw,CONDITION)
    if raw[at:at+len(DISPLACED)]!=DISPLACED:
        raise ValueError('Original native exit condition entry required')
    context=runtime._position(raw,CONTEXT)
    if raw[context:context+5]!=bytes.fromhex('a164c58b00'):
        raise ValueError('Exact preceding current-ID Bunker context required')
    h,opt,table=pe.pe._headers(raw);count=struct.unpack_from('<H',raw,h+6)[0]
    header=table+count*40
    if (header+40>struct.unpack_from('<I',raw,opt+60)[0]
            or raw[header:header+40]!=bytes(40) or len(raw)%4096
            or struct.unpack_from('<I',raw,opt+56)[0]>ADDRESS-pe.BASE):
        raise ValueError('Unused bounded Bunker exit RX header required')
    machine,symbols,_=code();out=bytearray(raw)
    out[at:at+len(DISPLACED)]=b'\xe9'+struct.pack('<i',symbols['condition']-CONDITION-5)+b'\x90'
    start=len(out);out+=machine+bytes(4096-len(machine))
    struct.pack_into('<8sIIIIIIHHI',out,header,b'.bexit',len(machine),ADDRESS-pe.BASE,
                     4096,start,0,0,0,0,0x60000020)
    struct.pack_into('<H',out,h+6,count+1)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+4096)
    struct.pack_into('<I',out,opt+56,ADDRESS-pe.BASE+4096)
    return bytes(out),dict(parent_sha256=SOURCE_SHA,executable_sha256=pe.sha(out),
        address=ADDRESS,bytes=len(machine),symbols=symbols,helper_sha256=pe.sha(machine),
        hooks=[dict(address=CONDITION,bytes=len(DISPLACED),label='bunker_shared_exit',
                    previous_bytes=DISPLACED.hex(),router=symbols['condition'])],
        limits='Qualified Bunker shared physical exit only. Native map lifecycle, guest map '
               'updates, next mission, Windows and release acceptance remain pending.')
