"""Alpha 3.3 layer 41: the committed paired encounter exit runs the special's own exit triggers once, so their authored campaign variables are recorded again.

Defect (Sol, build35 verdict; reproduced from the original maps): layer 40 makes ``All Alive at Exit Grid`` false in every co-op encounter, so the one trigger that carries it never
fires.  In thirteen of the fourteen admitted specials that trigger also writes campaign variables before ``End Mission``: ``CVAR_Zxx_VISITED`` (Z02-Z08, Z10, Z11, Z15, Z19, Z23,
Z26), ``CVAR_Z02_MORTE`` and ``CVAR_Z08_RIDDICK``; Z08 carries a second variable-only trigger with the same condition.  Original Bunker Beta (``bunker03.mis``, trigger
``CVAR_Z08_RIDDICK``) reads ``CVAR_Z08_RIDDICK == TRUE`` to add ``mis_z08`` (Riddick) to the recruit pool: a build35 campaign that leaves Z08 never unlocks him.

Engine facts this layer relies on (disassembly of the accepted image, ``poc/alpha33/CAMPAIGN_FIDELITY_INVESTIGATION.md``):

* triggers live in the World's manager (``World+0x30d``; list sentinel ``[World+0x311]``, node ``+0`` next, ``+8`` trigger) and are polled once per game second (``0x679050``);
  a trigger's conditions are a list at ``+0x1d``, ``+0xc`` is "preserve", ``+0x2b`` the fired count (a one-shot with a count above zero is inert);
* ``0x679150`` is the engine's own "evaluate this trigger now" (its event dispatcher ``0x67a760`` calls it): conditions, then every action through the native action runner;
* ``End Mission -> World Map`` (``0x680b60``) arms the script exit timer ``GameMain+0x19d``, whose handler (``0x47a630``) zeroes both exit timers and calls the mission ending
  ``0x6a2410`` with no agreement between the two games (the stranding layer 40 removed);
* the paired exit commits in the engine's exit-grid handler: the accepted co-op boundary jumps to the native leave block ``0x47a8a3``, which zeroes the timers and calls
  ``0x6a2410`` at ``0x47a8de``.  The campaign export, the cache and the history are produced inside that call.

Correction, three re-pointed instructions and one page; layer 40 and every accepted page are unchanged:

* ``0x47a8de`` (``call 0x6a2410`` of the leave block): in co-op mode, context 4, first walk the World's triggers; each one that carries ``All Alive at Exit Grid`` for exactly
  Player 1 and has not fired is evaluated by the engine's ``0x679150`` with a latch set (``S`` = the World).  Then the original call target runs with its registers.
* ``0x6949b0`` (the condition, layer 40's router head): with the latch set for the current World that condition is true for exactly Player 1.  The paired placement has just been
  agreed by both games, which is the co-op meaning of the script's exit condition.  Without the latch the route is layer 40's (false in an encounter), so the periodic poll still
  can never end the map.  Every other condition of the trigger (Z08's Player 2 test) is the native one.
* ``0x680b60`` (``End Mission`` action): with the latch set it does nothing, because the mission is already ending through the agreed exit.  Without the latch it is the native action.

The trigger's own ``Set Variable`` actions therefore run through the native action code, with the authored names and values, on each game at its own committed exit, before the
ending publishes anything.  A one-shot that ran to completion gets the native fired count, so it cannot run twice (a refused ending that is retried, or a saved revisit).
Nothing is written for a map without such a trigger (T01-T04, the landscapes, Z01's exit, which has no variable).

``S`` (``0x1551f00``, zero-filled writable ``.bsavdat``, never saved): +0 the latch (the World whose exit triggers are being evaluated, else 0).
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, CONTEXT, WORLD = 0x948000, 0xd02000, 0x8bc564
ENCOUNTER = 4
S, S_BYTES = 0x1551f00, 16
READABLE = 0xd0f86e                              # readable(EAX, EDX) -> EAX; preserves ECX and EDX
EVALUATE_NOW = 0x679150                          # thiscall bool Trigger::evaluate-now (AL = 0: a one-shot ran to completion)
EXIT_CONDITION_VTABLE = 0x82c22c                 # "All Alive at Exit Grid"
PLAYER_ONE = 0x0101                              # the condition's selector at +4: one entry, player 1
MANAGER_LIST, TRIGGER_BYTES = 0x311, 0x2f        # [World+0x311] = list sentinel of the trigger manager at World+0x30d
LEAVE_SITE, LEAVE_OLD, ENDING = 0x47a8de, bytes.fromhex('e82d7b2200'), 0x6a2410          # call 0x6a2410
CONDITION_SITE, CONDITION_BYTES = 0x6949b0, 6    # jmp <layer 40> ; nop
END_SITE, END_OLD, END_NEXT = 0x680b60, bytes.fromhex('6aff68e1c37e00'), 0x680b67       # push -1 ; push 0x7ec3e1
LAYER40_HEAD = bytes.fromhex('9c833d0080940001')  # layer 40's page: pushfd ; cmp dword [0x948000],1
CONTEXT_BYTES = {
    0x47a8a3: bytes.fromhex('33c033c98986c3010000'),                    # the leave block: xor eax,eax ; xor ecx,ecx ; mov [esi+0x1c3],eax
    0x47a8d8: bytes.fromhex('8b0d2cdd8b00'),                                 # mov ecx,[0x8bdd2c]
    0x47a8e3: bytes.fromhex('5f5e5d5b83c414c20400'),                         # the handler's return
    END_NEXT: bytes.fromhex('64a100000000'),                                 # End Mission continues: mov eax,fs:[0]
    EVALUATE_NOW: bytes.fromhex('535556578bf98a472584c07514e8'),            # push ebx/ebp/esi/edi ; mov edi,ecx ; mov al,[edi+0x25] ; test ; jne ; call conditions
    0x679c50: bytes.fromhex('56578bf98b472185c0'),                           # conditions: the list at +0x1d, its count at +0x21
    0x679050: bytes.fromhex('5355568bf1578a460c84c0750b8b462b85c0'),         # periodic update: a one-shot ([+0xc] == 0) with [+0x2b] > 0 is skipped
    0x82c22c + 0x20: bytes.fromhex('b0496900'),                              # the condition vtable's evaluate slot is 0x6949b0
    0x82b2e0 + 0x3c: bytes.fromhex('600b6800'),                              # the End Mission vtable's execute slot is 0x680b60
    0x4fc257: bytes.fromhex('8d8b0d030000e8'),                               # the World step: lea ecx,[ebx+0x30d] ; call <manager update>
    READABLE: bytes.fromhex('51523d00000100'),
}
# Literal constant (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((LEAVE_SITE, 5), (CONDITION_SITE, CONDITION_BYTES), (END_SITE, 7))


def previous(raw):
    """Verify every native fact and return (the ending the leave block calls, the accepted condition route)."""
    for address, expected in ((LEAVE_SITE, LEAVE_OLD), (END_SITE, END_OLD), *CONTEXT_BYTES.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact native script-outcome bytes required at {address:#x}')
    at = offset(raw, CONDITION_SITE, CONDITION_BYTES)
    if raw[at] != 0xe9 or raw[at + 5] != 0x90:
        raise ValueError('Exact re-pointed exit condition entry required')
    route = hotfix.jump_target(raw, CONDITION_SITE)
    where = offset(raw, route, len(LAYER40_HEAD))
    if raw[where:where + len(LAYER40_HEAD)] != LAYER40_HEAD:
        raise ValueError('Exact layer 40 exit condition route required')              # also refuses a second application
    at = offset(raw, S, S_BYTES)
    if any(raw[at:at + S_BYTES]):
        raise ValueError('Zero-filled script-outcome latch required')
    return hotfix.jump_target(raw, LEAVE_SITE), route


def source(ending, route):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global leave,condition,end_mission,outcome
.equ S,{S:#x}
.equ WORLD,{WORLD:#x}

# Replaces "call <ending>" in the engine's exit-grid leave block.  ECX = the campaign manager; the ending sees the registers and the stack it always saw.
leave:
 pushfd
 cmp dword ptr [{COOP:#x}],1
 jne leave_now
 cmp dword ptr [{CONTEXT:#x}],{ENCOUNTER}
 jne leave_now
 pushad
 cld
 call outcome
 popad
leave_now:
 popfd
 jmp {ending:#x}

# Every unfired trigger that carries the exit condition for exactly Player 1 is evaluated once by the engine, with the latch set.
outcome:
 mov dword ptr [S],0
 mov eax,[WORLD]
 mov edx,0x800
 call {READABLE:#x}
 test eax,eax
 jz finished
 mov ebx,[WORLD]
 mov esi,[ebx+{MANAGER_LIST:#x}]
 mov eax,esi
 mov edx,12
 call {READABLE:#x}
 test eax,eax
 jz finished
 mov edi,[esi]
 mov ebp,4096
trigger:
 cmp edi,esi
 je finished
 dec ebp
 js finished
 mov eax,edi
 mov edx,12
 call {READABLE:#x}
 test eax,eax
 jz finished
 mov ecx,[edi+8]
 mov eax,ecx
 mov edx,{TRIGGER_BYTES:#x}
 call {READABLE:#x}
 test eax,eax
 jz next_trigger
 cmp byte ptr [ecx+0xc],0
 jne candidate
 cmp dword ptr [ecx+0x2b],0
 jg next_trigger
candidate:
 call exit_script
 test eax,eax
 jz next_trigger
 push ecx
 mov [S],ebx
 call {EVALUATE_NOW:#x}
 mov dword ptr [S],0
 pop ecx
 test al,al
 jnz next_trigger
 # A one-shot that ran to completion: the native fired count (the manager's own pass unlinks such a trigger; its update skips this state).
 mov dword ptr [ecx+0x2b],1
next_trigger:
 mov edi,[edi]
 jmp trigger
finished:
 mov dword ptr [S],0
 ret

# ECX = a readable trigger (preserved).  EAX = 1 when one of its conditions is "All Alive at Exit Grid" for exactly Player 1.
exit_script:
 push esi
 push edi
 push ebp
 push ecx
 mov esi,[ecx+0x1d]
 mov eax,esi
 mov edx,12
 call {READABLE:#x}
 test eax,eax
 jz no_script
 mov edi,[esi]
 mov ebp,64
condition_node:
 cmp edi,esi
 je no_script
 dec ebp
 js no_script
 mov eax,edi
 mov edx,12
 call {READABLE:#x}
 test eax,eax
 jz no_script
 mov ecx,[edi+8]
 mov eax,ecx
 mov edx,8
 call {READABLE:#x}
 test eax,eax
 jz no_script
 cmp dword ptr [ecx],{EXIT_CONDITION_VTABLE:#x}
 jne next_condition
 cmp word ptr [ecx+4],{PLAYER_ONE:#x}
 jne next_condition
 mov eax,1
 jmp script_done
next_condition:
 mov edi,[edi]
 jmp condition_node
no_script:
 xor eax,eax
script_done:
 pop ecx
 pop ebp
 pop edi
 pop esi
 ret

# thiscall bool: ECX = the trigger condition, result in AL, plain return.  True only inside the committed exit's evaluation of this World, for exactly Player 1.
condition:
 pushfd
 push eax
 mov eax,[S]
 test eax,eax
 jz condition_route
 cmp eax,[WORLD]
 jne condition_route
 cmp dword ptr [{COOP:#x}],1
 jne condition_route
 cmp dword ptr [{CONTEXT:#x}],{ENCOUNTER}
 jne condition_route
 cmp word ptr [ecx+4],{PLAYER_ONE:#x}
 jne condition_route
 pop eax
 popfd
 mov eax,1
 ret
condition_route:
 pop eax
 popfd
 jmp {route:#x}

# thiscall void: ECX = the End Mission action, plain return.  Inside the committed exit's evaluation the mission is already ending through the agreed exit.
end_mission:
 pushfd
 push eax
 mov eax,[S]
 test eax,eax
 jz end_native
 cmp eax,[WORLD]
 jne end_native
 cmp dword ptr [{COOP:#x}],1
 jne end_native
 cmp dword ptr [{CONTEXT:#x}],{ENCOUNTER}
 jne end_native
 pop eax
 popfd
 ret
end_native:
 pop eax
 popfd
 .byte {','.join(str(byte) for byte in END_OLD)}
 jmp {END_NEXT:#x}
'''


def build(address, ending, route):
    machine, labels = emitter.assemble(source(ending, route), address, 'leave')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded script-outcome page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    ending, route = previous(raw)
    machine, labels = build(hotfix.next_page_address(raw), ending, route)
    return machine, [(LEAVE_SITE, b'\xe8' + hotfix.rel32(LEAVE_SITE, labels['leave'])),
                     (CONDITION_SITE, b'\xe9' + hotfix.rel32(CONDITION_SITE, labels['condition']) + b'\x90'),
                     (END_SITE, b'\xe9' + hotfix.rel32(END_SITE, labels['end_mission']) + b'\x90\x90')]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
