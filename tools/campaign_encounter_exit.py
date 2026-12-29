"""Original landscape exit routing for the paired native return candidate.

The downstream preflight must attest that both peers can complete the native
terminal transaction. This module emits the routing code without installing it.
"""
import re

from tools import campaign_bunker_exit as shared
from tools import campaign_debrief_patch as debrief
from tools import campaign_encounter_admission as admission
from tools import campaign_runtime_mission_handoff as handoff
from tools import campaign_runtime_rockfalls_terminal as terminal
from tools import campaign_runtime_rockfalls_entry as entry
from tools import campaign_runtime_roster as roster
from tools.campaign_freeport_debrief_patch import assemble, replace_once


SITE = 0x47a6a6
ORIGINAL_CONTINUE = 0x47a6ac
ORIGINAL_LEAVE = 0x47a8a3
WAIT_FOR_GRID = 0x47a8e3
STEP_SITE, STEP_BYTES = 0x4fc163, bytes.fromhex('84db0f843dffffff')
TICK_SITE = 0x4fbf76


def members_code(address, *, readable=None):
    """Borrow the existing two-member check without borrowing debrief state.

    The physical gate already qualified ESI as the current Game. This
    preflight checks its current Client and two active participant rows. It
    does not grant permission to consume the terminal transaction. On success,
    EDX is the other member ID and ECX packs the own and other native slots in
    the low and high nibble respectively.
    """
    readable = roster.code()[1]['readable'] if readable is None else readable
    start = debrief.ASM.index('\nmembers:\n')
    stop = debrief.ASM.index('\ninvalid:\n', start)
    member_check = debrief.ASM[start:stop]
    scratch = {44: 0, 48: 4, 52: 8, 56: 12, 60: 16}
    member_check = re.sub(r'\[D\+(\d+)\]', lambda m: f'[esp+{scratch[int(m[1])]}]', member_check)
    member_check = member_check.replace('call readable', f'call {readable:#x}')
    member_check = replace_once(member_check, ' mov [esp+4],eax\n jmp members_next',
        ' mov [esp+4],eax\n mov eax,[esi+0x39]\n mov [esp+24],eax\n jmp members_next')
    member_check = replace_once(member_check, 'members_own:\n',
        'members_own:\n mov eax,[esi+0x39]\n mov [esp+20],eax\n')
    member_check = replace_once(member_check, ' mov eax,1\n ret', ''' mov edx,[esp+4]
 mov ecx,[esp+24]
 shl ecx,4
 or ecx,[esp+20]
 mov eax,1
 jmp done''')
    return assemble(f'''.intel_syntax noprefix
.section .text,"ax"
.global paired_members
.equ LOAD_LEASE,{terminal.RESET_DATA:#x}
.equ FLOW,0xd0e000
paired_members:
 sub esp,28
 mov eax,[esi+0xfe]
 cmp dword ptr [LOAD_LEASE],1
 jne invalid
 cmp eax,[LOAD_LEASE+20]
 jne invalid
 cmp eax,[FLOW+16]
 jne invalid
 mov ecx,[LOAD_LEASE+24]
 test ecx,ecx
 jz invalid
 cmp ecx,[LOAD_LEASE+80]
 jne invalid
 mov edx,0x24c
 call {readable:#x}
 test eax,eax
 jz invalid
 mov eax,[esi+0xfe]
 cmp dword ptr [eax],0x824ec0
 jne invalid
 cmp dword ptr [eax+9],0x824d34
 jne invalid
 mov [esp],eax
 mov edi,eax
 mov esi,[edi+4]
 cmp dword ptr [LOAD_LEASE+16],1
 je host
 cmp dword ptr [LOAD_LEASE+16],2
 jne invalid
 cmp dword ptr [FLOW+4],3
 jne invalid
 cmp byte ptr [edi+0x10b],38
 jne invalid
 cmp word ptr [edi+0x138],8
 jne invalid
 cmp dword ptr [edi+0x130],1
 jbe invalid
 cmp dword ptr [edi+0x248],0
 jne invalid
 mov eax,esi
 mov edx,0x54
 call {readable:#x}
 test eax,eax
 jz invalid
 cmp dword ptr [esi],0x832aa4
 jne invalid
 cmp [esi+0x48],edi
 jne invalid
 jmp members
host:
 cmp dword ptr [FLOW+4],1
 jne invalid
 cmp byte ptr [edi+0x10b],1
 jne invalid
 cmp word ptr [edi+0x138],1
 jne invalid
 cmp dword ptr [edi+0x130],1
 jne invalid
 mov eax,esi
 mov edx,0x2c
 call {readable:#x}
 test eax,eax
 jz invalid
 cmp dword ptr [esi],0x83366c
 jne invalid
 cmp [esi+0x28],edi
 jne invalid
 mov eax,[edi+0x248]
 cmp eax,[FLOW+104]
 jne invalid
 mov edx,0xef
 call {readable:#x}
 test eax,eax
 jz invalid
 mov eax,[edi+0x248]
 cmp dword ptr [eax],0x825260
 jne invalid
{member_check}
invalid:
 xor eax,eax
done:
 add esp,28
 ret
''', address, 'paired_members')


def code(address, preflight, *, readable=None, validate=None, placement=None,
         ordinary=ORIGINAL_CONTINUE, leave=ORIGINAL_LEAVE, wait=WAIT_FOR_GRID):
    """Keep the native callback and require readiness before clearing timers.

    Preflight runs synchronously with the restored native ESI Game and EBP
    World. It must not mutate the Game, World, campaign or player rosters.
    """
    _, validators = roster.code()
    if readable is None:
        readable = validators['readable']
    if validate is None:
        validate = validators['validate']
    if placement is None:
        _, placement_code, _ = shared.code(export_placement=True)
        placement = placement_code['party_placement']
    return assemble(f'''.intel_syntax noprefix
.section .text,"ax"
.global physical_exit,local_placement
.equ ACCEPTED,{entry.ADMISSION:#x}

physical_exit:
 pushfd
 cmp dword ptr [{admission.WORLD_CONTEXT:#x}],{admission.CONTEXT}
 jne ordinary
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 mov [esp+512],ebp
 fninit
 fldcw [esp]
 cld
 call local_placement
 test eax,eax
 jz qualified_wait
 call {preflight:#x}
 test eax,eax
 jnz qualified_exit
qualified_wait:
 fxrstor [esp]
 mov esp,[esp+512]
 popad
 popfd
 jmp {wait:#x}
qualified_exit:
 fxrstor [esp]
 mov esp,[esp+512]
 popad
 popfd
 jmp {leave:#x}
ordinary:
 popfd
 mov ebx,[0x8bc564]
 jmp {ordinary:#x}

local_placement:
 cmp dword ptr [{admission.WORLD_CONTEXT:#x}],{admission.CONTEXT}
 jne not_ready
 cmp dword ptr [0x948000],1
 jne not_ready
 cmp dword ptr [ACCEPTED],3
 jne not_ready
 cmp dword ptr [ACCEPTED+164],3
 jne not_ready
 cmp esi,[0x8bc384]
 jne not_ready
 mov eax,esi
 mov edx,0x1cb
 call {readable:#x}
 test eax,eax
 jz not_ready
 cmp dword ptr [esi],0x801ac8
 jne not_ready
 mov eax,[esi+0xfe]
 cmp eax,[0xd0e010]
 jne not_ready
 cmp eax,[ACCEPTED+20]
 jne not_ready
 mov ebp,[0x8bc564]
 cmp ebp,[ACCEPTED+16]
 jne not_ready
 call {validate:#x}
 test eax,eax
 jz not_ready
 mov eax,[0x8bdd2c]
 mov edx,0x18
 call {readable:#x}
 test eax,eax
 jz not_ready
 mov eax,[0x8bdd2c]
 cmp dword ptr [eax+0x14],2
 jne not_ready
 call {placement:#x}
 test eax,eax
 jz not_ready
 mov esi,[0x8bc384]
 mov ebp,[0x8bc564]
 mov eax,1
 ret
not_ready:
 xor eax,eax
 ret
''', address, 'physical_exit')


def boundary_code(address, *, state, placement, members, poll, prior_tick,
                  mailbox=None, rollback=None, defeat_guard=None,
                  step_done=0x4fc16b, step_more=0x4fc0a8,
                  tick_done=0x4fc178):
    """Capture a complete simulation step and consume only a paired exit permit.

    `step` replaces TEST BL and its branch after the native step increments
    World+0x2eb. `tick` precedes the next update. `poll` receives the private
    receipt in ECX and returns 0 to wait or 1 to permit this exact step. The
    host waits for accepted peer preflight. The guest waits for confirmed host
    export. A coordinated cancellation before export returns -1. The callback
    may neither advance simulation nor rebind the current encounter. When a
    mailbox is present, also give late notices to the current passive scope.
    """
    if (mailbox is None) != (rollback is None):
        raise ValueError('Native idle poll requires both signal sources')
    defeat_check = '' if defeat_guard is None else f'''
 call {defeat_guard:#x}
 test eax,eax
 jnz retired
'''
    idle_poll = '' if mailbox is None else f'''
 cmp dword ptr [CONTEXT],ENCOUNTER
 jne false
 cmp dword ptr [{mailbox:#x}],1
 je idle_ready
 cmp dword ptr [{rollback:#x}],0
 je false
idle_ready:
 cmp dword ptr [D+28],0
 jne true
 call poll_receipt
'''
    return assemble(f'''.intel_syntax noprefix
.section .text,"ax"
.global step,tick,permission
.equ D,{state:#x}
.equ LOAD,{terminal.RESET_DATA:#x}
.equ CONTEXT,{admission.WORLD_CONTEXT:#x}
.equ ENCOUNTER,{admission.CONTEXT}
.equ WORLD,0x8bc564
.equ GAME,0x8bc384
.equ CLIENT,0xd0e010

# D: phase0, World4, Game8, Client12, load sequence16, load epoch20,
# completed step24, polling28. Phase2 is a cancelled grid attempt and stays
# disarmed until a later synchronized step sees the party leave the grid.
step:
 pushfd
 pushad
 call step_body
 test eax,eax
 jnz step_stop
 popad
 popfd
 test bl,bl
 jz {step_more:#x}
 jmp {step_done:#x}
step_stop:
 popad
 popfd
 test bl,bl
 jmp {step_done:#x}

step_body:
 cmp dword ptr [CONTEXT],ENCOUNTER
 jne false
 cmp esi,[WORLD]
 jne false
 cmp dword ptr [D],0
 je check_placement
 call same_encounter
 jz already_bound
 mov dword ptr [D],0
already_bound:
 cmp dword ptr [D],3
 je true
 cmp dword ptr [D],1
 je true
check_placement:{defeat_check}
 mov esi,[GAME]
 call protected_placement
 test eax,eax
 jz off_grid
 cmp dword ptr [D],2
 je false
 mov eax,[CLIENT]
 mov [D+12],eax
 mov [D+4],ebp
 mov [D+8],esi
 mov eax,[LOAD+24]
 mov [D+16],eax
 mov eax,[LOAD+4]
 mov [D+20],eax
 mov eax,[ebp+0x2eb]
 mov [D+24],eax
 mov dword ptr [D+28],0
 mov dword ptr [D],1
 jmp true
off_grid:
 mov dword ptr [D],0
 jmp false

# Keep FP/SSE state intact around the original grid and membership helpers.
protected_placement:
 sub esp,544
 mov eax,esp
 and esp,-16
 fxsave [esp]
 mov [esp+512],eax
 fninit
 fldcw [esp]
 cld
 call {placement:#x}
 test eax,eax
 jz placement_done
 cmp dword ptr [D],2
 je placement_done
 cmp byte ptr [esi+0x1be],1
 jne placement_ineligible
 # The live Host World can retain the original release baseline -1.
 cmp byte ptr [ebp+0x2da],0
 jne placement_ineligible
 mov eax,[ebp+0x2db]
 inc eax
 cmp eax,1
 ja placement_ineligible
 push ebp
 push esi
 call {members:#x}
 pop esi
 pop ebp
 jmp placement_done
placement_ineligible:
 xor eax,eax
placement_done:
 fxrstor [esp]
 mov esp,[esp+512]
 add esp,544
 ret

tick:
 pushfd
 pushad
 call tick_body
 test eax,eax
 jnz tick_stop
 popad
 popfd
 jmp {prior_tick:#x}
tick_stop:
 popad
 popfd
 jmp {tick_done:#x}

tick_body:
 cmp esi,[WORLD]
 jne false
 cmp dword ptr [D],0
 je idle_tick
 call same_encounter
 jne retired
 cmp dword ptr [D],2
 je idle_tick
 mov eax,[esi+0x2eb]
 cmp eax,[D+24]
 jne retired
 cmp dword ptr [D],3
 je true{defeat_check}
 cmp dword ptr [D+28],0
 jne true
 call poll_receipt
 push eax
 call same_encounter
 pop eax
 jne retired
 mov edx,[WORLD]
 mov edx,[edx+0x2eb]
 cmp edx,[D+24]
 jne retired
 cmp eax,-1
 je cancelled
 cmp eax,1
 jne true
 mov dword ptr [D],3
 jmp true

idle_tick:{defeat_check}{idle_poll}
 jmp false

poll_receipt:
 mov dword ptr [D+28],1
 sub esp,544
 mov eax,esp
 and esp,-16
 fxsave [esp]
 mov [esp+512],eax
 fninit
 fldcw [esp]
 cld
 mov ecx,D
 call {poll:#x}
 fxrstor [esp]
 mov esp,[esp+512]
 add esp,544
 mov dword ptr [D+28],0
 ret
cancelled:
 mov dword ptr [D],2
 jmp false
retired:
 mov dword ptr [D],0
 jmp false

# Actual timer callback arrives while this World is still held. Its local
# timestamp carries no permission and cannot substitute for the peer result.
permission:
 cmp dword ptr [D],3
 jne false
 call same_encounter
 jne false
 cmp ebp,[D+4]
 jne false
 cmp esi,[D+8]
 jne false
 mov eax,[ebp+0x2eb]
 cmp eax,[D+24]
 jne false
 jmp true

same_encounter:
 cmp dword ptr [CONTEXT],ENCOUNTER
 jne compared
 mov edx,[WORLD]
 cmp edx,[D+4]
 jne compared
 mov edx,[GAME]
 cmp edx,[D+8]
 jne compared
 mov edx,[CLIENT]
 cmp edx,[D+12]
 jne compared
 mov edx,[LOAD+24]
 cmp edx,[D+16]
 jne compared
 mov edx,[LOAD+4]
 cmp edx,[D+20]
compared:
 ret
true:
 mov eax,1
 ret
false:
 xor eax,eax
 ret
''', address, 'step')


def handoff_code(address, *, phase, placement, members, permission, reject, previous, notify=None):
    """Compose the existing survivor merge, writer observer and map lifecycle.

    The authenticated permit is specific to the completed step. `reject` runs
    only before any roster conversion and owns recovery of the native End
    hold and timers. Cache failures after the first conversion still use the
    existing fail-closed route. `notify` publishes only the verified Host
    export, from the original map entry or its still-active window.
    """
    # The scope placeholder must remain distinct even if a test places its
    # permit at the original Bunker scope address used in the source anchors.
    scope_placeholder = 0x7e000010
    barrier = dict(scope=scope_placeholder, body_context=placement, body_same_context=permission,
                   body_members=members, body_same_members=members)
    _, _, source = handoff.code(barrier, old_symbols=previous)
    source = source.replace('cmp dword ptr [0xd02000],2',
                            f'cmp dword ptr [{admission.WORLD_CONTEXT:#x}],{admission.CONTEXT}')
    source = source.replace(f'[{handoff.debrief.DATA+32:#x}]', f'[{phase:#x}]')
    source = replace_once(source,
        f' call {scope_placeholder:#x}\n test eax,eax\n jz handoff_plain\n call ending_ready',
        f''' cmp dword ptr [{admission.WORLD_CONTEXT:#x}],{admission.CONTEXT}
 jne handoff_plain
 call ending_ready''')
    source = replace_once(source,
        f' call {members:#x}\n test eax,eax\n jz no\n mov dword ptr [B+76],3',
        ' mov dword ptr [B+76],3')
    source = replace_once(source,
        f''' sub esp,8
 mov dword ptr [esp],0
 mov dword ptr [esp+4],0x101
 mov ecx,esp
 call {handoff.debrief.extraction.ADDRESS:#x}
 add esp,8''', f''' mov esi,[B+8]
 call {placement:#x}''')
    source = replace_once(source,
        'handoff_hold:\n mov dword ptr [B+60],1\n pop ebp',
        f'handoff_hold:\n mov dword ptr [B+60],1\n call {reject:#x}\n pop ebp')
    if notify is not None:
        source = replace_once(source, ' push ebp\n call present_map\n pop ebp',
            f' push ebp\n call {notify:#x}\n call present_map\n pop ebp')
        source = replace_once(source, ' mov dword ptr [esp+28],1\n jmp active_done',
            f' call {notify:#x}\n mov dword ptr [esp+28],1\n jmp active_done')
    source = source[:source.index('\nending_ready:')] + f'''
ending_ready:
 mov esi,[0x8bc384]
 call {placement:#x}
 test eax,eax
 jz no
 call {permission:#x}
 test eax,eax
 jz no
 jmp {members:#x}
'''
    machine, symbols = assemble(source, address, 'handoff')
    if len(machine) > 8192:
        raise ValueError('Bounded encounter terminal handoff required')
    return machine, symbols, source
