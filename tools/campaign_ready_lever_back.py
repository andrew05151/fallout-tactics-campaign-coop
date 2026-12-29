"""V1.1: a Guest's Ready lever pulled while the saved game is still arriving goes back.

In a Co-op Load the Guest's Ready counts only once the campaign has arrived and been checked (``campaign_load_delivery``'s ``permit``).  Until
then the press was swallowed, but the lever had already moved and stayed lit: the Guest believed it was ready and the Host's START said "Not all
players were ready" (V1 report, item 2.4; native Wine, 2026-12-24).

This layer stands in front of the lobby's Ready handler (``0x484ae0``).  Only for a Guest whose delivery for this lobby has not finished (state
1..3) it calls the handler chain as before and then, if the lever no longer shows the member value the Client holds, sets the lever back with the
lobby's own call (``0x6e08a0``, without notifying, as the member list listener does at ``0x4847ba``).  Nothing is sent, queued or honoured later:
the player pulls the lever again when the save is there.  Every other press is passed on untouched.

State: ``campaign_alpha5_state.V11_WAIT + 0x24`` = levers set back.  No assembler is imported by the launcher.
"""
from tools import campaign_alpha5_state as state
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP = 0x948000
READY = 0x484ae0                                 # WGameSetup: the Ready lever's handler (ECX lobby, one argument: its event, +8 the new value)
Q = 0xd20000                                     # campaign_load_delivery: +0 state, +4 role (2 Guest), +12 the lobby
SET_LEVER = 0x6e08a0                             # lever->set(value, notify), callee pops
LEVER, CLIENT, VALUE, SHOWN = 0x1ab, 0x107, 0x104, 0x11b
BACK = state.V11_WAIT + 0x24
STATE_BYTES = 4
HOOK_SPANS = ((READY, 5),)
# the member list listener's own use of the three: mov edx,[esi+0x107] ; mov ecx,[esi+0x1ab] ; push ebx ; mov al,[edx+0x104] ; push eax ; call
CONTEXT = ((0x4847a6, bytes.fromhex('8b96070100008b8eab010000538a820401000050e8')),
           # the setter: mov al,[esp+0x10] ; sub esp,0xc ; push esi ; mov esi,ecx ; cmp [esi+0x11b],al
           (0x6e08b5, bytes.fromhex('8a44241083ec0c568bf138861b010000')))


def verify(raw):
    for address, expected in CONTEXT:
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact lobby lever code required at {address:#x}')
    if raw[offset(raw, READY, 1)] != 0xe9 or hotfix.jump_target(raw, READY) < 0x1000000:
        raise ValueError(f'Exact earlier Ready route required at {READY:#x}')
    head = offset(raw, hotfix.jump_target(raw, READY), 1)
    if b'\xff\x05' + BACK.to_bytes(4, 'little') in raw[head:head + 0x100]:
        raise ValueError('The Ready lever is already set back')
    state.verify_free(raw, BACK, STATE_BYTES)


def source(previous):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global ready
# In place of the jump at the Ready handler's entry: ECX = the lobby, [esp+4] = the lever's event.
ready:
 cmp dword ptr [{COOP:#x}],1
 jne pass
 cmp dword ptr [{Q + 4:#x}],2
 jne pass
 mov eax,[{Q:#x}]
 dec eax
 cmp eax,2
 ja pass                                  # 1..3: the saved game has not arrived and been checked
 cmp ecx,[{Q + 12:#x}]
 jne pass
 push ecx
 push dword ptr [esp+8]
 call {previous:#x}
 pop ecx
 pushfd
 pushad
 mov esi,[ecx+{LEVER:#x}]
 test esi,esi
 jz out
 mov edx,[ecx+{CLIENT:#x}]
 test edx,edx
 jz out
 movzx eax,byte ptr [edx+{VALUE:#x}]
 cmp al,[esi+{SHOWN:#x}]
 je out                                   # accepted (or nothing moved)
 inc dword ptr [{BACK:#x}]
 mov ecx,esi
 push 0
 push eax
 call {SET_LEVER:#x}
out:
 popad
 popfd
 ret 4
pass:
 jmp {previous:#x}
'''


def build(address, previous):
    machine, labels = emitter.assemble(source(previous), address, 'ready')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Ready lever page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), hotfix.jump_target(raw, READY))
    return machine, [(READY, b'\xe9' + hotfix.rel32(READY, labels['ready']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
