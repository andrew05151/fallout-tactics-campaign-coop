"""Uninstalled original-Recruits ownership transaction backend.

No hooks, UI or network authority are installed here. A future caller must
establish host authority, peer agreement and a qualified noncombat seam.
Idle/order/FX refusals are necessary components, NOT a complete combat guard.

prepare(ECX=World,EAX=fullID,EDX=Player1/38) snapshots canonical listed state;
temporary cache copies are cancelled before any network wait.
apply(ECX=same World) revalidates that snapshot/tick, freshly prepares caches,
executes whole native ChangePlayer and publishes the preserved cache banks.
cancel() is pre-mutation only. Flags/registers are preserved except boolean EAX.
Post-mutation failure parks; caller must block closure/simulation while busy or
poisoned. Original allocation/SEH failures are not recoverable boolean results.
"""
from functools import lru_cache
from tools import campaign_assignment_cache as cache
from tools import campaign_recruits_view as view
from tools.campaign_freeport_debrief_patch import assemble

ADDRESS, DATA = 0xd15000, 0xd16000
SELECTOR_CALL = 0x685858
# FullID, owner, HP, XP, position, inventory/equipment, unarmed ID/tier words.
FIELDS = (0x146,0x163,0x281,0xc76,0x9a,0x9e,0xa2,0x1006,
          0x100e,0x1012,0x1016,0xf9e,0xfa2,0xfa6,0xfaa)
STRIDE = 72


@lru_cache(maxsize=4)
def code(old_selector):
    _,c=cache.code()
    asm=f'''.intel_syntax noprefix
.section .text,"ax"
.global prepare,apply,cancel,selector
.equ A,{DATA:#x}
.equ C,{cache.DATA:#x}
.equ V,{view.DATA:#x}
.equ S,0xa1fd80

scope:
 cmp dword ptr [0xd02000],1
 jne bad
 cmp dword ptr [S],3
 jne bad
 cmp dword ptr [S+164],3
 jne bad
 cmp dword ptr [V],2
 jne bad
 mov eax,[0x8bc564]
 cmp eax,[A+4]
 jne bad
 cmp eax,[S+16]
 jne bad
 cmp eax,[V+4]
 jne bad
 mov edx,0x800
 call {c['readable']:#x}
 test eax,eax
 jz bad
 mov eax,[A+4]
 cmp byte ptr [eax+0x7c9],1
 jne bad
 mov edx,[eax+0x2eb]
 cmp edx,[A+16]
 jne bad
 mov eax,[V+8]
 mov edx,0x153
 call {c['readable']:#x}
 test eax,eax
 jz bad
 mov eax,[V+8]
 cmp dword ptr [eax],0x808bc0
 jne bad
 mov eax,[0x8bc384]
 mov edx,0x160
 call {c['readable']:#x}
 test eax,eax
 jz bad
 mov eax,[0x8bc384]
 cmp dword ptr [eax+0x156],8
 jne bad
 mov edx,[V+8]
 cmp [eax+0x122],edx
 jne bad
 mov eax,[V+12]
 dec eax
 cmp eax,5
 ja bad
 mov eax,1
 ret
bad:
 xor eax,eax
 ret

prepare:
 pushfd
 pushad
 cld
 cmp dword ptr [A],1
 je busy
 cmp dword ptr [A],2
 je busy
 cmp dword ptr [A],14
 je busy
 mov [A+4],ecx
 mov [A+8],eax
 mov [A+12],edx
 inc dword ptr [A+36]
 cmp edx,1
 je destination_ok
 cmp edx,38
 jne refused
destination_ok:
 mov eax,ecx
 mov edx,0x800
 call {c['readable']:#x}
 test eax,eax
 jz refused
 mov eax,[A+4]
 mov eax,[eax+0x2eb]
 mov [A+16],eax
 call scope
 test eax,eax
 jz refused
 mov ecx,[A+4]
 call {c['prepare']:#x}
 test eax,eax
 jz refused
 call canonical
 test eax,eax
 jz cancel_refused
 call quiet_components
 test eax,eax
 jz cancel_refused
 call snapshot
 call {c['cancel']:#x}
 mov dword ptr [A],1
 jmp yes

# Cache census validates the union; compare the view as a bijection by fullID,
# independent of native roster order. These are local pointers, never wire data.
canonical:
 mov eax,[V+12]
 cmp eax,[C+12]
 jne bad
 mov [A+28],eax
 mov dword ptr [A+24],0
 xor ebx,ebx
canonical_view:
 mov eax,[V+128+ebx*4]
 xor edi,edi
view_unique:
 cmp edi,ebx
 jae find_begin
 cmp eax,[V+128+edi*4]
 je bad
 inc edi
 jmp view_unique
find_begin:
 xor edi,edi
canonical_find:
 cmp edi,[C+12]
 jae bad
 imul edx,edi,20
 cmp eax,[C+128+edx]
 je canonical_found
 inc edi
 jmp canonical_find
canonical_found:
 mov esi,[C+132+edx]
 cmp esi,[V+160+ebx*4]
 jne bad
 mov ecx,[C+140+edx]
 cmp ecx,[V+192+ebx*4]
 jne bad
 cmp byte ptr [esi+0x141],0
 jne bad
 cmp eax,[A+8]
 jne canonical_next
 cmp ecx,[A+12]
 je bad
 cmp dword ptr [esi+0x281],0
 jle bad
 mov [A+20],ecx
 mov [A+24],esi
canonical_next:
 inc ebx
 cmp ebx,[A+28]
 jb canonical_view
 cmp dword ptr [A+24],0
 je bad
 mov eax,1
 ret

# No assumption that idle excludes queued attacks. Dead members cannot issue
# orders; pending delayed hits are covered separately. Caller still owns the
# unresolved AI/other-damage/input-ordering combat boundary.
quiet_components:
 xor ebx,ebx
quiet_actor:
 mov esi,[V+160+ebx*4]
 cmp dword ptr [esi+0x281],0
 jle quiet_actor_next
 mov ecx,esi
 call 0x541ad0
 test al,al
 jz bad
 cmp dword ptr [esi+0x1066],0
 jne bad
 mov eax,[esi+0x1062]
 mov edx,8
 call {c['readable']:#x}
 test eax,eax
 jz bad
 mov eax,[esi+0x1062]
 cmp [eax],eax
 jne bad
 cmp [eax+4],eax
 jne bad
quiet_actor_next:
 inc ebx
 cmp ebx,[A+28]
 jb quiet_actor
 mov eax,[A+4]
 mov ebx,[eax+0x743]
 mov ebp,[eax+0x747]
 xor edi,edi
quiet_entity:
 cmp ebx,ebp
 jae quiet_done
 mov esi,[ebx]
 test esi,esi
 jz quiet_next
 mov eax,esi
 mov edx,4
 call {c['readable']:#x}
 test eax,eax
 jz bad
 cmp dword ptr [esi],0x80ec10
 jne quiet_next
 mov eax,esi
 mov edx,0x20c
 call {c['readable']:#x}
 test eax,eax
 jz bad
 cmp byte ptr [esi+0x141],0
 jne quiet_next
 mov eax,edi
 shl eax,16
 mov ax,[ebx+6]
 cmp [esi+0x146],eax
 jne bad
 cmp [esi+4],di
 jne bad
 mov eax,[esi+0x1a5]
 sub eax,5
 cmp eax,2
 ja bad
quiet_next:
 add ebx,8
 inc edi
 jmp quiet_entity
quiet_done:
 mov eax,1
 ret

# Canonical listed-state fingerprint excludes local pointers/cache indices.
# This is not a cryptographic commitment or a complete character-state audit.
snapshot:
 mov dword ptr [A+32],2166136261
 xor ebx,ebx
snapshot_actor:
 imul edi,ebx,{STRIDE}
 add edi,A+256
 mov esi,[V+160+ebx*4]
 mov [edi],esi
 mov eax,[esi+0xff9]
 mov [edi+4],eax
 xor ecx,ecx
snapshot_word:
 mov edx,[offsets+ecx*4]
 mov eax,[esi+edx]
 mov [edi+8+ecx*4],eax
 xor [A+32],eax
 imul eax,[A+32],16777619
 mov [A+32],eax
 inc ecx
 cmp ecx,{len(FIELDS)}
 jb snapshot_word
 inc ebx
 cmp ebx,[A+28]
 jb snapshot_actor
 ret

# EDX=0 pre-mutation, EDX=1 post-mutation: expect only selected owner to change.
unchanged:
 mov [A+64],edx
 xor ebx,ebx
compare_actor:
 imul edi,ebx,{STRIDE}
 add edi,A+256
 mov esi,[V+160+ebx*4]
 cmp esi,[edi]
 jne bad
 cmp dword ptr [A+64],0
 jne compare_words
 mov eax,[esi+0xff9]
 cmp eax,[edi+4]
 jne bad
compare_words:
 xor ecx,ecx
compare_word:
 mov edx,[offsets+ecx*4]
 mov eax,[edi+8+ecx*4]
 cmp ecx,1
 jne compare_value
 cmp dword ptr [A+64],1
 jne compare_value
 cmp esi,[A+24]
 jne compare_value
 mov eax,[A+12]
compare_value:
 cmp eax,[esi+edx]
 jne bad
 inc ecx
 cmp ecx,{len(FIELDS)}
 jb compare_word
 inc ebx
 cmp ebx,[A+28]
 jb compare_actor
 mov eax,1
 ret

apply:
 pushfd
 pushad
 cld
 cmp dword ptr [A],1
 jne busy
 cmp ecx,[A+4]
 jne refused
 call scope
 test eax,eax
 jz refused
 mov ecx,[A+4]
 call {c['prepare']:#x}
 test eax,eax
 jz refused
 # canonical() records its current census. Never let a changed view/roster
 # shorten the prepared snapshot before unchanged() has checked every actor.
 mov eax,[A+28]
 cmp eax,[V+12]
 jne cancel_refused
 cmp eax,[C+12]
 jne cancel_refused
 call canonical
 test eax,eax
 jz cancel_refused
 xor edx,edx
 call unchanged
 test eax,eax
 jz cancel_refused
 call quiet_components
 test eax,eax
 jz cancel_refused
 mov dword ptr [A],2
 mov dword ptr [A+48],1
 sub esp,32
 mov edi,esp
 mov [A+44],edi
 mov ecx,edi
 call 0x6856b0
 mov eax,[A+12]
 mov [edi+0x10],al
 mov ecx,edi
 call 0x685800
 # Constructor's owned String reference; native selector consumed its by-value
 # copy separately. No invented vtable destructor is called for this stack object.
 mov eax,[edi+0xb]
 sub eax,12
 dec dword ptr [eax]
 jnz action_released
 push eax
 call 0x6c4e50
 add esp,4
action_released:
 add esp,32
 mov dword ptr [A+44],0
 cmp dword ptr [A+48],3
 jne poisoned
 mov edx,1
 call unchanged
 test eax,eax
 jz poisoned
 mov ecx,[A+4]
 call {c['commit']:#x}
 test eax,eax
 jz poisoned
 mov edx,1
 call unchanged
 test eax,eax
 jz poisoned
 xor ebx,ebx
publish_view_owner:
 mov eax,[V+160+ebx*4]
 mov eax,[eax+0x163]
 mov [V+192+ebx*4],eax
 inc ebx
 cmp ebx,[A+28]
 jb publish_view_owner
 call snapshot
 mov dword ptr [A],3
 inc dword ptr [A+40]
 jmp yes

cancel:
 pushfd
 pushad
 cmp dword ptr [A],2
 je busy
 cmp dword ptr [A],14
 je busy
 mov dword ptr [A],0
 jmp yes
cancel_refused:
 call {c['cancel']:#x}
refused:
 mov dword ptr [A],13
busy:
 inc dword ptr [A+56]
 mov dword ptr [esp+28],0
 popad
 popfd
 ret
yes:
 mov dword ptr [esp+28],1
 popad
 popfd
 ret
poisoned:
 mov dword ptr [A],14
 inc dword ptr [A+60]
parked:
 push 1000
 call dword ptr [0x7fc19c]
 jmp parked

selector:
 push ebp
 mov ebp,esp
 push ecx
 pushfd
 pushad
 cmp dword ptr [A],2
 jne selector_forward
 cmp dword ptr [A+48],1
 jne selector_forward
 cmp esi,[A+44]
 jne selector_forward
 cmp dword ptr [ebp+4],0x68585d
 jne selector_forward
 cmp dword ptr [ebp+8],0x8af7e4
 jne selector_forward
 test ebx,ebx
 jnz selector_forward
 cmp edi,[A+4]
 jne selector_forward
 lea eax,[edi+0x603]
 cmp eax,[ebp-4]
 jne selector_forward
 lea eax,[ebp+0x24]
 cmp eax,[ebp+12]
 jne selector_forward
 mov eax,[ebp+12]
 mov [A+52],eax
 mov dword ptr [A+48],2
 popad
 popfd
 push dword ptr [ebp+12]
 push dword ptr [ebp+8]
 call {old_selector:#x}
 pushfd
 pushad
 mov ecx,[A+52]
 mov eax,ecx
 mov edx,16
 call {c['readable']:#x}
 test eax,eax
 jz selector_poisoned
 cmp dword ptr [ecx+4],0
 jne selector_poisoned
 cmp dword ptr [ecx+8],0
 jne selector_poisoned
 cmp dword ptr [ecx+12],0
 jne selector_poisoned
 push offset A+8
 push 1
 push dword ptr [ecx+8]
 call 0x430c60
 mov ecx,[A+52]
 mov eax,[ecx+4]
 mov edx,[ecx+8]
 sub edx,eax
 cmp edx,4
 jne selector_poisoned
 mov edx,[ecx+8]
 cmp edx,[ecx+12]
 ja selector_poisoned
 mov edx,4
 call {c['readable']:#x}
 test eax,eax
 jz selector_poisoned
 mov ecx,[A+52]
 mov eax,[ecx+4]
 mov eax,[eax]
 cmp eax,[A+8]
 jne selector_poisoned
 mov dword ptr [A+48],3
selector_return:
 popad
 popfd
 lea esp,[esp+4]
 pop ebp
 ret 8
selector_poisoned:
 # Never let the native Action consume an unexpected or unvalidated vector.
 # Keep its SEH frame/cache copies held until the owned process is stopped.
 jmp poisoned
selector_forward:
 popad
 popfd
 lea esp,[esp+4]
 pop ebp
 jmp {old_selector:#x}

.balign 4
offsets:
 .long '''+','.join(hex(v)for v in FIELDS)+'\n'
    machine,symbols=assemble(asm,ADDRESS,'prepare')
    if len(machine)>4096:
        raise ValueError('Bounded uninstalled action helper page exceeded')
    return machine,symbols

