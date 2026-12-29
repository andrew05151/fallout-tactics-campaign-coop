"""Alpha 4 layer: a message window after the Guest's debrief no longer strands the Guest in the finished mission.

The original scripts stop stepping while a message window is open.  In co-op both games run the same scripts, and the
Host leaves the World a few seconds after the paired debrief Done.  When a further window opens on the Guest in that
interval (an objective "Success" text raised in the same update as the debrief), the Guest's scripts stop before its own
End Mission; the Host goes to the world map and the Guest stays in the retired World on "Saving or Host menu - waiting",
also after closing the window (native, 2026-11-30 and again 2026-12-01 with the Mission 2 ending).

Rule, Guest only: once the Guest's debrief window has closed in a World, any further message window in that World is
closed at the next World update with the window's own Done handler.  The Host's windows, the debrief itself and every
window before it are untouched.  The mark is dropped when a co-op transition starts, on the session reset, and after
``LIMIT`` ticks, so it cannot act in a later World that reuses the address.

Not covered (``poc/alpha4/ALPHA4_BLOCKERS.md``, FB4): the paired ending still needs both End Missions close together.  When the
Guest presses Done first and the Host then has two windows in a row (Mission 2 with the final objective raised together with
the debrief), the Host leaves before the Guest's script reaches End Mission.  A Host-only delay was tried and makes it worse.

Three sites, each continuing at its previous target: the debrief window's creation (``0x688207``), the World update
(``0x4fbf8e``, in front of the popup pause) and the session reset call (``0x16063b8``).  ``E`` (``0x1551da0``, unused
zero-filled writable ``.bsavdat``, never saved): +0 World, +4 debrief window, +8 the tick after the one at which the debrief had
closed (0: still open), +12 windows closed (test observation only).
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, WORLD, POPUP, MULTIPLAYER = 0x948000, 0x8bc564, 0x8bc494, 0x7c9
J = 0x1581dc0                      # campaign_entry_reconnect.DATA: 3..10 = a co-op transition is running; J+4 role
GUEST_ROLE = 2
TICK = 0x2ef                       # World update counter
DONE = 0x4d0ab0                    # the message window's Done handler (ECX window, one argument, callee pops)
E = 0x1551da0
LIMIT = 1200                       # ticks after the debrief closed (the mission ends about three seconds later)
OPENED, UPDATE, RESET = 0x688207, 0x4fbf8e, 0x16063b8
# their targets in the predecessor: the debrief router, the popup pause page and the story pages' reset
PREVIOUS = {OPENED: 0x15dc000, UPDATE: 0x16a1000, RESET: 0x167d000}
HOOK_SPANS = ((OPENED, 5), (UPDATE, 5), (RESET, 5))


def verify(raw):
    for site, opcode in ((OPENED, 0xe9), (UPDATE, 0xe9), (RESET, 0xe8)):
        at = offset(raw, site, 5)
        if raw[at] != opcode or hotfix.jump_target(raw, site) != PREVIOUS[site]:
            raise ValueError(f'Exact earlier route required at {site:#x}')     # also refuses a second application
    at = offset(raw, E, 16)
    if raw[at:at + 16] != bytes(16):
        raise ValueError('Unused guest ending state required')
    at = offset(raw, DONE + 0x35, 3)
    if raw[at:at + 3] != bytes.fromhex('c20400'):
        raise ValueError('Exact original message window Done handler required')


def source(opened_next, update_next, reset_next):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global opened, update, reset
# The debrief action has just built its window.  EAX is reloaded by the displaced instruction further down the chain.
opened:
 pushfd
 push eax
 cmp dword ptr [{COOP:#x}],1
 jne opened_out
 cmp dword ptr [{J + 4:#x}],{GUEST_ROLE}
 jne opened_out
 mov eax,[{WORLD:#x}]
 test eax,eax
 jz opened_out
 cmp byte ptr [eax+{MULTIPLAYER:#x}],0
 je opened_out
 mov [{E:#x}],eax
 mov eax,[{POPUP:#x}]
 mov [{E + 4:#x}],eax
 mov dword ptr [{E + 8:#x}],0
opened_out:
 pop eax
 popfd
 jmp {opened_next:#x}

# World update.  ESI = the World.  Every register and the flags are passed on.
update:
 pushfd
 pushad
 cmp dword ptr [{E:#x}],0
 je update_out
 cmp esi,[{E:#x}]
 jne update_out
 mov eax,[{J:#x}]
 sub eax,3
 cmp eax,7
 jbe forget
 cmp dword ptr [{COOP:#x}],1
 jne update_out
 cmp dword ptr [{J + 4:#x}],{GUEST_ROLE}
 jne update_out
 cmp esi,[{WORLD:#x}]
 jne update_out
 cmp byte ptr [esi+{MULTIPLAYER:#x}],0
 je update_out
 mov eax,[{POPUP:#x}]
 mov edx,[esi+{TICK:#x}]
 cmp dword ptr [{E + 8:#x}],0
 jne closed
 test eax,eax
 jz mark
 cmp eax,[{E + 4:#x}]
 je update_out
mark:
 lea ecx,[edx+1]
 mov [{E + 8:#x}],ecx
closed:
 inc edx
 sub edx,[{E + 8:#x}]
 cmp edx,{LIMIT}
 ja forget
 test eax,eax
 jz update_out
 inc dword ptr [{E + 12:#x}]
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 mov ecx,eax
 push 0
 call {DONE:#x}
 fxrstor [esp]
 mov esp,ebp
 jmp update_out
forget:
 mov dword ptr [{E:#x}],0
 mov dword ptr [{E + 8:#x}],0
update_out:
 popad
 popfd
 jmp {update_next:#x}

# Called by the global runtime reset (New, Join, Load) in front of the previous reset chain.
reset:
 mov dword ptr [{E:#x}],0
 mov dword ptr [{E + 4:#x}],0
 mov dword ptr [{E + 8:#x}],0
 jmp {reset_next:#x}
'''


def build(address, opened_next, update_next, reset_next):
    machine, labels = emitter.assemble(source(opened_next, update_next, reset_next), address, 'opened')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded guest ending page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), *(PREVIOUS[site] for site in (OPENED, UPDATE, RESET)))
    patches = [(OPENED, b'\xe9' + hotfix.rel32(OPENED, labels['opened'])),
               (UPDATE, b'\xe9' + hotfix.rel32(UPDATE, labels['update'])),
               (RESET, b'\xe8' + hotfix.rel32(RESET, labels['reset']))]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
