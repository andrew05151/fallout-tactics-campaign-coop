"""Coordinate original encounter exit on a held completed World step."""

from tools import campaign_encounter_admission as admission
from tools import campaign_encounter_return_signal as signal
from tools import campaign_runtime_mission_handoff as handoff
from tools import campaign_runtime_freeport as runtime
from tools import campaign_runtime_roster as roster
from tools.campaign_freeport_debrief_patch import assemble


def preflight_code(address, *, cache=None):
    """Check whether the existing complete native cache can be copied."""
    cache = handoff.previous.cache_code()[1] if cache is None else cache
    return assemble(f'''.intel_syntax noprefix
.section .text,"ax"
.global preflight
.equ B,{handoff.DATA:#x}
.equ C,{handoff.CACHE_DATA:#x}
preflight:
 cmp ecx,[0x8bc564]
 jne refused
 cmp dword ptr [B],0
 je prepare
 cmp dword ptr [B],6
 jne refused
prepare:
 cmp dword ptr [C],1
 je refused
 cmp dword ptr [C+68],0
 jne refused
 cmp dword ptr [C+84],0
 jne refused
 call {cache['prepare']:#x}
 test eax,eax
 jz refused
 # Only cancel scratch owned by this particular successful prepare.
 jmp {cache['cancel']:#x}
refused:
 xor eax,eax
 ret
''', address, 'preflight')


def recovery_code(address, *, data, boundary, coordinator, permission,
                  hold=0x4fc800, readable=None):
    """Borrow and recover only the native End hold on a refused Host exit.

    `arm` runs in the original physical callback before its timer fields are
    zeroed. `qualified` verifies the same receipt during EndMission. A return
    after roster conversion, or after a Guest saw Host export, stays held.
    """
    readable = roster.code()[1]['readable'] if readable is None else readable
    return assemble(f'''.intel_syntax noprefix
.section .text,"ax"
.global arm,qualified,reject
.equ X,{data:#x}
.equ D,{boundary:#x}
.equ U,{coordinator:#x}
.equ B,{handoff.DATA:#x}
.equ R,{signal.terminal.RESET_DATA:#x}

# X: armed0, World4, Game8, reset epoch12, live step16, two packed
# original timer objects at 20 and 33, Manager48, expected End depth52.
arm:
 call {permission:#x}
 test eax,eax
 jz bad
 cmp byte ptr [ebp+0x2da],0
 jne bad
 mov eax,[ebp+0x2db]
 inc eax
 cmp eax,1
 ja bad
 mov [X+52],eax
 cmp byte ptr [esi+0x1be],1
 jne bad
 mov eax,[0x8bdd2c]
 mov [X+48],eax
 mov [X+4],ebp
 mov [X+8],esi
 mov eax,[D+20]
 mov [X+12],eax
 mov eax,[D+24]
 mov [X+16],eax
 mov edi,X+20
 lea esi,[esi+0x1be]
 mov ecx,13
 rep movsb
 mov esi,[X+8]
 add esi,0x19d
 mov ecx,13
 rep movsb
 mov esi,[X+8]
 mov dword ptr [X],1
 jmp yes

qualified:
 call {permission:#x}
 test eax,eax
 jz bad
 cmp dword ptr [X],1
 jne bad
 cmp [X+4],ebp
 jne bad
 cmp [X+8],esi
 jne bad
 mov eax,[0x8bdd2c]
 cmp eax,[X+48]
 jne bad
 mov edx,0x18
 call {readable:#x}
 test eax,eax
 jz bad
 mov eax,[X+48]
 cmp dword ptr [eax+0x14],2
 jne bad
 mov eax,[D+20]
 cmp eax,[X+12]
 jne bad
 mov eax,[D+24]
 cmp eax,[X+16]
 jne bad
 jmp yes

reject:
 cmp dword ptr [R+16],1
 jne bad
 mov esi,[0x8bc384]
 mov ebp,[0x8bc564]
 call qualified
 test eax,eax
 jz bad
 mov eax,[D+20]
 cmp eax,[U]
 jne bad
 mov eax,[D+24]
 cmp eax,[U+4]
 jne bad
 mov eax,[X+52]
 cmp [ebp+0x2db],eax
 jne bad
 cmp byte ptr [esi+0x1be],0
 jne bad
 cmp byte ptr [esi+0x19d],0
 jne bad
 mov eax,[B]
 cmp eax,0
 je restore
 cmp eax,6
 je restore
 cmp eax,13
 jne bad
 # A scratch-cache refusal precedes the first roster conversion and write.
 cmp [B+4],ebp
 jne bad
 cmp [B+8],esi
 jne bad
 mov eax,[D+24]
 cmp [B+20],eax
 jne bad
 cmp dword ptr [B+48],0
 jne bad
 mov dword ptr [B],0
restore:
 lea edi,[esi+0x1be]
 mov esi,X+20
 mov ecx,13
 rep movsb
 mov edi,[X+8]
 add edi,0x19d
 mov ecx,13
 rep movsb
 mov eax,[D+24]
 mov [U+20],eax
 mov dword ptr [X],0
 mov dword ptr [D],2
 mov ecx,ebp
 push 0
 call {hold:#x}
yes:
 mov eax,1
 ret
bad:
 xor eax,eax
 ret
''', address, 'arm')


def notify_code(address, *, boundary, transport, send):
    """Submit the verified Host writer step on the current retained lane."""
    source = f'''.intel_syntax noprefix
.section .text,"ax"
.global notify
.equ D,{boundary:#x}
.equ T,{transport:#x}
.equ R,{signal.terminal.RESET_DATA:#x}
body:
 cmp dword ptr [R+16],1
 jne wait
 cmp dword ptr [D],3
 jne wait
 mov eax,[D+20]
 cmp eax,[R+4]
 jne wait
 cmp eax,[T+76]
 jne wait
 mov edx,[D+24]
 cmp edx,[T+116]
 je sent
 mov eax,{signal.EXPORTED}
 call {send:#x}
 test eax,eax
 jz wait
 mov edx,[D+24]
 mov [T+116],edx
sent:
 mov eax,1
 ret
wait:
 xor eax,eax
 ret
'''+runtime.fx_wrapper('notify','body')
    return assemble(source, address, 'notify')


def code(address, *, data, boundary, transport, scope, validate, send, preflight,
         clock=0x7fc14c, wait_ms=5000):
    """Return 0 to hold, 1 to permit this step, -1 to cancel before export.

    The Host alone can abandon an unanswered offer. The Guest can abandon
    its attempt only before sending PREPARED or when the Host cancels it.
    Call with the same receipt even while idle so the Host can cancel late
    offers. `preflight` may use the existing scratch cache, but may not
    change the live World or player records.
    """
    if type(wait_ms) is not int or not 1 <= wait_ms <= 30000:
        raise ValueError('Bounded native encounter response wait required')
    return assemble(f'''.intel_syntax noprefix
.section .text,"ax"
.global poll
.equ D,{boundary:#x}
.equ U,{data:#x}
.equ T,{transport:#x}
.equ WORLD,0x8bc564
.equ CONTEXT,{admission.WORLD_CONTEXT:#x}
.equ WAIT_MS,{wait_ms}

# U: reset epoch0, held step4, local preflight8 (1 bad, 2 good),
# start time12, Guest preparation sent16, pending Host rollback step20.
# Mailbox is owned for the entire read. Native send uses a separate buffer.
poll:
 cmp ecx,D
 jne wait
 cmp dword ptr [CONTEXT],{admission.CONTEXT}
 jne wait
 cmp dword ptr [D],1
 je body
 cmp dword ptr [U+20],0
 jne body
 cmp dword ptr [T+136],1
 jne wait
body:
 call {scope:#x}
 test eax,eax
 jz lost_scope
 cmp dword ptr [U+20],0
 jne rollback
 cmp dword ptr [D],1
 jne passive
 mov eax,[D+20]
 cmp eax,[T+76]
 jne wait
 mov edx,[D+24]
 test edx,edx
 jle wait
 cmp eax,[U]
 jne local_new
 cmp edx,[U+4]
 je local_result
local_new:
 mov [U],eax
 mov [U+4],edx
 mov dword ptr [U+8],1
 mov dword ptr [U+16],0
 call dword ptr [{clock:#x}]
 mov [U+12],eax
 mov ecx,[D+4]
 call {preflight:#x}
 test eax,eax
 jz local_result
 mov dword ptr [U+8],2
local_result:
 cmp dword ptr [T+16],1
 je host
 cmp dword ptr [U+8],2
 jne cancel
 cmp dword ptr [U+16],0
 jne guest_receive
 mov eax,{signal.PREPARED}
 mov edx,[D+24]
 call {send:#x}
 test eax,eax
 jz guest_unsent
 mov dword ptr [U+16],1
guest_receive:
 call take
 jz wait
 mov edx,[T+256+88]
 mov ecx,[T+256+8]
 call drop
 cmp edx,[D+24]
 jne wait
 cmp ecx,{signal.CANCELLED}
 je cancel
 cmp ecx,{signal.EXPORTED}
 je permit
 jmp wait
guest_unsent:
 call expired
 jae cancel
 jmp wait

host:
 call take
 jz host_no_mail
 mov edx,[T+256+88]
 cmp edx,[D+24]
 jne refuse
 cmp dword ptr [U+8],2
 jne refuse
 call drop
 jmp permit
host_no_mail:
 cmp dword ptr [U+8],2
 jne cancel
 call expired
 jae cancel
 jmp wait

# A Host that never committed may decline a late offer after it has already
# completed that step. Future offers remain queued until local progress has
# reached or refused that step. Cancellation echoes the offered Guest step.
passive:
 cmp dword ptr [T+16],1
 jne wait
 cmp dword ptr [D],3
 je wait
 call take
 jz wait
 mov edx,[T+256+88]
 mov eax,[WORLD]
 cmp [eax+0x2eb],edx
 jb defer
refuse:
 mov eax,{signal.CANCELLED}
 call {send:#x}
 test eax,eax
 jz defer
 call drop
 cmp dword ptr [D],1
 je cancel
 jmp wait
defer:
 mov dword ptr [T+136],1
 jmp wait

rollback:
 mov eax,[T+76]
 cmp eax,[U]
 jne rollback_clear
 cmp dword ptr [T+16],1
 jne rollback_clear
 mov eax,{signal.CANCELLED}
 mov edx,[U+20]
 call {send:#x}
 test eax,eax
 jz wait
rollback_clear:
 mov dword ptr [U+20],0
 jmp wait

# Protect against stale local scratch after a disconnected/retired scope.
# A Guest that has submitted PREPARED can no longer resume unilaterally.
lost_scope:
 cmp dword ptr [D],1
 jne wait
 cmp dword ptr [U+16],1
 jne cancel
 mov eax,[D+20]
 cmp eax,[U]
 jne cancel
 mov eax,[D+24]
 cmp eax,[U+4]
 jne cancel
 jmp wait
expired:
 call dword ptr [{clock:#x}]
 sub eax,[U+12]
 cmp eax,WAIT_MS
 ret

# ZF is clear only with a readable, still current, opposite-role signal.
take:
 mov eax,1
 mov edx,2
 lock cmpxchg [T+136],edx
 jne empty
 mov edx,3
 sub edx,[T+16]
 mov esi,T+256
 call {validate:#x}
 test eax,eax
 jnz taken
 call drop
empty:
 xor eax,eax
taken:
 ret
drop:
 mov dword ptr [T+136],0
 ret
cancel:
 mov eax,-1
 ret
permit:
 mov eax,1
 ret
wait:
 xor eax,eax
 ret
''', address, 'poll')
