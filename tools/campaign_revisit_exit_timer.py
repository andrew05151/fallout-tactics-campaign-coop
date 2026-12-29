"""Alpha 3.2 layer 39: an authored encounter REVISIT runs the engine's exit-grid check, so the players can leave.

Native reproduction on the Alpha 3.2 foundation build (two Wine clients, forced original T01 "Farmer" encounter in a disposable test image, 2026-11-26,
``~/claude/alpha32-native/evidence/b35/``): the first visit's exit works; on the revisit both squads stand inside the exit region with the grid flag set (``World+0x1f4 == 1``, layer 20)
and nothing happens (the Nov 24 playtest report "the exit grids did not work on the second visit").  The GameMain exit timer flag ``GameMain+0x1be`` is 0 on both games, so neither
the stock check nor the co-op boundary (``campaign_encounter_exit.protected_placement``, ``cmp byte [GameMain+0x1be],1``) can ever see the party.

Cause: GameMain start arms that timer only when the campaign-mode predicate ``0x6a23f0`` holds (``call`` at ``0x47151c``; campaign mode 2, 3 or 4).  A revisit of a saved authored
location runs in campaign mode 1, and the T01 map (like the other authored specials) has no exit script of its own: its only trigger is "Exit Grid On".  The co-op return routes already
accept the revisit mode (``campaign_authored_encounter_admission.REVISIT_RETURN_MODE_ROUTES``); only the timer was missing.

This layer re-points that one ``call``: the stock predicate first, and only when it says no, in co-op mode, context 4, with an authored encounter selected (``[0xd0a040] != 0``), revisit
mode (``[0xd0a044] == 1``) and the manager in that same mode, the answer is yes.  Every other case keeps the stock result.  No save, map or trigger data changes.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, CONTEXT = 0x948000, 0xd02000
AUTHORED, AUTHORED_MODE = 0xd0a040, 0xd0a044            # literals (the admission module assembles at import; the tests compare them)
PREDICATE, MANAGER = 0x6a23f0, 0x8bdd2c
SITE, OLD = 0x47151c, bytes.fromhex('e8cf0e2300')       # call 0x6a23f0
CONTEXT_BYTES = {
    0x471516: bytes.fromhex('8b0d2cdd8b00'),            # mov ecx,[0x8bdd2c]
    0x471521: bytes.fromhex('84c074758daebe010000c6450001'),    # test al,al ; je skip ; lea ebp,[esi+0x1be] ; mov byte [ebp],1
    PREDICATE: bytes.fromhex('8b411483f802740d'),       # mov eax,[ecx+0x14] ; cmp eax,2 ; je yes
}
# Literal constant (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((SITE, 5),)


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT_BYTES.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock exit-timer block required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global armed
# thiscall, ECX = campaign manager; EAX is the answer.  ECX is preserved as the predicate preserves it.
armed:
 call {PREDICATE:#x}
 test al,al
 jnz done
 cmp dword ptr [{COOP:#x}],1
 jne done
 cmp dword ptr [{CONTEXT:#x}],4
 jne done
 cmp dword ptr [{AUTHORED:#x}],0
 je done
 cmp dword ptr [{AUTHORED_MODE:#x}],1
 jne done
 cmp dword ptr [ecx+0x14],1
 jne done
 mov eax,1
done:
 ret
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'armed')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded revisit exit-timer page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe8' + hotfix.rel32(SITE, labels['armed']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
