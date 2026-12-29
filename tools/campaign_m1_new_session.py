"""Typed native New-session lease, retained while its actual CFG is alive.

Room/password/endpoint Strings stay in native owned references, never logs or
files. Guest's original descriptor GUID is retained as provenance, not reused as
a new session GUID. No Load/Q nonce, permission or checkpoint is manufactured.
"""
from functools import lru_cache

from tools import campaign_m1_auto_capture as capture
from tools import campaign_entry_reconnect as reconnect
from tools import campaign_debrief_patch as debrief
from tools.campaign_freeport_debrief_patch import assemble

DATA=capture.DATA+768
SIZE=256
ADDRESS=0x1602000
HOST_HOOK=0x4a9b81
HOST_BYTES=bytes.fromhex('8b136a048bcb')
GUEST_HOOK=0x4a9945
GUEST_BYTES=bytes.fromhex('8bbe00010000')


def snapshot(memory):
    # No owned String slots, room names, passwords, endpoints or GUID bytes.
    names=('state','role','source_client','source_provider','source_server',
           'reserved','source_world','source_manager','source_game')
    return {name:memory.u32(DATA+4*i)for i,name in enumerate(names)}


@lru_cache(maxsize=4)
def code(old_tick,old_map):
    readable=reconnect.host.entry.capture.departure.cache_code()[1]['readable']
    prior=capture.intermission.code(0x180000)[1]
    # Reuse the original full M1 context and complete two-member validators in
    # separate lease scratch. Their observations must not mutate debrief state.
    context=debrief.ASM[debrief.ASM.index('\ncontext:'):debrief.ASM.index('\nsame_context:')]
    members=debrief.ASM[debrief.ASM.index('\nmembers:'):debrief.ASM.index('\ninvalid:')]
    context=context.replace('context:','new_context:',1)
    members=members.replace('members:','new_members:',1)
    prefix=f'''.intel_syntax noprefix
.section .text,"ax"
.global host,guest,tick,map_tick,bind_world,qualify_map,check_pending
.equ Z,{DATA:#x}
.equ D,{DATA+128:#x}
.equ J,{reconnect.DATA:#x}
.equ N,{reconnect.host.entry.DATA:#x}
.equ C,{capture.DATA:#x}
.equ F,0xd0e000
.equ A,0x1561000
.equ M,0x948000
readable:
 jmp {readable:#x}
'''
    wrappers=(reconnect.fx('host','host_capture',f'''mov edx,[ebx]
 push 4
 mov ecx,ebx
 jmp {HOST_HOOK+6:#x}''')
        +reconnect.fx('guest','guest_capture',f'''mov edi,[esi+0x100]
 jmp {GUEST_HOOK+6:#x}''')
        +reconnect.fx('tick','bind_world',f'jmp {old_tick:#x}')
        +reconnect.fx('map_tick','qualify_map',f'jmp {old_map:#x}'))
    body=f'''
fresh:
 call check_pending
 cmp dword ptr [Z],0
 jne invalid
 cmp dword ptr [J],0
 jne invalid
 cmp dword ptr [0x948000],1
 jne invalid
 cmp dword ptr [0xd02000],0
 jne invalid
 cmp dword ptr [0xd1b000],0
 jne invalid
 cmp dword ptr [0xd1b02c],0
 jne invalid
 mov eax,[F+16]
 mov edx,0x255
 call readable
 test eax,eax
 jz invalid
 mov eax,[F+16]
 cmp dword ptr [eax],0x824ec0
 jne invalid
 cmp dword ptr [eax+9],0x824d34
 jne invalid
 mov eax,1
 ret

host_capture:
 call fresh
 test eax,eax
 jz done
 cmp dword ptr [F+4],1
 jne done
 cmp dword ptr [F+64],1
 jne done
 mov ebx,[ebp+16]
 cmp ebx,[F+12]
 jne done
 mov eax,ebx
 mov edx,0x13e
 call readable
 test eax,eax
 jz done
 cmp dword ptr [ebx],0x805228
 jne done
 mov esi,[F+16]
 cmp [ebx+0x100],esi
 jne done
 cmp byte ptr [esi+8],1
 jne done
 mov edi,[ebp]
 cmp [esi+0x248],edi
 jne done
 mov eax,edi
 mov edx,0xfb
 call readable
 test eax,eax
 jz done
 cmp dword ptr [edi],0x825260
 jne done
 cmp byte ptr [edi+0x10],1
 jne done
 mov [Z+16],edi
 lea esi,[edi+0x11]
 mov edi,Z+64
 call retain
 test eax,eax
 jz failed
 mov esi,[Z+16]
 add esi,0x15
 mov edi,Z+68
 call retain
 test eax,eax
 jz failed
 mov eax,[F+16]
 mov [Z+8],eax
 mov eax,[eax+4]
 mov [Z+12],eax
 mov eax,[Z+12]
 mov edx,0x50
 call readable
 test eax,eax
 jz failed
 mov eax,[Z+12]
 cmp dword ptr [eax],0x83366c
 jne failed
 mov dword ptr [Z+4],1
 call remember_generation
 mov dword ptr [Z],2
 ret

guest_capture:
 call fresh
 test eax,eax
 jz done
 cmp dword ptr [F+4],3
 jne done
 cmp dword ptr [F+68],1
 jne done
 mov esi,[ebp+4]
 cmp esi,[F+12]
 jne done
 mov eax,esi
 mov edx,0x13e
 call readable
 test eax,eax
 jz done
 cmp dword ptr [esi],0x805228
 jne done
 mov ebx,[F+16]
 cmp [esi+0x100],ebx
 jne done
 cmp byte ptr [ebx+8],1
 jne done
 cmp dword ptr [ebx+0x248],0
 jne done
 mov edi,[ebp]
 mov eax,edi
 mov edx,0x140
 call readable
 test eax,eax
 jz done
 cmp dword ptr [edi],0x8056e4
 jne done
 mov edi,[edi+0x134]
 mov eax,edi
 mov edx,0x85
 call readable
 test eax,eax
 jz done
 cmp dword ptr [edi],0x833768
 jne done
 mov esi,edi
 add esi,0x25
 mov eax,[esi]
 or eax,[esi+4]
 or eax,[esi+8]
 or eax,[esi+12]
 jz done
 push edi
 mov edi,Z+36
 mov ecx,4
 rep movsd
 pop esi
 add esi,8
 mov edi,Z+64
 call retain
 test eax,eax
 jz failed
 mov ebx,[F+16]
 mov [Z+8],ebx
 mov eax,[ebx+4]
 mov [Z+12],eax
 mov edx,0xac
 call readable
 test eax,eax
 jz failed
 mov eax,[Z+12]
 cmp dword ptr [eax],0x832aa4
 jne failed
 cmp [eax+0x48],ebx
 jne failed
 cmp byte ptr [eax+0x18],1
 jne failed
 lea esi,[eax+0x10]
 mov edi,Z+72
 call retain
 test eax,eax
 jz failed
 mov dword ptr [Z+4],2
 call remember_generation
 mov dword ptr [Z],2
 ret

# ESI points to an actual native String slot; EDI is our zero-owned slot.
# Increment its existing reference only after complete metadata/buffer checks.
retain:
 cmp dword ptr [edi],0
 jne invalid
 mov eax,esi
 mov edx,4
 call readable
 test eax,eax
 jz invalid
 mov ebx,[esi]
 test ebx,ebx
 jz invalid
 mov eax,ebx
 sub eax,12
 mov edx,12
 call readable
 test eax,eax
 jz invalid
 cmp dword ptr [ebx-12],1
 jl invalid
 cmp dword ptr [ebx-12],0x7ffffffe
 jae invalid
 mov ecx,[ebx-4]
 cmp ecx,256
 ja invalid
 lea edx,[ecx*2+2]
 mov eax,ebx
 call readable
 test eax,eax
 jz invalid
 mov ecx,[ebx-4]
 cmp word ptr [ebx+ecx*2],0
 jne invalid
 inc dword ptr [ebx-12]
 mov [edi],ebx
 mov eax,1
 ret
failed:
 # Partial retention grants no lease. Release only our own native references.
 # Z+76 records only the J references this typed lease actually retained;
 # an unrelated ordinary Load's J ownership is never released here.
 test dword ptr [Z+76],1
 jz failed_password
 mov ecx,J+120
 call release
failed_password:
 test dword ptr [Z+76],2
 jz failed_endpoint
 mov ecx,J+128
 call release
failed_endpoint:
 test dword ptr [Z+76],4
 jz failed_role_refs
 mov ecx,J+124
 call release
failed_role_refs:
 cmp dword ptr [Z+76],0
 je failed_source_refs
 mov dword ptr [J],13
 mov dword ptr [Z+76],0
failed_source_refs:
 mov ecx,Z+64
 call release
 mov ecx,Z+68
 call release
 mov ecx,Z+72
 call release
 mov dword ptr [Z],13
 xor eax,eax
 ret
release:
 jmp {capture.capture.load.flow.code()[1]['release_string']:#x}

remember_generation:
 mov esi,M+4
 mov edi,Z+80
 mov ecx,4
 rep movsd
 mov eax,[F+4]
 mov [Z+96],eax
 mov eax,[F+64]
 mov [Z+100],eax
 mov eax,[F+68]
 mov [Z+104],eax
 ret

generation_ok:
 cmp dword ptr [M],1
 jne invalid
 cmp dword ptr [0xd02000],0
 jne invalid
 cmp dword ptr [0xd1b02c],0
 jne invalid
 mov esi,M+4
 mov edi,Z+80
 mov ecx,4
 repe cmpsd
 jne invalid
 mov eax,[F+4]
 cmp eax,[Z+96]
 jne invalid
 mov eax,[F+64]
 cmp eax,[Z+100]
 jne invalid
 mov eax,[F+68]
 cmp eax,[Z+104]
 jne invalid
 mov eax,1
 ret

check_pending:
 cmp dword ptr [Z],2
 je check_generation
 cmp dword ptr [Z],3
 je check_generation
 cmp dword ptr [Z],4
 jne checked
 # A native constructor/dialog/Provider callback may still borrow our slots.
 # Its existing busy guard owns that frame; defer cleanup until it unwinds.
 cmp dword ptr [N+36],0
 jne checked
 cmp dword ptr [J+220],0
 jne checked
 cmp dword ptr [N],13
 je failed
 cmp dword ptr [J],13
 je failed
 # Once native entry/loss authorization has committed, its existing N/J menu
 # epochs govern the intentional Main Menu / Co-op Load / Join transition.
 cmp dword ptr [Z+4],1
 jne check_guest_commit
 cmp dword ptr [N],0
 jne checked
 jmp check_generation
check_guest_commit:
 cmp dword ptr [J],2
 jne checked
check_generation:
 call generation_ok
 test eax,eax
 jz failed
checked:
 mov eax,1
 ret

bind_world:
 call check_pending
 cmp dword ptr [Z],2
 je bind_current
 cmp dword ptr [Z],3
 jne done
bind_current:
 call new_context
 test eax,eax
 jz world_wait
 call new_members
 test eax,eax
 jz world_wait
 mov ebx,[Z+8]
 cmp ebx,[D+44]
 jne failed
 cmp ebx,[F+16]
 jne failed
 mov eax,[ebx+4]
 cmp eax,[Z+12]
 jne failed
 mov eax,[Z+4]
 cmp eax,1
 je host_world
 cmp eax,2
 jne failed
 cmp byte ptr [ebx+0x10b],38
 jne failed
 cmp word ptr [ebx+0x138],8
 jne failed
 cmp dword ptr [ebx+0x248],0
 jne failed
 jmp world_identity
host_world:
 cmp byte ptr [ebx+0x10b],1
 jne failed
 cmp word ptr [ebx+0x138],1
 jne failed
 mov eax,[ebx+0x248]
 cmp eax,[Z+16]
 jne failed
 cmp eax,[F+104]
 jne failed
world_identity:
 mov eax,[D+36]
 cmp dword ptr [Z],2
 je record_world
 cmp eax,[Z+24]
 jne failed
 mov eax,[D+40]
 cmp eax,[Z+32]
 jne failed
 ret
record_world:
 mov [Z+24],eax
 mov eax,[D+40]
 mov [Z+32],eax
 mov eax,[0x8bdd2c]
 mov [Z+28],eax
 mov dword ptr [Z],3
 ret
world_wait:
 cmp dword ptr [Z],3
 jne done
 # The genuine completed-M1 map may outlive GameMain and its member lists.
 # Only that original terminal receipt permits the already bound lease to wait.
 cmp dword ptr [0x91f0a0],3
 jne failed
 cmp dword ptr [0x91f0a8],2
 jne failed
 mov eax,[0x91f0a4]
 cmp eax,[Z+24]
 jne failed
 cmp dword ptr [A],2
 je waiting_terminal
 cmp dword ptr [A],3
 jne failed
waiting_terminal:
 mov eax,[A+8]
 cmp eax,[Z+8]
 jne failed
 mov eax,[A+28]
 cmp eax,[Z+24]
 jne failed
 ret

qualify_map:
 call check_pending
 cmp dword ptr [Z],3
 jne done
 cmp dword ptr [J],0
 jne done
 call {prior['active_map']:#x}
 test eax,eax
 jz done
 mov eax,[A+8]
 cmp eax,[Z+8]
 jne failed
 mov eax,[A+28]
 cmp eax,[Z+24]
 jne failed
 mov eax,[A+4]
 mov edx,1
 cmp dword ptr [Z+4],1
 je source_role
 mov edx,38
source_role:
 cmp eax,edx
 jne failed
 mov eax,[Z+8]
 mov eax,[eax+4]
 cmp eax,[Z+12]
 jne failed
 # Native source membership, New flow and successful original M1 outcome have
 # now qualified this lease. No Q/Load fields are borrowed or written.
 mov eax,[Z+4]
 mov [J+4],eax
 mov eax,[Z+8]
 mov [J+8],eax
 mov eax,[Z+12]
 mov [J+12],eax
 mov eax,[Z+24]
 mov [J+140],eax
 mov eax,[Z+28]
 mov [J+152],eax
 mov eax,[A+12]
 mov [J+144],eax
 mov eax,[A+16]
 mov [J+148],eax
 mov esi,Z+64
 mov edi,J+120
 call retain
 test eax,eax
 jz failed
 or dword ptr [Z+76],1
 mov esi,Z+68
 mov edi,J+128
 cmp dword ptr [Z+4],1
 je copy_role_string
 mov esi,Z+72
 mov edi,J+124
copy_role_string:
 push edi
 call retain
 pop edi
 test eax,eax
 jz failed
 cmp edi,J+128
 jne retained_endpoint
 or dword ptr [Z+76],2
 jmp retained_role
retained_endpoint:
 or dword ptr [Z+76],4
retained_role:
 mov dword ptr [J+504],0
 mov dword ptr [J+508],1
 mov dword ptr [J],2
 mov dword ptr [Z],4
 ret
done:
 ret
invalid:
 xor eax,eax
 ret
'''
    # The copied validators use their own scratch and the same actual native
    # readable helper; labels stay local to this appended page group.
    text=prefix+wrappers+body+context+members
    machine,symbols=assemble(text,ADDRESS,'host')
    if len(machine)>8192:raise ValueError('Bounded typed New-session helper required')
    return machine,symbols,text
