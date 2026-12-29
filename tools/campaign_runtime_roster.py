"""Read current native shared-squad identities without fixture IDs or display names.

Read-only emitter for the Goal4 gameplay composition. Validate both circular
native player rosters, registry generations and Actor ownership on every call.
No cached identity survives a native Load, no new ownership/state database.
Not installed until composed gameplay hooks and native regressions qualify.
"""
from functools import lru_cache
from tools.campaign_freeport_debrief_patch import assemble

ADDRESS=0x1554000
MAX_ACTORS=6
MAX_SLOTS=8192


def assembly():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global validate,resolve,resolve_any,resolve_npc
# validate(EBP=World) -> EAX boolean. resolve(EAX=fullID, EBP=World)
# -> EAX current party Actor pointer or0. Every other GPR/flag is preserved.
# All scratch is stack-local, including six duplicate-detection fullIDs.
validate:
 pushfd
 pushad
 sub esp,64
 mov dword ptr [esp],0
 mov dword ptr [esp+56],0
 jmp begin
resolve:
 pushfd
 pushad
 sub esp,64
 mov [esp],eax
 mov dword ptr [esp+56],1
begin:
 mov dword ptr [esp+4],0
 mov dword ptr [esp+8],0
 cmp ebp,[0x8bc564]
 jne invalid
 mov eax,ebp
 mov edx,0x800
 call readable
 test eax,eax
 jz invalid
 cmp byte ptr [ebp+0x7c9],1
 jne invalid
 mov eax,[ebp+0x743]
 mov edx,[ebp+0x747]
 sub edx,eax
 jc invalid
 cmp edx,8
 jb invalid
 cmp edx,{MAX_SLOTS}*8
 ja invalid
 test edx,7
 jnz invalid
 call readable
 test eax,eax
 jz invalid
 mov eax,[ebp+0x733]
 mov edx,[ebp+0x737]
 sub edx,eax
 jc invalid
 cmp edx,39*349
 jne invalid
 call readable
 test eax,eax
 jz invalid
 mov ebx,1
player:
 imul esi,ebx,349
 add esi,[ebp+0x733]
 cmp dword ptr [esi],0x80942c
 jne invalid
 cmp dword ptr [esi+0x159],2
 jne invalid
 cmp byte ptr [esi+4],1
 jne invalid
 cmp [esi+0x3b],ebx
 jne invalid
 mov eax,1
 cmp ebx,1
 je team
 mov eax,8
team:
 cmp word ptr [esi+0x39],ax
 jne invalid
 mov ecx,[esi+0x4f]
 cmp ecx,{MAX_ACTORS}
 ja invalid
 mov eax,[esp+4]
 add eax,ecx
 cmp eax,{MAX_ACTORS}
 ja invalid
 mov [esp+16],ecx
 mov eax,[esi+0x4b]
 mov edx,12
 call readable
 test eax,eax
 jz invalid
 mov edi,[esi+0x4b]
 mov [esp+12],edi
 mov [esp+20],edi
 mov edi,[edi]
 mov dword ptr [esp+24],0
node:
 mov eax,[esp+24]
 cmp eax,[esp+16]
 jae tail
 cmp edi,[esp+12]
 je invalid
 mov eax,edi
 mov edx,12
 call readable
 test eax,eax
 jz invalid
 mov eax,[esp+20]
 cmp [edi+4],eax
 jne invalid
 mov ecx,[edi+8]
 test ecx,ecx
 jz invalid
 mov edx,[ebp+0x747]
 sub edx,[ebp+0x743]
 shr edx,3
 mov eax,ecx
 shr eax,16
 cmp eax,edx
 jae invalid
 mov edx,eax
 mov eax,[ebp+0x743]
 lea eax,[eax+edx*8]
 lea edx,[eax+8]
 cmp edx,[ebp+0x747]
 ja invalid
 cmp word ptr [eax+6],cx
 jne invalid
 mov eax,[eax]
 mov edx,0x285
 call readable
 test eax,eax
 jz invalid
 mov eax,[ebp+0x743]
 mov edx,ecx
 shr edx,16
 mov eax,[eax+edx*8]
 cmp dword ptr [eax],0x80c1d0
 jne invalid
 cmp [eax+0x146],ecx
 jne invalid
 cmp [eax+0x163],ebx
 jne invalid
 # Detect duplicate nodes/identities even within one owner's list.
 xor edx,edx
unique:
 cmp edx,[esp+4]
 jae unique_id
 cmp [esp+32+edx*4],ecx
 je invalid
 inc edx
 jmp unique
unique_id:
 mov [esp+32+edx*4],ecx
 inc dword ptr [esp+4]
 cmp ecx,[esp]
 jne next_node
 mov [esp+8],eax
next_node:
 mov [esp+20],edi
 mov edi,[edi]
 inc dword ptr [esp+24]
 jmp node
tail:
 cmp edi,[esp+12]
 jne invalid
 mov eax,[esp+20]
 cmp [edi+4],eax
 jne invalid
 cmp ebx,1
 jne complete
 mov ebx,38
 jmp player
complete:
 cmp dword ptr [esp+4],0
 je invalid
 mov eax,1
 cmp dword ptr [esp+56],0
 je result
 mov eax,[esp+8]
 jmp result
invalid:
 xor eax,eax
result:
 mov [esp+92],eax
 add esp,64
 popad
 popfd
 ret
# Resolve a borrowed native callback fullID without assuming a party member or
# any saved NPC slot. Every read is bounded; no identity is retained across calls.
resolve_any:
 pushfd
 pushad
 mov esi,eax
 cmp ebp,[0x8bc564]
 jne any_bad
 mov eax,ebp
 mov edx,0x800
 call readable
 test eax,eax
 jz any_bad
 test esi,esi
 jz any_bad
 mov ebx,[ebp+0x743]
 mov edx,[ebp+0x747]
 sub edx,ebx
 jc any_bad
 cmp edx,8
 jb any_bad
 cmp edx,{MAX_SLOTS}*8
 ja any_bad
 test edx,7
 jnz any_bad
 mov eax,ebx
 call readable
 test eax,eax
 jz any_bad
 shr edx,3
 mov eax,esi
 shr eax,16
 cmp eax,edx
 jae any_bad
 lea edi,[ebx+eax*8]
 cmp word ptr [edi+6],si
 jne any_bad
 mov eax,[edi]
 mov edx,0x1100
 call readable
 test eax,eax
 jz any_bad
 mov eax,[edi]
 cmp dword ptr [eax],0x80c1d0
 jne any_bad
 cmp [eax+0x146],esi
 jne any_bad
 jmp any_result
any_bad:
 xor eax,eax
any_result:
 mov [esp+28],eax
 popad
 popfd
 ret
resolve_npc:
 pushfd
 pushad
 call resolve_any
 test eax,eax
 jz npc_bad
 mov esi,eax
 mov ebx,[eax+0x163]
 cmp ebx,39
 jae npc_bad
 cmp ebx,1
 je npc_bad
 cmp ebx,38
 je npc_bad
 mov eax,[ebp+0x733]
 mov edx,[ebp+0x737]
 sub edx,eax
 jc npc_bad
 cmp edx,39*349
 jne npc_bad
 call readable
 test eax,eax
 jz npc_bad
 imul edi,ebx,349
 add edi,[ebp+0x733]
 cmp dword ptr [edi],0x80942c
 jne npc_bad
 cmp dword ptr [edi+0x159],1
 jne npc_bad
 cmp [edi+0x3b],ebx
 jne npc_bad
 mov eax,esi
 jmp npc_result
npc_bad:
 xor eax,eax
npc_result:
 mov [esp+28],eax
 popad
 popfd
 ret
readable:
 push ecx
 push edx
 cmp eax,0x10000
 jb unreadable
 mov ecx,eax
 add ecx,edx
 jc unreadable
 push edx
 push eax
 call dword ptr [0x7fc13c]
 test eax,eax
 sete al
 movzx eax,al
 pop edx
 pop ecx
 ret
unreadable:
 xor eax,eax
 pop edx
 pop ecx
 ret
'''


@lru_cache(maxsize=2)
def code(address=ADDRESS):
    machine,symbols=assemble(assembly(),address,'validate')
    if len(machine)>4096:raise ValueError('Runtime roster helper exceeds one RX page')
    return machine,symbols
