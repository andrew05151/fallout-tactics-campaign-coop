"""Final campaign content preparation: in an authored special encounter, a ``Selected`` unit count is the stock ``Alive`` count of the zone.

Z08 (Pitch Black) wakes its three Deathclaw groups with ``Quantity - Player`` conditions on Player 1 in three adjacent zones: groups 1 and 3 count
type ``Alive``, group 2 (trigger [3] 'Deathclaw Attack 2', six Deathclaws of controller 4) counts type ``Selected``.  The stock per-player count
(``0x4e0e20``) returns 0 for ``Selected`` whenever the global World is a multiplayer World (``0x4e1480``: ``[World+0x7c9] != 0`` jumps to the
``xor eax,eax`` exit ``0x4e1e0e``): unit selection is local interface state, so the original game does not count it in multiplayer.  In co-op the
second group therefore never attacks, for Host and Guest alike (``campaign_special_party_count`` adds the Guest's count through the same call, so
it is 0 too).  No other special uses ``Selected`` (Neon High review of the final content preparation, finding 2).

In single player the player moves into a zone with selected soldiers, so the condition is met when the squad walks in.  The co-op equivalent that
both games evaluate identically is the stock ``Alive`` count of the same zone, as zones 1 and 3 use it.  For a named zone that body counts every
unit on the player's list whose box the zone test ``0x4ffdd0`` accepts, without a hit-point check (only the ``Anywhere`` zone asks each actor
through its virtual ``+0x480``), so a corpse still on the list counts as it does for zones 1 and 3 (Sol High review 4).  This page continues the multiplayer case into the stock ``Alive``
body (``0x4e12ed``, the instruction after its type test), only when the co-op mode word is 1, the unified context is 4 (an encounter) and an
authored special is selected (``[0xd0a040] != 0``), the same gate as ``campaign_special_party_count``.  The two bodies run in the same frame: the
stack is at the function's base level, the exception state word ``[esp+0x64]`` is -1 and the temporary type string at ``[esp+0x6c]`` is
released at both addresses; the ``Alive`` body loads every register it uses (zone ``[esp+0x70]``, player ``[esp+0x10]``).  Single player keeps the
stock selected count (the page repeats the stock test and continues at ``0x4e1494`` with EDX = World and AL = 0 as before); story missions,
random encounters, the Bunkers and PvP keep the stock 0.  One site (the stock test, 20 bytes), one page.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, CONTEXT, AUTHORED, WORLD = 0x948000, 0xd02000, 0xd0a040, 0x8bc564
MULTIPLAYER = 0x7c9
SITE, SINGLE, ALIVE, ZERO = 0x4e1480, 0x4e1494, 0x4e12ed, 0x4e1e0e
OLD = bytes.fromhex('8b1564c58b00' '8a82c9070000' '84c0' '0f857a090000')    # mov edx,[World] ; mov al,[edx+0x7c9] ; test al,al ; jne 0x4e1e0e
HOOK_SPANS = ((SITE, len(OLD)),)
# The stock function as the page relies on it.
CONTEXT_BYTES = {
    0x4e1289: bytes.fromhex('68c4528900'),                           # push 'Alive' (the Alive type test)
    0x4e12e5: bytes.fromhex('84db0f8428010000'),                     # test bl,bl ; je 0x4e1415 (not Alive: the Selected test follows)
    0x4e12ed: bytes.fromhex('8b1544ea82008d4c246c52'),               # mov edx,[0x82ea44] ; lea ecx,[esp+0x6c] ; push edx (the Alive body)
    0x4e1304: bytes.fromhex('8b7c2470'),                             # mov edi,[esp+0x70] (the zone)
    0x4e1420: bytes.fromhex('6858e28900'),                           # push 'Selected' (the Selected type test)
    0x4e1461: bytes.fromhex('896c2464'),                             # mov [esp+0x64],ebp (exception state -1, as at 0x4e12ce)
    0x4e12ce: bytes.fromhex('896c2464'),
    0x4e1478: bytes.fromhex('84db0f842c010000'),                     # test bl,bl ; je 0x4e15ac (not Selected)
    0x4e1494: bytes.fromhex('8b7f4b33ed'),                           # mov edi,[edi+0x4b] ; xor ebp,ebp (the stock selected count)
    0x4e1e0e: bytes.fromhex('33c08b4c245c'),                         # xor eax,eax ; mov ecx,[esp+0x5c] (the zero exit)
}


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT_BYTES.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock per-player Selected count bytes required at {address:#x}')
    for address, text in ((0x89e258, b'Selected\0'), (0x8952c4, b'Alive\0')):
        at = offset(raw, address, len(text))
        if raw[at:at + len(text)] != text:
            raise ValueError(f'Exact stock quantity type name required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global selected
selected:
 mov edx,dword ptr ds:[{WORLD:#x}]
 mov al,byte ptr [edx+{MULTIPLAYER:#x}]
 test al,al
 jz {SINGLE:#x}
 cmp dword ptr [{COOP:#x}],1
 jne zero
 cmp dword ptr [{CONTEXT:#x}],4
 jne zero
 cmp dword ptr [{AUTHORED:#x}],0
 je zero
 jmp {ALIVE:#x}
zero:
 jmp {ZERO:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'selected')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded selected-count page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['selected']) + b'\x90' * (len(OLD) - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
