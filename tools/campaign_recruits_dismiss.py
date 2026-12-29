"""Normal stock dismissal backend for the existing authenticated agreement.

No independent request/transport authority. The normal lease dispatches owner
word0 here; assignments1/38 retain their accepted backend. The complete original
4d6980 frame runs with an exact scoped real-owner resolver and native index
lookup mapping. Nonpositive-HP casualties use the original `dead` campaign status
instead of `add`; original serialization, pool insertion and retirement stay native.
Surviving cache records use the separate exact minus-one transaction.
"""
from tools import campaign_recruits_hire_probe as hire
from tools import campaign_recruits_cache_remove as compact
from tools.campaign_freeport_debrief_patch import assemble
from tools.campaign_runtime_freeport import fx_wrapper

ADDRESS,DATA=0x15f8000,hire.DATA


def source(w,h):
    c=hire.view.cache.code()[1]
    v=hire.layout()['view']
    k=compact.code()[1]
    fields=tuple(x for x in hire.action.FIELDS if x not in (0x163,0x9a,0x9e,0xa2))
    text=f'''.intel_syntax noprefix
.section .text,"ax"
.global prepare,apply,cancel,player,index,status
.equ N,{DATA:#x}
.equ W,{0xd13000+768:#x}
.equ A,{hire.action.DATA:#x}
.equ V,{hire.view.DATA:#x}
.equ C,{compact.DATA:#x}

prepare_body:
 mov esi,ecx
 call {w['arm_action']:#x}
 test eax,eax
 jz refused
 mov eax,[esi+28]
 mov ecx,[esi+24]
 cmp ecx,[0x8bc564]
 jne refused
 cmp dword ptr [N],0
 jne refused
 mov [N+4],ecx
 mov [N+8],eax
 mov dword ptr [A+12],0
 call current_target
 test eax,eax
 jz refused
 mov ecx,[N+4]
 mov eax,[N+8]
 call {k['prepare']:#x}
 test eax,eax
 jz refused
 call {k['cancel']:#x}
 test eax,eax
 jz refused
 mov eax,[V+12]
 mov [A+28],eax
 dec eax
 mov [N+68],eax
 call survivor_bytes
 mov [N+40],eax
 mov esi,[N+12]
 call character
 mov [N+36],eax
 call {w['fingerprint']:#x}
 test eax,eax
 jz refused
 mov eax,[W+72]
 mov [N+44],eax
 mov [A+32],eax
 mov eax,[N+4]
 mov [A+4],eax
 mov eax,[N+8]
 mov [A+8],eax
 mov eax,[N+4]
 mov eax,[eax+0x2eb]
 mov [A+16],eax
 mov dword ptr [A],1
 mov dword ptr [N],1
 mov eax,1
 ret

apply_body:
 cmp dword ptr [N],1
 jne refused
 cmp dword ptr [A],1
 jne refused
 call {w['action_scope']:#x}
 test eax,eax
 jz refused
 mov eax,[N+4]
 mov eax,[eax+0x2eb]
 cmp eax,[A+16]
 jne refused
 call current_target
 test eax,eax
 jz refused
 call survivor_bytes
 cmp eax,[N+40]
 jne refused
 mov esi,[N+12]
 call character
 cmp eax,[N+36]
 jne refused
 call {w['fingerprint']:#x}
 test eax,eax
 jz refused
 mov eax,[W+72]
 cmp eax,[N+44]
 jne refused
 mov ecx,[N+4]
 mov eax,[N+8]
 call {k['prepare']:#x}
 test eax,eax
 jz refused
 mov dword ptr [N],2
 mov dword ptr [A],2
 mov dword ptr [W+40],3
 mov ecx,[V+8]
 push dword ptr [N+28]
 call native_dismiss
 mov dword ptr [W+40],0
 call survivor_bytes
 cmp eax,[N+40]
 jne poison
 mov esi,[N+12]
 cmp byte ptr [esi+0x141],0
 jne poison
 mov eax,[N+8]
 cmp eax,[esi+0x146]
 jne poison
 call character
 cmp eax,[N+36]
 jne poison
 mov ecx,[N+4]
 call {k['commit']:#x}
 test eax,eax
 jz poison
 call survivor_bytes
 cmp eax,[N+40]
 jne poison
 call {v['prepare_view']:#x}
 test eax,eax
 jz poison
 mov eax,[A+28]
 dec eax
 cmp eax,[V+12]
 jne poison
 mov [A+28],eax
 mov ecx,[V+8]
 call 0x4d51d0
 call survivor_bytes
 cmp eax,[N+40]
 jne poison
 xor edi,edi
removed_from_union:
 cmp edi,[V+12]
 jae dismissed_pool
 mov eax,[V+128+edi*4]
 cmp eax,[N+8]
 je poison
 inc edi
 jmp removed_from_union
dismissed_pool:
 mov esi,[V+8]
 mov edi,[esi+0x102]
 mov ebp,[esi+0x106]
 sub ebp,edi
 cmp ebp,128*4
 ja poison
 test ebp,3
 jnz poison
 add ebp,edi
 xor ecx,ecx
find_dismissed:
 cmp edi,ebp
 jae dismissed_found
 mov eax,[edi]
 cmp eax,[N+12]
 jne dismissed_next
 inc ecx
dismissed_next:
 add edi,4
 jmp find_dismissed
dismissed_found:
 cmp ecx,1
 jne poison
 call {w['fingerprint']:#x}
 test eax,eax
 jz poison
 mov eax,[W+72]
 mov [A+32],eax
 mov dword ptr [A],3
 mov dword ptr [N],0
 mov eax,1
 ret

cancel_body:
 cmp dword ptr [N],2
 je poison
 cmp dword ptr [N],1
 jne no
 mov dword ptr [N],0
 mov dword ptr [A],0
 mov eax,1
 ret

current_target:
 call {w['action_scope']:#x}
 test eax,eax
 jz no
 cmp dword ptr [V+12],2
 jb no
 xor edi,edi
target_slot:
 cmp edi,[V+12]
 jae no
 mov eax,[V+128+edi*4]
 cmp eax,[N+8]
 je target_slot_found
 inc edi
 jmp target_slot
target_slot_found:
 test edi,edi
 jz no
 mov [N+28],edi
 mov esi,[V+160+edi*4]
 mov eax,esi
 mov edx,0x1100
 call {c['readable']:#x}
 test eax,eax
 jz no
 cmp dword ptr [esi],0x80c1d0
 jne no
 mov eax,[N+8]
 cmp [esi+0x146],eax
 jne no
 mov [N+12],esi
 # Vehicles remain the established deferred scope, never silently ejected.
 cmp word ptr [esi+0x195],0
 jne no
 mov eax,[esi+0x163]
 cmp eax,1
 je target_owner
 cmp eax,38
 jne no
target_owner:
 mov [N+20],eax
 imul edx,eax,349
 mov eax,[N+4]
 add edx,[eax+0x733]
 mov [N+16],edx
 mov eax,edx
 mov edx,349
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov edx,[N+16]
 cmp dword ptr [edx+0x4f],6
 ja no
 mov ebp,[edx+0x4b]
 mov eax,ebp
 mov edx,12
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov esi,[ebp]
 xor edi,edi
target_owner_slot:
 cmp esi,ebp
 je no
 mov eax,esi
 mov edx,12
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov eax,[esi+8]
 cmp eax,[N+8]
 je target_owner_found
 inc edi
 cmp edi,6
 jae no
 mov esi,[esi]
 jmp target_owner_slot
target_owner_found:
 mov [N+24],edi
 mov eax,1
 ret

player:
 pushfd
 cmp dword ptr [W+40],3
 jne player_original
 cmp dword ptr [N],2
 jne player_original
 cmp dword ptr [esp+4],0x4d69ab
 jne player_original
 mov eax,[N+16]
 popfd
 ret
player_original:
 popfd
 jmp 0x65af20
index:
 pushfd
 cmp dword ptr [W+40],3
 jne index_original
 cmp dword ptr [N],2
 jne index_original
 cmp dword ptr [esp+4],0x4d69d0
 jne index_original
 mov eax,[N+24]
 mov [esp+12],eax
index_original:
 popfd
 jmp 0x4df6e0

# Exact native dismissal String-constructor argument seam at4d6c42. The original
# constructor/serializer/destructor still own the String and Actor snapshot.
# The agreed target stays owner38 when dead: no ChangePlayer, HP or item writes.
# Ordinary and living paths retain the native `add` literal and flags/registers.
status:
 pushfd
 cmp dword ptr [W+40],3
 jne status_add
 cmp dword ptr [N],2
 jne status_add
 push eax
 mov eax,[N+12]
 cmp dword ptr [eax+0x281],0
 pop eax
 jg status_add
 popfd
 push 0x8ae6e4
 jmp 0x4d6c47
status_add:
 popfd
 push 0x89dea8
 jmp 0x4d6c47

character:
 pushad
 mov ebx,2166136261
 xor ecx,ecx
character_word:
 mov edx,[fields+ecx*4]
 mov eax,[esi+edx]
 call word_hash
 inc ecx
 cmp ecx,{len(fields)}
 jb character_word
 lea edx,[esi+0x2a2]
 mov ecx,4*0x339
character_attribute:
 movzx eax,byte ptr [edx]
 call word_hash
 inc edx
 loop character_attribute
 mov [esp+28],ebx
 popad
 ret

survivor_bytes:
 mov ebx,2166136261
 xor edi,edi
 xor ebp,ebp
survivor_actor:
 xor ecx,ecx
 xor esi,esi
 mov edx,0xffffffff
survivor_select:
 cmp ecx,[V+12]
 jae survivor_selected
 mov eax,[V+128+ecx*4]
 cmp eax,[N+8]
 je survivor_scan_next
 cmp eax,ebp
 jbe survivor_scan_next
 cmp eax,edx
 jae survivor_scan_next
 mov edx,eax
 mov esi,[V+160+ecx*4]
survivor_scan_next:
 inc ecx
 jmp survivor_select
survivor_selected:
 test esi,esi
 jz survivors_done
 mov ebp,edx
 xor ecx,ecx
survivor_byte:
 cmp ecx,0x41
 jb survivor_include
 cmp ecx,0x45
 jb survivor_skip
 cmp ecx,0x72
 jb survivor_include
 cmp ecx,0x76
 jb survivor_skip
 cmp ecx,0xff9
 jb survivor_include
 cmp ecx,0xffd
 jb survivor_skip
survivor_include:
 movzx eax,byte ptr [esi+ecx]
 call word_hash
survivor_skip:
 inc ecx
 cmp ecx,0x1100
 jb survivor_byte
survivor_next:
 inc edi
 cmp edi,6
 ja poison
 jmp survivor_actor
survivors_done:
 cmp edi,[N+68]
 jne poison
 mov eax,ebx
 ret
word_hash:
 xor ebx,eax
 imul ebx,ebx,16777619
 ret
native_dismiss:
 push -1
 push 0x7cec14
 jmp 0x4d6987
refused:
 mov dword ptr [A],13
no:
 xor eax,eax
 ret
poison:
 mov dword ptr [N],14
 mov dword ptr [A],14
 mov dword ptr [W],14
park:
 push 1000
 call dword ptr [0x7fc19c]
 jmp park
fields:.long {','.join(hex(x)for x in fields)}
'''
    for name in ('prepare','apply','cancel'):
        text+=fx_wrapper(name,name+'_body')
    return text


def code(w,h):
    machine,labels=assemble(source(w,h),ADDRESS,'prepare')
    if len(machine)>8192:raise ValueError('Bounded stock-dismiss backend required')
    return machine,labels
