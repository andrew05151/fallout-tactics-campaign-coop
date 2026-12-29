"""V1.3 ``campaign_field_barter_ready``: the Client is "ready" again after a shared trade in a World without a finished
conversation (found 2026-12-28; V1.2 has the defect).

A shared session publishes its phase in the Client's ready byte (``Client+0x104``, 19 and higher); native 1 means "ready".  After a click
trade the byte stays at the trade's last phase (26 or 27).  A finished conversation record of the story (state 2) writes 1 again by itself;
a record in state 0 (no conversation yet in this World, or a Bunker, whose click trades use and reset the conversation record) writes
nothing.  Then every later test for 1 refuses for the rest of the World: the first conversation (``0x15d92a4`` and its copies), and the
admission of a film (``0x15e919e``), which holds both games for ever: a Bunker's end-of-stage slideshow after a click trade never ends.

Rule, on each game for its own byte, at the start of each simulated tick (the call at ``0x4fc0d4``, in front of the tick's orders
``0x4fc0db`` and its script triggers ``0x4fc0e2``), so a click or a film trigger in the very first tick after the trade's release already
finds it (V1.3 review 1, finding 3).  ``F``, the two counts and the abort's hold are final there: the session ends in the frame's World update
in front of the tick loop, and a game that waits for its partner's abort runs no tick.  (A session that fails inside a tick's own orders is
looked at at the start of the next tick.)  When a field session has ended since the last look (its closed and aborted counts moved; none is bound), the game is a co-op game
in a multiplayer World of context 1, 2 or 3, that context's conversation record is in state 0 and the byte is a session phase (19 or
higher), write 1 and send the Client's words once (``0x6347a0``), as the finished record does.  Films (4..18), native values and every
other presentation's phase are never touched without a trade having just ended.

State ``V13_READY``: +0 the session ends already looked at, +4 how often 1 was written.  Nothing is saved.
"""
from tools import campaign_alpha5_state as alpha5
from tools import campaign_field_barter as field
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, CONTEXT, WORLD, MULTIPLAYER, F = field.COOP, field.CONTEXT, field.WORLD, field.MULTIPLAYER, field.F
CLOSES, ABORTS = F + 24, F + 48
CLIENT_ROOT, CLIENT, READY, PHASES = 0x8bc384, 0xfe, 0x104, 19
SEND = 0x6347a0                                     # the Client sends its own player words (thiscall, no arguments)
RECORDS = {1: 0xa45000, 2: 0xb45000, 3: 0xc45000}   # the conversation record of each context
W, STATE_BYTES = alpha5.V13_READY, 8
SEEN, WRITTEN = W, W + 4
STEP, STEP_STOCK = 0x4fc0d4, 0x4fc1f0               # the first call of every simulated tick (ECX = the World), stock until here
HOOK_SPANS = ((STEP, 5),)


def verify(raw):
    """Returns where the tick's call goes now; this layer runs in front of it."""
    at = offset(raw, STEP, 1)
    if raw[at] != 0xe8 or hotfix.jump_target(raw, STEP) != STEP_STOCK:
        raise ValueError(f'Exact per-tick call required at {STEP:#x}')
    for counter in (CLOSES, ABORTS):
        if raw.count(b'\xff\x05' + counter.to_bytes(4, 'little')) < 1:
            raise ValueError('The field barter session counts are required')
    alpha5.verify_free(raw, W, STATE_BYTES)
    return hotfix.jump_target(raw, STEP)


def source(prior):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global step
step:
 pushfd
 pushad
 cld
 mov eax,[{CLOSES:#x}]
 add eax,[{ABORTS:#x}]
 cmp eax,[{SEEN:#x}]
 je out
 cmp dword ptr [{F:#x}],1
 je out
 mov [{SEEN:#x}],eax
 cmp dword ptr [{COOP:#x}],1
 jne out
 mov eax,[{WORLD:#x}]
 test eax,eax
 jz out
 cmp byte ptr [eax+{MULTIPLAYER:#x}],0
 je out
 mov eax,[{CONTEXT:#x}]
 mov ebx,{RECORDS[1]:#x}
 cmp eax,1
 je record
 mov ebx,{RECORDS[2]:#x}
 cmp eax,2
 je record
 mov ebx,{RECORDS[3]:#x}
 cmp eax,3
 jne out
record:
 cmp dword ptr [ebx],0
 jne out
 mov eax,[{CLIENT_ROOT:#x}]
 test eax,eax
 jz out
 mov ecx,[eax+{CLIENT:#x}]
 test ecx,ecx
 jz out
 cmp byte ptr [ecx+{READY:#x}],{PHASES}
 jb out
 mov byte ptr [ecx+{READY:#x}],1
 inc dword ptr [{WRITTEN:#x}]
 mov eax,{SEND:#x}
 call eax
out:
 popad
 popfd
 jmp {prior:#x}
'''


def build(address, prior):
    machine, labels = emitter.assemble(source(prior), address, 'step')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded field barter ready page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    prior = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), prior)
    return machine, [(STEP, b'\xe8' + hotfix.rel32(STEP, labels['step']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
