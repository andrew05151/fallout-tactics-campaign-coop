"""V1.1: an armed Guest of an in-game Load follows when the Host's server player leaves, not only on "session lost".

After its COMMIT the Guest is armed (``campaign_seamless_load``, ``P+4`` = 1) and follows the loss of the session.  Closing
the session, the Host's DirectPlay sends two DeletePlayer messages: the server player (DPID 1) and then one more, on which
the Guest's DirectPlay reports "session lost".  Traced on a loopback with 55 ms delay (2026-12-24, packet capture): in the
late runs only the first was ever sent.  The Guest's DirectPlay then found the Host gone by its own time limit, 75-82 s
later.  The first message did arrive, as "player destroyed" for DPID 1, but the game acts on that notice only where the
wrapper's +0x19 is set, which a Guest's is not: it was dropped.  Constant delay hit a large share of Loads; without delay
it was not seen.  Why the Host's DirectPlay leaves the second message out is not known (native Microsoft code).

The server player exists as long as the Host's session: its destruction is the Host closing it, so it is no guess and
cannot come from a Host that stays.  In most normal Loads the Guest's game is handed "session lost" alone; the notice for
DPID 1 is what remains when that does not come (traced with a logging build: a late Load handed over DPID 1 and nothing
else, and this layer followed it).  This layer notes it while the Guest is armed.  If "session lost" has not followed
``LEFT_MS`` later (it normally comes with it), the main pump calls the Client's own connection-lost handler (vtable slot 3),
exactly as DirectPlay's "session lost" does.  Everything behind that handler is unchanged: the seamless loss gate checks
the Client, provider, role and World as for a real loss.  A "session lost" that DirectPlay still reports for a session this
layer already follows is dropped (it would open the stock dialog and end the follow).

Nothing is done for a Guest that is not armed, for the Host, outside a co-op campaign, or when the loss is reported in
time.

State ``campaign_alpha5_state.V11_LOAD``: +0 the arming (``P+12``) in which the server player left (0 none), +4 when,
+8 the Client, +12 the wrapper whose loss this layer made (else 0), +16 server-player departures a co-op Guest saw,
+20 follows made, +24 late "session lost" dropped, +28 pump re-entry guard.
"""
from tools import campaign_alpha5_state as state
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

P, J, M, TICK = state.SEAMLESS, 0x1581dc0, 0x948000, 0x7fc14c
S, STATE_BYTES = state.V11_LOAD, 32
ARMING, SEEN, CLIENT, FOLLOWED, DEPARTURES, FOLLOWS, DROPPED, BUSY = (S + 4 * n for n in range(8))
FLOW_CLIENT, READABLE, CLIENT_VTABLE = 0xd0e010, 0x15a286e, 0x824ec0
LEFT_MS = 2000                                   # "session lost" normally arrives in the same instant

# The DirectPlay wrapper's system-message handler (thiscall: ECX = wrapper, args message, size; ret 8).
SYSTEM_SITE, SYSTEM_OLD = 0x75a780, bytes.fromhex('568b742408')          # push esi ; mov esi,[esp+8]
SYSTEM_NEXT = 0x75a785
PUMP_SITE, PUMP_BYTES = 0x705370, 8
CONTEXT = {
    # by type: 3 create, 5 destroy (only if byte [wrapper+0x19]), 0x31 session lost -> [wrapper+0x48]->vt+0xc
    SYSTEM_NEXT: bytes.fromhex('578bf98b0683e803744283e802741683e82c755c8b4f4885c974558b01ff500c5f5ec208008a471984c074'),
    CLIENT_VTABLE + 0xc: (0x632080).to_bytes(4, 'little'),               # Client slot 3: the connection-lost handler
}
HOOK_SPANS = ((SYSTEM_SITE, len(SYSTEM_OLD)), (PUMP_SITE, PUMP_BYTES))


def verify(raw):
    """The bytes relied on; returns the main pump's current next hook."""
    for site, expected in ((SYSTEM_SITE, SYSTEM_OLD), *CONTEXT.items()):
        at = offset(raw, site, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact DirectPlay handler bytes required at {site:#x}')
    at = offset(raw, PUMP_SITE, PUMP_BYTES)
    if raw[at] != 0xe9 or raw[at + 5:at + PUMP_BYTES] != b'\x90' * (PUMP_BYTES - 5):
        raise ValueError(f'Exact chained jump required at {PUMP_SITE:#x}')
    state.verify_free(raw, S, STATE_BYTES)
    return hotfix.jump_target(raw, PUMP_SITE)


def source(previous_pump):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global system, pump
# ---------------- system message head: every register and flag kept ----------------
system:
 pushfd
 pushad
 mov ebp,esp                                  # message [ebp+40], size [ebp+44]
 cmp dword ptr ds:[{M:#x}],1
 jne pass
 cmp dword ptr ds:[{J + 4:#x}],2
 jne pass
 mov ebx,dword ptr ds:[{J + 8:#x}]
 test ebx,ebx
 jz pass
 cmp dword ptr [ecx+0x48],ebx                 # the wrapper that feeds the campaign Client
 jne pass
 cmp byte ptr [ecx+0x19],0                    # ... on which the game itself ignores player departures
 jne pass
 cmp dword ptr [ebp+44],4
 jb pass
 mov esi,dword ptr [ebp+40]
 cmp dword ptr [esi],0x31                     # DPSYS_SESSIONLOST: its type alone, 4 bytes
 je lost
 cmp dword ptr [esi],5                        # DPSYS_DESTROYPLAYERORGROUP
 jne pass
 cmp dword ptr [ebp+44],12
 jb pass
 cmp dword ptr [esi+4],1                      # a player
 jne pass
 cmp dword ptr [esi+8],1                      # DPID_SERVERPLAYER
 jne pass
 inc dword ptr ds:[{DEPARTURES:#x}]
 cmp dword ptr ds:[{P + 4:#x}],1
 jne pass
 mov eax,dword ptr ds:[{P + 12:#x}]
 mov dword ptr ds:[{ARMING:#x}],eax
 mov dword ptr ds:[{CLIENT:#x}],ebx
 mov dword ptr ds:[{FOLLOWED:#x}],0
 call dword ptr ds:[{TICK:#x}]
 mov dword ptr ds:[{SEEN:#x}],eax
 jmp pass
# "session lost" of the wrapper this layer already follows (J 3 or 4 is only between the loss and the menu).
lost:
 cmp ecx,dword ptr ds:[{FOLLOWED:#x}]
 jne pass
 mov eax,dword ptr ds:[{J:#x}]
 sub eax,3
 cmp eax,1
 ja pass
 inc dword ptr ds:[{DROPPED:#x}]
 popad
 popfd
 ret 8
pass:
 popad
 popfd
 push esi
 mov esi,dword ptr [esp+8]
 jmp {SYSTEM_NEXT:#x}
# ---------------- main pump ----------------
pump:
 pushfd
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 push ebp
 call step
 pop ebp
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 jmp {previous_pump:#x}
step:
 mov eax,dword ptr ds:[{J:#x}]                # the follow is over (J 0, or 5 and later): its wrapper is gone
 dec eax
 cmp eax,3
 jbe armed
 mov dword ptr ds:[{FOLLOWED:#x}],0
armed:
 cmp dword ptr ds:[{ARMING:#x}],0
 je done
 cmp dword ptr ds:[{BUSY:#x}],0
 jne done
 mov eax,dword ptr ds:[{ARMING:#x}]
 cmp eax,dword ptr ds:[{P + 12:#x}]
 jne forget
 cmp dword ptr ds:[{P + 4:#x}],1              # "session lost", a CANCEL or the bound ended the arming
 jne forget
 call dword ptr ds:[{TICK:#x}]
 sub eax,dword ptr ds:[{SEEN:#x}]
 cmp eax,{LEFT_MS}
 jb done
 mov esi,dword ptr ds:[{CLIENT:#x}]
 cmp dword ptr ds:[{M:#x}],1
 jne forget
 cmp dword ptr ds:[{J + 4:#x}],2
 jne forget
 mov eax,dword ptr ds:[{J:#x}]
 dec eax
 cmp eax,1
 ja forget
 cmp dword ptr ds:[{J + 8:#x}],esi
 jne forget
 cmp dword ptr ds:[{FLOW_CLIENT:#x}],esi
 jne forget
 mov eax,esi
 mov edx,0x255
 call {READABLE:#x}
 test eax,eax
 jz forget
 cmp dword ptr [esi],{CLIENT_VTABLE:#x}
 jne forget
 mov eax,dword ptr [esi+4]
 cmp eax,dword ptr ds:[{J + 12:#x}]
 jne forget
 mov dword ptr ds:[{ARMING:#x}],0
 mov dword ptr ds:[{FOLLOWED:#x}],eax
 inc dword ptr ds:[{FOLLOWS:#x}]
 mov dword ptr ds:[{BUSY:#x}],1
 mov ecx,esi
 mov eax,dword ptr [ecx]
 call dword ptr [eax+0xc]
 mov dword ptr ds:[{BUSY:#x}],0
done:
 ret
forget:
 mov dword ptr ds:[{ARMING:#x}],0
 ret
'''


def build(address, previous_pump):
    machine, labels = emitter.assemble(source(previous_pump), address, 'system')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded server-left page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    previous_pump = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), previous_pump)
    patches = [(SYSTEM_SITE, b'\xe9' + hotfix.rel32(SYSTEM_SITE, labels['system'])),
               (PUMP_SITE, b'\xe9' + hotfix.rel32(PUMP_SITE, labels['pump']) + b'\x90' * (PUMP_BYTES - 5))]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
