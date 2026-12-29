"""Alpha 4 layer: the Host's World waits while the Guest has a script message window open.

Native finding (Wine pair, ff4 image ``64167e26``, Quincy fixture ``m6-rescued.sav``, 2026-12-02, evidence
``~/claude/alpha4-work/final-fidelity/evidence/v5``): a game's script engine stops at a blocking ``Display World Text`` until that
game's window is closed.  ``campaign_popup_pause`` pauses the World while the **Host** has the window open, but the Guest's own
window changes nothing: with the Host closed at once and the Guest's window left open for 30 s, the Host ran its trigger's next
action (Quincy trigger 13, ``Toggle Exit Grids``: World ``+0x1f4`` 5 on the Host, 0 on the Guest) 430 World ticks before the
Guest did; the World counters kept equal because the Host drives the ticks, so only the scripts diverged.  Any later action of
such a trigger (spawns, team changes, AI orders) would be applied at different ticks on the two games.

Rule: the single-player pause extended to both readers.  The Guest reports whether it has a message window open (the game's own
pointer ``0x8bc494``, as the Host's pause reads it) on the reliable chat transport the paired ending uses; the Host leaves its World
update exactly as the popup pause does while its own window **or** the Guest's reported window is open.  Triggers are stepped from
the World tick, so both games resume the script on the same tick whoever closes last.  The Guest repeats an open report every
``REFRESH`` updates; the Host drops a report not refreshed for ``STALE`` updates (a lost partner never freezes the World) and a report
bound to another World.  Menus, inventory and the other windows never set the pointer.

Closer refinement (final fidelity V8): ``campaign_guest_ending_popups`` closed any window that opened on the Guest after its debrief
Done, so in the Mission 2 ending the Guest never read the final "Success" text the Host reads.  It did so to stop a strand that the paired
ending (``campaign_paired_ending``) now prevents (the Guest follows ``ENDED``), and with the report above an open Guest window holds
the Host's World exactly as in single player.  The closer's one call of the window's Done handler (``0x16a40fc``, ``call 0x4d0ab0``
inside its page, a byte-exact unique match) is re-pointed to ``closer_gate``: the window is still closed at once when ``ENDED`` has
arrived for this World (the Host has exported; nothing is left to read), and otherwise the Guest's window stays open for the player
(``ret 4`` pops the handler's argument like the handler).  Outside the contexts with the paired ending (0 Mission 1, 2, 3; the Bunker context 1 and others have no
``ENDED``) the closer is unchanged.  The closer's own window (``LIMIT`` ticks after the debrief) still ends it.

Four sites, each continuing at its previous target except the closer call: the chat receive head ``0x632ed0``, the World update
``0x4fbf8e`` (the Host leaves through the stock early exit ``0x4fc178`` like ``campaign_popup_pause``; every other frame is passed on),
the session reset call ``0x16063b8`` and the closer's Done call.

``Q`` (``0xf00000``, zero-filled writable BSS never used by another layer): +0 Host: the Guest's window is open, +4 World it
belongs to, +8 poll count of the last report, +12 Guest: last state sent, +16 poll count of its last send, +20 poll counter,
+24 sends, +28 receives, +32 holds, +36 send view, +40 length, +44 payload (magic, 1, state 1 open / 2 closed, World counter).
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, WORLD, POPUP, MULTIPLAYER = 0x948000, 0x8bc564, 0x8bc494, 0x7c9
CONTEXT = 0xd02000                 # the story context: 0, 2 and 3 have the paired ending (``campaign_paired_ending``)
J = 0x1581dc0                      # campaign_entry_reconnect.DATA: 3..10 = a co-op transition is running
CLIENT_VTABLE, SERVER = 0x824ec0, 0x248
LEAVE = 0x4fc178
ARGUMENT = 0x18                    # the update's third argument (the Client) at hook entry
READABLE, SERIALIZE_CHAT = 0xd0f86e, 0x6347f0
MAGIC, UNITS = 0x31504f50, 8       # 'POP1'; 16 payload bytes (the paired ending's frame)
Q = 0xf00000
REFRESH, STALE = 150, 3000
RECEIVE, UPDATE, RESET = 0x632ed0, 0x4fbf8e, 0x16063b8
CLOSER_PAGE, CLOSER_CALL, DONE = 0x16a4000, 0x16a40fc, 0x4d0ab0      # the guest ending popups page, its ``call DONE`` and the handler
ENDED = 0x1551dc0                  # campaign_paired_ending.R: +4 World bound at receive, +12 ENDED received
PREVIOUS = {RECEIVE: 0x16a5147, UPDATE: 0x16a692d, RESET: 0x16a69ec}      # layer 86 labels (the FB5 correction shortened its admit by 49 bytes)
HOOK_SPANS = ((RECEIVE, 7), (UPDATE, 5), (RESET, 5), (CLOSER_CALL, 5))


def verify(raw):
    for site, opcode in ((RECEIVE, 0xe9), (UPDATE, 0xe9), (RESET, 0xe8)):
        at = offset(raw, site, 5)
        if raw[at] != opcode or hotfix.jump_target(raw, site) != PREVIOUS[site]:
            raise ValueError(f'Exact earlier route required at {site:#x}')      # also refuses a second application
    at = offset(raw, RECEIVE, 7)
    if raw[at + 5:at + 7] != b'\x90\x90':
        raise ValueError('Exact re-pointed chat receive head required')
    page = offset(raw, CLOSER_PAGE, hotfix.PAGE)
    found = [m for m in range(page, page + hotfix.PAGE - 9) if raw[m:m + 5] == b'\x89\xc1\x6a\x00\xe8']
    if len(found) != 1 or found[0] - page + 4 != CLOSER_CALL - CLOSER_PAGE or hotfix.jump_target(raw, CLOSER_CALL) != DONE:
        raise ValueError('Exact guest ending popup closer call required')


def source(previous):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global receive, update, reset, closer_gate

# Client chat receive head (ECX = Client, first argument = packet).  Every packet of this protocol is consumed.
receive:
 pushfd
 pushad
 cld
 mov esi,[esp+40]
 mov eax,esi
 mov edx,{16 + 2 * UNITS}
 call {READABLE:#x}
 test eax,eax
 jz receive_prior
 cmp dword ptr [esi],0x12e
 jne receive_prior
 cmp dword ptr [esi+8],{UNITS << 16:#x}
 jne receive_prior
 cmp dword ptr [esi+12],0
 jne receive_prior
 cmp dword ptr [esi+16],{MAGIC:#x}
 jne receive_prior
 cmp dword ptr [{COOP:#x}],1
 jne consumed
 cmp dword ptr [esi+20],1
 jne consumed
 mov ecx,[esp+24]
 test ecx,ecx
 jz consumed
 cmp dword ptr [ecx],{CLIENT_VTABLE:#x}
 jne consumed
 cmp dword ptr [ecx+{SERVER:#x}],0
 je consumed
 mov eax,[{WORLD:#x}]
 test eax,eax
 jz consumed
 cmp byte ptr [eax+{MULTIPLAYER:#x}],0
 je consumed
 inc dword ptr [{Q + 28:#x}]
 cmp dword ptr [esi+24],2
 je closed
 cmp dword ptr [esi+24],1
 jne consumed
 mov dword ptr [{Q:#x}],1
 mov [{Q + 4:#x}],eax
 mov edx,[{Q + 20:#x}]
 mov [{Q + 8:#x}],edx
 jmp consumed
closed:
 mov dword ptr [{Q:#x}],0
consumed:
 popad
 popfd
 ret 8
receive_prior:
 popad
 popfd
 jmp {previous[RECEIVE]:#x}

# World update.  ESI = the World.  Every register and the flags are passed on, except that the Host leaves the update while
# the Guest's window is open.
update:
 pushfd
 pushad
 cld
 inc dword ptr [{Q + 20:#x}]
 cmp dword ptr [{COOP:#x}],1
 jne update_out
 cmp esi,[{WORLD:#x}]
 jne update_out
 cmp byte ptr [esi+{MULTIPLAYER:#x}],0
 je update_out
 mov eax,[{J:#x}]
 sub eax,3
 cmp eax,7
 jbe update_out
 mov ecx,[esp+{ARGUMENT + 36:#x}]
 test ecx,ecx
 jz update_out
 cmp dword ptr [ecx],{CLIENT_VTABLE:#x}
 jne update_out
 cmp dword ptr [ecx+{SERVER:#x}],0
 je update_guest
 cmp dword ptr [{Q:#x}],1
 jne update_out
 cmp esi,[{Q + 4:#x}]
 jne update_drop
 mov eax,[{Q + 20:#x}]
 sub eax,[{Q + 8:#x}]
 cmp eax,{STALE}
 ja update_drop
 inc dword ptr [{Q + 32:#x}]
 popad
 popfd
 jmp {LEAVE:#x}
update_drop:
 mov dword ptr [{Q:#x}],0
 jmp update_out
update_guest:
 cmp byte ptr [ecx+0x10b],38
 jne update_out
 xor edx,edx
 cmp dword ptr [{POPUP:#x}],0
 je update_state
 mov edx,1
update_state:
 cmp edx,[{Q + 12:#x}]
 jne update_send
 test edx,edx
 jz update_out
 mov eax,[{Q + 20:#x}]
 sub eax,[{Q + 16:#x}]
 cmp eax,{REFRESH}
 jb update_out
update_send:
 mov [{Q + 12:#x}],edx
 mov eax,[{Q + 20:#x}]
 mov [{Q + 16:#x}],eax
 mov dword ptr [{Q + 44:#x}],{MAGIC:#x}
 mov dword ptr [{Q + 48:#x}],1
 mov dword ptr [{Q + 52:#x}],2
 test edx,edx
 jz update_view
 mov dword ptr [{Q + 52:#x}],1
update_view:
 mov eax,[esi+0x2eb]
 mov [{Q + 56:#x}],eax
 mov dword ptr [{Q + 36:#x}],{Q + 44:#x}
 mov dword ptr [{Q + 40:#x}],{UNITS}
 inc dword ptr [{Q + 24:#x}]
 push 0
 push 0
 push {Q + 36:#x}
 call {SERIALIZE_CHAT:#x}
update_out:
 popad
 popfd
 jmp {previous[UPDATE]:#x}

# The closer's ``call DONE`` (ECX = the window, one argument pushed): close it now only when the Host's ENDED has arrived for this World.
closer_gate:
 push eax
 mov eax,[{CONTEXT:#x}]
 cmp eax,1
 je closer_close
 cmp eax,3
 ja closer_close
 cmp dword ptr [{ENDED + 12:#x}],1
 jne closer_hold
 mov eax,[{WORLD:#x}]
 cmp eax,[{ENDED + 4:#x}]
 jne closer_hold
closer_close:
 pop eax
 jmp {DONE:#x}
closer_hold:
 pop eax
 ret 4

# Called by the global runtime reset (New, Join, Load) in front of the previous reset chain.
reset:
 mov dword ptr [{Q:#x}],0
 mov dword ptr [{Q + 4:#x}],0
 mov dword ptr [{Q + 8:#x}],0
 mov dword ptr [{Q + 12:#x}],0
 mov dword ptr [{Q + 16:#x}],0
 jmp {previous[RESET]:#x}
'''


def build(address, previous=None):
    machine, labels = emitter.assemble(source(previous or PREVIOUS), address, 'receive')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Guest popup hold page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patches = [(RECEIVE, b'\xe9' + hotfix.rel32(RECEIVE, labels['receive']) + b'\x90\x90'),
               (UPDATE, b'\xe9' + hotfix.rel32(UPDATE, labels['update'])),
               (RESET, b'\xe8' + hotfix.rel32(RESET, labels['reset'])),
               (CLOSER_CALL, b'\xe8' + hotfix.rel32(CLOSER_CALL, labels['closer_gate']))]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
