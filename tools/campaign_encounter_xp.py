"""Alpha 3.1 hotfix: ordinary random encounters (co-op context 4) pay the original single-player kill XP to the shared party.

Playtest 1 and ``poc/alpha31-hotfix/XP_ENCOUNTER_DIAGNOSIS.md``: the combat-XP hook at ``0x4e05fb`` (displaced
``mov edx,[eax]; mov ecx,eax; call [edx+0x5dc]``) is routed by the unified router at ``0xd00200`` on ``[0xd02000]``:
2 -> Freeport page, 3 -> Rock Falls page, anything else -> ``0x91e100`` (the original MP22 thunk, which declines an encounter
World and falls back to the stock call).  Encounters are context 4, so they ran the stock multiplayer kill formula
(``0.25 x points(victim)``, 1,218-2,509 per kill) for the killer's roster only.

This layer re-points the router's final default jump (``0xd00214``, ``jmp 0x91e100``) at a page that, for context 4 only,
runs the SAME combat thunk the Freeport and Rock Falls pages use (``campaign_combat_xp_patch.thunk``, single-player formula
``max(XP Reward,1) x 1.1892^(level-1)`` computed by the unchanged ``0x57d971`` interior, one award for each of the two human
rosters, ``0x4e0640`` once per roster) with an encounter admission guard.  The thunk itself verifies the victim is an Actor,
the World is multiplayer-flagged and XP-enabled, the credited Player is Player 1 or Player 38 with the exact Player class, human
kind, index, team (1 / 8), active flag and the established Host<->Co-op friendly relation; anything else falls back to the
displaced stock call.  The entry stub sends an AUTHORED special encounter (``[AUTHORED_LOBBY_CODE] != 0``) to the previous target (Sol, 886e9f2b).  The
guard, which the thunk calls only after its full admission and before any XP is computed, takes the stock no-award return for a
victim owned by Player 1 or 38 killed by a party Player (a friendly kill across the two rosters; the stock tail only skips equal
team ids), by unwinding the thunk frame exactly as the thunk's own award path does (Sol, dcea7b45 and 6b75c8e4).  The guard adds: context 4, the co-op session flag ``[0x948000]==1`` and that the hook's World is the
current World.  Stock multiplayer (PvP) and every other context keep the previous target unchanged; the stock tail already
skips same-team kills before the hook.
"""
from tools import campaign_combat_xp_patch as combat
from tools import campaign_encounter_admission as admission
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

CONTEXT = 0xd02000
AUTHORED = admission.AUTHORED_LOBBY_CODE       # nonzero while an AUTHORED special encounter is the selected context-4 World
RETURN = 0x4e062b                               # stock tail return: no award, the tail unwinds
VICTIM_OWNER = 0x163
FACTION = 0x520                                 # the faction table base the thunk is built with
COOP_FLAG = 0x948000
ENCOUNTER = 4
ROUTER = 0xd00200
SITE = 0xd00214                                # the router's final "popf-done" default jump
PREVIOUS = 0x91e100                            # original MP22 combat thunk
ROUTER_HEAD = bytes.fromhex('9c833d0020d00002740f833d0020d00003740c9d')
THUNK_AT = 512


def verify(raw):
    at = offset(raw, ROUTER, len(ROUTER_HEAD))
    if raw[at:at + len(ROUTER_HEAD)] != ROUTER_HEAD:
        raise ValueError('Exact combat-XP router head required')
    if hotfix.jump_target(raw, SITE) != PREVIOUS:
        raise ValueError('Exact combat-XP router default jump required')
    hook = offset(raw, combat.HOOK, 10)
    if raw[hook:hook + 5] != b'\xe9' + hotfix.rel32(combat.HOOK, ROUTER)[:4]:
        raise ValueError('Exact combat-XP hook jump required')


def entry_source(guard_label='guard'):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global entry,guard
entry:
 cmp dword ptr [{CONTEXT:#x}],{ENCOUNTER}
 jne previous
 cmp dword ptr [{AUTHORED:#x}],0
 jne previous
 jmp thunk_address
previous:
 jmp {PREVIOUS:#x}
# Called by the thunk AFTER its full admission (Actor victim, MP/XP-enabled World, credited Player 1/38 with class, kind, index,
# team, active flag, friendly 1<->8 relation) and BEFORE any XP is computed.  The thunk frame is [return][regs x8][flags]; the
# hook-time victim is its saved EAX and the credited Player its saved [ESP+0x10].
guard:
 pushfd
 pushad
 xor ebx,ebx
 cmp dword ptr [{CONTEXT:#x}],{ENCOUNTER}
 jne guarded
 cmp dword ptr [{COOP_FLAG:#x}],1
 jne guarded
 mov eax,[0x8bc564]
 test eax,eax
 jz guarded
 cmp eax,ebp
 jne guarded
 mov eax,[esp+0x44]
 mov ecx,[esp+0x5c]
 mov edx,[eax+{VICTIM_OWNER:#x}]
 cmp edx,1
 je party_victim
 cmp edx,38
 jne award
party_victim:
 mov ecx,[ecx+0x3b]
 cmp ecx,1
 je friendly
 cmp ecx,38
 je friendly
award:
 mov ebx,1
guarded:
 mov [esp+28],ebx
 popad
 popfd
 ret
friendly:
 popad
 popfd
 add esp,4
 popad
 popfd
 jmp {RETURN:#x}
'''


def build(address):
    thunk_address = address + THUNK_AT
    # two-pass: the guard address is needed by the thunk, the thunk address by the entry
    text = entry_source().replace('thunk_address', f'{thunk_address:#x}')
    head, labels = emitter.assemble(text, address, 'entry')
    if len(head) > THUNK_AT:
        raise ValueError('Bounded encounter XP entry exceeded')
    thunk = combat.thunk(thunk_address, actors=None, faction_base=FACTION, admission_guard=labels['guard'])
    machine = head + bytes(THUNK_AT - len(head)) + thunk
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded encounter XP page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels['entry'], labels['guard']


def plan(raw):
    verify(raw)
    machine, entry, _ = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, entry))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
