"""Alpha 4 layer 54: a saved Bunker that holds the recruit pool starts in co-op.

Defect (native, 2026-11-28; ours, present since the saved-Bunker World start was introduced): after anyone opens the Recruits
screen, the candidates stay in that Bunker World as Actors of Player 0 (the map's "Scenery" controller, kind 0).  The Bunker
World-start check (``campaign_bunker_xp_cache``, live copy at ``0x155e000``) admits a non-human Player that owns Actors only if
it is an AI (kind 1), so it refused such a World.  The engine then showed "Failed to start mission" from inside the loading
code, and its HUD redraw under that dialog faulted (``0x4e0848``): both games ended.  Every later Co-op Load of such a save and
every return to that Bunker failed (traced by exception throw ``0x63765d``, verifier state ``[0xd08000]==14``).

Every opening of the screen adds another dozen candidates (24 saved after two openings), so the check's 128-Actor limit
per Player would refuse the same Bunker again after about ten openings.

Rule: Player index 0 with its original kind 0 may own Actors, up to ``POOL_ACTORS`` of them (and the matching record
capacity).  Every other Player is judged as before, and the check still validates each of those Actors against the registry
(identity, class, owner) and builds its records like any other roster.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

POOL_ACTORS = 1024                       # candidates Scenery may hold (a Bunker map's registry holds 1000-2000 entities)
RECORD = 123                             # bytes of one per-Actor record; the vector's capacity may exceed its size
# Each site: (address, length, the compare it replaces).  EBX = Player index, ESI = Player at all three.
SIZE_SITE, SIZE_BACK = 0x155e2e3, 0x155e2e8          # cmp eax,128             (Actors owned)   ; ja invalid
KIND_SITE, KIND_BACK = 0x155e2fd, 0x155e304          # cmp dword [esi+0x159],1 (non-human kind) ; jne invalid
ROOM_SITE, ROOM_BACK = 0x155e3ed, 0x155e3f3          # cmp ecx,128*123         (record room)    ; ja invalid
# Literal constants (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((SIZE_SITE, 5), (KIND_SITE, 7), (ROOM_SITE, 6))
CONTEXT = (
    (0x155e2e0, bytes.fromhex('8b464f' '3d80000000' '0f87e9020000' '83fb01741983fb267414')),
    (0x155e2f8, bytes.fromhex('83f800747c' '83be5901000001' '0f85cd020000' 'eb6d')),
    (0x155e3e5, bytes.fromhex('8b8e55010000' '29c1' '81f9803d0000' '0f87de010000')),
)


def verify(raw):
    for address, expected in CONTEXT:
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact Bunker World-start roster check required at {address:#x}')     # refuses a second application


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global size,kind,room
size:
 cmp eax,128
 jbe size_back
 test ebx,ebx
 jne size_back
 cmp dword ptr [esi+0x159],0
 jne size_back
 cmp eax,{POOL_ACTORS}
size_back:
 jmp {SIZE_BACK:#x}
kind:
 cmp dword ptr [esi+0x159],1
 je kind_back
 test ebx,ebx
 jne kind_back
 cmp dword ptr [esi+0x159],ebx
kind_back:
 jmp {KIND_BACK:#x}
room:
 cmp ecx,128*{RECORD}
 jbe room_back
 test ebx,ebx
 jne room_back
 cmp dword ptr [esi+0x159],0
 jne room_back
 cmp ecx,{2 * POOL_ACTORS * RECORD}
room_back:
 jmp {ROOM_BACK:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'size')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded recruit pool page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(site, b'\xe9' + hotfix.rel32(site, labels[name]) + b'\x90' * (length - 5))
                     for (site, length), name in zip(HOOK_SPANS, ('size', 'kind', 'room'))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
