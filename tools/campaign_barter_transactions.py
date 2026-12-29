"""Private original-Octavius native stage/Offer synchronization.

The inherited cancel hook name at455860 actually identifies Gamble; keep it
blocked in this private MP context. Staged-goods cancellation uses native Done
cleanup and still requires real paired qualification.

Extends the verified first guest merchant UI using the original reliable native
transport. Wire data is integer IDs/quantities, never pointers or function names.
Native staging, item rules, prices, auto-change and cleanup remain original.
Opcode2 is reserved and rejected; Gamble is not adapted into cancellation.
Each action requires matching bounded inventory state; host acknowledgements
carry matching post-state before the initiator may act again or close. This is
finite private engineering, not general campaign/rejoin/release acceptance.
"""
from functools import lru_cache
import struct
from tools import campaign_barter_shared_ui_probe as ui
from tools import campaign_inventory_reader as inventories

previous=ui.previous
ADDRESS,RAW=0x946000,0x521000
T=previous.DATA+768
MAGIC=0x32425441
WORDS=9
PAYLOAD_BYTES=WORDS*4
PACKET_BYTES=16+PAYLOAD_BYTES
# T+0 applying,4 pending,8 applied seq,12 host ack seq,16 ack hash,20 posthash,
#24 last sent,28 error,32 sent actions,36 applied actions,40 ACKs,44 rejected,
#48 deferred,52 item membership,56 hash actor,60 wanted actor,64 item,68 qty.
# Native view88/92 -> TX96..131; RX160..195; last applied208..243.
# Diagnostic-only words256..316: source frame and last guard phases.
HOOKS=((0x632ed0,7,'receive'),(0x456f20,6,'stage'),(0x457058,6,'quantity'),
       (0x455830,6,'offer'),(0x455860,5,'cancel'),(0x455880,8,'done'))


def assembly(spec):
    previous.validate(spec);_,h=previous.helper_code(spec);_,u=ui.code(spec)
    guest=spec.guest_slot<<16
    types=','.join(hex(x)for x in inventories.ITEM_TYPES)
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global receive,stage,quantity,offer,cancel,done,scope,hash_all,send_native
.equ D,{previous.DATA:#x}
.equ B,{ui.B:#x}
.equ T,{T:#x}

scope:
 mov dword ptr [T+316],1
 cmp dword ptr [B],2
 jne scope_bad
 cmp dword ptr [D],2
 jne scope_bad
 cmp dword ptr [D+88],1
 jne scope_bad
 cmp dword ptr [D+176],19
 jne scope_bad
 cmp dword ptr [D+180],0
 jne scope_bad
 cmp dword ptr [D+256],0
 jne scope_bad
 cmp dword ptr [D+260],1
 jne scope_bad
 cmp dword ptr [D+12],{guest:#x}
 jne scope_bad
 cmp dword ptr [D+16],{previous.NPC:#x}
 jne scope_bad
 mov dword ptr [T+316],2
 call {h['context']}
 test eax,eax
 jz scope_bad
 mov dword ptr [T+316],3
 call {h['members']}
 test eax,eax
 jz scope_bad
 mov dword ptr [T+316],4
 # Helpers qualify the current globals; bind those snapshots to this session.
 mov eax,[{previous.Q+36:#x}]
 cmp eax,[D+4]
 jne scope_bad
 mov eax,[{previous.Q+40:#x}]
 cmp eax,[D+8]
 jne scope_bad
 mov eax,[{previous.Q+44:#x}]
 cmp eax,[D+160]
 jne scope_bad
 mov eax,[eax+0x130]
 cmp eax,[D+164]
 jne scope_bad
 mov eax,[{previous.Q+48:#x}]
 cmp eax,[D+168]
 jne scope_bad
 mov dword ptr [T+316],5
 call {u['merchant_eligible']}
 test eax,eax
 jz scope_bad
 mov dword ptr [T+316],6
 mov esi,[D+8]
 mov eax,esi
 mov edx,0x160
 call {h['readable']}
 test eax,eax
 jz scope_bad
 cmp dword ptr [esi+0x156],6
 jne scope_bad
 mov dword ptr [T+316],7
 cmp dword ptr [esi+0x136],0
 jne scope_bad
 mov dword ptr [T+316],8
 mov eax,[esi+0x11a]
 cmp eax,[B+16]
 jne scope_bad
 mov edx,4
 call {h['readable']}
 test eax,eax
 jz scope_bad
 mov eax,[B+16]
 cmp dword ptr [eax],0x7ff758
 jne scope_bad
 mov dword ptr [T+316],9
 mov eax,[esi+0x11e]
 cmp eax,[B+20]
 jne scope_bad
 mov edx,0x10c
 call {h['readable']}
 test eax,eax
 jz scope_bad
 mov eax,[B+20]
 cmp dword ptr [eax],0x7ff8ec
 jne scope_bad
 # Native UI callers pass their inherited window+b7 GUI parent, not GameMain.
 mov eax,[eax+0xb7]
 mov edx,0xd3
 call {h['readable']}
 test eax,eax
 jz scope_bad
 mov dword ptr [T+316],10
 cmp dword ptr [0x8bc20c],{previous.NPC:#x}
 jne scope_bad
 cmp dword ptr [0x8bc210],{guest:#x}
 jne scope_bad
 mov dword ptr [T+316],0
 mov eax,1
 ret
scope_bad:
 xor eax,eax
 ret

# Native EntityID -> bounded registry object. Preserve caller loop registers.
# EAX id, EDX minimum bytes; return EAX pointer/CF clear or CF set.
resolve:
 mov dword ptr [T+320],1
 mov [T+328],edx
 push ebx
 push ecx
 push edx
 push esi
 mov ebx,eax
 mov ecx,eax
 shr ecx,16
 test ecx,ecx
 jz resolve_bad
 mov eax,[D+4]
 mov esi,[eax+0x743]
 mov [T+332],esi
 mov eax,[eax+0x747]
 sub eax,esi
 cmp eax,65536*8
 ja resolve_bad
 test eax,7
 jnz resolve_bad
 shr eax,3
 mov dword ptr [T+320],2
 cmp ecx,eax
 jae resolve_bad
 lea esi,[esi+ecx*8]
 mov eax,esi
 mov edx,8
 call {h['readable']}
 test eax,eax
 jz resolve_bad
 mov dword ptr [T+320],3
 cmp word ptr [esi+6],bx
 jne resolve_bad
 mov esi,[esi]
 mov [T+324],esi
 mov dword ptr [T+320],4
 mov eax,esi
 mov edx,[esp+4]
 call {h['readable']}
 test eax,eax
 jz resolve_bad
 mov dword ptr [T+320],5
 cmp [esi+0x146],ebx
 jne resolve_bad
 mov dword ptr [T+320],0
 mov eax,esi
 pop esi
 pop edx
 pop ecx
 pop ebx
 clc
 ret
resolve_bad:
 pop esi
 pop edx
 pop ecx
 pop ebx
 stc
 ret

# Order-independent item mix, including ID/type/quantities/native base value.
# Four original actor inventories and native offer values qualify each action.
hash_all:
 push ebx
 push esi
 push edi
 push ebp
 mov ebx,0x811c9dc5
 mov dword ptr [T+52],0
 mov eax,{guest:#x}
 call hash_actor
 jc hash_bad
 mov eax,{previous.NPC:#x}
 call hash_actor
 jc hash_bad
 mov esi,[B+20]
 mov edi,0x104
hash_price:
 mov dword ptr [T+292],30
 mov ebp,[esi+edi]
 mov eax,ebp
 mov edx,0x14b
 call {h['readable']}
 test eax,eax
 jz hash_bad
 xor ebx,[ebp+0x147]
 imul ebx,ebx,0x1000193
 add edi,4
 cmp edi,0x108
 jbe hash_price
 mov dword ptr [T+292],0
 xor ebx,[0x8bc214]
 mov eax,ebx
 pop ebp
 pop edi
 pop esi
 pop ebx
 clc
 ret
hash_bad:
 pop ebp
 pop edi
 pop esi
 pop ebx
 stc
 ret

hash_actor:
 push esi
 mov [T+56],eax
 xor ebx,eax
 imul ebx,ebx,0x1000193
 mov dword ptr [T+292],1
 mov edx,0x100e
 call resolve
 jc actor_bad
 mov dword ptr [T+292],2
 cmp dword ptr [eax],0x80c1d0
 jne actor_bad
 mov ecx,38
 cmp dword ptr [T+56],{guest:#x}
 je hash_owner
 mov ecx,3
hash_owner:
 mov dword ptr [T+292],3
 cmp [eax+0x163],ecx
 jne actor_bad
 mov esi,eax
 mov eax,[esi+0x1006]
 call hash_inventory
 jc actor_bad
 mov dword ptr [T+292],4
 mov eax,[esi+0x100a]
 test eax,eax
 jz actor_bad
 call hash_inventory
 jc actor_bad
 pop esi
 clc
 ret
actor_bad:
 pop esi
 stc
 ret

hash_inventory:
 mov [T+296],eax
 mov dword ptr [T+292],10
 push esi
 push edi
 push ebp
 sub esp,12
 mov [esp+8],eax
 mov edx,0x1b1
 call resolve
 jc inventory_bad
 mov dword ptr [T+292],11
 cmp dword ptr [eax],{inventories.INVENTORY:#x}
 jne inventory_bad
 mov ebp,[eax+0x1ad]
 mov [T+308],ebp
 mov dword ptr [T+292],12
 cmp ebp,512
 ja inventory_bad
 mov edi,[eax+0x1a9]
 mov [esp],edi
 mov [T+312],edi
 mov dword ptr [T+292],13
 mov eax,edi
 mov edx,12
 call {h['readable']}
 test eax,eax
 jz inventory_bad
 mov esi,edi
 mov eax,[edi+4]
 mov [esp+4],eax
 mov edi,[edi]
 xor ebx,[esp+8]
 imul ebx,ebx,0x1000193
 xor ebx,ebp
inventory_loop:
 test ebp,ebp
 jz inventory_end
 mov dword ptr [T+292],14
 cmp edi,[esp]
 je inventory_bad
 mov [T+312],edi
 mov dword ptr [T+292],15
 mov eax,edi
 mov edx,12
 call {h['readable']}
 test eax,eax
 jz inventory_bad
 mov dword ptr [T+292],16
 cmp [edi+4],esi
 jne inventory_bad
 mov eax,[edi+8]
 mov [T+300],eax
 mov dword ptr [T+292],17
 mov edx,0x1ba
 call resolve
 jc inventory_bad
 mov [T+304],eax
 mov dword ptr [T+292],18
 call known_item
 jc inventory_bad
type_good:
 mov dword ptr [T+292],19
 mov ecx,[eax+0x1ad]
 cmp ecx,1000000000
 ja inventory_bad
 mov dword ptr [T+292],20
 mov edx,[eax+0x1b1]
 cmp edx,1000000000
 ja inventory_bad
 mov dword ptr [T+292],21
 add edx,ecx
 jz inventory_bad
 cmp edx,1000000000
 ja inventory_bad
 mov dword ptr [T+292],22
 cmp dword ptr [eax+0x1b6],0
 jl inventory_bad
 mov ecx,[T+56]
 cmp ecx,[T+60]
 jne no_member
 mov ecx,[edi+8]
 cmp ecx,[T+64]
 jne no_member
 cmp edx,[T+68]
 jb no_member
 mov dword ptr [T+52],1
no_member:
 mov ecx,[edi+8]
 xor ecx,[eax]
 imul ecx,ecx,0x1000193
 xor ecx,[eax+0x1ad]
 imul ecx,ecx,0x1000193
 xor ecx,[eax+0x1b1]
 imul ecx,ecx,0x1000193
 xor ecx,[eax+0x1b6]
 add ebx,ecx
 mov esi,edi
 mov edi,[edi]
 dec ebp
 jmp inventory_loop
inventory_end:
 mov dword ptr [T+292],23
 cmp edi,[esp]
 jne inventory_bad
 mov dword ptr [T+292],24
 cmp esi,[esp+4]
 jne inventory_bad
 add esp,12
 pop ebp
 pop edi
 pop esi
 clc
 ret
inventory_bad:
 add esp,12
 pop ebp
 pop edi
 pop esi
 stc
 ret

# Typed positive Collectable whitelist shared by strict hashing and cleanup
# preflight. No native function address is derived from wire data.
known_item:
 mov ecx,offset item_types
 mov edx,{len(inventories.ITEM_TYPES)}
known_loop:
 push edx
 mov edx,[ecx]
 cmp [eax],edx
 pop edx
 je known_good
 add ecx,4
 dec edx
 jnz known_loop
 stc
 ret
known_good:
 clc
 ret

# Original GetList calls Inventory::Validate5b4970 before observing entries.
# Offer can leave freed cloned stack handles until that native cleanup occurs.
# Qualify both exact local auxiliary carts before each native invocation.
clean_carts:
 push ebx
 push esi
 push edi
 push ebp
 mov ebp,{guest:#x}
clean_actor:
 mov eax,ebp
 mov edx,0x100e
 call resolve
 jc clean_bad
 cmp dword ptr [eax],0x80c1d0
 jne clean_bad
 mov ecx,38
 cmp ebp,{guest:#x}
 je clean_owner
 mov ecx,3
clean_owner:
 cmp [eax+0x163],ecx
 jne clean_bad
 mov eax,[eax+0x100a]
 mov edx,0x1b1
 call resolve
 jc clean_bad
 cmp dword ptr [eax],{inventories.INVENTORY:#x}
 jne clean_bad
 mov ebx,eax
 call cart_preflight
 jc clean_bad
 mov ecx,ebx
 call 0x5b4970
 inc dword ptr [T+336]
 cmp ebp,{guest:#x}
 jne clean_good
 mov ebp,{previous.NPC:#x}
 jmp clean_actor
clean_good:
 pop ebp
 pop edi
 pop esi
 pop ebx
 clc
 ret
clean_bad:
 inc dword ptr [T+340]
 pop ebp
 pop edi
 pop esi
 pop ebx
 stc
 ret

# Bound the original raw cleanup walk: exact circular topology/count<=512,
# mapped nodes/registry slots and known live item types. A generation-stale
# bounded slot may be pruned ONLY here after native Offer. Strict hash never
# admits stale handles; final posthash and host ACK still have to succeed.
cart_preflight:
 push ebp
 push esi
 push edi
 sub esp,8
 mov ebp,[eax+0x1ad]
 cmp ebp,512
 ja cart_bad
 mov edi,[eax+0x1a9]
 mov [esp],edi
 mov eax,edi
 mov edx,12
 call {h['readable']}
 test eax,eax
 jz cart_bad
 mov eax,[edi+4]
 mov [esp+4],eax
 mov esi,edi
 mov edi,[edi]
cart_loop:
 test ebp,ebp
 jz cart_end
 cmp edi,[esp]
 je cart_bad
 mov eax,edi
 mov edx,12
 call {h['readable']}
 test eax,eax
 jz cart_bad
 cmp [edi+4],esi
 jne cart_bad
 mov ecx,[edi+8]
 shr ecx,16
 test ecx,ecx
 jz cart_bad
 mov eax,[D+4]
 mov edx,[eax+0x743]
 mov eax,[eax+0x747]
 sub eax,edx
 cmp eax,65536*8
 ja cart_bad
 test eax,7
 jnz cart_bad
 shr eax,3
 cmp ecx,eax
 jae cart_bad
 lea esi,[edx+ecx*8]
 mov eax,esi
 mov edx,8
 call {h['readable']}
 test eax,eax
 jz cart_bad
 mov eax,[edi+8]
 cmp word ptr [esi+6],ax
 jne cart_next
 mov edx,0x1ba
 call resolve
 jc cart_bad
 call known_item
 jc cart_bad
cart_next:
 mov esi,edi
 mov edi,[edi]
 dec ebp
 jmp cart_loop
cart_end:
 cmp edi,[esp]
 jne cart_bad
 cmp esi,[esp+4]
 jne cart_bad
 add esp,8
 pop edi
 pop esi
 pop ebp
 clc
 ret
cart_bad:
 add esp,8
 pop edi
 pop esi
 pop ebp
 stc
 ret

ready:
 call settled
 test eax,eax
 jz not_ready
 cmp dword ptr [T+8],4096
 jae not_ready
 mov eax,1
 ret
settled:
 cmp dword ptr [T],0
 jne not_ready
 cmp dword ptr [T+4],0
 jne not_ready
 cmp dword ptr [T+28],0
 jne not_ready
 mov eax,[T+8]
 cmp eax,[T+12]
 jne not_ready
 mov eax,1
 ret
not_ready:
 xor eax,eax
 ret

send_native:
 mov dword ptr [T+88],T+96
 mov dword ptr [T+92],{PAYLOAD_BYTES//2}
 push 0
 push 0
 push T+88
 mov ecx,[D+160]
 call 0x6347f0
 ret

# TX fields4/16/20/24/28 already contain the original UI request.
send_action:
 mov dword ptr [T+96],{MAGIC:#x}
 mov eax,[D+4]
 mov eax,[eax+0x2eb]
 mov [T+104],eax
 mov eax,[T+8]
 inc eax
 mov [T+108],eax
 mov eax,[T+116]
 mov [T+60],eax
 mov eax,[T+120]
 mov [T+64],eax
 mov eax,[T+124]
 mov [T+68],eax
 call hash_all
 jc request_rejected
 cmp dword ptr [T+100],1
 jne send_hash
 cmp dword ptr [T+52],1
 jne request_rejected
send_hash:
 mov [T+128],eax
 mov eax,[T+108]
 mov [T+24],eax
 mov dword ptr [T+4],1
 inc dword ptr [T+32]
 call send_native
 ret
request_rejected:
 inc dword ptr [T+44]
 ret

stage:
 pushfd
 pushad
 call {u['active_scope']}
 test eax,eax
 jz stage_original
 cmp dword ptr [T],1
 je stage_original
 cmp dword ptr [D+188],1
 je stage_original
 call scope
 test eax,eax
 jz stage_blocked
 cmp dword ptr [D+172],1
 jne stage_blocked
 call ready
 test eax,eax
 jnz stage_original
stage_blocked:
 inc dword ptr [T+44]
 popad
 popfd
 ret
stage_original:
 popad
 popfd
 .byte 0x64,0xa1,0x00,0x00,0x00,0x00
 jmp 0x456f26

# Inside original456f20 after native quantity UI; +36 from pushfd/pushad.
quantity:
 pushfd
 pushad
 inc dword ptr [T+256]
 mov eax,[esp]
 mov [T+260],eax
 mov eax,[esp+0x84]
 mov [T+264],eax
 mov eax,[esp+0x88]
 mov [T+268],eax
 mov eax,[esp+0x8c]
 mov [T+272],eax
 mov eax,[esp+0x90]
 mov [T+276],eax
 mov dword ptr [T+280],1
 call {u['active_scope']}
 test eax,eax
 jz quantity_original
 cmp dword ptr [T],1
 je quantity_original
 cmp dword ptr [D+188],1
 je quantity_original
 mov dword ptr [T+280],2
 call scope
 test eax,eax
 jz quantity_blocked
 mov dword ptr [T+280],3
 cmp dword ptr [D+172],1
 jne quantity_blocked
 mov dword ptr [T+280],4
 call ready
 test eax,eax
 jz quantity_blocked
 mov dword ptr [T+280],5
 mov eax,[esp]
 test eax,eax
 jle quantity_blocked
 mov [T+124],eax
 mov dword ptr [T+280],6
 mov edx,[B+20]
 mov eax,[esp+0x84]
 cmp eax,[edx+0xb7]
 jne quantity_blocked
 mov dword ptr [T+280],7
 movzx eax,byte ptr [esp+0x88]
 cmp eax,1
 ja quantity_blocked
 mov [T+112],eax
 mov dword ptr [T+280],8
 mov eax,[esp+0x8c]
 cmp eax,{guest:#x}
 je source_valid
 cmp eax,{previous.NPC:#x}
 jne quantity_blocked
source_valid:
 mov [T+116],eax
 mov eax,[esp+0x90]
 mov [T+120],eax
 mov dword ptr [T+100],1
 inc dword ptr [T+48]
 mov dword ptr [T+280],0
 call send_action
quantity_blocked:
 popad
 popfd
 jmp 0x457270
quantity_original:
 popad
 popfd
 je 0x4571e5
 jmp 0x45705e

offer:
 pushfd
 pushad
 mov ebp,3
 jmp ui_request
# Inherited hook label retained for exact parent-byte pinning. Native455860 is
# barterGUI_gamble, not cancellation; keep prior MP block and original SP path.
cancel:
 jmp {u['cancel']}
ui_request:
 call {u['active_scope']}
 test eax,eax
 jz ui_original
 cmp dword ptr [T],1
 je ui_original
request_scope:
 push ebp
 call scope
 pop ebp
 test eax,eax
 jz ui_blocked
 cmp dword ptr [D+172],1
 jne ui_blocked
 mov eax,[esp+24]
 cmp eax,[B+20]
 jne ui_blocked
 call ready
 test eax,eax
 jz ui_blocked
 mov [T+100],ebp
 mov dword ptr [T+112],0
 mov dword ptr [T+116],0
 mov dword ptr [T+120],0
 mov dword ptr [T+124],0
 call send_action
ui_blocked:
 popad
 popfd
 ret 4
ui_original:
 popad
 popfd
 mov eax,[ecx+0x108]
 jmp 0x455836

done:
 pushfd
 pushad
 call {u['active_scope']}
 test eax,eax
 jz done_prior
 cmp dword ptr [D+188],1
 je done_prior
 call settled
 test eax,eax
 jnz done_prior
 inc dword ptr [T+44]
 popad
 popfd
 ret 4
done_prior:
 popad
 popfd
 jmp {u['done']}

# The original server stamps packet+4 from its authenticated native peer.
# Only this exact binary control is consumed; normal native chat stays original.
receive:
 pushfd
 pushad
 mov esi,[esp+40]
 mov eax,esi
 mov edx,{PACKET_BYTES}
 call {h['readable']}
 test eax,eax
 jz receive_prior
 cmp dword ptr [esi],0x12e
 jne receive_prior
 cmp dword ptr [esi+8],{PAYLOAD_BYTES//2<<16:#x}
 jne receive_prior
 cmp dword ptr [esi+12],0
 jne receive_prior
 cmp dword ptr [esi+16],{MAGIC:#x}
 jne receive_prior
 mov dword ptr [T+284],1
 mov eax,[esp+24]
 mov [T+288],eax
 cmp eax,[D+160]
 jne control_rejected
 mov dword ptr [T+284],2
 call scope
 test eax,eax
 jz control_rejected
 mov dword ptr [T+284],3
 mov esi,[esp+40]
 cmp dword ptr [T+28],0
 jne control_rejected
 mov dword ptr [T+284],4
 mov eax,[D+4]
 mov eax,[eax+0x2eb]
 cmp [esi+24],eax
 jne control_rejected
 mov dword ptr [T+284],5
 mov eax,[esi+28]
 test eax,eax
 jz control_rejected
 cmp eax,4096
 ja control_rejected
 mov dword ptr [T+284],6
 mov eax,[esi+20]
 cmp eax,4
 je receive_ack
 cmp eax,1
 jb control_rejected
 cmp eax,3
 ja control_rejected
 cmp eax,2
 je control_rejected
 mov eax,[D+168]
 cmp dword ptr [D+172],1
 jne action_source
 mov eax,[D+164]
action_source:
 mov dword ptr [T+284],7
 cmp [esi+4],eax
 jne control_rejected
 mov dword ptr [T+284],8
 cmp dword ptr [T],0
 jne control_rejected
 mov eax,[esi+28]
 cmp eax,[T+8]
 jbe receive_duplicate
 mov edx,[T+8]
 inc edx
 cmp eax,edx
 jne sequence_error
 push esi
 add esi,16
 mov edi,T+160
 mov ecx,{WORDS}
 cld
 rep movsd
 pop esi
 cmp dword ptr [T+164],1
 jne nonstage_fields
 cmp dword ptr [T+176],1
 ja control_rejected
 mov eax,[T+180]
 cmp eax,{guest:#x}
 je stage_fields
 cmp eax,{previous.NPC:#x}
 jne control_rejected
stage_fields:
 cmp dword ptr [T+188],0
 jle control_rejected
 jmp fields_valid
nonstage_fields:
 mov eax,[T+176]
 or eax,[T+180]
 or eax,[T+184]
 or eax,[T+188]
 jnz control_rejected
fields_valid:
 mov dword ptr [T+284],9
 mov eax,[T+180]
 mov [T+60],eax
 mov eax,[T+184]
 mov [T+64],eax
 mov eax,[T+188]
 mov [T+68],eax
 call hash_all
 jc state_error
 cmp eax,[T+192]
 jne state_error
 cmp dword ptr [T+164],1
 jne apply_action
 cmp dword ptr [T+52],1
 jne state_error
apply_action:
 mov dword ptr [T+284],10
 mov dword ptr [T],1
 cmp dword ptr [T+164],1
 jne apply_other
 push dword ptr [T+188]
 push dword ptr [T+184]
 push dword ptr [T+180]
 push dword ptr [T+176]
 mov eax,[B+20]
 push dword ptr [eax+0xb7]
 call 0x456f20
 add esp,20
 jmp applied
apply_other:
 mov ecx,[B+20]
 push 0
 call 0x455830
applied:
 mov dword ptr [T],0
 mov eax,[T+172]
 mov [T+8],eax
 inc dword ptr [T+36]
 mov esi,T+160
 mov edi,T+208
 mov ecx,{WORDS}
 cld
 rep movsd
 cmp dword ptr [T+164],3
 jne post_hash
 call clean_carts
 jc state_error
post_hash:
 call hash_all
 jc state_error
 mov [T+20],eax
 cmp dword ptr [D+172],1
 je try_complete
 call send_ack
 jmp consumed

receive_duplicate:
 cmp eax,[T+8]
 jne consumed
 push esi
 add esi,16
 mov edi,T+208
 mov ecx,{WORDS}
 cld
 repe cmpsd
 pop esi
 jne state_error
 cmp dword ptr [D+172],1
 je consumed
 call send_ack
 jmp consumed

send_ack:
 mov dword ptr [T+96],{MAGIC:#x}
 mov dword ptr [T+100],4
 mov eax,[D+4]
 mov eax,[eax+0x2eb]
 mov [T+104],eax
 mov eax,[T+8]
 mov [T+108],eax
 mov [T+12],eax
 mov dword ptr [T+112],0
 mov dword ptr [T+116],0
 mov dword ptr [T+120],0
 mov dword ptr [T+124],0
 mov eax,[T+20]
 mov [T+128],eax
 call send_native
 ret

receive_ack:
 mov eax,[D+164]
 cmp dword ptr [D+172],1
 jne ack_source
 mov eax,[D+168]
ack_source:
 cmp [esi+4],eax
 jne control_rejected
 cmp dword ptr [D+172],1
 jne consumed
 mov eax,[esi+32]
 or eax,[esi+36]
 or eax,[esi+40]
 or eax,[esi+44]
 jnz control_rejected
 mov eax,[esi+28]
 cmp eax,[T+24]
 ja control_rejected
 cmp eax,[T+8]
 jb consumed
 cmp eax,[T+12]
 jb consumed
 mov [T+12],eax
 mov eax,[esi+48]
 mov [T+16],eax
 inc dword ptr [T+40]
try_complete:
 mov eax,[T+8]
 cmp eax,[T+12]
 jne consumed
 mov eax,[T+20]
 cmp eax,[T+16]
 jne state_error
 mov dword ptr [T+4],0
 jmp consumed
sequence_error:
 mov dword ptr [T+28],1
 jmp control_rejected
state_error:
 mov dword ptr [T+28],2
control_rejected:
 inc dword ptr [T+44]
consumed:
 popad
 popfd
 ret 8
receive_prior:
 popad
 popfd
 jmp {u['receive']}
.balign 4
item_types:
.long {types}
'''


@lru_cache(maxsize=2)
def code(spec):
    machine,symbols=previous.emitter.assemble(assembly(spec),ADDRESS,'receive')
    if len(machine)>4096:raise ValueError('Bounded native barter action RX page exceeded')
    return machine,symbols


def transform(raw,*,profile):
    out=bytearray(ui.transform(raw,profile=profile));machine,symbols=code(profile)
    pe,opt,table=previous.original._headers(out);count=struct.unpack_from('<H',out,pe+6)[0]
    header=table+count*40
    if (count!=12 or len(out)!=RAW or header+40>struct.unpack_from('<I',out,opt+60)[0]
            or out[header:header+40]!=bytes(40)):
        raise ValueError('Exact private merchant image and spare RX header required')
    _,old=ui.code(profile)
    for at,n,label in HOOKS:
        pos=at-0x400000
        expected=(bytes.fromhex('0f8487010000')if label=='quantity'else
                  b'\xe9'+struct.pack('<i',old[label]-at-5)+b'\x90'*(n-5))
        if out[pos:pos+n]!=expected:raise ValueError('Exact preceding native merchant hook required')
        out[pos:pos+n]=b'\xe9'+struct.pack('<i',symbols[label]-at-5)+b'\x90'*(n-5)
    if out[previous.DATA_RAW+768:previous.DATA_RAW+1112]!=bytes(344):
        raise ValueError('Unused bounded native transaction state required')
    out+=machine+bytes(4096-len(machine))
    struct.pack_into('<8sIIIIIIHHI',out,header,b'.btrade',len(machine),ADDRESS-0x400000,
                     4096,RAW,0,0,0,0,0x60000020)
    struct.pack_into('<H',out,pe+6,count+1)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',out,opt+4)[0]+4096)
    struct.pack_into('<I',out,opt+56,ADDRESS-0x400000+4096)
    return bytes(out)


def snapshot(mem):
    values=struct.unpack('<18I',mem.read(T,72))
    names=('applying','pending','applied_seq','ack_seq','ack_hash','post_hash','last_sent',
           'error','sent_actions','applied_actions','acks','rejected','deferred',
           'item_member','hash_actor','wanted_actor','wanted_item','wanted_qty')
    result=dict(zip(names,values))
    diagnostic=struct.unpack('<20I',mem.read(T+256,80))
    labels=('quantity_entries','resolved_quantity','source_parent','source_flag','source_actor',
            'source_item','quantity_guard','receive_guard','receive_client','hash_guard',
            'hash_inventory_id','hash_item_id','hash_object','hash_inventory_count','hash_node','scope_guard',
            'resolve_guard','resolve_object','resolve_min_bytes','resolve_registry')
    result['diagnostic']=dict(zip(labels,diagnostic))
    result['native_cart_cleanup']=dict(zip(('calls','failures'),struct.unpack('<2I',mem.read(T+336,8))))
    return result
