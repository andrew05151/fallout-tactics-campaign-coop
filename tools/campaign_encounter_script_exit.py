"""Alpha 3.2 layer 40: in a co-op encounter only the paired party exit ends the map; a script's Host-only exit condition can no longer strand both players.

Native reproduction (two Wine clients, forced original special Z26 in a disposable test image, 2026-11-26, ``~/claude/alpha32-native/evidence/b35/``): the Host's soldiers walked onto the
exit grid first, then the Guest's.  Nothing happened and nothing could any more: the map stayed open with both squads on the grid, and the engine's exit timer
(``GameMain+0x19d`` / ``+0x1be``) was cleared on both games, so the co-op exit boundary (``campaign_encounter_exit``) could not see the party.

Cause: fourteen original specials the co-op build admits (Z01-Z08, Z10, Z11, Z15, Z19, Z23, Z26) carry their own trigger ``All Alive at Exit Grid -> [Set Variable] End Mission``, whose
condition names **Player 1 only** (``Players at Exit Grid`` = one entry, player 1).  In co-op that is the Host alone: the script ends the mission as soon as the Host's soldiers are on the
grid, the co-op ending hook refuses an exit the two games have not agreed on, and the one-shot trigger has already fired.  The co-op exit of an encounter is the engine's own exit timer
with both parties (armed in campaign modes 2-4, and in revisit mode 1 by layer 39), as in the landscape encounters and T01-T04, which have no such script.

This layer re-points the head of the condition's context router (``0x6949b0``): in co-op mode with context 4 the script condition ``All Alive at Exit Grid`` is false; every other context
(Bunker, Freeport, Rock Falls, original single player and multiplayer) keeps its previous route.  The co-op placement test calls the native predicate directly, not through this entry,
and is unaffected.  Known limit: the script's campaign variable (``CVAR_Zxx_VISITED``, in two maps a second flag) is not set by this route.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, CONTEXT = 0x948000, 0xd02000
ENCOUNTER = 4
SITE, BYTES = 0x6949b0, 6                       # the condition entry: jmp <context router> ; nop
CONTEXT_BYTES = {
    0x6949b6: bytes.fromhex('6aff68dfe77e00'),  # the native body continues: push -1 ; push 0x7ee7df
    0x694c71: bytes.fromhex('32c08b4c243c'),    # its false result: xor al,al ; ...
}
ROUTER_HEAD = bytes.fromhex('9c833d0020d00003')   # the accepted router: pushfd ; cmp dword [0xd02000],3
HOOK_SPANS = ((SITE, BYTES),)                   # also a span of the frozen contract: both are checked against the composed image


def previous(raw):
    at = offset(raw, SITE, BYTES)
    if raw[at] != 0xe9 or raw[at + 5] != 0x90:
        raise ValueError('Exact re-pointed exit condition entry required')
    for address, expected in CONTEXT_BYTES.items():
        where = offset(raw, address, len(expected))
        if raw[where:where + len(expected)] != expected:
            raise ValueError(f'Exact native exit condition bytes required at {address:#x}')
    prior = hotfix.jump_target(raw, SITE)
    where = offset(raw, prior, len(ROUTER_HEAD))
    if raw[where:where + len(ROUTER_HEAD)] != ROUTER_HEAD:
        raise ValueError('Exact accepted exit condition context router required')       # also refuses a second application
    return prior


def source(prior):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global condition
# thiscall bool: ECX = the trigger condition, result in AL, plain return.
condition:
 pushfd
 cmp dword ptr [{COOP:#x}],1
 jne route
 cmp dword ptr [{CONTEXT:#x}],{ENCOUNTER}
 jne route
 popfd
 xor eax,eax
 ret
route:
 popfd
 jmp {prior:#x}
'''


def build(address, prior):
    machine, labels = emitter.assemble(source(prior), address, 'condition')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded encounter script-exit page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    prior = previous(raw)
    machine, labels = build(hotfix.next_page_address(raw), prior)
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['condition']) + b'\x90')]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
