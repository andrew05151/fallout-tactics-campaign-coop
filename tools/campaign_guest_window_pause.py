"""Alpha 4 layer: the Guest executes no World tick while its own script message window is open (shared blocking interactions).

Owner requirement (2026-12-02): an interaction that blocks the single-player simulation blocks the shared one.  Every game must therefore
execute zero World ticks under its own modal window, so that a script that waits for the window resumes at the same tick on both games.

Root cause of the blocking-message residual (Sol ff12 finding, Fable investigation ``poc/alpha4/sync/SONNET_HANDOFF.md`` section 1, native on the
Wine pair, evidence ``~/claude/alpha4-work/final-sync/evidence/q12a`` and ``qg1a``): the pause for a message window was one-sided.
``campaign_popup_pause`` stops the **Host's** World while the Host's window is open and ``campaign_guest_popup_hold`` stops the Host's World
while the Guest's reported window is open, but nothing stopped the **Guest** from executing the ticks the Server had already issued while the
Guest's own window was open.  The Server issues ticks one or two ahead of the Host's World and the Host free-runs until the Guest's report
arrives, so the Guest always executed some ticks under its window, with its script waiting at the blocking action.  The two scripts then ran
the trigger's next action on different ticks (Quincy trigger 13, ``Toggle Exit Grids``: tick 451 on the Host, 455 on the Guest after a close
12 s later, at 100 ms one way).  A lockstep command inside those ticks also met a different message-window word on the two games, which was the
ordinary-play source of the one-sided field barter admission (FB5, ``campaign_field_barter`` ``admit``).

Rule: the single-player pause, per game.  The stock World update asks the Client whether the next tick may be stepped (``call 0x635ce0`` at
``0x4fc060``; a zero answer leaves the update through the stock exit ``0x4fc178``).  For the co-op Guest with its message window pointer set that
call answers zero.  The queued ticks stay queued (the dialogue hold keeps the Guest's World the same way for minutes) and are stepped, by the
stock catch-up, as soon as the window closes.  Every game executes zero ticks under its own window; ``POPUP`` is clear on both games at every
executed command.  The site lies behind the whole ``0x4fbf8e`` hook chain, so the Guest's report to the Host (layer 87), the paired ending
(layer 85) and the ending closer (layer 84) keep running while the Guest waits.  The Host is untouched (its own pause leaves earlier).

The gate is layer 87's report gate, built from the same constants on purpose (co-op, the multiplayer World, no transition ``J`` in 3..10, the
Client has no Server, player 38): the Guest waits exactly when it reports.  Layer 87 stays: it keeps the Host from running far ahead while the
Guest reads.  The ticks the Host runs before the report arrives are harmless, the Guest replays them after its close.  No grace period, no new
message, no timer.  Native measurements on the prototype: Guest counter fixed at 451 for the 12 s of a window (2729 refused steps), the action in
tick 451 on both.

Two sites, two calls re-pointed, no state.  The stock update asks can-step twice: once at the head (``0x4fc060``, the outer call above) and once per
tick of its catch-up loop (``call 0x635ce0`` at ``0x4fc0c5``; a zero answer leaves the loop through the stock termination ``0x4fc16b``).  The
loop's later iterations are asked only the inner question, so a window opened by a script in tick *k* of a catch-up must stop tick *k+1* there too
(Sol High review of ``si1``, 2026-12-02, question 1).  The inner call already points at the cinematic layer's stub (``0x15e9257`` in the composed
image); the new inner stub answers zero under the same gate and otherwise jumps to whatever route the image has at that site, read from the image
when the layer is planned (no accepted layer is edited).  Record in layer 87's scratch area ``Q`` (``0xf00000``, +64 and +68 were unused there): +64
refused steps (both sites), +68 the World counter at the last refused step (diagnostics for the native samplers).
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_guest_popup_hold as hold
from tools.campaign_session_lifecycle import offset

COOP, WORLD, POPUP, MULTIPLAYER, J = hold.COOP, hold.WORLD, hold.POPUP, hold.MULTIPLAYER, hold.J
CLIENT_VTABLE, SERVER, Q = hold.CLIENT_VTABLE, hold.SERVER, hold.Q
GUEST = 38                          # the Guest's player number (``Client+0x10b``), as layer 87's report tests it
REFUSED_STEPS, LAST_REFUSED = Q + 64, Q + 68
SITE, CAN_STEP = 0x4fc060, 0x635ce0
OLD = bytes.fromhex('8bcf' 'e87b9c1300' '84c0' '0f840b010000')      # mov ecx,edi ; call 0x635ce0 ; test al,al ; je 0x4fc178
INNER = 0x4fc0c5                                                     # the catch-up loop's per-tick question
INNER_TAIL = bytes.fromhex('84c0' '0f8499000000')                    # test al,al ; je 0x4fc16b (stock bytes after the call)
HOOK_SPANS = ((SITE, 5), (INNER, 5))


def verify(raw):
    at = offset(raw, SITE - 2, len(OLD))
    if raw[at:at + len(OLD)] != OLD:
        raise ValueError('Exact stock World update step test required')       # also refuses a second application
    inner = offset(raw, INNER - 2, 2 + 5 + len(INNER_TAIL))
    if raw[inner:inner + 2] != b'\x8b\xcf' or raw[inner + 2] != 0xe8 or raw[inner + 7:inner + 7 + len(INNER_TAIL)] != INNER_TAIL:
        raise ValueError('Exact stock catch-up step test required')
    previous = hotfix.jump_target(raw, INNER)
    if previous != CAN_STEP and previous < 0x1000000:
        raise ValueError('The catch-up step test must be the stock call or an appended layer route')


def source(previous=CAN_STEP):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global can_step
# ECX = EDI = the Client, ESI = the World.  Thiscall without arguments; AL is the answer.
can_step:
 pushfd
 cmp dword ptr [{POPUP:#x}],0
 je pass
 cmp dword ptr [{COOP:#x}],1
 jne pass
 cmp esi,[{WORLD:#x}]
 jne pass
 cmp byte ptr [esi+{MULTIPLAYER:#x}],0
 je pass
 mov eax,[{J:#x}]
 sub eax,3
 cmp eax,7
 jbe pass
 cmp dword ptr [ecx],{CLIENT_VTABLE:#x}
 jne pass
 cmp dword ptr [ecx+{SERVER:#x}],0
 jne pass
 cmp byte ptr [ecx+0x10b],{GUEST}
 jne pass
 inc dword ptr [{REFUSED_STEPS:#x}]
 mov eax,[esi+0x2eb]
 mov [{LAST_REFUSED:#x}],eax
 popfd
 xor eax,eax
 ret
pass:
 popfd
 jmp {CAN_STEP:#x}

# The catch-up loop's per-tick question (same registers): the same gate, then the route the image already had at the site.
.global inner
inner:
 pushfd
 cmp dword ptr [{POPUP:#x}],0
 je inner_pass
 cmp dword ptr [{COOP:#x}],1
 jne inner_pass
 cmp esi,[{WORLD:#x}]
 jne inner_pass
 cmp byte ptr [esi+{MULTIPLAYER:#x}],0
 je inner_pass
 mov eax,[{J:#x}]
 sub eax,3
 cmp eax,7
 jbe inner_pass
 cmp dword ptr [ecx],{CLIENT_VTABLE:#x}
 jne inner_pass
 cmp dword ptr [ecx+{SERVER:#x}],0
 jne inner_pass
 cmp byte ptr [ecx+0x10b],{GUEST}
 jne inner_pass
 inc dword ptr [{REFUSED_STEPS:#x}]
 mov eax,[esi+0x2eb]
 mov [{LAST_REFUSED:#x}],eax
 popfd
 xor eax,eax
 ret
inner_pass:
 popfd
 jmp {previous:#x}
'''


def build(address, previous=CAN_STEP):
    machine, labels = emitter.assemble(source(previous), address, 'can_step')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), hotfix.jump_target(raw, INNER))
    return machine, [(SITE, b'\xe8' + hotfix.rel32(SITE, labels['can_step'])), (INNER, b'\xe8' + hotfix.rel32(INNER, labels['inner']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
