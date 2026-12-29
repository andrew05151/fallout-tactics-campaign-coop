"""V1.3: a dead soldier of a player who has not joined yet is kept, with what he carries.

At a World's first start (``0x4f53d0``) the game removes every unit of a human seat that nobody has claimed (``0x4f56c8``).  In a co-op
campaign the Guest's seat is such a seat when the Host enters a place from the World Map: the Guest's living soldiers are brought in
afterwards, but a soldier who died there is still on the Guest's controller in the kept map and was removed, body and equipment.  The
Host's dead soldiers are on no player's controller at all (the exit store ``0x6a31d0`` writes ``Player Index = 0`` for a unit that is not
alive) and stay, as in Solo Play.

In co-op a unit that the Actor's own alive test (vtable ``+0x480``, ``0x56df50``: HP above 0, no dead flag, animation not ``Death``; the
test the exit store uses) calls not alive now gets ``Player Index = 0`` and takes the game's ordinary path for a unit that stays
(``0x4f564a``).  A living unit is removed as before.  A unit that is already on controller 0 is left to the original too, so the unit
passes this place once at most.  Solo Play and ordinary multiplayer are unchanged.  Both games run the same code on the same World.

A body that an earlier build has already removed from a kept map is not brought back.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP = 0x948000
ALIVE_SLOT, OWNER = 0x480, 0x163            # Actor vtable slot of the alive test; the actor's Player Index
SITE, SITE_OLD = 0x4f56c8, bytes.fromhex('8b45008bcd')      # mov eax,[ebp] ; mov ecx,ebp
REMOVE_CALL = 0x4f56cd                      # call [eax+0x28]: the unit is removed
KEEP = 0x4f564a                             # the loop's path for a unit that stays; it reads the unit's controller itself
HOOK_SPANS = ((SITE, len(SITE_OLD)),)
CONTEXT_BYTES = {
    # player kind is human, seat not claimed, unit is an Actor
    0x4f56a5: bytes.fromhex('e866aafeff84c074278a460484c075208b55008bcdff92dc00000084c00f8464010000'),
    REMOVE_CALL: bytes.fromhex('ff5028e957010000'),
    KEEP: bytes.fromhex('8b8333070000c644241300'),
    0x4f5676: bytes.fromhex('8b8d630100003bca0f8da8010000'),
}


def verify(raw):
    for address, expected in ((SITE, SITE_OLD), *CONTEXT_BYTES.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact unclaimed seat removal bytes required at {address:#x}')   # also refuses a second application


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global stay

# EBP = the unit, EBX = the World, ESI = the seat's Player record; EAX, ECX, EDX are free here
stay:
 cmp dword ptr [{COOP:#x}],1
 jne remove
 mov eax,dword ptr [ebp]
 mov ecx,ebp
 call dword ptr [eax+{ALIVE_SLOT:#x}]
 test al,al
 jne remove
 cmp dword ptr [ebp+{OWNER:#x}],0
 je remove
 mov dword ptr [ebp+{OWNER:#x}],0
 jmp {KEEP:#x}
remove:
 mov eax,dword ptr [ebp]
 mov ecx,ebp
 jmp {REMOVE_CALL:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'stay')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded dead soldier page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['stay']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
