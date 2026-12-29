"""Encounter exit fields carried by the existing native terminal serializer.

Used only inside the held native callback's sender checks. A payload cannot
authenticate a sender, confirm a writer, or grant a return on its own.
"""
from tools import campaign_encounter_admission as admission
from tools import campaign_runtime_mission_handoff as handoff
from tools import campaign_runtime_rockfalls_entry as entry
from tools import campaign_runtime_rockfalls_terminal as terminal
from tools import campaign_runtime_roster as roster
from tools.campaign_freeport_debrief_patch import assemble, replace_once


MAGIC = int.from_bytes(b'FTRE', 'little')
EXPORTED, PREPARED, CANCELLED = 1, 2, 3
WORDS = 23
PAYLOAD_BYTES = WORDS * 4
PACKET_BYTES = 16 + PAYLOAD_BYTES
STATE_BYTES = 1280


def scope_code(address, *, data, members, readable=None):
    """Bind the existing terminal endpoints to one admitted encounter.

    The Host's native writer can retire actor state before its queued export
    notice is relayed. That window borrows an existing binding and requires
    the original writer and mode-zero receipts. It cannot establish a new
    binding. The Guest stays on the admitted encounter until the notice.
    `members` receives ESI=Game and returns the other member ID and both slots.
    """
    readable = roster.code()[1]['readable'] if readable is None else readable
    return assemble(f'''.intel_syntax noprefix
.section .text,"ax"
.global scope
.equ T,{data:#x}
.equ R,{terminal.RESET_DATA:#x}
.equ S,{entry.ADMISSION:#x}
.equ B,{handoff.DATA:#x}
.equ CONTEXT,{admission.CONTEXT}
.equ WORLD,0x8bc564
.equ GAME,0x8bc384
.equ CAM,0x8bdd2c
.equ FLOW,0xd0e000

# T+72 is the bound Manager, T+76 its authenticated Load reset epoch.
# T+104/108/112 are the exact other ID, own ID and packed slot per member.
# T+176..247 hold the complete request tuple, nonce and envelope digest.
scope:
 cmp dword ptr [0x948000],1
 jne bad
 cmp dword ptr [{admission.WORLD_CONTEXT:#x}],CONTEXT
 jne bad
 cmp dword ptr [R],1
 jne bad
 cmp dword ptr [R+4],0
 je bad
 mov eax,[R+24]
 test eax,eax
 jz bad
 cmp eax,[R+80]
 jne bad
 mov ebp,[WORLD]
 mov eax,ebp
 mov edx,0x800
 call {readable:#x}
 test eax,eax
 jz bad
 mov esi,[GAME]
 mov eax,esi
 mov edx,0x1cb
 call {readable:#x}
 test eax,eax
 jz bad
 cmp dword ptr [esi],0x801ac8
 jne bad
 mov edi,[CAM]
 mov eax,edi
 mov edx,0x18
 call {readable:#x}
 test eax,eax
 jz bad
 cmp dword ptr [edi+0x14],2
 je live
 cmp dword ptr [edi+0x14],0
 jne bad

 # Match the same live objects and native terminal receipt. Do not read
 # tactical Actors here: original EndMission may already have retired them.
 cmp dword ptr [T],1
 jne bad
 cmp dword ptr [R+16],1
 jne bad
 mov eax,[B]
 cmp eax,4
 je exported
 cmp eax,6
 jne bad
exported:
 cmp [B+4],ebp
 jne bad
 cmp [B+8],esi
 jne bad
 cmp [B+64],edi
 jne bad
 mov eax,[R+20]
 cmp [B+12],eax
 jne bad
 cmp dword ptr [B+16],1
 jne bad
 cmp dword ptr [B+48],1
 jne bad
 # The original writer returns bool in AL and leaves the upper bits free.
 cmp byte ptr [B+52],1
 jne bad
 cmp dword ptr [B+60],0
 jne bad
 mov eax,[R+4]
 cmp eax,[T+76]
 jne bad
 jmp endpoints

live:
 cmp dword ptr [S],3
 jne bad
 cmp dword ptr [S+164],3
 jne bad
 cmp [S+16],ebp
 jne bad
 mov eax,[R+20]
 cmp [S+20],eax
 jne bad
 cmp byte ptr [ebp+0x7c9],1
 jne bad
endpoints:
 push ebp
 push esi
 push edi
 call {members:#x}
 pop edi
 pop esi
 pop ebp
 test eax,eax
 jz bad
 push edx
 push ecx
 call bind_membership
 add esp,8
 ret

bind_membership:
 mov esi,[esi+0xfe]
 cmp esi,[R+20]
 jne bad
 cmp esi,[FLOW+16]
 jne bad
 mov ebx,[esi+4]
 mov edx,[esi+0x248]
 mov ecx,[R+4]
 cmp dword ptr [T],1
 jne bind
 cmp ecx,[T+76]
 jne bind
 cmp [T+4],ebp
 jne bad
 mov eax,[GAME]
 cmp [T+8],eax
 jne bad
 mov eax,[R+16]
 cmp [T+16],eax
 jne bad
 cmp [T+20],esi
 jne bad
 cmp [T+24],ebx
 jne bad
 cmp [T+28],edx
 jne bad
 cmp [T+72],edi
 jne bad
 mov eax,[esp+8]
 cmp [T+104],eax
 jne bad
 mov eax,[esi+0x130]
 cmp [T+108],eax
 jne bad
 mov eax,[esp+4]
 cmp [T+112],eax
 jne bad
 mov edi,T+176
 mov esi,R+80
 mov ecx,6
 repe cmpsd
 jne bad
 mov esi,R+32
 mov ecx,12
 repe cmpsd
 jne bad
 jmp yes

bind:
 cmp dword ptr [edi+0x14],2
 jne bad
 push esi
 push edi
 mov edi,T
 mov ecx,{STATE_BYTES // 4}
 xor eax,eax
 rep stosd
 pop edi
 pop esi
 mov [T+4],ebp
 mov eax,[GAME]
 mov [T+8],eax
 mov dword ptr [T+12],CONTEXT
 mov eax,[R+16]
 mov [T+16],eax
 mov [T+20],esi
 mov [T+24],ebx
 mov [T+28],edx
 mov [T+72],edi
 mov eax,[R+4]
 mov [T+76],eax
 mov eax,[esp+8]
 mov [T+104],eax
 mov eax,[esi+0x130]
 mov [T+108],eax
 mov eax,[esp+4]
 mov [T+112],eax
 mov edi,T+176
 mov esi,R+80
 mov ecx,6
 rep movsd
 mov esi,R+32
 mov ecx,12
 rep movsd
 mov dword ptr [T],1
yes:
 mov eax,1
 ret
bad:
 xor eax,eax
 ret
''', address, 'scope')


def code(address, *, payload):
    """Pack/check a terminal signal against the accepted native Load identity.

    Both entries borrow the currently qualified Load lease. `pack` receives
    kind in EAX and a completed step in EDX. `validate` receives the readable
    payload in ESI and the already authenticated sender role in EDX (1 host,
    2 guest). The caller matches the offered step to the held World, or uses
    it to acknowledge cancellation of a refused offer with that same step.
    """
    return assemble(f'''.intel_syntax noprefix
.section .text,"ax"
.global pack,validate
.equ P,{payload:#x}
.equ R,{terminal.RESET_DATA:#x}
.equ ID,{MAGIC:#x}
.equ CONTEXT,{admission.CONTEXT}

# Use the same accepted request tuple, nonce and envelope digest as the
# existing terminal traffic. A new lobby cannot inherit a pending offer.
pack:
 pushfd
 cld
 push esi
 push edi
 push ecx
 call live_lease
 jnz refused
 mov ecx,[R+16]
 call legal
 jnz refused
 mov dword ptr [P],ID
 mov dword ptr [P+4],1
 mov [P+8],eax
 mov dword ptr [P+12],CONTEXT
 mov [P+88],edx
 lea edi,[P+16]
 mov esi,R+80
 mov ecx,6
 rep movsd
 mov esi,R+32
 mov ecx,12
 rep movsd
 jmp accepted

validate:
 pushfd
 cld
 push esi
 push edi
 push ecx
 call live_lease
 jnz refused
 cmp edx,[R+16]
 je refused
 cmp dword ptr [esi],ID
 jne refused
 cmp dword ptr [esi+4],1
 jne refused
 cmp dword ptr [esi+12],CONTEXT
 jne refused
 mov eax,[esi+8]
 mov ecx,edx
 mov edx,[esi+88]
 call legal
 jnz refused
 add esi,16
 mov edi,R+80
 mov ecx,6
 repe cmpsd
 jne refused
 mov edi,R+32
 mov ecx,12
 repe cmpsd
 jne refused
accepted:
 mov eax,1
 jmp done
refused:
 xor eax,eax
done:
 pop ecx
 pop edi
 pop esi
 popfd
 ret

live_lease:
 cmp dword ptr [R],1
 jne invalid_lease
 mov ecx,[R+24]
 test ecx,ecx
 jz invalid_lease
 cmp ecx,[R+80]
 ret
invalid_lease:
 or ecx,1
 ret

# ECX is the native carrier role, with EAX kind and EDX step. No flag from
# the peer can replace the ownership, World or terminal checks at the caller.
legal:
 test edx,edx
 jz illegal
 cmp edx,0x7fffffff
 ja illegal
 cmp ecx,1
 jne guest
 cmp eax,{EXPORTED}
 je checked
 cmp eax,{CANCELLED}
 ret
guest:
 cmp ecx,2
 jne illegal
 cmp eax,{PREPARED}
checked:
 ret
illegal:
 or ecx,1
 ret
''', address, 'pack')


def transport_code(address, *, data, framing, scope, prior_receive, prior_server, prior_callback):
    """Reuse terminal Provider authentication and a bounded deferred mailbox.

    `scope` must validate the current encounter and bind the inherited role,
    Client, Provider and Server words. `send` takes a locally authorized kind
    and step in EAX and EDX. The consumer revalidates a queued signal against
    the current Load lease and exact held step before acting on it.
    """
    original = terminal.previous
    runtime = original.runtime
    readable = roster.code()[1]['readable']
    routers = (prior_receive,prior_server,prior_callback)
    _, _, source = original.code(0x180000, *routers)
    header = source[source.index('\nprefix:'):source.index('\n# ESI=payload,')]
    header = replace_once(header, f'cmp dword ptr [esi+16],{original.MAGIC:#x}',
                          f'cmp dword ptr [esi+16],{MAGIC:#x}')
    header = replace_once(header, f'cmp ebx,{original.PACKET_BYTES}', f'cmp ebx,{PACKET_BYTES}')
    header = replace_once(header, f'mov edx,{original.PACKET_BYTES}', f'mov edx,{PACKET_BYTES}')
    header = replace_once(header, f'{original.PAYLOAD_BYTES//2<<16:#x}', f'{PAYLOAD_BYTES//2<<16:#x}')
    receive = source[source.index('\nqueue:'):source.index('\nscope:\n')]
    receive = replace_once(receive, f' mov edi,T+256\n mov ecx,{original.WORDS}',
                           f' mov edi,T+256\n mov ecx,{WORDS}')
    receive = replace_once(receive, f' mov edi,T+512\n mov ecx,{original.WORDS}',
                           f' mov edi,T+512\n mov ecx,{WORDS}')
    receive = replace_once(receive, ' cmp dword ptr [esi+8],1\n jne rejected\n call validate',
                           f' mov edx,1\n call {framing["validate"]:#x}')
    receive = replace_once(receive, ' cmp dword ptr [esi+4],1\n jne rejected',
                           ' cmp dword ptr [esi+4],1\n jne rejected\n cmp dword ptr [T+104],1\n jne rejected')
    receive = replace_once(receive, ' cmp dword ptr [P+120],1\n je rejected',
                           ' cmp dword ptr [P+120],1\n je rejected\n mov eax,[T+104]\n cmp [P+120],eax\n jne rejected')
    start = receive.index(' cmp dword ptr [esi+8],2\n')
    stop = receive.index('\nserver_prior:', start)
    receive = receive[:start] + f''' mov edx,2
 call {framing['validate']:#x}
 test eax,eax
 jz rejected
 inc dword ptr [T+64]
 call queue
 jmp consumed
''' + receive[stop:]
    source = f'''.intel_syntax noprefix
.section .text,"ax"
.global receive,server_chat,callback,send
.equ T,{data:#x}
.equ P,T+800
.equ Q,T+1024
.equ B,{handoff.DATA:#x}
.equ READABLE,terminal_readable
yes:
 mov eax,1
 ret
bad:
 xor eax,eax
 ret
send_body:
 push eax
 push edx
 call scope
 test eax,eax
 pop edx
 pop eax
 jz bad
 cmp dword ptr [T+172],0
 jne bad
 mov ecx,[T+72]
 cmp eax,{EXPORTED}
 jne live_signal
 cmp dword ptr [ecx+0x14],0
 jne bad
 cmp [B+20],edx
 jne bad
 jmp pack_signal
live_signal:
 cmp dword ptr [ecx+0x14],2
 jne bad
pack_signal:
 call {framing['pack']:#x}
 test eax,eax
 jz bad
 mov dword ptr [T+508],{PAYLOAD_BYTES//2}
 mov dword ptr [T+768],T+512
 cmp dword ptr [T+16],1
 jne send_now
 # Keep the exact bytes alive until the native Host loopback forwards them.
 mov dword ptr [T+172],1
send_now:
 inc dword ptr [T+60]
 push 0
 push 0
 push T+768
 mov ecx,[T+20]
 call 0x6347f0
 jmp yes
{header}
{receive}
'''+runtime.fx_wrapper('send','send_body')+runtime.fx_wrapper('scope',hex(scope)) \
        +runtime.fx_wrapper('terminal_readable',hex(readable))
    machine, symbols = assemble(source, address, 'send')
    if len(machine)>4096:
        raise ValueError('Bounded encounter terminal native transport required')
    return machine, symbols
